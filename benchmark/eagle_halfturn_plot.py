"""Measure explicit right-hand references on the four P3.87 proof sheets.

First-print digests bind every non-wire mark and SHX rectangle. Independently
recover each glyph group, resolve the real symbol edges, and measure margins
against the printed outlines and variable conductor paths in PDF points.
"""

import math
from collections import Counter
from itertools import pairwise

import eagle_centered as centered
import eagle_connector_plot as prior
import eagle_halfturn as text
import eagle_print_paths as paths
import eagle_shield as shield
from walrus_sheet import require

INK = "15da14bfa3869f20e75fa62b981aadee003c181dab8465f2f1784e85ae6abf61"
NOTES = "75dde39efb4d3d65c8af435a212a6544f8b2f3daf62ce7b4dceb598ee432289d"
# Expected strokes per glyph, drawn with the frozen TXT.SHX configuration.
PARTS = {"D5": (2, 1), "D6": (2, 1), "BAS3010": (3, 2, 1, 2, 1, 2, 1), "+5V": (2, 1, 1)}
UNIT = paths.SCALE * text.HEIGHT * text.WIDTH / 6


def _inventory(view):
    records = sorted(
        (a["contents"], a["data"]["Rect"])
        for a in view.annots
        if "SHX" in (a["title"] or "").upper() and a["contents"]
    )
    require(
        not view.chars
        and not view.images
        and len(records) == len(view.annots) == 198
        and shield._stamp(records) == NOTES,
        "different half-turn annotations",
    )
    ink = [p for p in view.lines + view.curves + view.rects if p["linewidth"] != 0.72]
    require(
        len(ink) == 2496
        and shield._stamp([[p[k] for k in prior.KEYS] for p in ink]) == INK,
        "different half-turn paths",
    )
    return records, ink


def _lines(obj):
    ops = obj["path"]
    require(
        len(ops) >= 2
        and ops[0][0] == "m"
        and all(op[0] == "l" for op in ops[1:])
        and obj["stroke"]
        and not obj["fill"]
        and not obj["dash"]
        and obj["linewidth"] == 0.48
        and obj["stroking_color"] == (0, 0, 0),
        "unexpected path near half-turn text",
    )
    return list(pairwise((x, 842 - y) for _, (x, y) in ops))


def _letters(word, boxes):
    """Group separate strokes by their common horizontal extent."""
    spans = []
    counts = []
    for left, right in sorted(boxes):
        if not spans or left > spans[-1][1] + 0.01:
            spans.append((left, right))
            counts.append(1)
        else:
            spans[-1] = (spans[-1][0], max(spans[-1][1], right))
            counts[-1] += 1
    require(tuple(counts) == PARTS[word], "wrong text strokes")
    for char, (left, right) in zip(word, spans, strict=True):
        units = {"1": 2, "0": 3, "V": 6}.get(char, 4)
        require(
            abs(right - left - units * UNIT) < 0.14, "different half-turn glyph width"
        )
    gaps = [b[0] - a[1] for a, b in pairwise(spans)]
    require(all(abs(gap - 2 * UNIT) < 0.14 for gap in gaps), "different letter spacing")
    return gaps


def _run(ink, item):
    d = item.dxf
    x, y = paths._approx(d.insert)
    end, _ = paths._approx(d.align_point)
    hits = {
        i: o
        for i, o in enumerate(ink)
        if x - 0.5 <= o["x0"]
        and o["x1"] <= end + 0.5
        and y - 0.5 <= o["y0"]
        and o["y1"] <= y + 6.5
    }
    gaps = _letters(d.text, [(o["x0"], o["x1"]) for o in hits.values()])
    baseline = min(p["y0"] for p in hits.values())
    right = max(p["x1"] for p in hits.values())
    error = math.dist((right, baseline), (end, y))
    require(error < 0.5, "misplaced printed anchor")
    return hits.keys(), [pair for p in hits.values() for pair in _lines(p)], gaps, error


def _symbol(space, owner, candidates):
    refs = [r for r in space.query("INSERT") if r.get_attrib_text("REF") == owner]
    require(len(refs) == 1, "ambiguous half-turn symbol")
    edges = []
    claimed = set()
    for line in refs[0].virtual_entities():
        require(line.dxftype() == "LINE", "unknown half-turn symbol geometry")
        p, q = paths._approx(line.dxf.start), paths._approx(line.dxf.end)
        hits = [
            i
            for i, (a, b) in enumerate(candidates)
            if min(
                max(math.dist(a, p), math.dist(b, q)),
                max(math.dist(b, p), math.dist(a, q)),
            )
            < 0.5
        ]
        require(
            len(hits) == 1 and hits[0] not in claimed, "unbound printed symbol edge"
        )
        claimed.add(hits[0])
        edges.append(candidates[hits[0]])
    require(
        len(edges) == (11 if owner in text.DIODES else 3), "different symbol inventory"
    )
    return edges


def _clearance(strokes, edges, width, counts):
    """Minimum separation of round strokes, including their finite end caps."""
    gap = math.inf
    for a, b in strokes:
        for c, d in edges:
            relation = centered._interaction(a, b, c, d)
            counts[relation] += 1
            require(relation is None, "half-turn stroke contact")
            gap = min(gap, prior._gap(a, b, c, d))
    value = round(gap - (0.48 + width) / 2, 3)
    require(math.isfinite(value) and value > 0, "overlapping half-turn ink")
    return value


def _nearby(ink, ids):
    # Every excluded mark is more than 5pt outside the measured ink bounds.
    # With the frozen line weights it cannot be closer than a verified
    # neighbour within 4pt, even after accounting for both pen radii.
    left = min(ink[i]["x0"] for i in ids)
    right = max(ink[i]["x1"] for i in ids)
    bottom = min(ink[i]["y0"] for i in ids)
    top = max(ink[i]["y1"] for i in ids)
    return [
        pair
        for i, p in enumerate(ink)
        if i not in ids
        and p["x0"] <= right + 5
        and p["x1"] >= left - 5
        and p["y0"] <= top + 5
        and p["y1"] >= bottom - 5
        for pair in _lines(p)
    ]


def _measure(doc, records, ink, wires):
    space = doc.modelspace()
    rows = text.expected()
    items = text._read(space, rows, native=True, original=False)
    used = set()
    claimed = set()
    gaps = []
    errors = []
    runs = {}
    wire_edges = [pair for path in wires for pair in pairwise(path)]
    require(len(wire_edges) == 101, "wrong conductor inventory")
    for row, item in zip(rows, items, strict=True):
        prior._claim(records, used, row.word, item.dxf.insert, 0, connector=True)
        ids, strokes, spacing, error = _run(ink, item)
        require(claimed.isdisjoint(ids), "reused half-turn stroke")
        claimed.update(ids)
        gaps.extend(spacing)
        errors.append(error)
        runs[row.owner, row.word] = (ids, strokes)
    require(
        len(claimed) == 62 and len(gaps) == 30 and len(used) == 12,
        "different half-turn inventory",
    )
    candidates = [
        pair
        for i, p in enumerate(ink)
        if i not in claimed
        and p["linewidth"] == 0.48
        and all(op[0] == "l" for op in p["path"][1:])
        for pair in _lines(p)
    ]
    outlines = {
        owner: _symbol(space, owner, candidates)
        for owner in (*text.DIODES, *text.SUPPLIES)
    }
    diode, supply, paired, wire_margins, minimum = [], [], [], [], []
    counts = Counter()
    for (owner, word), (ids, strokes) in runs.items():
        body = _clearance(strokes, outlines[owner], 0.48, counts)
        conductors = _clearance(strokes, wire_edges, 0.72, counts)
        closest = min(conductors, _clearance(strokes, _nearby(ink, ids), 0.48, counts))
        require(2 < closest < 4, "insufficient or unbound local clearance")
        minimum.append(closest)
        if owner == word:
            diode.append(body)
            wire_margins.append(conductors)
            paired.append(_clearance(strokes, runs[owner, "BAS3010"][1], 0.48, counts))
        elif owner in text.SUPPLIES:
            supply.append(body)
    return {
        "attributes": len(used),
        "glyphs": len(used) + len(gaps),
        "strokes": len(claimed),
        "letter_gaps": len(gaps),
        "min_letter_gap_pt": round(min(gaps), 3),
        "max_letter_gap_pt": round(max(gaps), 3),
        "max_anchor_error_pt": round(max(errors), 3),
        "diode_clearance_pt": diode,
        "diode_wire_clearance_pt": wire_margins,
        "name_value_clearance_pt": paired,
        "supply_clearance_pt": supply,
        "min_clearance_pt": min(minimum),
        "crossing_segment_pairs": counts["cross"],
        "touching_segment_pairs": counts["touch"],
    }


def plot(doc, proof, file):
    import eagle_resistor_contacts as resistors
    import pdfplumber

    require(proof["window"] == [-12, -12, 275, 192], "different half-turn window")
    with pdfplumber.open(file) as book:
        (view,) = book.pages
        wires = paths.strokes(view)
        records, ink = _inventory(view)
        prior._labels(doc, records)
        return wires, prior.contacts(ink, wires) | {
            "annotations": len(records),
            "nonwire_paths": len(ink),
            "halfturn_print": _measure(doc, records, ink, wires),
            "resistor_contacts": resistors.inspect(doc, view, wires),
        }
