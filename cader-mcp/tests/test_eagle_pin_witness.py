"""Constructed strokes, independent of any real schematic or PDF dependency."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_pin_witness")


def _circle(x, y, r, color, width, filled=False):
    k = r * 0.55228475
    a = (x + r, y)
    path = [
        ("m", a),
        ("c", (x + r, y + k), (x + k, y + r), (x, y + r)),
        ("c", (x - k, y + r), (x - r, y + k), (x - r, y)),
        ("c", (x - r, y - k), (x - k, y - r), (x, y - r)),
        ("c", (x + k, y - r), (x + r, y - k), a),
        ("h",),
    ]
    return dict(
        path=path,
        pts=[row[-1] for row in path[:-1]] + [a],
        stroke=True,
        fill=filled,
        linewidth=width,
        dash=([], 0),
        stroking_color=color,
        non_stroking_color=color,
    )


@pytest.mark.parametrize(
    "fault", ["ok", "control", "knot", "open", "dash", "fill", "line", "width", "style", "radius"]
)
def test_page_marks_and_outlines(api, fault):
    p = api.paper
    junction = _circle(8, 30, 1.56, p.GREEN, 0, True)
    ring = _circle(8, 40, 3, p.RED, 0.48)
    large = _circle(8, 100, 7.74, p.RED, 0.78)
    a, b = (8, 30), (8, 37)
    line = dict(ring, pts=[a, b], path=[("m", a), ("l", b)])
    page = SimpleNamespace(height=150, lines=[line], curves=[junction, ring, large])
    match fault:
        case "ok":
            lines, rings, marks = p.strokes(page)
            assert lines == [p.Line((120, -8), (113, -8), 0.48)]
            assert rings == [p.Ring((110, -8), 3)]
            assert marks == [(120, -8)]
            return
        case "control":
            curve = ring["path"][3]
            ring["path"][3] = (*curve[:2], (7, 37), curve[3])
        case "knot":
            ring["path"][1] = (*ring["path"][1][:3], (8, 42.99))
            ring["pts"][1] = (8, 42.99)
        case "open":
            ring["path"].pop()
        case "dash":
            line["dash"] = ([1, 2], 0)
        case "fill":
            junction["non_stroking_color"] = p.RED
        case "line":
            line["path"][-1] = ("l", (8, 38))
        case "width":
            ring["linewidth"] = 0.47
        case "style":
            ring["stroke"] = False
        case "radius":
            page.curves[0] = _circle(8, 30, 1.58, p.GREEN, 0, True)
    with pytest.raises(ValueError):
        p.strokes(page)


@pytest.mark.parametrize("centers", [[], [(1, 2), (1, 2)], [(1, 2), (3, 4)], [(1.13, 2)]])
def test_unique_green_junction(api, centers):
    verify = api.paper.verify_marks
    verify([(1, 2), (3, 4)], [(3, 4.01), (0.9, 2)])
    with pytest.raises(ValueError):
        verify([(1, 2)], centers)
    with pytest.raises(ValueError):
        verify([(1, 2), (1, 2)], [(1, 2)])


@pytest.mark.parametrize("x,y", [(1, 0), (0, 1), (-1, 0), (0, -1)])
def test_distinct_pins_at_one_anchor(api, x, y):
    p = api.paper
    origin = (7, 11)

    def on(d):
        return 7 + d * x, 11 + d * y

    spans = [(origin, on(12)), (origin, on(-12))]
    lines = [p.Line(on(6), origin, 0.48), p.Line(origin, on(-12), 0.48)]
    ring = p.Ring(on(9), 3)
    assert p.classify(spans, lines, [ring]) == {0: p.Trace(ring, on(6), 6)}
    assert p.classify(spans[::-1], lines[::-1], [ring]) == {1: p.Trace(ring, on(6), 6)}


@pytest.mark.parametrize(
    "fault",
    [
        "short",
        "offset",
        "far",
        "unused",
        "double",
        "reuse",
        "shared",
        "long",
        "wide",
        "skew",
        "diagonal",
        "zero",
    ],
)
def test_no_best_effort_pairing(api, fault):
    p = api.paper
    spans = [((0, 0), (12, 0))]
    lines = [p.Line((0, 0), (6, 0), 0.48)]
    rings = [p.Ring((9, 0), 3)]
    match fault:
        case "short":
            rings.clear()
        case "offset":
            rings[0] = p.Ring((9, 0.13), 3)
        case "far":
            rings[0] = p.Ring((9.1, 0), 3.1)
        case "unused":
            lines[0] = lines[0]._replace(b=(12, 0))
        case "double":
            rings *= 2
        case "reuse":
            spans.append(((9, -9), (9, 3)))
            lines.append(p.Line((9, -9), (9, -3), 0.48))
        case "shared":
            spans *= 2
        case "long":
            lines[0] = lines[0]._replace(b=(13, 0))
        case "wide":
            lines[0] = lines[0]._replace(width=0.5)
        case "skew":
            lines[0] = lines[0]._replace(b=(6, 0.01))
        case "diagonal":
            spans[0] = ((0, 0), (12, 1))
        case "zero":
            spans[0] = ((0, 0), (0, 0))
    with pytest.raises(ValueError):
        p.classify(spans, lines, rings)


def test_radius_is_not_identifiable(api):
    p = api.paper
    spans, lines, rings = [], [], []
    for x in (100, 200):
        end = x - 5.08 * 3.0387
        spans.append(((x, 10), (end, 10)))
        lines.extend([p.Line((x, 10), (x - 9.42, 10), 0.48), p.Line((end, 5), (end, 15), 1.26)])
        rings.append(p.Ring((x - 12.48, 10), 3))
    dots = p.classify(spans, lines, rings)
    checks = api._profiles(spans, dots, lines)
    assert checks["tested_radii"] == 2539
    assert 1 < checks["within_120_mpt"] < checks["within_150_mpt"]
    assert checks["max_um"] < 1000 and checks["one_mm_residual_mpt"] > 120
    assert checks["unique_radius"] is False
    with pytest.raises(ValueError, match="missing body edge"):
        api._profiles(spans, dots, lines[:-1])


@pytest.mark.parametrize(
    "fault",
    ["ok", "none", "different", "primitive", "anchor", "contact", "net", "mirror", "role", "swap"],
)
def test_independent_xml_and_board_comparison(api, fault):
    symbol = ET.Element("symbol")
    pin = ET.SubElement(symbol, "pin", name="N", length="middle", function="dot", direction="in")
    for tag in ["pin"] * 8 + ["wire"] * 4 + ["text"] * 2:
        ET.SubElement(symbol, tag)
    page = ET.Element("sheet")
    nets = ET.SubElement(page, "nets")
    items, physical, pads = [], {}, {}
    for i, gate in enumerate("AB", 1):
        key = ("P", gate, "N")
        items.append(api._Pin(key, ((i, 0), (i - 5, 0)), pin, symbol, "MR0"))
        physical[key] = [gate]
        pads["P", gate] = str(i)
        seg = ET.SubElement(ET.SubElement(nets, "net", name=str(i)), "segment")
        ET.SubElement(seg, "pinref", part="P", gate=gate, pin="N")
        mark = ET.SubElement(seg, "junction", x=str(i), y="0")
        for end in ("1", "-1"):
            ET.SubElement(seg, "wire", x1=str(i), y1="0", x2=str(i), y2=end)
    seen = {0: object(), 1: object()}
    match fault:
        case "ok":
            api._cross_check(items, seen, page, physical, pads)
            return
        case "none":
            pin.attrib.pop("function")
        case "different":
            items[1] = api._Pin(key, items[1].span, ET.Element("pin", pin.attrib), symbol, "MR0")
        case "primitive":
            ET.SubElement(symbol, "circle")
        case "anchor":
            mark.set("y", "1")
        case "contact":
            physical[key] = ["A", "B"]
        case "net":
            pads["P", "B"] = "1"
        case "mirror":
            items[1] = api._Pin(key, items[1].span, pin, symbol, "R0")
        case "role":
            pin.set("direction", "out")
        case "swap":
            seen[2] = seen.pop(0)
    with pytest.raises(ValueError):
        api._cross_check(items, seen, page, physical, pads)


@pytest.mark.parametrize("index", [0, 1, 2])
@pytest.mark.parametrize("invalid", [b"x", b"", bytearray(b"a"), None])
def test_all_bytes_bound_before_parse(api, monkeypatch, index, invalid):
    data = [b"a", b"a", b"a"]
    monkeypatch.setattr(api, "PINNED", tuple(map(api.sheet.sha, data)))
    monkeypatch.setitem(
        sys.modules,
        "pdfplumber",
        SimpleNamespace(open=lambda *_: pytest.fail("unverified input parsed")),
    )
    data[index] = invalid
    with pytest.raises(ValueError, match="unverified pin publication"):
        api.inspect(*data)
