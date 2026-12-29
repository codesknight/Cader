"""Print-space controls for the 12 explicit attributes. No PDF or CAD required."""

import importlib
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_halfturn_plot")


def stroke(a, b):
    return {
        "x0": min(a[0], b[0]),
        "x1": max(a[0], b[0]),
        "y0": min(a[1], b[1]),
        "y1": max(a[1], b[1]),
        "path": [("m", (a[0], 842 - a[1])), ("l", (b[0], 842 - b[1]))],
        "linewidth": 0.48,
        "stroke": True,
        "fill": False,
        "dash": None,
        "stroking_color": (0, 0, 0),
        "non_stroking_color": (0, 0, 0),
    }


@pytest.mark.parametrize(
    "word,intervals,gaps",
    [
        ("D5", [(0.84, 0.84), (0, 3.24), (4.8, 8.16)], [1.56]),
        ("D6", [(0, 3.24), (0.84, 0.84), (4.92, 8.16)], [1.68]),
        ("+5V", [(0, 3.24), (1.56, 1.56), (4.8, 8.04), (9.72, 14.64)], [1.56, 1.68]),
        (
            "BAS3010",
            [
                (0, 3.24),
                (0, 3.24),
                (0.84, 0.84),
                (4.8, 8.16),
                (4.8, 8.16),
                (9.72, 12.96),
                (14.64, 17.88),
                (14.64, 17.88),
                (19.44, 21.96),
                (23.52, 24.36),
                (23.52, 25.2),
                (26.76, 29.28),
            ],
            [1.56, 1.56, 1.68, 1.56, 1.56, 1.56],
        ),
    ],
)
def test_group_individual_glyphs_prior_to_spacing(api, word, intervals, gaps):
    assert api._letters(word, intervals[::-1]) == pytest.approx(gaps)


@pytest.mark.parametrize(
    "boxes",
    [
        [],
        [(0, 3.24), (4.8, 8.16)],
        [(0, 3.24), (0.84, 0.84), (0.84, 0.84), (4.8, 8.16)],
        [(0, 3.24), (0.84, 0.84), (5.4, 8.64)],
        [(0, 3.24), (0.84, 0.84), (4.4, 7.64)],
        [(0, 3.24), (0.84, 0.84), (2, 5.24)],
        [(0, 3.24), (0.84, 0.84), (4.8, 8.8)],
    ],
)
def test_missing_reused_overlapping_or_stretched_strokes(api, boxes):
    with pytest.raises(ValueError):
        api._letters("D5", boxes)


def printed_name():
    # A simple synthetic outline with the same stroke spans as a two-letter name.
    item = SimpleNamespace(
        dxf=SimpleNamespace(text="D5", insert=(197.167754, 105.537), align_point=(199.136, 105.537))
    )
    ink = [
        stroke((866.28, 484.92), (869.52, 490.92)),
        stroke((867.12, 484.92), (867.12, 490.92)),
        stroke((871.08, 484.92), (874.44, 490.92)),
    ]
    return item, ink


def test_origin_and_margin_search_use_disjoint_strokes(api):
    item, ink = printed_name()
    ink.append(stroke((866, 494), (871, 494)))
    ink.append(stroke((800, 440), (900, 440)))
    ids, lines, gaps, error = api._run(ink, item)
    assert set(ids) == {0, 1, 2}
    assert len(lines) == 3 and gaps == pytest.approx([1.56])
    assert 0.2 < error < 0.4
    assert api._nearby(ink, ids) == [((866, 494), (871, 494))]


@pytest.mark.parametrize(
    "attr,value",
    [
        ("stroke", False),
        ("fill", True),
        ("dash", ([1, 2], 3)),
        ("linewidth", 0.72),
        ("stroking_color", (1, 1, 1)),
        ("path", []),
        ("path", [("m", (0, 0)), ("c", (1, 1))]),
    ],
)
def test_unknown_local_ink(api, attr, value):
    item, ink = printed_name()
    ink[1][attr] = value
    with pytest.raises(ValueError):
        api._run(ink, item)


@pytest.mark.parametrize("dx,dy", [(1, 0), (0, -1), (0.2, 0.2)])
def test_origin_rectangle_and_pen_end_must_agree(api, dx, dy):
    item, ink = printed_name()
    for endpoint in ("insert", "align_point"):
        x, y = getattr(item.dxf, endpoint)
        setattr(item.dxf, endpoint, (x + dx / api.paths.SCALE, y + dy / api.paths.SCALE))
    with pytest.raises(ValueError):
        api._run(ink, item)


def test_margin_measures_pen_caps(api):
    counts = Counter()
    strokes = [((0, 0), (2, 0))]
    peers = [((5, 4), (9, 6)), ((2, 7), (1, 7))]
    assert api._clearance(strokes, peers, 0.72, counts) == 4.4
    assert counts[None] == 2 and not counts["cross"] and not counts["touch"]
    assert api._clearance(strokes, [((1, 4), (1, 9))], 0.48, counts) == 3.52


@pytest.mark.parametrize(
    "edge,kind",
    [
        (((1, -2), (1, 3)), "cross"),
        (((1, 0), (1, 5)), "touch"),
        (((2, 0), (4, 0)), "touch"),
        (((1, 0), (4, 0)), "touch"),
        (((1, 0.59), (3, 0.59)), None),
        (((2.3, 0.3), (2.4, 0.4)), None),
    ],
)
def test_centerlines_and_finite_ink_contact_both_reject(api, edge, kind):
    counts = Counter()
    with pytest.raises(ValueError):
        api._clearance([((0, 0), (2, 0))], [edge], 0.72, counts)
    assert counts[kind] == 1


class FakeRef:
    def __init__(self, edges):
        self.edges = edges

    def virtual_entities(self):
        for start, end in self.edges:
            yield SimpleNamespace(dxftype=lambda: "LINE", dxf=SimpleNamespace(start=start, end=end))

    @staticmethod
    def get_attrib_text(tag):
        assert tag == "REF"
        return "P+2"


@pytest.mark.parametrize(
    "fault", [None, "copy", "missing", "duplicate", "shift", "reused", "count"]
)
def test_select_actual_symbol_segments_without_reuse(api, fault):
    source = [((10, 4), (12, 6)), ((12, 6), (14, 4)), ((12, 6), (12, 1))]
    printed = [(api.paths._approx(b), api.paths._approx(a)) for a, b in source]
    refs = [FakeRef(source)]
    model = SimpleNamespace(query=lambda _: refs)
    if fault is None:
        assert api._symbol(model, "P+2", printed) == printed
        return
    if fault == "copy":
        refs.extend(refs)
    elif fault == "missing":
        printed.pop()
    elif fault == "duplicate":
        printed.append(printed[0])
    elif fault == "shift":
        (x, y), b = printed[0]
        printed[0] = ((x + 0.51, y), b)
    elif fault == "reused":
        source[0] = source[1]
    elif fault == "count":
        source.pop()
    with pytest.raises(ValueError):
        api._symbol(model, "P+2", printed)


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "old",
        "value",
        "visible",
        "title",
        "annotation",
        "extra",
        "image",
        "stroke",
        "position",
        "colour",
        "order",
        "weight",
    ],
)
def test_fixed_ink_and_shx_digests_except_variable_wires(api, monkeypatch, fault):
    annots = [
        {"title": "AutoCAD SHX Text", "contents": f"word{i}", "data": {"Rect": [10, i, 0, i + 8]}}
        for i in range(198)
    ]
    ink = [stroke((8, y), (20, y)) for y in range(2496)]
    view = SimpleNamespace(annots=annots, lines=ink, curves=[], rects=[], images=[], chars=[])
    records = sorted((a["contents"], a["data"]["Rect"]) for a in annots)
    monkeypatch.setattr(api, "NOTES", api.shield._stamp(records))
    monkeypatch.setattr(
        api, "INK", api.shield._stamp([[p[k] for k in api.prior.KEYS] for p in ink])
    )
    wire = stroke((2, 3), (5, 3))
    wire["linewidth"] = 0.72
    view.lines.append(wire)
    if fault is None:
        result, shapes = api._inventory(view)
        assert result == records and len(shapes) == 2496
        return
    if fault == "old":
        monkeypatch.setattr(api, "INK", api.prior.INK)
    elif fault == "value":
        annots[0]["contents"] = "different"
    elif fault == "visible":
        view.chars.append("new")
    elif fault == "title":
        annots[0]["title"] = "unrelated"
    elif fault == "annotation":
        annots[0]["data"]["Rect"][1] += 0.1
    elif fault == "extra":
        annots.append(annots[0])
    elif fault == "image":
        view.images.append("overlay")
    elif fault == "stroke":
        ink[0]["stroke"] = False
    elif fault == "position":
        ink[0]["path"][1] = ("l", (22, 980))
    elif fault == "colour":
        ink[0]["stroking_color"] = (0.3, 0.2, 0.5)
    elif fault == "order":
        ink.reverse()
    else:
        ink[0]["linewidth"] = 0.72
    with pytest.raises(ValueError):
        api._inventory(view)
