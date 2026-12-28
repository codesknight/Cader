"""The independent planning and checked-write paths must both refuse a blocked lead."""

import json

import pytest

from cader_mcp import engineering as eng

ezdxf = pytest.importorskip("ezdxf")

from cader_mcp.terminal_blind import diagnose  # noqa: E402
from cader_mcp.terminal_clearance import MAX_DEPTH, MAX_EXPANSION, clearance_shapes  # noqa: E402
from cader_mcp.terminal_plan import _check_spans  # noqa: E402


def _drawing():
    doc = ezdxf.new()
    model = doc.modelspace()
    for i in range(7):
        x = i * 5
        model.add_circle((x, 0), 1)
        model.add_text(str(i + 1), dxfattribs=dict(insert=(x, 0), height=1.5))
        model.add_line((x, 3 if i == 0 else 1), (x, 8))
    return doc


def _plan(doc, tmp_path):
    source = tmp_path / "source.dxf"
    doc.saveas(source)
    folder = tmp_path / "plan"
    folder.mkdir()
    eng.build(source, folder, eng.digest(source), terminal_plan=True)
    plan = json.loads((folder / "sheet-1/terminal-plan.json").read_bytes())
    return source, plan


def _nested(doc, kind, x=0):
    # The inner origin (2, 1) ends up at (x, 2) after both transforms.
    inner = doc.blocks.new("INNER", base_point=(2, 1))
    if kind == "circle":
        inner.add_circle((2, 1), 0.25)
    elif kind == "poly":
        inner.add_lwpolyline([(2, 0), (2, 2)])
    else:
        inner.add_line((2, 0), (2, 2))
    outer = doc.blocks.new("OUTER", base_point=(4, 3))
    outer.add_blockref("INNER", (5, 3), dxfattribs=dict(xscale=0.5, yscale=-1.5))
    doc.modelspace().add_blockref(
        "OUTER", (x, 0), dxfattribs=dict(xscale=2, yscale=-0.5, rotation=90)
    )


@pytest.mark.parametrize(
    "kind",
    [
        "arc",
        "circle",
        "ellipse",
        "spline",
        "fitted",
        "bulge",
        "nested",
        "nested_circle",
        "nested_poly",
        "array",
    ],
)
def test_obstacle_in_new_segment_blocks_planning_and_direct_checked_copy(tmp_path, kind):
    doc = _drawing()
    model = doc.modelspace()
    if kind == "arc":
        model.add_arc((0, 1.5), 0.5, 0, 180)
    elif kind == "circle":
        model.add_circle((0, 2), 0.25)
    elif kind == "ellipse":
        model.add_ellipse((0, 2), major_axis=(1, 0, 0), ratio=0.2)
    elif kind == "spline":
        model.add_open_spline([(-1, 2), (-0.5, 1.5), (0.5, 2.5), (1, 2)])
    elif kind == "fitted":
        model.add_spline([(-1, 1.5), (0, 2), (1, 1.5)])
    elif kind == "bulge":
        model.add_lwpolyline([(-0.5, 2, 1), (0.5, 2, 0)], format="xyb")
    elif kind == "array":
        doc.blocks.new("ROW").add_line((-1, 0), (1, 0))
        model.add_blockref("ROW", (-4, 2), dxfattribs=dict(column_count=2, column_spacing=4))
    else:
        _nested(doc, kind.removeprefix("nested_"))

    source, plan = _plan(doc, tmp_path)
    assert plan["status"] == "needs_evidence" and plan["blockers"] == {"simulation_failed": 1}
    assert not (tmp_path / "plan/sheet-1/terminal-edits.json").exists()
    edits = diagnose(doc)["edits"]
    assert len(edits) == 1
    request = tmp_path / "edits.json"
    digest = eng.digest(source)
    eng.write(request, dict(sha256=digest, edits=edits))
    out = tmp_path / "direct"
    out.mkdir()
    with pytest.raises(ValueError, match="clearance|crossing"):
        eng.build(
            source,
            out,
            digest,
            edits=request,
            edits_sha256=eng.digest(request),
            terminal_check=True,
        )
    assert eng.digest(source) == digest
    assert not (out / "manifest.json").exists()
    assert not list((out / "sheet-1").iterdir())


def test_fixed_endpoint_and_disjoint_transforms_are_preserved(tmp_path):
    doc = _drawing()
    _nested(doc, "line", 2.5)
    model = doc.modelspace()
    model.add_arc((0, 9), 1, 180, 360)
    model.add_circle((3, 2), 0.5)
    model.add_ellipse((3, 5), major_axis=(1, 0), ratio=0.2)
    model.add_spline([(2, 1), (2, 2), (2.5, 3)])
    doc.blocks.new("TIP").add_line((-1, 0), (1, 0))
    model.add_blockref("TIP", (0, 8))
    _, plan = _plan(doc, tmp_path)
    assert plan["status"] == "ready_for_review"


def test_only_real_target_marker_and_supported_transverse_are_exempt():
    doc = _drawing()
    (proposal,) = diagnose(doc)["proposals"]
    line = doc.entitydb[proposal["edit"]["handle"]]
    line.dxf.start = (0, 1)
    model = doc.modelspace()
    model.add_line((-1, 1), (31, 1))
    _check_spans(doc, [proposal])
    model.add_circle((0, 0), 1)
    with pytest.raises(ValueError, match="clearance"):
        _check_spans(doc, [proposal])


@pytest.mark.parametrize(
    "kind", ["height", "tilt", "line", "missing", "cycle", "xref", "array", "depth"]
)
def test_unresolved_nonplanar_or_unbounded_geometry_stops_before_expansion(kind):
    doc = ezdxf.new()
    model = doc.modelspace()
    if kind == "height":
        model.add_circle((0, 2, 1), 0.1)
    elif kind == "tilt":
        model.add_arc((0, 2), 0.25, 0, 180, dxfattribs={"extrusion": (0, 1, 1)})
    elif kind == "missing":
        model.add_blockref("ABSENT", (0, 0))
    else:
        block = doc.blocks.new("BASE")
        ref = model.add_blockref("BASE", (0, 0))
        if kind == "line":
            block.add_line((0, 0), (1, 0, 1))
        elif kind == "cycle":
            block.add_blockref("BASE", (0, 0))
        elif kind == "xref":
            block.block.dxf.flags = 4
        elif kind == "array":
            ref.dxf.column_count = ref.dxf.row_count = 1000
            assert ref.dxf.column_count * ref.dxf.row_count > MAX_EXPANSION
        elif kind == "depth":
            for i in range(MAX_DEPTH):
                child = doc.blocks.new(f"NEXT{i}")
                block.add_blockref(child.name, (0, 0))
                block = child
    with pytest.raises(ValueError):
        clearance_shapes(doc)
