"""Read-only residual crossings on switch 34 and its new layout, independent of the wire verdict.

Only the 47 circuit annotations are examined. The title block is outside
the review band. Count proper centerline crossings separately from touches.
"""

import json
from collections import Counter, defaultdict
from itertools import combinations, pairwise
from math import dist, isfinite

import eagle_switch_layout as layout
import eagle_switch_plot as plot
from eagle_centered import _interaction
from eagle_symbols import flat
from walrus_sheet import require, sha

# These two anchored texts and their own component outlines, in drawing units.
_PAD = ("GND", (371, 446, 358, 455))
_NAME = ("JP1", (777, 410, 759, 422))
_EDGES = {
    _PAD: ((76.2, 93.98), (76.2, 104.14)),
    _NAME: ((168.91, 88.9), (175.26, 88.9)),
}
# Normalized annotation boxes, line weights, and text polylines, not PDF bytes.
_LETTERS = "326739cd9a932fe394c1ad559eec71fb5ba8ec38507941eefae844ef2b351774"


_NEW_PAD = ("GND", (368, 446, 355, 455))
_NEW_NAME = ("JP1", (777, 405, 759, 417))
_MOVED_EDGES = {_NEW_PAD: _EDGES[_PAD], _NEW_NAME: _EDGES[_NAME]}
_MOVED_LETTERS = "8e70d8706da3ad7dc9d2357bc10a9b8935b8526a951c7a1f63b60750b9e00368"


def _owners(doc, moved=False):
    title = layout.TITLE if moved else plot.switch.TITLE
    plot.labels._layers(doc)
    space = doc.modelspace()
    require(
        sum(t.dxf.text == title for t in space.query('TEXT[layer=="REF"]')) == 1,
        "different switch title",
    )
    for number, owner, origin, turn, key in [
        (3, "S1", (86.36, 99.06), 0, _PAD),
        (9, "JP1", (170.18, 101.6), 180, _NAME),
    ]:
        block = f"SYMBOL_{number}"
        refs = [
            r
            for r in space.query("INSERT")
            if r.dxf.name == block or r.get_attrib_text("REF") == owner
        ]
        require(len(refs) == 1, "ambiguous switch owner")
        ref = refs[0]
        d = ref.dxf
        require(
            d.name == block
            and ref.get_attrib_text("REF") == owner
            and d.layer == "DEVICE"
            and flat(d.insert) == origin
            and d.rotation == turn
            and d.xscale == d.yscale == d.zscale == 1,
            "different switch owner",
        )
        symbol = doc.blocks[block]
        matrix = ref.matrix44()
        lines = Counter()
        for line in symbol.query("LINE"):
            plot.labels._style(line)
            lines[
                frozenset(
                    flat(matrix.transform(p)) for p in (line.dxf.start, line.dxf.end)
                )
            ] += 1
        require(lines[frozenset(_EDGES[key])] == 1, "different switch outline")
        if key == _PAD:
            entities = symbol.query("TEXT")
            point = (-12.192, -2.063) if moved else (-11.43, -2.19)
            expected = [(*point, 0.7626), (-9.46, -2.54, 0.943)]
            layer = "PINS"
        else:
            entities = space.query("TEXT")
            expected = [(172.0670676, 86.995 if moved else 88.138, 1.45796)]
            layer = "REF"
        rows = [plot.labels._observed(t) for t in entities if t.dxf.text == key[0]]
        require(
            Counter(rows)
            == Counter((key[0], (x, y), h, 0, layer) for x, y, h in expected),
            "changed crossing text",
        )


def _boxes(annotations, edges=_EDGES):
    result = set()
    for item in annotations:
        rect = tuple(item["data"]["Rect"])
        require(
            len(rect) == 4 and all(type(n) is int for n in rect),
            "invalid switch annotation box",
        )
        x1, y0, x0, y1 = rect
        if y1 < 380 or y0 > 585:
            continue
        key = item["contents"], rect
        require(
            item["title"] == "AutoCAD SHX Text"
            and key not in result
            and x1 > x0
            and 380 < y0 < y1 < 585,
            "ambiguous circuit annotation",
        )
        result.add(key)
    require(
        len(result) == 47 and result >= edges.keys(), "different circuit annotations"
    )
    return result


def _inside(points, rect):
    x1, y0, x0, y1 = rect
    # The SHX rectangles include three points of padding, rounded down.
    return all(
        x0 + 2.88 <= x <= x1 - 1.88 and y0 + 2.88 <= y <= y1 - 1.88 for x, y in points
    )


def _curve(obj):
    path = obj["path"]
    require(
        obj["linewidth"] == 0.48
        and obj["stroke"]
        and not obj["fill"]
        and not obj["dash"]
        and obj["stroking_color"] == (0, 0, 0)
        and [v[0] for v in path] == ["m", "c", "c", "c", "c"]
        and path[0][1] == path[-1][-1],
        "different switch mark",
    )
    pts = [(x, 842 - y) for _, *coords in path for x, y in coords]
    require(
        len(pts) == 13 and all(isfinite(v) for pt in pts for v in pt),
        "invalid switch mark",
    )
    return plot.labels._bounds(pts)


def _partition(objects, boxes, letters=_LETTERS):
    words = defaultdict(list)
    other = defaultdict(list)
    circles = []
    signatures = []
    for obj in objects:
        if obj["y1"] < 380 or obj["y0"] > 585:
            continue
        if any(cmd[0] == "c" for cmd in obj["path"]):
            circles.append(_curve(obj))
            continue
        weight = obj["linewidth"]
        require(weight in (0.36, 0.48, 0.72), "unexpected switch weight")
        pts = plot._stroke(dict(obj, linewidth=0.48))
        candidates = [key for key in boxes if _inside(pts, key[1])]
        require(len(candidates) <= 1, "ambiguous circuit stroke")
        if not candidates:
            other[weight].extend(pairwise(pts))
            continue
        key = candidates[0]
        require(weight in (0.36, 0.48), "wire misread as lettering")
        words[key].extend(pairwise(pts))
        grid = tuple((round(x * 1000), round(y * 1000)) for x, y in pts)
        signatures.append((key, weight, min(grid, grid[::-1])))
    require(
        words.keys() == boxes
        and len(signatures) == 244
        and sum(map(len, words.values())) == 693,
        "incomplete circuit lettering",
    )
    require(
        sha(json.dumps(sorted(signatures), separators=(",", ":")).encode()) == letters,
        "changed circuit lettering",
    )
    require(
        {w: len(lines) for w, lines in other.items()} == {0.48: 93, 0.72: 36}
        and len(circles) == 8,
        "changed circuit paths",
    )
    return words, other, circles, len(signatures)


def _printed_edge(edge, lines, project):
    p, q = map(project, edge)
    hits = [
        (a, b)
        for a, b in lines
        if min(max(dist(a, p), dist(b, q)), max(dist(a, q), dist(b, p))) <= 0.12
    ]
    require(len(hits) == 1, "missing or ambiguous printed edge")
    return hits[0]


def _registration(doc, project, lines, circles, edges=_EDGES):
    wires = doc.modelspace().query('LINE[layer=="WIRE"]')
    pairs = [
        _printed_edge((flat(w.dxf.start), flat(w.dxf.end)), lines[0.72], project)
        for w in wires
    ]
    require(len(set(pairs)) == len(pairs) == 36, "different switch wire registration")
    dots = doc.modelspace().query('CIRCLE[layer=="NET"]')
    require(len(dots) == len(circles), "different switch dot count")
    seen = set()
    for dot in dots:
        pos = project(flat(dot.dxf.center))
        # Cubic control bounds are not LINE endpoints. On the first proof
        # the largest offset of their midpoint was 0.167 pt on a 0.12 pt grid.
        hits = [
            box
            for box in circles
            if dist(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), pos) <= 0.18
        ]
        require(
            dot.dxf.radius == 0.4
            and len(hits) == 1
            and hits[0] not in seen
            and all(abs(hits[0][i + 2] - hits[0][i] - 3.3) <= 0.16 for i in range(2)),
            "different switch dot position",
        )
        seen.add(hits[0])
    return {
        key: _printed_edge(edge, lines[0.48], project) for key, edge in edges.items()
    }


def _contacts(words, other, circles, targets, *, moved=False):
    found = Counter()
    records = []
    for key, edges in words.items():
        for a, b in edges:
            box = plot.labels._bounds((a, b))
            require(
                all(plot.labels._distance(box, c) > 0.48 for c in circles),
                "switch lettering near mark",
            )
            records.append((key, a, b, box))
    obstacles = [
        (c, d, plot.labels._bounds((c, d)))
        for lines in other.values()
        for c, d in lines
    ]
    for key, a, b, box in records:
        for c, d, region in obstacles:
            if _apart(box, region):
                continue
            kind = _interaction(a, b, c, d)
            if kind:
                require(targets.get(key) == (c, d), "unregistered circuit crossing")
                found[key, kind] += 1
    for (left, a, b, r), (right, c, d, s) in combinations(records, 2):
        if left != right and not _apart(r, s):
            require(not _interaction(a, b, c, d), "overlapping switch labels")
    require(
        found
        == (Counter() if moved else Counter({(_PAD, "cross"): 2, (_NAME, "cross"): 4})),
        "different switch text contacts",
    )
    return found


def _apart(a, b):
    return (
        a[0] > b[2] + 0.001
        or a[2] + 0.001 < b[0]
        or a[1] > b[3] + 0.001
        or a[3] + 0.001 < b[1]
    )


# Recorded on 34 before translation, in sixths of a TXT cap.
_GLYPHS = {
    _NEW_PAD: (
        (74.168, 96.997),
        0.7626,
        0.36,
        (
            ((13, 0), (13, 6)),
            ((3, 3), (4, 3), (4, 0), (1, 0), (0, 1), (0, 5), (1, 6), (4, 6)),
            ((6, 0), (6, 6), (10, 0), (10, 6)),
            ((12, 0), (15, 0), (16, 1), (16, 5), (15, 6), (12, 6)),
        ),
    ),
    _NEW_NAME: (
        (172.0670676, 86.995),
        1.45796,
        0.48,
        (
            ((12, 0), (14, 0)),
            ((0, 1), (1, 0), (3, 0), (4, 1), (4, 6)),
            ((6, 0), (6, 6), (9, 6), (10, 5), (10, 4), (9, 3), (6, 3)),
            ((12, 5), (13, 6), (13, 0)),
        ),
    ),
}


def _paper_gap(key, words, other, circles, targets, project):
    """Bound the entire cap box against individual strokes, including pen widths."""
    anchor, height, weight, traces = _GLYPHS[key]
    x, y = project(anchor)
    dy = height * plot.paths.SCALE / 6
    dx = dy * 0.81

    def grid(point):
        u, v = point
        i, j = round((u - x) / dx), round((v - y) / dy)
        require(dist((x + i * dx, y + j * dy), point) <= 0.12, "displaced layout ink")
        return i, j

    actual = Counter(frozenset(map(grid, edge)) for edge in words[key])
    expected = Counter(frozenset(pair) for path in traces for pair in pairwise(path))
    require(actual == expected, "different translated switch glyph")
    bounds = plot.labels._bounds(point for edge in words[key] for point in edge)
    edge = plot.labels._bounds(targets[key])
    require(
        (bounds[2] < edge[0] if key == _NEW_PAD else bounds[3] < edge[1]),
        "wrong side of switch outline",
    )
    # Use the larger of the two text pen widths for all neighbouring words.
    obstacles = [
        (plot.labels._bounds(seg), w) for w, lines in other.items() for seg in lines
    ]
    obstacles.extend((box, 0.48) for box in circles)
    obstacles.extend(
        (plot.labels._bounds(seg), 0.48)
        for k, lines in words.items()
        if k != key
        for seg in lines
    )
    clearance = min(
        plot.labels._distance(bounds, box) - (weight + w) / 2 for box, w in obstacles
    )
    require(clearance >= 1.0, "insufficient printed switch clearance")
    return round(clearance * 1000)


def inspect(doc, page):
    """Case 34 must reproduce its original crossings."""
    return _inspect(doc, page, False)


def inspect_layout(doc, page):
    """Case 35 must preserve both glyphs with clearance on the new proof."""
    return _inspect(doc, page, True)


def _inspect(doc, page, moved):
    require(
        (page.width, page.height) == (1191, 842)
        and page.mediabox == page.cropbox == (0, 0, 1191, 842)
        and not page.rotation
        and not page.images
        and not page.chars
        and len(page.annots) == 62,
        "different switch contact proof",
    )
    if moved:
        _owners(doc, True)
    else:
        _owners(doc)
    edges = _MOVED_EDGES if moved else _EDGES
    pad, name = edges
    objects = page.lines + page.curves + page.rects
    border, frame = plot._frame(doc, objects)
    words, other, circles, count = _partition(
        [o for o in objects if o is not border],
        _boxes(page.annots, edges),
        _MOVED_LETTERS if moved else _LETTERS,
    )
    project = plot.paths._fit(frame)
    targets = _registration(doc, project, other, circles, edges)
    hits = _contacts(words, other, circles, targets, moved=moved)
    result = {
        "circuit_annotations": len(words),
        "circuit_strokes": count,
        "circuit_segments": sum(map(len, words.values())),
        "crossing_texts": len({k for k, kind in hits if kind == "cross"}),
        "crossing_segment_pairs": sum(
            n for (_, kind), n in hits.items() if kind == "cross"
        ),
        "touching_segment_pairs": sum(
            n for (_, kind), n in hits.items() if kind == "touch"
        ),
        "ground_pad_crossings": hits[pad, "cross"],
        "connector_name_crossings": hits[name, "cross"],
        "review_only": True,
        "write_authorized": False,
    }
    if moved:
        for key, field in [
            (pad, "ground_pad_gap_mpt"),
            (name, "connector_name_gap_mpt"),
        ]:
            result[field] = _paper_gap(key, words, other, circles, targets, project)
    return result
