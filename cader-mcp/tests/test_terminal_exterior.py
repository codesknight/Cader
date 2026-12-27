"""Geometry outside the paper boundary remains visible in the acceptance report."""

import importlib
from itertools import pairwise
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return [importlib.import_module("terminal_" + k) for k in ("frame", "exterior")]


def example(*, origins=((0, 0),)):
    d = ezdxf.new()
    block = d.blocks.new("SHEET")
    for a in (0, 12):
        block.add_lwpolyline([(a, a), (420 - a, a), (420 - a, 297 - a), (a, 297 - a)], close=True)
    refs = []
    m = d.modelspace()
    for x, y in origins:
        refs.append(m.add_blockref("SHEET", (x, y)).dxf.handle)
        m.add_line((x + 25, y + 30), (x + 45, y + 30))
    return d, refs


def inspect(api, d, count=1):
    frame, ext = api
    return ext.inspect_exterior(d, frame.inspect_model_sheets(d, count))


def test_row_context_needs_unique_alignment_and_does_not_waive_review(api):
    d, refs = example(origins=((0, 0), (500, 0), (0, 400)))
    m = d.modelspace()
    a = m.add_text("A", height=150).set_placement((-300, 60))
    b = m.add_text("B", height=150).set_placement((-295, 460))
    layout = api[0].inspect_model_sheets(d, 3)
    report = api[1].inspect_exterior(d, layout)
    assert {t["handle"]: t["sheets"] for t in report["row_labels"]} == {
        a.dxf.handle: refs[:2],
        b.dxf.handle: refs[2:],
    }
    assert not layout["ok"] and len(layout["issues"]["outside"]) == 2
    b.dxf.text = "A"
    assert not inspect(api, d, 3)["row_labels"]
    b.dxf.text = "B"
    m.add_text("C", height=150).set_placement((-299, 65))
    assert not inspect(api, d, 3)["row_labels"]


def outline(d):
    m = d.modelspace()
    points = [(-40, -10), (430, -10), (430, 307), (-10, 307), (-10, -30)]
    return [m.add_line(a, b) for a, b in pairwise(points)]


def test_crossing_never_becomes_a_junction_or_a_closed_polyline(api):
    d, refs = example()
    edges = outline(d)
    (item,) = inspect(api, d)["outlines"]
    assert item["sheet"] == refs[0] and item["overruns"] == [30, 20]
    assert set(item["handles"]) == {e.dxf.handle for e in edges}
    assert all(e.is_alive for e in edges)


@pytest.mark.parametrize(
    "change", ["branch", "layer", "t", "gap", "duplicate", "oblique", "off_plane", "no_sheet"]
)
def test_unproven_outlines_are_not_grouped(api, change):
    d, _ = example()
    edges = outline(d)
    if change == "branch":
        d.modelspace().add_line((50, -10), (50, -20))
    elif change == "layer":
        d.layers.new("extra")
        edges[1].dxf.layer = "extra"
    elif change == "t":
        edges[0].dxf.start = (-10, -10)
    elif change == "gap":
        edges[0].dxf.end = (429, -10)
    elif change == "duplicate":
        d.modelspace().add_line((-40, -10), (430, -10))
    elif change == "oblique":
        edges[0].dxf.start = (-40, -11)
    elif change == "off_plane":
        edges[3].dxf.end = (-10, -30, 1)
    else:
        for e in edges:
            e.translate(1000, 0, 0)
    assert not inspect(api, d)["outlines"]


def test_same_bounds_different_block_text_is_detected(api):
    frame, ext = api

    def view(word):
        d, _ = example()
        b = d.blocks.new("NOTE")
        b.add_lwpolyline([(0, 0), (100, 0), (100, 100), (0, 100)], close=True)
        b.add_text(word, height=3).set_placement((10, 10))
        h = d.modelspace().add_blockref("NOTE", (600, 0)).dxf.handle
        return d, h

    a, h = view("V1")
    b, _ = view("V2")
    report = ext.compare_exterior([a, b], [frame.inspect_model_sheets(d, 1) for d in (a, b)])
    assert report["views"][0] == report["views"][1]
    assert not report["same_exterior"] and report["changed"] == [h]
    assert not report["write_authorized"] and "V1" not in str(report)


def test_new_unsupported_object_is_both_changed_and_unverified(api):
    frame, ext = api
    a, _ = example()
    b, _ = example()
    h = b.modelspace().add_arc((900, 0), 20, 0, 180).dxf.handle
    report = ext.compare_exterior([a, b], [frame.inspect_model_sheets(d, 1) for d in (a, b)])
    assert not report["same_exterior"]
    assert report["changed"] == report["unverified"] == [h]


def test_foreign_sheet_at_guard_edge_and_zero_width_stroke(api):
    d, (a, b) = example(origins=((0, 0), (425, 0)))
    h = d.modelspace().add_line((-5, 0), (-5, 100)).dxf.handle
    view = inspect(api, d, 2)
    assert view["objects"][h]["exact_gap"] == 5
    assert not any(view["contacts"]["exact"].values())
    assert set(view["contacts"]["guarded"][a]) == {b, h}
    assert view["contacts"]["guarded"][b] == [a]
