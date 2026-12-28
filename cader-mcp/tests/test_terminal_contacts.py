"""Read-only geometry controls for repeated circles and ambiguous lead paths."""

import importlib
from collections import Counter
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")

from cader_mcp.terminal_contacts import StemContacts, _relation  # noqa: E402
from cader_mcp.terminal_plan import plan, review_blockers  # noqa: E402
from cader_mcp.terminal_review import review  # noqa: E402


def _row(*, damaged=False):
    doc = ezdxf.new()
    space = doc.modelspace()
    for i in range(6):
        x = 5 * i
        space.add_circle((x, 0), 1)
        space.add_text(str(i + 1), dxfattribs={"height": 1, "insert": (x, 0)})
        space.add_line((x, 3 if damaged and i == 0 else 1), (x, 8))
    return doc


def test_coincident_extra_circle_preserves_diagnosis_but_withholds_plan(tmp_path):
    doc = _row(damaged=True)
    before = review(doc, "a" * 64, "b" * 64)
    assert len(before["candidates"]) == 1 and not review_blockers(before, [])
    twin = doc.modelspace().add_circle((25 + 1e-9, 0), 1)
    result = review(doc, "a" * 64, "b" * 64)
    assert result["candidates"] == before["candidates"]
    (pair,) = result["coincident_markers"]
    assert pair["other"] == twin.dxf.handle and pair["same_layer"]
    assert 0 < pair["center_distance"] < pair["tolerance"] and not pair["write_authorized"]
    assert review_blockers(result, []) == {"coincident_marker": 1}
    info = plan(tmp_path / "drawing.dxf", result, "c" * 64, warnings=[])
    assert info["status"] == "needs_evidence"
    assert not (tmp_path / "terminal-edits.json").exists()


@pytest.mark.parametrize("change", ["hidden", "height", "radius", "nearby"])
def test_unrelated_circles_do_not_block_a_supported_lead(change):
    doc = _row(damaged=True)
    twin = doc.modelspace().add_circle((25, 0), 1)
    if change == "hidden":
        twin.dxf.invisible = 1
    elif change == "height":
        twin.dxf.center = (25, 0, 1)
    elif change == "radius":
        twin.dxf.radius = 0.7
    else:
        twin.dxf.center = (25.001, 0)
    result = review(doc, "a" * 64, "b" * 64)
    assert not result["coincident_markers"] and not result["stem_contacts"]
    assert len(result["candidates"]) == 1 and not review_blockers(result, [])


def test_both_stem_ends_touching_separate_cross_layer_lines_remain_review_only():
    doc = _row()
    doc.layers.add("TRANSVERSE")
    space = doc.modelspace()
    for y in (1, 8):
        space.add_line((-1, y), (26, y), dxfattribs={"layer": "TRANSVERSE"})
    report = review(doc, "a" * 64, "b" * 64)
    items = report["stem_contacts"]
    assert Counter(p["relation"] for p in items) == {"stem_endpoint_inside": 12}
    assert Counter(p["offset"] for p in items) == {0: 6, 7: 6}
    assert all(not p["same_layer"] and not p["write_authorized"] for p in items)
    assert not report["candidates"] and review_blockers(report, [])["shared_transverse"] == 1


def test_oblique_contact_classification_and_limit():
    a, b = (2, 1), (8, 9)
    assert _relation(a, b, (6, 2), (2, 1), 1e-7) is None
    relation, offset = _relation(a, b, (4, 8), (6, 2), 1e-7)
    assert relation == "interior_crossing" and offset == pytest.approx(5)
    inspection = StemContacts({"A": (*a, *b, "A", "0")}, {"M": (*a, 1, "M")})
    inspection.remaining = 0
    path = dict(lines=["A"], stop="end", tip=b)
    (entry,) = inspection.inspect("M", path)
    assert entry["relation"] == "inspection_limit" and not entry["write_authorized"]
    assert path["stop"] == "contact_review" and path["tip"] is None


def test_nested_device_contact_controls(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    results = importlib.import_module("terminal_stem_cases").measure()
    assert results == {
        "cases": 144,
        "withheld": 144,
        "conflicts": 80,
        "conflicts_found": 80,
        "clues_beyond_conflict": 0,
        "clear": 64,
        "clear_located": 64,
    }
