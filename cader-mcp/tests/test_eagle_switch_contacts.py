"""Synthetic centerline and owner controls for the post-print findings on 34."""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_switch_contacts")


def layout(api):
    targets = {api._PAD: ((2, 0), (2, 5)), api._NAME: ((8, 2), (18, 2))}
    lines = {
        api._PAD: [((1, 1), (3, 1)), ((1, 4), (3, 4))],
        api._NAME: [((i, 1), (i, 3)) for i in (9, 11, 13, 17)],
        ("other", (3, 0, 1, 2)): [((21, 3), (22, 3))],
    }
    other = {0.48: list(targets.values()), 0.72: [((1, 7), (21, 7))]}
    return lines, other, [(5, 5, 6, 6)], targets


def test_only_two_preserved_outline_crossings_are_registered(api):
    words, obstacles, circles, targets = layout(api)
    result = api._contacts(words, obstacles, circles, targets)
    assert result == {(api._PAD, "cross"): 2, (api._NAME, "cross"): 4}
    assert result.total() == 6


@pytest.mark.parametrize(
    "change", ["hidden", "endpoint", "substitute", "extra", "overprint", "dot", "wire", "near_miss"]
)
def test_contacts_are_not_a_threshold_for_an_equivalent_total(api, change):
    words, obstacles, circles, targets = layout(api)
    if change == "hidden":
        words[api._NAME].pop()
    elif change == "endpoint":
        words[api._NAME][0] = ((9, 2), (9, 3))
    elif change == "substitute":
        words[api._NAME], words[api._PAD] = words[api._PAD], words[api._NAME]
    elif change == "extra":
        obstacles[0.48].append(((2.5, 0), (2.5, 2)))
    elif change == "overprint":
        words["alien"] = [((1.5, 0), (1.5, 2))]
    elif change == "dot":
        circles.append((3.25, 1, 4, 2))
    elif change == "wire":
        obstacles[0.72].append(((21, 0), (21, 4)))
    else:
        words[api._PAD][0] = ((1, 1), (1.995, 1))
    with pytest.raises(ValueError):
        api._contacts(words, obstacles, circles, targets)


def test_direction_free_unique_printed_edge(api):
    edge = ((0, 1), (3, 4))
    printed = ((30, 40), (0, 10))

    def project(p):
        return p[0] * 10, p[1] * 10

    assert api._printed_edge(edge, [printed], project) == printed
    for lines in ([], [printed, printed[::-1]], [((29.85, 40), (0, 10))]):
        with pytest.raises(ValueError):
            api._printed_edge(edge, lines, project)


def tags(api):
    keys = [api._PAD, api._NAME, *[(f"L{i}", (15, 400 + i, 0, 410 + i)) for i in range(45)]]
    keys.extend([("frame", (20, 10, 5, 18))] * 15)
    return [
        {"title": "AutoCAD SHX Text", "contents": k, "data": {"Rect": list(rect)}}
        for k, rect in keys
    ]


@pytest.mark.parametrize(
    "fault", ["duplicate", "shift", "text", "rotation", "title", "noninteger", "clipped"]
)
def test_floor_bounded_annotation_inventory(api, fault):
    items = tags(api)
    assert len(api._boxes(items)) == 47
    rect = items[0]["data"]["Rect"]
    if fault == "duplicate":
        items[4] = items[3]
    elif fault == "shift":
        rect[0] += 1
    elif fault == "text":
        items[1]["contents"] = "P1"
    elif fault == "rotation":
        rect.reverse()
    elif fault == "title":
        items[0]["title"] = "not SHX"
    elif fault == "noninteger":
        rect[1] += 0.1
    else:
        items[2]["data"]["Rect"][1] = 375
    with pytest.raises(ValueError):
        api._boxes(items)


@pytest.mark.parametrize("fault", ["source", "wire", "dot", "missing", "diameter"])
def test_distinct_registration_tolerances(api, fault):
    wires = [
        SimpleNamespace(dxf=SimpleNamespace(start=point(i, 0), end=point(i, 1))) for i in range(36)
    ]
    dots = [
        SimpleNamespace(dxf=SimpleNamespace(center=point(x, 100), radius=0.4)) for x in (10, 20)
    ]
    space = SimpleNamespace(query=lambda q: wires if q.startswith("LINE") else dots)
    doc = SimpleNamespace(modelspace=lambda: space)
    boxes = [(x - 1.62 + 0.16, 100 - 1.62, x + 1.62 + 0.16, 100 + 1.62) for x in (10, 20)]
    lines = {0.72: [((i, 1), (i, 0)) for i in range(36)], 0.48: list(api._EDGES.values())}
    assert api._registration(doc, tuple, lines, boxes) == api._EDGES
    if fault == "source":
        wires[0].dxf.end = point(0, 2)
    elif fault == "wire":
        lines[0.72][0] = ((0.16, 1), (0, 0))
    elif fault == "dot":
        dots[0].dxf.center = point(9.95, 100)
    elif fault == "missing":
        boxes.pop()
    else:
        dots[1].dxf.radius = 0.6
    with pytest.raises(ValueError):
        api._registration(doc, tuple, lines, boxes)


def point(x, y):
    return SimpleNamespace(x=x, y=y, z=0)


def test_contact_response_is_a_read_only_warning(api, monkeypatch):
    words, obstacles, circles, targets = layout(api)
    page = SimpleNamespace(
        width=1191,
        height=842,
        rotation=0,
        mediabox=(0, 0, 1191, 842),
        cropbox=(0, 0, 1191, 842),
        annots=tags(api),
        chars=[],
        images=[],
        lines=[],
        curves=[],
        rects=[],
    )
    monkeypatch.setattr(api, "_owners", lambda _: None)
    monkeypatch.setattr(api.plot, "_frame", lambda *_: (None, ()))
    monkeypatch.setattr(api.plot.paths, "_fit", lambda _: None)
    monkeypatch.setattr(api, "_partition", lambda *_: (words, obstacles, circles, 7))
    monkeypatch.setattr(api, "_registration", lambda *_: targets)
    result = api.inspect(None, page)
    assert result == {
        "circuit_annotations": 3,
        "circuit_strokes": 7,
        "circuit_segments": 7,
        "crossing_texts": 2,
        "crossing_segment_pairs": 6,
        "touching_segment_pairs": 0,
        "ground_pad_crossings": 2,
        "connector_name_crossings": 4,
        "review_only": True,
        "write_authorized": False,
    }
    page.images.append({})
    with pytest.raises(ValueError):
        api.inspect(None, page)


@pytest.mark.parametrize("pin", [True, False])
@pytest.mark.parametrize(
    "change",
    ["clean", "duplicate", "missing", "moved", "wrong_side", "ink", "other_letter", "dot", "wire"],
)
def test_translated_glyphs_require_measured_ink_clearance(api, pin, change):
    key = api._NEW_PAD if pin else api._NEW_NAME
    anchor, height, weight, traces = api._GLYPHS[key]
    h = height * api.plot.paths.SCALE

    def position(grid):
        i, j = grid
        return (i * 0.81 * h / 6, j * h / 6)

    def project(point):
        assert point == ((74.168, 96.997) if pin else (172.0670676, 86.995))
        return 0, 0

    from itertools import pairwise

    glyph = [(position(a), position(b)) for path in traces for a, b in pairwise(path)]
    assert len(glyph) == (16 if pin else 13) and len(traces) == 4
    assert weight == (0.36 if pin else 0.48)
    width = position((16 if pin else 14, 0))[0]
    words = {key: glyph}
    circles = []
    right = width + 1.68 if pin else width
    edge = ((right, -10), (right, 10)) if pin else ((-2, h + 1.80), (right + 2, h + 1.80))
    targets = {key: edge}
    body = {0.48: [edge]}
    near = ((0, -1.30), (width, -1.30))
    match change:
        case "duplicate":
            glyph.append(glyph[0])
        case "missing":
            glyph.pop()
        case "moved":
            (x, y), b = glyph[1]
            glyph[1] = ((x + 0.13, y), b)
        case "wrong_side":
            body[0.48] = [((-2, -2), (-2, 10)) if pin else ((-2, -2), (right + 2, -2))]
            targets[key] = body[0.48][0]
        case "ink":
            body[0.48].append(near)
        case "other_letter":
            words["other"] = [near]
        case "dot":
            circles.append((0, -2, width, -1.3))
        case "wire":
            body[0.72] = [near]
    if change != "clean":
        with pytest.raises(ValueError):
            api._paper_gap(key, words, body, circles, targets, project)
    else:
        assert api._paper_gap(key, words, body, circles, targets, project) == (
            1260 if pin else 1320
        )
        assert not api._contacts(words, body, circles, targets, moved=True)


def test_translation_does_not_make_the_old_crossings_optional(api):
    words, other, circles, targets = layout(api)
    with pytest.raises(ValueError):
        api._contacts(words, other, circles, targets, moved=True)
    old = tags(api)
    with pytest.raises(ValueError):
        api._boxes(old, api._MOVED_EDGES)
    for tag, (_, rect) in zip(old[:2], api._MOVED_EDGES, strict=True):
        tag["data"]["Rect"] = list(rect)
    assert len(api._boxes(old, api._MOVED_EDGES)) == 47
    with pytest.raises(ValueError):
        api._boxes(old)
