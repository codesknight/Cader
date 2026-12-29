"""Whole-sheet registration and horizontal label review for switch 34.

The wire endpoints alone span only 33.02 mm vertically. Use the independent
frame corners as additional controls and keep the full spread/residual checks.
TXT lettering is checked as positioned SHX annotations and visible strokes.
"""

import json
from collections import Counter
from itertools import pairwise
from math import dist, floor, isfinite

import eagle_print_paths as paths
import eagle_switch as switch
import eagle_switch_labels as labels
import walrus_sheet as sheet
from walrus_sheet import require

_FRAME = ((0, 0), (248.92, 0), (248.92, 185.42), (0, 185.42))
# Post-reveal regression signatures from the first independent native proof.
# Keep the same-word comparison too. Two identical substitutions could agree.
_SIGNATURES = {
    "UP": "b538c7ccf07123aa4606bb6626780e1d6a2f9af26d9224fcca61efe1edc14b0a",
    "DOWN": "217b49ea39c80115315d3802976e4506868de29de82769e9fb038254fc75ab3b",
    "LEFT": "6a4224de2e134f6cbe83c2bccb611f4c61575f51c542475fc6f097737ee31471",
    "RIGHT": "a2256ebd1feff2bc87d19292e88fb936065b667673f231975fba568c9e3fb2a0",
    "CENTER": "b8fb17b2a277359deeb029f8958cf0417dbe1829f21184e483afc45cb8b1f8ab",
    "S1": "ee1484b35226cf7e0e139996fe46671588c46a186f55777264d47e7ccc709275",
    "5-WAY-TACTILE-SWITCH": "84c546d9b94d1b34308f8bdc5ec0ab77cabf4bb99d3970c7350ddcdf6727fdfb",
}

# Width in sixths of a TXT cap, pen paths, straight segments.
_WORDS = {
    "UP": (10, 2, 11),
    "DOWN": (24, 5, 17),
    "LEFT": (22, 8, 11),
    "RIGHT": (26, 11, 22),
    "CENTER": (34, 12, 27),
    "S1": (8, 3, 10),
    "5-WAY-TACTILE-SWITCH": (118, 34, 74),
}


def _segments(points):
    return Counter(frozenset((a, b)) for a, b in pairwise(points))


def _stroke(obj):
    steps = obj["path"]
    require(
        obj["linewidth"] == 0.48
        and obj["stroke"]
        and not obj["fill"]
        and not obj["dash"]
        and obj["stroking_color"] == (0, 0, 0)
        and len(steps) >= 2
        and steps[0][0] == "m"
        and all(step[0] == "l" for step in steps[1:]),
        "unknown switch stroke",
    )
    points = [(x, 842 - y) for _, (x, y) in steps]
    require(all(isfinite(u) for p in points for u in p), "invalid switch path")
    return points


def _frame(doc, objects):
    outline = _segments((*_FRAME, _FRAME[0]))
    observed = Counter()
    for ref in doc.modelspace().query("INSERT"):
        matrix = ref.matrix44()
        for line in doc.blocks[ref.dxf.name].query("LINE"):
            d = line.dxf
            if dist(d.start, d.end) > 160:
                endpoints = [
                    tuple(round(v, 7) for v in matrix.transform(pt))
                    for pt in (d.start, d.end)
                ]
                require(all(p[2] == 0 for p in endpoints), "tilted switch frame")
                observed[frozenset(p[:2] for p in endpoints)] += 1
    require(observed == outline, "different model frame")
    borders = [obj for obj in objects if max(obj["width"], obj["height"]) > 500]
    require(len(borders) == 1, "missing or duplicate printed frame")
    points = _stroke(borders[0])
    require(len(points) == 5 and points[0] == points[-1], "open switch frame")
    match = {}
    for q in points[:-1]:
        hits = [p for p in _FRAME if dist(paths._approx(p), q) < 0.5]
        require(len(hits) == 1 and q not in match, "wrong switch corner")
        match[q] = hits[0]
    require(_segments([match[p] for p in points]) == outline, "crossed switch frame")
    corners = tuple((p, q) for q, p in match.items())
    transform = paths._fit(corners)
    require(
        all(dist(transform(p), q) <= 0.12 for p, q in corners),
        "distorted switch frame",
    )
    return borders[0], corners


def _ink(objects, x, y, word):
    units, count, lines = _WORDS[word]
    dy = labels.HEIGHT * paths.SCALE / 6
    dx = labels.WIDTH * dy
    traces = Counter()
    # Leave a one-point band around the nominal text. A crossing, clipping
    # or foreign stroke entering this band cannot silently disappear.
    for obj in objects:
        if (
            max(
                obj["x0"] - x - units * dx,
                x - obj["x1"],
                obj["y0"] - y - 6 * dy,
                y - obj["y1"],
            )
            >= 1
        ):
            continue
        points = []
        for u, v in _stroke(obj):
            i, j = round((u - x) / dx), round((v - y) / dy)
            require(
                0 <= i <= units
                and 0 <= j <= 6
                and dist((x + i * dx, y + j * dy), (u, v)) <= 0.12,
                "displaced switch ink",
            )
            points.append((i, j))
        require(all(a != b for a, b in pairwise(points)), "empty switch stroke")
        traces[min(tuple(points), tuple(reversed(points)))] += 1
    require(
        len(traces) == traces.total() == count
        and sum(len(t) - 1 for t in traces) == lines,
        "different switch pen paths",
    )
    xs, ys = zip(*(pt for trace in traces for pt in trace), strict=True)
    require(
        (min(xs), max(xs), min(ys), max(ys)) == (0, units, 0, 6),
        "truncated switch lettering",
    )
    encoded = json.dumps(sorted(traces), separators=(",", ":")).encode()
    require(sheet.sha(encoded) == _SIGNATURES[word], "different switch glyphs")
    return traces


def _annotation(annotations, word, x, y):
    end = x + _WORDS[word][0] * labels.WIDTH * labels.HEIGHT * paths.SCALE / 6
    expected = (end + 3, y - 3, x - 3, y + labels.HEIGHT * paths.SCALE + 3)
    hits = [
        i
        for i, a in enumerate(annotations)
        if a["contents"] == word
        and a["title"] == "AutoCAD SHX Text"
        and all(
            type(u) is int and u == floor(v)
            for u, v in zip(a["data"]["Rect"], expected, strict=True)
        )
    ]
    require(len(hits) == 1, "wrong positioned switch annotation")
    return hits[0]


def check(doc, schematic, page):
    require(
        sheet.sha(schematic) in (switch.INPUTS[0], switch.DAMAGE)
        and (page.width, page.height) == (1191, 842)
        and page.rotation == 0
        and not page.images
        and page.mediabox == page.cropbox == (0, 0, 1191, 842)
        and not page.chars
        and len(page.annots) == 62,
        "different switch print",
    )
    objects = page.lines + page.curves + page.rects
    border, frame = _frame(doc, objects)
    objects = [v for v in objects if v is not border]
    project = paths._fit(frame)
    tips = labels._rows(
        sheet.ET.fromstring(schematic).find("drawing/schematic/sheets/sheet")
    )
    anchors = []
    for tip in tips:
        x, y = tip.anchor
        if tip.right:
            x -= _WORDS[tip.name][0] * labels.HEIGHT * labels.WIDTH / 6
        anchors.append((tip.name, (x, y)))
    tags = set()
    ink = {}
    for word, position in [*anchors, *labels.SWITCH.items()]:
        x, y = project(position)
        tags.add(_annotation(page.annots, word, x, y))
        strokes = _ink(objects, x, y, word)
        if word in ink:
            require(strokes == ink[word], "different paired lettering")
        else:
            ink[word] = strokes
    require(len(tags) == 12 and ink.keys() == _WORDS.keys(), "missing switch labels")
    return frame, {
        "frame_corners": len(frame),
        "label_pairs": len(anchors) // 2,
        "mirrored_inputs": sum(t.right for t in tips),
        "label_strokes": sum(len(ink[word]) for word, _ in anchors),
        "switch_fields": len(labels.SWITCH),
        "field_strokes": sum(len(ink[word]) for word in labels.SWITCH),
    }
