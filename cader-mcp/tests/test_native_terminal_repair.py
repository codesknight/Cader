"""Source-bound pin-to-pin repairs on synthetic devices with independent terminal names."""

import json
import math

import pytest

from cader_mcp.engineering import build, digest
from cader_mcp.native_branch_repair import plan_branch
from cader_mcp.native_terminal_repair import plan_terminal

ezdxf = pytest.importorskip("ezdxf")


def example(*, angle=0, poly=False, gap=0.5, shift=0, flip=False):
    doc = ezdxf.new("R2018")
    doc.layers.new("WIRE")
    block = doc.blocks.new("LOAD")
    block.add_lwpolyline([(-4, -1), (-1, -1), (-1, 1), (-4, 1)], close=True)
    block.add_line((-1, 0), (0, 0))

    def rotate(x, y):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        return x * c - y * s, x * s + y * c

    entities = doc.modelspace()
    for name, xy, turn in [("X1", (0, 0), 0), ("X2", (10, shift), 0 if flip else 180)]:
        at = rotate(*xy)
        ref = entities.add_blockref("LOAD", at, dxfattribs={"rotation": angle + turn})
        ref.add_attrib("REF", name, rotate(xy[0], xy[1] + 2), dxfattribs={"height": 0.3})
    start, end = (0, 0), rotate(10 - gap, 0)
    if poly:
        entities.add_lwpolyline([end, start], dxfattribs={"layer": "WIRE"})
    else:
        entities.add_line(start, end, dxfattribs={"layer": "WIRE"})
    net = dict(
        wire_layers=["WIRE"],
        reference_attribute="REF",
        block_ports={"LOAD": {"p": [0, 0, 0]}},
        expected_nets=[["X1:p", "X2:p"]],
    )
    return doc, net


def files(tmp_path, doc, net):
    source = tmp_path / "source.dxf"
    network = tmp_path / "network.json"
    doc.saveas(source)
    network.write_text(json.dumps(dict(sha256=digest(source), **net)))
    return source, network


@pytest.mark.parametrize("angle", [0, 90, -30, 180, 237])
@pytest.mark.parametrize("poly", [True, False])
def test_recover_terminal_and_restore_unconnected_source(tmp_path, angle, poly):
    doc, net = example(poly=poly, angle=angle)
    src, ref = files(tmp_path, doc, net)
    sha = digest(src)
    out = build(src, tmp_path, sha, network=ref, repair_terminal=0.6)
    assert digest(src) == sha and out["edits"] == 1 and not out["engineering_verified"]
    assert out["sheets"][0]["network_passed"] and "branch_repair" not in out
    proof_file = tmp_path / "sheet-1/terminal-repair.json"
    proof = json.loads(proof_file.read_bytes())
    assert out["terminal_repair"]["sha256"] == digest(proof_file)
    assert proof["network_sha256"] == digest(ref) and proof["gap"] == pytest.approx(0.5)
    assert proof["anchor"] == "X1:p" and proof["terminal"] == "X2:p"
    assert proof["before"]["missed_pairs"] == [["X1:p", "X2:p"]]
    assert proof["simulated"]["actual_nets"] == [["X1:p", "X2:p"]]
    side = "start" if poly else "end"
    assert proof["edits"][0]["endpoint"] == {side: proof["before"]["ports"]["X2:p"]}
    rollback = tmp_path / "sheet-1/rollback.json"
    undo = tmp_path / "undo"
    undo.mkdir()
    revised = tmp_path / "sheet-1/drawing.dxf"
    build(revised, undo, digest(revised), edits=rollback)
    record = json.loads((undo / "sheet-1/model.json").read_bytes())
    assert record["verification"]["revision"]["rollback_verified"]


@pytest.mark.parametrize(
    "case",
    [
        "wrong-facing",
        "off-axis",
        "healthy",
        "too-far",
        "behind",
        "low-limit",
        "crossing",
        "body",
        "no-tip",
        "reference",
        "bad-net",
        "no-attribute",
        "bent",
        "elevation",
        "two-modes",
    ],
)
def test_refuse_unsafe_or_unsupported_terminal_before_edit(tmp_path, case):
    doc, net = example(
        flip=case == "wrong-facing",
        shift=0.01 if case == "off-axis" else 0,
        gap={"healthy": 0, "too-far": 3, "behind": -0.5}.get(case, 0.5),
    )
    ms = doc.modelspace()
    if case == "no-tip":
        block = doc.blocks.get("LOAD")
        block.delete_entity(block.query("LINE").first)
    elif case == "reference":
        net["block_ports"]["LOAD"]["p"] = [-0.5, 0, 0]
    elif case == "bad-net":
        net["expected_nets"] = [["X1:p"], ["X2:p"]]
    elif case == "no-attribute":
        del net["reference_attribute"]
    elif case == "bent":
        ms.delete_entity(ms.query("LINE").first)
        ms.add_lwpolyline([(0, 0), (5, 1), (9.5, 0)], dxfattribs={"layer": "WIRE"})
    elif case == "elevation":
        ms.query("LINE").first.dxf.end = (9.5, 0, 0.1)
    elif case == "crossing":
        for name, p in (("K1", (9.75, -5)), ("K2", (9.75, 5))):
            ms.add_blockref("LOAD", p).add_attrib("REF", name, p)
        ms.add_line((9.75, -5), (9.75, 5), dxfattribs={"layer": "WIRE"})
        net["expected_nets"].append(["K1:p", "K2:p"])
    elif case == "body":
        doc.blocks.get("LOAD").add_circle((-0.25, 0), 0.45)
    src, ref = files(tmp_path, doc, net)
    sha = digest(src)
    with pytest.raises(ValueError):
        build(
            src,
            tmp_path,
            sha,
            network=ref,
            repair_terminal=0.4 if case == "low-limit" else 4,
            repair_branch=1 if case == "two-modes" else None,
        )
    assert digest(src) == sha
    assert not (tmp_path / "manifest.json").exists()
    assert not (tmp_path / "sheet-1/drawing.dxf").exists()


def test_never_reinterpret_a_branch_as_a_terminal(tmp_path):
    doc, net = example()
    src, _ = files(tmp_path, doc, net)
    with pytest.raises(ValueError, match="expected one open end"):
        plan_branch(src, net, max_gap=1)
    assert plan_terminal(src, net, max_gap=1)["simulated"]["passed"]


def test_offset_ports_relative_to_nonzero_base_and_scaled_instances(tmp_path):
    doc, net = example()
    ms = doc.modelspace()
    original = doc.blocks.get("LOAD")
    original.block.dxf.base_point = (-1, 0)
    net["block_ports"]["LOAD"]["p"] = [1, 0]
    for ref, scale, pos in zip(ms.query("INSERT"), (2, 3), (-2, 13), strict=True):
        ref.dxf.insert = (pos, 0)
        ref.dxf.xscale = ref.dxf.yscale = scale
    src, _ = files(tmp_path, doc, net)
    plan = plan_terminal(src, net, max_gap=0.6)
    assert plan["gap"] == pytest.approx(0.5)
    assert plan["edits"][0]["endpoint"]["end"] == pytest.approx([10, 0, 0])


def test_declared_port_near_but_outside_wire_plane_cannot_be_pulled_down(tmp_path):
    doc, net = example()
    target = list(doc.modelspace().query("INSERT"))[1]
    target.dxf.insert = (10, 0, 1e-7)
    src, _ = files(tmp_path, doc, net)
    with pytest.raises(ValueError, match="straight extension"):
        plan_terminal(src, net, max_gap=0.6)


@pytest.mark.parametrize("angle", [0, 35, 90])
@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("poly", [True, False])
def test_pin_direction_uses_only_the_adjacent_transformed_segment(tmp_path, angle, reverse, poly):
    doc, net = example(angle=angle, poly=poly)
    block = doc.blocks.get("LOAD")
    block.delete_entity(block.query("LINE").first)
    path = [(-1, 0.75), (-0.7, 0.75), (-0.7, 0), (0, 0)]
    block.add_lwpolyline(path[::-1] if reverse else path)
    src, ref = files(tmp_path, doc, net)
    result = build(src, tmp_path, digest(src), network=ref, repair_terminal=0.6)
    assert result["terminal_repair"]["gap"] == pytest.approx(0.5)
    assert result["sheets"][0]["network_passed"] and result["edits"] == 1
    proof = json.loads((tmp_path / "sheet-1/terminal-repair.json").read_bytes())
    assert proof["simulated"]["passed"] and proof["before"]["missed_pair_count"] == 1


@pytest.mark.parametrize("case", ["closed", "arc", "repeated", "flat", "wrong", "other"])
def test_never_use_a_chord_or_internal_vertex_as_a_pin(tmp_path, case):
    doc, net = example()
    block = doc.blocks.get("LOAD")
    if case != "other":
        block.delete_entity(block.query("LINE").first)
    paths = {
        "repeated": [(-1, 0), (0, 0), (-0.5, 0), (0, 0)],
        "flat": [(-1, 0), (0, 0), (0, 0)],
        # The chord points to the other device, but the terminal does not.
        "wrong": [(-1, 0), (0, 0.5), (0, 0)],
        "other": [(-2, 0), (0, 0), (-2, 1)],
    }
    pin = block.add_lwpolyline(paths.get(case, [(-1, 0), (-0.5, 0), (0, 0)]))
    if case == "closed":
        pin.closed = True
    if case == "arc":
        pin[1] = (-0.5, 0, 0, 0, 0.25)
    src, ref = files(tmp_path, doc, net)
    with pytest.raises(ValueError, match="(pin|internal vertex)"):
        build(src, tmp_path, digest(src), network=ref, repair_terminal=0.6)
    assert not (tmp_path / "sheet-1/drawing.dxf").exists()
