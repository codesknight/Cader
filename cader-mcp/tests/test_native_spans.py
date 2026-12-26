"""Local geometry and independently specified terminal truth on synthetic devices."""

import json

import pytest

from cader_mcp.corpus_audit import digest
from cader_mcp.native_connections import verify_connections
from cader_mcp.native_spans import DeviceSpans, SymbolIndex
from cader_mcp.span_benchmark import direct_spans, run_trial

ezdxf = pytest.importorskip("ezdxf")
WIRE = {"layer": "wire"}


def fixture(version="R2018", *, count=4, poly=False):
    doc = ezdxf.new(version)
    doc.layers.new("wire")
    block = doc.blocks.new("contact", base_point=(20, 3))
    block.add_line((19, 3), (20, 3))
    ms = doc.modelspace()
    handles = []
    for i in range(count):
        y = 5 * i
        for x, side in [(0, "L"), (10, "R")]:
            ref = ms.add_blockref("contact", (x, y), dxfattribs={"xscale": -1 if x else 1})
            ref.add_attrib("ID", f"{side}{i}", (x, y))
        if poly:
            wire = ms.add_lwpolyline([(0, y), (10, y)], dxfattribs=WIRE)
        else:
            wire = ms.add_line((0, y), (10, y), dxfattribs=WIRE)
        handles.append(wire.dxf.handle)
    return doc, handles


def truth():
    return dict(
        block_ports={"contact": {"P": [0, 0]}},
        expected_nets=[[f"L{i}:P", f"R{i}:P"] for i in range(4)],
        reference_attribute="ID",
    )


@pytest.mark.parametrize("version", ["R2018", "R2000"])
@pytest.mark.parametrize("poly", [False, True])
@pytest.mark.parametrize("side", [0, 1])
def test_autonomous_selection_and_independent_netlist(tmp_path, side, version, poly):
    doc, handles = fixture(version, poly=poly)
    source = tmp_path / "input.dxf"
    doc.saveas(source)
    sha = digest(source)
    out = tmp_path / "trial"
    args = dict(sha256=sha, wire_layer="WIRE", handle=handles[2], side=side, max_gap=0.75)
    report = run_trial(source, out, **args, network=truth())
    assert report["same_handle"] and report["same_ports"] and report["exact_native"]
    assert report["missing_before"] == 1 and report["added_before"] == 0
    assert report["expected_contacts"] == 8
    assert report["missing_after"] == report["added_after"] == 0
    assert not report["engineering_verified"] and report["electrical_verified"]
    assert digest(source) == sha and report["inverse_checked"]
    assert report["network"]["damaged"]["missed_pairs"] == [["L2:P", "R2:P"]]
    assert report["undo_reopened"] and not report["comparison"]["changed"]
    assert not verify_connections(
        ezdxf.readfile(out / "undo.dxf"), wire_layers=["wire"], **truth()
    )["passed"]
    assert json.loads((out / "undo.json").read_bytes())["sha256"] == digest(out / "trial.dxf")
    with pytest.raises(FileExistsError):
        run_trial(source, out, **args)
    with pytest.raises(ValueError, match="changed source"):
        run_trial(source, out, **(args | {"sha256": "0" * 64}))


@pytest.mark.parametrize(
    "fault,status",
    [
        ("cross", "obstructed"),
        ("touch", "obstructed"),
        ("duplicate", "ambiguous_gap"),
        ("near", "no_match"),
        ("offplane", "no_match"),
        ("arc", "review"),
        ("locked", "unsupported"),
        ("witness", "insufficient_witnesses"),
        ("array", "review"),
    ],
)
def test_do_not_guess_through_obstructions_and_ambiguity(fault, status):
    doc, handles = fixture(count=1 if fault == "witness" else 4)
    ms = doc.modelspace()
    h = handles[0]
    doc.entitydb[h].dxf.end = (9.5, 0)
    if fault == "cross":
        ms.add_line((9.75, -2), (9.75, 2), dxfattribs=WIRE)
    elif fault == "touch":
        ms.add_line((10, 0), (10, 2), dxfattribs=WIRE)
    elif fault == "duplicate":
        ms.add_blockref("contact", (10, 0))
    elif fault == "near":
        doc.entitydb[h].dxf.end = (9.5, 0.01)
    elif fault == "offplane":
        doc.entitydb[h].dxf.end = (9.5, 0, 1)
    elif fault == "arc":
        ms.add_arc((30, 0), 2, 0, 90, dxfattribs=WIRE)
    elif fault == "locked":
        doc.layers.get("wire").lock()
    elif fault == "array":
        ms.add_blockref("contact", (30, 0)).grid(size=(2, 2), spacing=(1, 1))
    view = DeviceSpans(doc, wire_layers=["wire"])
    item = view.inspect(h, max_gap=0.75)
    assert item["status"] == status and "edit" not in item


def test_port_support_excludes_both_subjects_and_limits_repair_length():
    doc, handles = fixture(count=2)
    view = DeviceSpans(doc, wire_layers=["wire"])
    assert len(list(direct_spans(view))) == 2
    for h in handles:
        result = view.inspect(h, max_gap=1)
        for peers in result["witnesses"]:
            assert len(peers) == 2 and set(peers).isdisjoint(p[0] for p in result["ports"])
    doc.entitydb[handles[0]].dxf.end = (7, 0)
    view = DeviceSpans(doc, wire_layers=["wire"])
    assert view.inspect(handles[0], max_gap=5)["status"] == "no_match"
    with pytest.raises(ValueError):
        view.inspect(handles[0], max_gap=float("nan"))
    with pytest.raises(ValueError):
        DeviceSpans(doc, wire_layers=[])


def test_symbol_from_anonymous_geometry_refuses_aliases_and_partial_outlines():
    doc = ezdxf.new()
    for name in ("device", "alias"):
        block = doc.blocks.new(name, base_point=(2, 3))
        block.add_line((2, 3), (3, 3))
        block.add_lwpolyline([(3, 3), (3, 5), (4, 5)])
        block.add_circle((3, 4), 0.2)
        if name == "device":
            ref = doc.modelspace().add_blockref(
                name, (30, 25), dxfattribs={"xscale": 2, "yscale": 2, "rotation": 90}
            )
            query = list(ref.virtual_entities())
            index = SymbolIndex(doc)
            assert index.identify(reversed(query)) == {"status": "matched", "block": name}
            assert index.identify([*query, ref])["status"] == "unmatched"
    assert SymbolIndex(doc).identify(query) == {"status": "ambiguous"}


def test_two_plausible_faults_never_select_a_wire_by_order(tmp_path):
    doc, handles = fixture()
    doc.entitydb[handles[1]].dxf.end = (9.5, 5)
    source = tmp_path / "source.dxf"
    doc.saveas(source)
    out = tmp_path / "case"
    report = run_trial(
        source, out, sha256=digest(source), wire_layer="wire", handle=handles[0], side=1, max_gap=1
    )
    assert report["status"] == "ambiguous"
    assert not (out / "trial.dxf").exists()


def test_exact_restoration_cannot_overrule_an_independent_net_conflict(tmp_path):
    doc, handles = fixture("R2000", poly=True)
    source = tmp_path / "source.dxf"
    doc.saveas(source)
    network = truth()
    network["expected_nets"] = [["L0:P", "R1:P"], ["R0:P", "L1:P"], *network["expected_nets"][2:]]
    report = run_trial(
        source,
        tmp_path / "case",
        sha256=digest(source),
        wire_layer="wire",
        handle=handles[0],
        side=1,
        max_gap=1,
        network=network,
    )
    assert report["exact_native"] and not report["electrical_verified"]
    assert report["network"]["trial"]["false_pair_count"] == 2
    assert not report["engineering_verified"]


def test_contact_graph_distinguishes_a_branch_from_an_unmarked_crossover():
    doc, handles = fixture()
    ms = doc.modelspace()
    crossing = ms.add_line((4, -1), (4, 1), dxfattribs=WIRE)
    branch = ms.add_line((5, 0), (5, 1), dxfattribs=WIRE)
    view = DeviceSpans(doc, wire_layers=["wire"])
    assert {edge for edge in view.contact_graph() if edge[0] == "wire"} == {
        ("wire", branch.dxf.handle, 0, handles[0])
    }
    assert all(crossing.dxf.handle not in edge for edge in view.contact_graph())
