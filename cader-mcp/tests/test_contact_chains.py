"""Native cross-net traces must follow observed contact points, never proximity."""

import json
import runpy
from pathlib import Path

import pytest

from cader_mcp.engineering import build, digest
from cader_mcp.native_connections import verify_connections

ezdxf = pytest.importorskip("ezdxf")


def _sheet(paths, end=10):
    doc = ezdxf.new()
    doc.blocks.new("P")
    ms = doc.modelspace()
    for ref, x in (("A", 0), ("B", 100)):
        ms.add_blockref("P", (x, -10)).add_attrib("REF", ref)
        ms.add_line((x, -10), (x, end), dxfattribs={"layer": "W"})
    handles = [ms.add_line(a, b, dxfattribs={"layer": "W"}).dxf.handle for a, b in paths]
    return doc, handles


def _check(doc, groups=None, junctions=None):
    return verify_connections(
        doc,
        wire_layers=["W"],
        reference_attribute="REF",
        block_ports={"P": {"p": [0, 0]}},
        expected_nets=groups or [["A:p"], ["B:p"]],
        junctions=junctions,
    )


def test_two_independent_chains_and_wrong_contact_block_entire_copy(tmp_path):
    demo = runpy.run_path(
        str(Path(__file__).resolve().parents[2] / "benchmark/make_repair_demo.py")
    )
    source = tmp_path / "chains.dxf"
    demo["drawing"]("chains").saveas(source)
    reference = tmp_path / "chains.json"
    reference.write_text(json.dumps(demo["reference"](source)), encoding="utf8")
    original = digest(source)
    run = tmp_path / "run"
    run.mkdir()
    with pytest.raises(ValueError):
        build(source, run, original, network=reference, repair_multiple=7)
    assert digest(source) == original and not (run / "sheet-1").exists()
    proof = json.loads((run / "network-diagnostic.json").read_bytes())
    assert (proof["false_pair_count"], proof["missed_pair_count"]) == (7, 6)
    a, b = [g for g in proof["fault_groups"] if g["code"] == "merged_nets"]
    found = sorted(a["contact_evidence"], key=lambda e: len(e["wires"]))
    assert [e["kind"] for e in found] == ["chain", "chain"]
    assert [len(e["wires"]) for e in found] == [2, 3]
    assert found[0]["via"] == [[80, 160, 0]]
    assert found[1]["via"] == [[135, 171, 0], [135, 137, 0]]
    assert b["contact_evidence"][0]["kind"] == "contact"


@pytest.mark.parametrize("count", [2, 3, 9, 1050])
@pytest.mark.parametrize("reverse", [True, False])
def test_trace_order_is_independent_of_entity_order(count, reverse):
    points = [(100 * i / count, 0) for i in range(count + 1)]
    seq = list(zip(points, points[1:], strict=False))
    doc, handles = _sheet([(b, a) for a, b in reversed(seq)] if reverse else seq, end=0)
    verdict = _check(doc)
    assert verdict["false_pair_count"] == 1 and not verdict["passed"]
    (entry,) = verdict["fault_groups"][0]["contact_evidence"]
    assert entry == dict(
        kind="chain",
        wires=handles[::-1] if reverse else handles,
        via=[[*p, 0] for p in points[1:-1]],
        contacts=[dict(point=[0, 0, 0], net=0), dict(point=[100, 0, 0], net=1)],
    )
    healthy = _check(doc, [["A:p", "B:p"]])
    assert healthy["passed"] and not healthy["fault_groups"]


def test_no_path_inference_across_a_gap_or_unmarked_crossover():
    doc, _ = _sheet([((0, 0), (50, 0)), ((50.01, 0), (100, 0))])
    assert _check(doc)["false_pair_count"] == 0
    doc, _ = _sheet([((0, 0), (60, 0)), ((50, -5), (50, 5)), ((50, 5), (100, 5))])
    assert _check(doc)["false_pair_count"] == 0
    (entry,) = _check(doc, junctions=[[50, 0]])["fault_groups"][0]["contact_evidence"]
    assert entry["via"] == [[50, 0, 0], [50, 5, 0]]


@pytest.mark.parametrize(
    "extra",
    [
        [((50, 0), (50, 5))],
        [((30, 0), (30, 6))],
        [((30, 0), (30, 6)), ((30, 6), (50, 6)), ((50, 6), (50, 0))],
        [((0, 3), (50, 0))],
    ],
)
def test_branched_and_cyclic_paths_are_not_unique(extra):
    doc, _ = _sheet([((0, 0), (50, 0)), ((50, 0), (100, 0)), *extra])
    verdict = _check(doc)
    assert verdict["false_pair_count"] == 1
    assert not verdict["fault_groups"][0]["contact_evidence"]


def _three_net(reverse=False, extra=None, cut=False):
    paths = [
        ((50, 0), (0, 0)),
        ((50, 0), (100, 0)),
        ((50, 0), (50, 10)),
        ((50, 10), (50, 19 if cut else 20)),
    ]
    paths.extend(extra or [])
    if reverse:
        paths = [(b, a) for a, b in reversed(paths)]
    doc, handles = _sheet(paths)
    ms = doc.modelspace()
    ms.add_blockref("P", (40, 20)).add_attrib("REF", "C")
    ms.add_line((40, 20), (60, 20), dxfattribs={"layer": "W"})
    return doc, list(reversed(handles)) if reverse else handles


@pytest.mark.parametrize("reverse", [False, True])
def test_fork_paths_follow_the_three_original_net_contacts(reverse):
    doc, h = _three_net(reverse)
    result = _check(doc, groups=[["B:p"], ["C:p"], ["A:p"]])
    assert not result["passed"] and result["false_pair_count"] == 3
    (fork,) = result["fault_groups"][0]["contact_evidence"]
    assert fork == dict(
        kind="fork",
        point=[50, 0, 0],
        arms=[
            dict(wires=[h[1]], via=[], contact=dict(net=0, point=[100, 0, 0])),
            dict(wires=h[2:], via=[[50, 10, 0]], contact=dict(net=1, point=[50, 20, 0])),
            dict(wires=[h[0]], via=[], contact=dict(net=2, point=[0, 0, 0])),
        ],
    )


@pytest.mark.parametrize(
    "change",
    ["loose", "duplicate_net", "fourth", "cycle", "tap", "twice", "unlabelled", "interior"],
)
def test_incomplete_or_ambiguous_fork_is_not_a_three_net_witness(change):
    extras = {
        "fourth": [((50, 0), (50, -5))],
        "cycle": [((50, 10), (70, 10)), ((70, 10), (70, 0))],
        "tap": [((25, 0), (25, 5))],
        "twice": [((50, 10), (65, 10)), ((50, 10), (35, 10))],
    }
    doc, h = _three_net(extra=extras.get(change), cut=change == "loose")
    if change == "interior":
        doc.entitydb[h[0]].dxf.end = (-5, 0)
    groups = [["A:p"], ["B:p"], ["C:p"]]
    if change == "duplicate_net":
        groups = [["A:p", "C:p"], ["B:p"]]
    if change == "unlabelled":
        groups.pop()
    check = _check(doc, groups=groups)
    assert not check["passed"]
    assert all(
        e["kind"] != "fork"
        for fault in check["fault_groups"]
        for e in fault.get("contact_evidence", [])
    )


def test_parallel_bridge_fork_and_split_net_are_all_reported(tmp_path):
    demo = runpy.run_path(
        str(Path(__file__).resolve().parents[2] / "benchmark/make_repair_demo.py")
    )
    src = tmp_path / "fork.dxf"
    demo["drawing"]("fork").saveas(src)
    net = src.with_suffix(".json")
    net.write_text(json.dumps(demo["reference"](src)), encoding="utf8")
    original = digest(src)
    run = tmp_path / "check"
    run.mkdir()
    with pytest.raises(ValueError):
        build(src, run, original, network=net, repair_multiple=7)
    assert digest(src) == original and not (run / "sheet-1").exists()
    report = json.loads((run / "network-diagnostic.json").read_bytes())
    assert report["missed_pair_count"] == 5 and report["false_pair_count"] == 24
    (merged,) = [g for g in report["fault_groups"] if g["code"] == "merged_nets"]
    assert merged["nets"] == [0, 1, 2] and merged["split_members"] == [0]
    bridge, fork = merged["contact_evidence"]
    assert bridge["kind"] == "bridge" and fork["kind"] == "fork"
    assert [len(arm["wires"]) for arm in fork["arms"]] == [1, 1, 3]
    assert fork["arms"][2]["via"] == [[200, 151, 0], [200, 100, 0]]


@pytest.mark.parametrize("reverse", [True, False])
def test_folded_back_last_wire_does_not_create_an_early_anchor(reverse):
    doc, _ = _three_net(reverse)
    # The final arm goes from y=10 up to 20 and folds back on the
    # C-anchored conductor. The contact at y=10 is ambiguous.
    ms = doc.modelspace()
    ms.delete_entity(ms.query("LINE")[-1])
    ms.add_lwpolyline([(50, 20), (50, 10), (40, 10)], dxfattribs={"layer": "W"})
    ms.query("INSERT")[-1].dxf.insert = (40, 10)
    result = _check(doc, groups=[["A:p"], ["B:p"], ["C:p"]])
    assert result["false_pair_count"] == 3
    assert not any(
        e["kind"] == "fork" for g in result["fault_groups"] for e in g.get("contact_evidence", [])
    )
