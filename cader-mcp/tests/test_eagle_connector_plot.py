"""Negative controls for the connector proof without a viewer, CAD or PDF libraries."""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_connector_plot")


def segment(a, b, width=0.36):
    return {
        "linewidth": width,
        "x0": min(a[0], b[0]),
        "x1": max(a[0], b[0]),
        "y0": min(a[1], b[1]),
        "y1": max(a[1], b[1]),
        "stroke": True,
        "fill": False,
        "dash": None,
        "stroking_color": (0, 0, 0),
        "non_stroking_color": (0, 0, 0),
        "path": [("m", (a[0], 842 - a[1])), ("l", (b[0], 842 - b[1]))],
    }


def schematic():
    # Synthetic horizontal strokes with the measured envelope and two neighbours.
    ink = [segment((918, 462 + i), (921.12, 462 + i)) for i in range(13)]
    ink.append(segment((918, 477.72), (921.12, 477.72)))
    ink.extend(
        [
            segment((922.56, 468.72), (922.56, 479.16), 0.48),
            segment((912.12, 479.16), (954, 479.16), 0.48),
        ]
    )
    wires = [[(922.56, 468.72), (922.56, 447.72), (901.68, 447.72)]]
    return ink, wires


def test_report_uses_pen_radii_and_not_centerline_distance(api):
    ink, wires = schematic()
    assert api.contacts(ink, wires) == {
        "shield_strokes": 14,
        "crossing_segment_pairs": 0,
        "touching_segment_pairs": 0,
        "pin_clearance_pt": 1.02,
        "frame_clearance_pt": 1.02,
    }
    assert api._gap((0, 1), (10, 1), (3, 5), (4, 7)) == 4
    assert api._distance((3, 4), (0, 0), (0, 0)) == 5


@pytest.mark.parametrize(
    "kind",
    [
        "pin",
        "frame",
        "lost",
        "more",
        "move",
        "weight",
        "fill",
        "dashed",
        "curve",
        "cross",
        "touch",
        "wire",
        "overlap",
        "beside",
        "attached",
    ],
)
def test_shape_rejections(api, kind):
    ink, wires = schematic()
    if kind == "pin":
        del ink[-2]
    elif kind == "frame":
        del ink[-1]
    elif kind == "lost":
        del ink[0]
    elif kind == "more":
        ink.append(ink[0])
    elif kind == "move":
        ink[0] = segment((918, 461.5), (921, 461.5))
    elif kind == "weight":
        ink[0]["linewidth"] = 0.25
    elif kind == "fill":
        ink[0]["fill"] = True
    elif kind == "dashed":
        ink[0]["dash"] = ([3], 2)
    elif kind == "curve":
        ink[0]["path"][1] = ("c", (920, 379))
    elif kind == "cross":
        wires.append([(920, 461.9), (920, 462.3)])
    elif kind == "touch":
        wires.append([(921.12, 462), (924, 462)])
    elif kind == "wire":
        wires.clear()
    elif kind == "overlap":
        wires.append([(919, 462), (920, 462)])
    elif kind == "beside":
        # No centerline contact. The 0.72 pt conductor still overlaps the 0.36 pt lettering.
        wires.append([(918, 461.5), (921, 461.5)])
    elif kind == "attached":
        ink.append(segment((919, 462), (921, 466), 0.48))
    with pytest.raises(ValueError):
        api.contacts(ink, wires)


def test_only_correct_side_of_the_duplicate_pad_is_admitted(api):
    records = [("D+", [913, 519, 903, 528]), ("D+", [923, 518, 912, 528])]
    used = set()
    pos = (206.90049, 114.65)
    api._claim(records, used, "D+", pos, 0, connector=True)
    assert used == {0}
    with pytest.raises(ValueError):
        api._claim(records, used, "D+", pos, 0, connector=True)
    with pytest.raises(ValueError):
        api._claim(records[1:], set(), "D+", pos, 0, connector=True)
    with pytest.raises(ValueError):
        api._claim(records + [records[0]], set(), "D+", pos, 0, connector=True)


@pytest.mark.parametrize(
    "word,x,y,angle,box",
    [
        ("SHLD1*8", 210.47, 99.877862, 90, [924, 458, 915, 480]),
        ("USB-MICROB-2", 220.98, 103.7979636, 90, [967, 474, 955, 536]),
        ("ISP-SMD", 208.28, 128.27, 0, [945, 575, 909, 587]),
        ("USB", 208.28, 117.92204, 0, [928, 533, 909, 545]),
        ("ISP", 208.28, 149.67204, 0, [926, 664, 909, 676]),
        ("1*2", 132.828686, 98.14, 0, [609, 451, 597, 460]),
        ("3*2", 140.05, 80.36, 0, [640, 378, 627, 387]),
        ("8*2", 40.442784, 107.03, 0, [229, 488, 216, 497]),
    ],
)
def test_independent_printed_origins(api, word, x, y, angle, box):
    records = [(word, box)]
    api._claim(records, set(), word, (x, y), angle, connector=True)
    for test, pos, rot in [
        (word + "x", (x, y), angle),
        (word, (x, y), 90 - angle),
        (word, (x, y + 1), angle),
    ]:
        with pytest.raises(ValueError):
            api._claim(records, set(), test, pos, rot, connector=True)


@pytest.fixture
def page(api, monkeypatch):
    notes = [
        {"title": "AutoCAD SHX Text", "contents": f"text{i}", "data": {"Rect": [10, i, 2, i + 3]}}
        for i in range(198)
    ]
    lines = [segment((i, 5), (i, 6)) for i in range(2496)]
    expected = sorted((a["contents"], a["data"]["Rect"]) for a in notes)
    monkeypatch.setattr(api, "NOTES", api.shield._stamp(expected))
    monkeypatch.setattr(api, "INK", api.shield._stamp([[p[k] for k in api.KEYS] for p in lines]))
    return SimpleNamespace(annots=notes, chars=[], lines=lines, rects=[], curves=[])


def test_only_wire_layer_excluded_from_ink_stamp(api, page):
    page.lines.append(segment((2, 3), (4, 5), 0.72))
    page.annots.reverse()
    records, ink = api._inventory(page)
    assert len(records) == 198 and len(ink) == 2496


@pytest.mark.parametrize(
    "fault",
    [
        "text",
        "rect",
        "title",
        "chars",
        "extra",
        "missing",
        "path",
        "colour",
        "weight",
        "pen",
        "order",
        "other",
    ],
)
def test_unbound_plot_content_fails(api, page, fault):
    if fault == "text":
        page.annots[0]["contents"] = api.shield.EXPANDED
    elif fault == "rect":
        page.annots[0]["data"]["Rect"][0] += 1
    elif fault == "title":
        page.annots[1]["title"] = "unrelated"
    elif fault == "chars":
        page.chars.append("A")
    elif fault == "extra":
        page.annots.append(page.annots[0])
    elif fault == "missing":
        page.lines.pop()
    elif fault == "path":
        page.lines[0]["path"][0] = ("m", (1, 2))
    elif fault == "colour":
        page.lines[0]["stroking_color"] = (1, 1, 1)
    elif fault == "weight":
        page.lines[0]["linewidth"] = 0.48
    elif fault == "pen":
        page.lines[0]["stroke"] = False
    elif fault == "order":
        page.lines.reverse()
    else:
        page.lines.append(segment((3, 5), (4, 5)))
    with pytest.raises(ValueError):
        api._inventory(page)
