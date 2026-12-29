"""Independent, synthetic print-space fixtures. No DXF, PDF or live CAD needed."""

import importlib
from itertools import pairwise
from math import floor
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def plot(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_switch_plot")


CORNERS = [(0, 0), (248.92, 0), (248.92, 185.42), (0, 185.42)]
SCALE = 842 / 204
X, Y = 243.27, 417.31
DY = 1.778 * 0.82 * SCALE / 6
DX = 0.81 * DY


@pytest.mark.parametrize(
    "field,changed",
    [
        ("images", [{"x0": X, "y0": Y, "x1": X + 8, "y1": Y + 9}]),
        ("rotation", 180),
        ("mediabox", (1, 0, 1192, 842)),
        ("cropbox", (0, 0, 1180, 842)),
        ("chars", [{"text": "UP"}]),
        ("annots", [None] * 61),
        ("width", 1190),
        ("height", 843),
    ],
)
def test_page_integrity_before_vector_selection(plot, monkeypatch, field, changed):
    source = b"synthetic page control"
    monkeypatch.setattr(plot.switch, "INPUTS", (plot.sheet.sha(source), "unused"))
    bounds = (0, 0, 1191, 842)
    page = SimpleNamespace(
        width=1191,
        height=842,
        mediabox=bounds,
        cropbox=bounds,
        images=[],
        rotation=0,
        chars=[],
        annots=[None] * 62,
    )
    setattr(page, field, changed)
    with pytest.raises(ValueError, match="different switch print"):
        plot.check(None, source, page)


def stroke(points):
    xs, ys = zip(*points, strict=True)
    return {
        "x0": min(xs),
        "x1": max(xs),
        "y0": min(ys),
        "y1": max(ys),
        "width": max(xs) - min(xs),
        "height": max(ys) - min(ys),
        "path": [("l" if i else "m", (x, 842 - y)) for i, (x, y) in enumerate(points)],
        "stroke": True,
        "fill": False,
        "dash": None,
        "linewidth": 0.48,
        "stroking_color": (0, 0, 0),
    }


def model(modification=None):
    vertices = [(*p, 0) for p in [*CORNERS, CORNERS[0]]]
    lines = [SimpleNamespace(dxf=SimpleNamespace(start=a, end=b)) for a, b in pairwise(vertices)]
    if modification == "missing":
        lines.pop()
    elif modification == "duplicate":
        lines.append(lines[0])
    elif modification == "tilt":
        lines[0].dxf.start = (0, 0, 0.01)
    elif modification == "offset":
        lines[0].dxf.start = (0.02, 0, 0)
    matrix = SimpleNamespace(transform=lambda point: point)
    ref = SimpleNamespace(dxf=SimpleNamespace(name="border"), matrix44=lambda: matrix)
    return SimpleNamespace(
        modelspace=lambda: SimpleNamespace(query=lambda _: [ref]),
        blocks={"border": SimpleNamespace(query=lambda _: lines)},
    )


def corners():
    return [((x - 131.5) * SCALE + 1191 / 2, (y - 90) * SCALE + 421) for x, y in CORNERS]


def test_control_frame_is_invariant_to_path_origin_and_traversal(plot):
    pts = corners()
    pts = pts[2:] + pts[:2]
    border = stroke([*pts, pts[0]][::-1])
    selected, controls = plot._frame(model(), [stroke([(0, 1), (2, 3)]), border])
    assert selected is border
    assert len(controls) == 4
    for xy, p in controls:
        assert p == pytest.approx(corners()[CORNERS.index(xy)])


def test_one_corner_within_search_window_but_off_fitted_frame(plot):
    pts = corners()
    x, y = pts[1]
    pts[1] = (x + 0.44, y + 0.10)
    with pytest.raises(ValueError, match="distorted"):
        plot._frame(model(), [stroke([*pts, pts[0]])])


@pytest.mark.parametrize("fault", ["missing", "duplicate", "tilt", "offset"])
def test_the_print_cannot_replace_an_invalid_model_frame(plot, fault):
    pts = corners()
    with pytest.raises(ValueError):
        plot._frame(model(fault), [stroke([*pts, pts[0]])])


@pytest.mark.parametrize(
    "fault", ["missing", "duplicate", "open", "self_cross", "repeat", "translated"]
)
def test_nonrectangular_or_ambiguous_printed_frame(plot, fault):
    pts = corners()
    pts.append(pts[0])
    if fault == "open":
        pts.pop()
    elif fault == "self_cross":
        pts[1], pts[2] = pts[2], pts[1]
    elif fault == "repeat":
        pts[1] = pts[2]
    elif fault == "translated":
        pts = [(x + 1, y) for x, y in pts]
    count = {"missing": 0, "duplicate": 2}.get(fault, 1)
    with pytest.raises(ValueError):
        plot._frame(model(), [stroke(pts) for _ in range(count)])


def tag():
    return {
        "title": "AutoCAD SHX Text",
        "contents": "UP",
        "data": {"Rect": list(map(floor, (X + 10 * DX + 3, Y - 3, X - 3, Y + 6 * DY + 3)))},
    }


def test_same_word_elsewhere_is_not_the_local_annotation(plot):
    other = tag()
    other["data"]["Rect"] = [v + 30 for v in other["data"]["Rect"]]
    assert plot._annotation([other, tag()], "UP", X, Y) == 1


@pytest.mark.parametrize("increase", [1, 0.5])
def test_floor_quantization_is_not_a_symmetric_one_point_tolerance(plot, increase):
    obj = tag()
    obj["data"]["Rect"] = [v + increase for v in obj["data"]["Rect"]]
    with pytest.raises(ValueError):
        plot._annotation([obj], "UP", X, Y)


@pytest.mark.parametrize(
    "fault", ["wrong_word", "title", "width", "shift", "duplicate", "missing", "swapped"]
)
def test_shx_location_and_identity(plot, fault):
    obj = tag()
    rect = obj["data"]["Rect"]
    if fault == "wrong_word":
        obj["contents"] = "PU"
    elif fault == "title":
        obj["title"] = "SHX Text"
    elif fault == "width":
        rect[0] -= 2
    elif fault == "shift":
        obj["data"]["Rect"] = [v - 1 for v in rect]
    elif fault == "swapped":
        rect[0], rect[2] = rect[2], rect[0]
    count = {"missing": 0, "duplicate": 2}.get(fault, 1)
    with pytest.raises(ValueError):
        plot._annotation([obj] * count, "UP", X, Y)


def grid(word):
    # Small orthogonal grid fixtures. Both are deliberately short so that
    # the endpoint sequence is visible and independent of the checker.
    if word == "UP":
        return [
            [(0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 6)],
            [(6, 0), (6, 6), (9, 6), (10, 5), (10, 4), (9, 3), (6, 3)],
        ]
    assert word == "S1"
    return [
        [(0, 1), (1, 0), (3, 0), (4, 1), (0, 5), (1, 6), (3, 6), (4, 5)],
        [(6, 0), (8, 0)],
        [(6, 5), (7, 6), (7, 0)],
    ]


def ink(traces, x=X, y=Y):
    return [stroke([(x + i * DX, y + j * DY) for i, j in trace]) for trace in traces]


@pytest.mark.parametrize("word", ["UP", "S1"])
def test_reversing_pens_and_reordering_strokes_preserves_the_word(plot, word):
    traces = grid(word)
    baseline = plot._ink(ink(traces), X, Y, word)
    reverse = ink([trace[::-1] for trace in reversed(traces)], X + 0.04, Y - 0.04)
    assert plot._ink(reverse, X, Y, word) == baseline


@pytest.mark.parametrize("word", ["UP", "S1"])
def test_replacement_preserves_counts_span_and_interword_equality(plot, word):
    traces = grid(word)
    # Move one interior vertex only. Both occurrences of UP can be wrong
    # in exactly the same way, and S1 has no second occurrence at all.
    traces[0][2] = (2, 3)
    for x in (X, X + 100):
        with pytest.raises(ValueError, match="glyph"):
            plot._ink(ink(traces, x), x, Y, word)


@pytest.mark.parametrize(
    "fault",
    [
        "lost",
        "duplicate",
        "truncated",
        "off_grid",
        "collapsed",
        "width",
        "dash",
        "fill",
        "color",
        "curve",
        "pen_up",
        "nonfinite",
    ],
)
def test_partial_clipped_or_modified_word(plot, fault):
    traces = grid("UP")
    if fault == "lost":
        traces.pop()
    elif fault == "duplicate":
        traces.append(traces[0][::-1])
    elif fault == "truncated":
        traces[0].pop()
    elif fault == "off_grid":
        traces[0][1] = (0.2, 1)
    elif fault == "collapsed":
        traces[0][1] = traces[0][0]
    strokes = ink(traces)
    if fault == "width":
        strokes[0]["linewidth"] = 0.72
    elif fault == "dash":
        strokes[0]["dash"] = ([1, 2], 3)
    elif fault == "fill":
        strokes[0]["fill"] = True
    elif fault == "color":
        strokes[0]["stroking_color"] = (1, 1, 1)
    elif fault == "curve":
        strokes[0]["path"][1] = ("c", (X, Y))
    elif fault == "pen_up":
        strokes[0]["path"][2] = ("m", (X, Y))
    elif fault == "nonfinite":
        strokes[0]["path"][2] = ("l", (float("nan"), Y))
    with pytest.raises(ValueError):
        plot._ink(strokes, X, Y, "UP")


@pytest.mark.parametrize("edge", ["left", "right", "top", "bottom", "crossing", "overprint"])
def test_foreign_path_or_partial_intrusion_near_a_valid_word(plot, edge):
    strokes = ink(grid("UP"))
    x1, y1 = X + 10 * DX, Y + 6 * DY
    outside = stroke([(X - 30, Y), (X - 10, Y)])
    assert plot._ink([outside, *strokes], X, Y, "UP") == plot._ink(strokes, X, Y, "UP")
    extra = {
        "left": [(X - 10, Y), (X - 0.85, Y)],
        "right": [(x1 + 10, Y), (x1 + 0.85, Y)],
        "top": [(X, y1 + 10), (X, y1 + 0.85)],
        "bottom": [(X, Y - 10), (X, Y - 0.85)],
        "crossing": [(X - 3, Y + 2), (x1 + 3, Y + 2)],
        "overprint": [(X, Y), (x1, y1)],
    }[edge]
    with pytest.raises(ValueError):
        plot._ink([stroke(extra), *strokes], X, Y, "UP")
