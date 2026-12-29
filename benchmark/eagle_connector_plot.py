"""Verify the isolated Robo-Badge connector proofs against the first damaged print."""

import math
from collections import Counter
from itertools import pairwise

import eagle_centered as centered
import eagle_compact as compact
import eagle_connectors as connectors
import eagle_print_paths as paths
import eagle_shield as shield
from walrus_sheet import require

INK = "0e4e95ddc87fed7ff6c2b42a08748ea4e1f5f63c47da0a9603a935bd00355341"
NOTES = "fd72b3d1c2ebc2a387ddc4b4bbc5e5610b7faf8aa9e56cf574ef6b555c89969b"
KEYS = (
    "linewidth",
    "stroke",
    "fill",
    "dash",
    "stroking_color",
    "non_stroking_color",
    "path",
)
PADS = {
    "USB": ("D+", "D-", "GND", "VBUS", shield.SHORT),
    "IC1": ("8*2",),
    "RST": ("1*2", "3*2"),
    "SW": ("1*2", "3*2"),
}
CAPTIONS = {
    "USB": ((208.28, 117.92204), False),
    "ISP": ((208.28, 149.67204), False),
    connectors.USB: ((220.98, 110.49), True),
    connectors.ISP: ((208.28, 128.27), False),
}


def _inventory(view):
    records = sorted(
        (a["contents"], a["data"]["Rect"])
        for a in view.annots
        if "SHX" in (a["title"] or "").upper() and a["contents"]
    )
    require(
        not view.chars
        and len(records) == len(view.annots) == 198
        and shield._stamp(records) == NOTES,
        "different connector annotations",
    )
    ink = [p for p in view.lines + view.curves + view.rects if p["linewidth"] != 0.72]
    require(
        len(ink) == 2496 and shield._stamp([[p[k] for k in KEYS] for p in ink]) == INK,
        "different connector paths",
    )
    return records, ink


def _claim(records, used, word, point, angle, *, connector=False):
    x, y = paths._approx(point)
    hits = []
    for i, (value, (right, bottom, left, _)) in enumerate(records):
        if value != word:
            continue
        dx = x - (right if angle == 90 else left)
        dy = y - bottom
        if connector:
            # Anchor to the printed origin side. The D+ and D- pin names
            # have the same spelling as the adjacent pad annotations.
            hit = (2 < -dx < 3.5 if angle == 90 else 3 < dx < 4.5) and 3 < dy < 4.5
        else:
            hit = abs(dx) < 6 and abs(dy) < 7
        if hit:
            hits.append(i)
    require(len(hits) == 1 and hits[0] not in used, "unbound connector text")
    used.add(hits[0])


def _labels(doc, records):
    space = doc.modelspace()
    used = set()
    captions = Counter()
    for item in space.query("TEXT"):
        d = item.dxf
        if d.layer == "REF" and d.text in CAPTIONS:
            anchor, vertical = CAPTIONS[d.text]
            connectors._require_text(
                item, d.text, anchor, vertical=vertical, center=vertical, native=True
            )
            captions[d.text] += 1
            _claim(records, used, d.text, d.insert, d.rotation, connector=True)
        elif d.layer in ("NET", "NOTES") or d.halign == 1:
            _claim(records, used, d.text, d.insert, d.rotation)
    require(
        captions == Counter(CAPTIONS.keys()) and len(used) == 88,
        "different mixed labels",
    )
    require(
        not any("SHLD" in word and word != shield.SHORT for word, _ in records),
        "expanded pad annotation",
    )
    for name, expected in PADS.items():
        refs = [r for r in space.query("INSERT") if r.get_attrib_text("REF") == name]
        require(len(refs) == 1, "different printed component")
        ref = refs[0]
        owner = ref.dxf
        require(
            owner.rotation == 0
            and owner.xscale == owner.yscale == 1
            and not owner.invisible,
            "transformed printed component",
        )
        matrix = ref.matrix44()
        found = Counter()
        for item in doc.blocks[owner.name].query("TEXT"):
            d = item.dxf
            require("SHLD" not in d.text or d.text == shield.SHORT, "expanded pad list")
            if d.text not in expected or abs(d.height - compact.HEIGHT) > 1e-8:
                continue
            require(
                d.layer == "PINS"
                and not d.invisible
                and d.rotation == (90 if d.text == shield.SHORT else 0)
                and abs(d.width - compact.WIDTH) < 1e-8,
                "wrong printed pad",
            )
            _claim(
                records,
                used,
                d.text,
                matrix.transform(d.insert),
                d.rotation,
                connector=True,
            )
            found[d.text] += 1
        require(found == Counter(expected), "missing printed pad caption")
    require(len(used) == 98, "different printed inventory")


def _segments(ink):
    letters = []
    peers = []
    for p in ink:
        if p["x1"] < 916 or p["x0"] > 926 or p["y1"] < 459 or p["y0"] > 481:
            continue
        require(
            p["stroke"]
            and not p["fill"]
            and not p["dash"]
            and p["path"][0][0] == "m"
            and all(op[0] == "l" for op in p["path"][1:]),
            "unexpected path near shield",
        )
        points = tuple((round(x, 3), round(842 - y, 3)) for _, (x, y) in p["path"])
        if p["linewidth"] == 0.36:
            require(
                len(points) > 1
                and all(
                    918 <= x <= 921.12 and 461.64 <= y <= 477.72 for x, y in points
                ),
                "overlong shield stroke",
            )
            letters.append(points)
        else:
            require(p["linewidth"] == 0.48, "unexpected symbol weight")
            peers.extend(pairwise(points))
    require(len(letters) == 14, "different shield strokes")
    return letters, peers


def _distance(point, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    square = dx * dx + dy * dy
    if not square:
        return math.dist(point, a)
    t = max(0, min(1, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / square))
    return math.dist(point, (a[0] + t * dx, a[1] + t * dy))


def _gap(a, b, c, d):
    return min(
        _distance(a, c, d), _distance(b, c, d), _distance(c, a, b), _distance(d, a, b)
    )


def contacts(ink, wires):
    letters, outline = _segments(ink)
    strokes = [pair for path in letters for pair in pairwise(path)]
    pin = ((922.56, 468.72), (922.56, 479.16))
    frame = ((912.12, 479.16), (954.0, 479.16))
    require(outline.count(pin) == outline.count(frame) == 1, "missing USB frame or pin")
    wire_segments = [
        pair
        for path in wires
        for pair in pairwise((round(x, 3), round(y, 3)) for x, y in path)
    ]
    require(
        any({a, b} == {(922.56, 468.72), (922.56, 447.72)} for a, b in wire_segments),
        "missing shield wire",
    )
    counts = Counter(
        centered._interaction(a, b, c, d)
        for a, b in strokes
        for c, d in outline + wire_segments
    )
    require(not counts["cross"] and not counts["touch"], "shield stroke contact")

    def clearance(peers, width):
        gap = min(_gap(a, b, c, d) for a, b in strokes for c, d in peers)
        return round(gap - (0.36 + width) / 2, 3)

    pin_gap = clearance([pin], 0.48)
    frame_gap = clearance([frame], 0.48)
    require(
        pin_gap == frame_gap == 1.02
        and clearance(outline, 0.48) >= 1.02
        and clearance(wire_segments, 0.72) > 0,
        "shield stroke clearance",
    )
    return {
        "shield_strokes": len(letters),
        "crossing_segment_pairs": counts["cross"],
        "touching_segment_pairs": counts["touch"],
        "pin_clearance_pt": pin_gap,
        "frame_clearance_pt": frame_gap,
    }


def plot(doc, proof, file):
    import pdfplumber

    require(proof["window"] == [-12, -12, 275, 192], "different connector window")
    with pdfplumber.open(file) as book:
        (view,) = book.pages
        wires = paths.strokes(view)
        records, ink = _inventory(view)
        _labels(doc, records)
        return wires, contacts(ink, wires) | {
            "annotations": len(records),
            "nonwire_paths": len(ink),
        }
