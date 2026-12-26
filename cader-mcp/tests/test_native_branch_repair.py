"""Independent expected connectivity on new synthetic DXF inputs."""

import json

import pytest

from cader_mcp.engineering import build, digest
from cader_mcp.native_branch_repair import plan_branch

ezdxf = pytest.importorskip("ezdxf")
WIRE = {"layer": "WIRE"}


def sample(*, poly=False, gap=0.5, mark=True):
    doc = ezdxf.new("R2018")
    doc.layers.new("WIRE")
    doc.blocks.new("PIN").add_circle((0, 0), 0.15)
    ms = doc.modelspace()
    for name, pos in (("A", (-5, 10)), ("B", (5, 10)), ("C", (0, 0))):
        e = ms.add_blockref("PIN", pos)
        if mark:
            e.add_attrib("REF", name, pos)
    ms.add_line((-5, 10), (5, 10), dxfattribs=WIRE)
    if poly:
        ms.add_lwpolyline([(0, 10 - gap), (0, 0)], dxfattribs=WIRE)
    else:
        ms.add_line((0, 0), (0, 10 - gap), dxfattribs=WIRE)
    params = dict(
        wire_layers=["WIRE"],
        reference_attribute="REF",
        block_ports={"PIN": {"p": [0, 0, 0]}},
        expected_nets=[["A:p", "B:p", "C:p"]],
    )
    return doc, params


def prepare(root, doc, params):
    source, net = root / "sample.dxf", root / "net.json"
    doc.saveas(source)
    net.write_text(json.dumps(dict(sha256=digest(source), **params)), encoding="utf8")
    return source, net


@pytest.mark.parametrize("poly", [True, False])
def test_fix_and_reopen(tmp_path, poly):
    doc, params = sample(poly=poly)
    source, net = prepare(tmp_path, doc, params)
    expected = digest(source)
    sheet = tmp_path / "sheet-1"
    out = build(source, tmp_path, expected, network=net, repair_branch=0.5)
    assert digest(source) == expected
    assert out["edits"] == 1 and out["sheets"][0]["network_passed"]
    assert not out["engineering_verified"]
    audit = json.loads((sheet / "model.json").read_bytes())["verification"]
    assert audit["network"]["passed"] and audit["revision"]["inverse_checked"]
    proof_file = sheet / "branch-repair.json"
    assert digest(proof_file) == out["branch_repair"]["sha256"]
    proof = json.loads(proof_file.read_bytes())
    assert proof["sha256"] == expected and proof["network_sha256"] == digest(net)
    assert proof["anchor"] == "C:p" and proof["missed_pairs"] == 2
    assert not proof["before"]["passed"] and proof["simulated"] == audit["network"]
    undo = json.loads((sheet / "rollback.json").read_bytes())
    assert undo["sha256"] == digest(sheet / "drawing.dxf")
    assert list(undo["edits"][0]["endpoint"].values()) == [[0, 9.5, 0]]
    restored = tmp_path / "restored"
    restored.mkdir()
    build(sheet / "drawing.dxf", restored, undo["sha256"], edits=sheet / "rollback.json")
    reopened = ezdxf.readfile(restored / "sheet-1/drawing.dxf")
    wire = reopened.entitydb[proof["edits"][0]["handle"]]
    assert (wire[0][1] if poly else wire.dxf.end.y) == 9.5


@pytest.mark.parametrize("limit", [0, -1, True, None, 0.49, "1", float("inf"), float("nan")])
def test_no_unbounded_repair(tmp_path, limit):
    doc, params = sample()
    source, _ = prepare(tmp_path, doc, params)
    with pytest.raises(ValueError):
        plan_branch(source, params, max_gap=limit)


@pytest.mark.parametrize(
    "case",
    ["missing", "labels", "typo", "truth", "tolerance", "two", "healthy", "large", "layers"],
)
def test_refused_before_copy(tmp_path, case):
    doc, params = sample(mark=case != "labels", gap={"healthy": 0, "large": 3}.get(case, 0.5))
    if case == "missing":
        params.pop("reference_attribute")
    if case == "typo":
        params["expected_nets"][0][-1] = "D:p"
    if case == "truth":
        params["expected_nets"] = [["A:p", "C:p"], ["B:p"]]
    if case == "tolerance":
        params["tolerance"] = 0.01
    if case == "two":
        doc.modelspace().add_line((-5, 10), (-5, 15), dxfattribs=WIRE)
    if case == "layers":
        params["wire_layers"].append("AUX")
    source, net = prepare(tmp_path, doc, params)
    sha = digest(source)
    with pytest.raises(ValueError):
        build(source, tmp_path, sha, network=net, repair_branch=5)
    assert digest(source) == sha
    assert not (tmp_path / "manifest.json").exists()
    assert not (tmp_path / "sheet-1/drawing.dxf").exists()


def test_only_simulation_can_disambiguate_equal_counts(tmp_path):
    doc, params = sample()
    ms = doc.modelspace()
    for name, pos in (("D", (-5, 20)), ("E", (5, 20))):
        ms.add_blockref("PIN", pos).add_attrib("REF", name, pos)
    ms.add_line((-5, 20), (5, 20), dxfattribs=WIRE)
    # Two pairs missing, but with the other host. Nearest geometry would short A and C.
    params["expected_nets"] = [["A:p", "B:p"], ["C:p", "D:p", "E:p"]]
    source, _ = prepare(tmp_path, doc, params)
    with pytest.raises(ValueError, match="simulated repair failed"):
        plan_branch(source, params, max_gap=1)


@pytest.mark.parametrize("case", ["changed", "duplicate", "missing", "manual"])
def test_ambiguous_requests_stop_before_edit(tmp_path, case):
    doc, params = sample()
    source, net = prepare(tmp_path, doc, params)
    if case == "changed":
        net.write_bytes(net.read_bytes().replace(digest(source).encode(), b"0" * 64))
    elif case == "duplicate":
        net.write_bytes(b'{"expected_nets":[],' + net.read_bytes()[1:])
    with pytest.raises(ValueError):
        build(
            source,
            tmp_path,
            digest(source),
            network=None if case == "missing" else net,
            repair_branch=1,
            edits=net if case == "manual" else None,
        )
    assert not (tmp_path / "sheet-1").exists()


def test_post_edit_must_match_simulation_before_dwg_save(tmp_path, monkeypatch):
    from cader_mcp import engineering

    doc, params = sample()
    source, net = prepare(tmp_path, doc, params)
    monkeypatch.setattr(engineering, "check_network", lambda *_: {"passed": True})
    monkeypatch.setattr(
        "cader_mcp.native_dwg.save_copy", lambda *_: pytest.fail("must not dispatch")
    )
    with pytest.raises(ValueError, match="differs from simulation"):
        build(
            source,
            tmp_path,
            digest(source),
            network=net,
            repair_branch=1,
            autocad=True,
            save_dwg=True,
        )
    assert not (tmp_path / "manifest.json").exists()
