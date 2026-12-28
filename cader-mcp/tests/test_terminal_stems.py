"""Architectural bubbles and real multi-stem shapes must never authorize edits."""

import pytest

from cader_mcp.terminal_blind import diagnose
from cader_mcp.terminal_review import review

ezdxf = pytest.importorskip("ezdxf")


def _read(doc):
    report = review(doc, "a" * 64, "b" * 64)
    assert not report["write_authorized"] and not report["engineering_verified"]
    return report


def _grid():
    from ezdxf.enums import TextEntityAlignment

    doc = ezdxf.new()
    m = doc.modelspace()
    layer = "A-GRID-MARKS"
    doc.layers.add(layer)
    doc.layers.add("A-GRID")
    doc.blocks.new("GRID_HEAD").add_circle((0, 0), 1)
    for i in range(5):
        x = i * 6
        label = str(i + 1)
        for y in (0, 80):
            m.add_circle((x, y), 1, dxfattribs={"layer": layer})
            # Both kinds of text corroborate the identity. Only the MTEXT
            # anchors use one consistent layout for the entire row.
            t = m.add_text(label, dxfattribs={"insert": (x, y - 0.4), "height": 1, "layer": layer})
            if i == 2:
                t.set_placement((x, y - 0.4), align=TextEntityAlignment.MIDDLE_CENTER)
            m.add_mtext(
                label, dxfattribs={"insert": (x, y + 0.5), "layer": layer, "char_height": 1}
            )
            m.add_blockref("GRID_HEAD", (x, y))
        m.add_line((x, 1), (x, 79), dxfattribs={"layer": "A-GRID"})
        m.add_line((x + 1e-9, 79), (x + 1e-9, 1), dxfattribs={"layer": "A-GRID"})
    return doc


def test_grid_excludes_only_the_repeated_axes_and_preserves_blind_solver():
    doc = _grid()
    before = diagnose(doc)
    assert before["excluded"] and before["status"] == "no_proposal"
    report = _read(doc)
    assert report["rows"] == report["multi_stem_paths"] == []
    assert report["unresolved"] == [{"reason": "no_supported_terminal_evidence"}]
    assert len(report["grid_axes"]) == 5
    for item in report["grid_axes"]:
        assert not item["write_authorized"] and 0 < item["endpoint_difference"] < item["tolerance"]
        assert len(set(item["lines"])) == 2
        assert len({end["heading"] for end in item["ends"]}) == 2
        assert all(len(end["labels"]) == 2 for end in item["ends"])
    assert diagnose(doc) == before


@pytest.mark.parametrize("fault", ["name", "label", "radius", "line", "tagged", "layer", "extra"])
def test_partial_grid_evidence_stays_unresolved(fault):
    doc = _grid()
    m = doc.modelspace()
    ref = m.query("INSERT")[0]
    if fault == "name":
        doc.blocks.new("DEVICE").add_circle((0, 0), 1)
        ref.dxf.name = "DEVICE"
    elif fault == "label":
        m.query("TEXT")[0].dxf.text = "17"
    elif fault == "radius":
        ref.dxf.xscale = 2
    elif fault == "line":
        m.query("LINE")[0].dxf.end = (0, 78)
    elif fault == "tagged":
        ref.add_attrib("REF", "U1", (0, 0))
    elif fault == "layer":
        for line in m.query("LINE"):
            line.dxf.layer = "0"
    else:
        m.add_blockref("GRID_HEAD", (0, 0))
    report = _read(doc)
    assert not report["grid_axes"] and not report["candidates"]
    assert any(q["reason"] == "multiple_stems" for q in report["unresolved"])
    assert report["multi_stem_paths"]


def _wires(doc):
    m = doc.modelspace()
    for i in range(5):
        x = 5 * i
        m.add_circle((x, 0), 1)
        m.add_text(str(i + 1), dxfattribs={"height": 1, "insert": (x, 0)})
        m.add_line((x, 1), (x, 8))
    m.add_line((0, -8), (0, -1))
    m.add_line((-5, 8), (0, 8))


def test_opposing_leads_preserve_nested_placement_evidence_and_duplicate_ids():
    doc = ezdxf.new()
    _wires(doc)
    m = doc.modelspace()
    block = doc.blocks.new("PIN")
    stroke = block.add_line((1, 0), (1.5, 0))
    group = doc.blocks.new("ASSEMBLY")
    child = group.add_blockref("PIN", (1, 0))
    tag = child.add_attrib("DEVICE", "QF1", (3, 0))
    parent = m.add_blockref(
        "ASSEMBLY", (-5, 4), dxfattribs={"rotation": 90, "xscale": 2, "yscale": 2}
    )
    m.add_blockref("ASSEMBLY", (70, 70))
    m.add_blockref("PIN", (0, -8)).add_attrib("位号", "U2", (0, -9))
    report = _read(doc)
    assert report["candidates"] == report["grid_axes"] == []
    (entry,) = report["multi_stem_paths"]
    assert not entry["write_authorized"] and not entry["electrical_verified"]
    assert not entry["device_identity_verified"]
    assert {"reason": "multiple_stems", "marker": entry["marker"]} in report["unresolved"]
    upper, lower = entry["paths"]
    assert [len(p["lines"]) for p in (upper, lower)] == [2, 1]
    (dev,) = upper["device_clues"]
    assert dev["path"] == [parent.dxf.handle, child.dxf.handle] and dev["occurrences"] == 2
    assert dev["attribute"] == tag.dxf.handle and dev["entity"] == stroke.dxf.handle
    assert dev["kind"] == "block_line_end" and dev["distance"] <= dev["tolerance"]
    assert lower["device_clues"][0]["kind"] == "base"
    assert lower["device_clues"][0]["value"] == "U2"
    for flags in (1, 0):
        tag.dxf.flags = flags
        if not flags:
            child.add_attrib("REF", "QF2", (3, 0))
        assert _read(doc)["multi_stem_paths"][0]["paths"][0]["device_clues"] == []


@pytest.mark.parametrize("kind", ["branch", "layer_change", "overlap"])
def test_stops_at_competing_geometry(kind):
    doc = ezdxf.new()
    _wires(doc)
    m = doc.modelspace()
    if kind == "branch":
        m.add_line((0, 8), (0, 10))
    elif kind == "layer_change":
        doc.layers.add("other")
        m.query("LINE")[-1].dxf.layer = "other"
    else:
        m.query("LINE")[-1].dxf.start = (0, 1)
    doc.blocks.new("P")
    m.add_blockref("P", (-5, 8)).add_attrib("REF", "U1", (-5, 8))
    entry = _read(doc)["multi_stem_paths"][0]
    assert entry["paths"][0]["stop"] == kind
    assert not entry["paths"][0]["device_clues"]


def test_mixed_rows_reindex_without_changing_the_real_lead_set():
    doc = _grid()
    for e in doc.modelspace():
        e.translate(100, 100, 0)
    _wires(doc)
    report = _read(doc)
    assert len(report["grid_axes"]) == 5 and len(report["rows"]) == 1
    assert len(report["multi_stem_paths"]) == 1
    assert {q["row"] for q in report["unresolved"] if "row" in q} == {0}
    assert not report["candidates"]
