"""Read the original CAM caption anchors and grade the new centered projections.

The publication and CAD print have different fonts, orientations and scales.
Check each against its own anchors. Never use an estimated font width as a
substitute for the printed strokes.
"""

import io
import json
import math
from dataclasses import dataclass
from itertools import pairwise

import eagle_net_flags as flags
import walrus_sheet as sheet
from walrus_sheet import require, sha


@dataclass(frozen=True)
class Caption:
    name: str
    x: float
    y: float
    vertical: bool

    def project(self, point, origin):
        x, y = point[0] - origin[0], point[1] - origin[1]
        return (y, -x) if self.vertical else (x, y)


def captions(scheme, explicit):
    """Resolve gate-local names separately from instance-space overrides."""
    parts = sheet.index(scheme.findall("parts/part"))
    libs = sheet.library_index(scheme)
    result = []
    for inst in scheme.findall("sheets/sheet/instances/instance"):
        part = parts[inst.attrib["part"]]
        lib = sheet.resolve_library(libs, part)
        model = sheet.index(lib.findall("devicesets/deviceset"))[
            part.attrib["deviceset"]
        ]
        gate = sheet.index(model.findall("gates/gate"))[inst.attrib["gate"]]
        symbol = sheet.index(lib.findall("symbols/symbol"))[gate.attrib["symbol"]]
        labels = [t for t in symbol.findall("text") if t.text == ">NAME"]
        if not any(t.get("align") == "bottom-center" for t in labels):
            continue
        require(len(labels) == 1, "ambiguous library name")
        label = labels[0]
        rotation = inst.get("rot", "R0")
        require(
            rotation in ("R0", "R90") and label.get("rot", "R0") == "R0",
            "unexpected centered axis",
        )
        vertical = rotation == "R90"
        dx, dy = sheet.xy(label)
        x, y = sheet.xy(inst)
        x, y = (x - dy, y + dx) if vertical else (x + dx, y + dy)
        attrs = inst.findall("attribute[@name='NAME']")
        require(
            len(attrs) == int(explicit) and (inst.get("smashed") == "yes") == explicit,
            "different caption source",
        )
        if explicit:
            require(
                sheet.xy(attrs[0]) == (x, y) and attrs[0].get("rot", "R0") == rotation,
                "moved instance name",
            )
        for item in [label, *attrs]:
            require(
                item.get("align") == "bottom-center"
                and item.get("layer") == "95"
                and item.get("size") == "1.778"
                and not len(item)
                and set(item.attrib)
                <= {"x", "y", "size", "layer", "name", "align", "rot"},
                "unsupported caption",
            )
        result.append(Caption(inst.attrib["part"], float(x), float(y), vertical))
    require(
        len(result)
        == len({a.name for a in result})
        == len({(a.x, a.y) for a in result})
        == 12
        and sum(a.vertical for a in result) == 6,
        "different centered inventory",
    )
    return result


def read_word(label, chars, origin, scale, landscape, used):
    spans = []
    for i, c in enumerate(chars):
        a, b, d, e, x, y = c["matrix"]
        if not landscape:
            a, b, d, e, x, y = b, -a, e, -d, y, -x
        offset, height = label.project((x, y), origin)
        if abs(height) >= 0.15 or abs(offset) > scale * 1.778 * len(label.name) * 0.55:
            continue
        if label.vertical:
            a, b, d, e = b, -a, e, -d
        vertical = label.vertical == landscape
        advance = c["y1"] - c["y0"] if vertical else c["x1"] - c["x0"]
        size = 0.0234375 if landscape else 0.06
        font = "CIDFont+F1" if landscape else "QMAAAA+TahomaStandard"
        require(
            i not in used
            and len(c["text"]) == 1
            and c["fontname"] == font
            and abs(a - size) < 0.00001
            and abs(e - size) < 0.00001
            and b == d == 0
            and advance > 0,
            "different centered glyph",
        )
        used.add(i)
        spans.append((offset, offset + advance, c["text"]))
    spans.sort()
    require(
        "".join(row[2] for row in spans) == label.name
        and all(abs(a[1] - b[0]) < 0.12 for a, b in pairwise(spans))
        and abs(spans[0][0] + spans[-1][1]) < 0.24,
        "misplaced or missing centered text",
    )


def witness(folder, name):
    import pdfplumber

    data = sheet.read(folder / (name + ".sch"))
    pdf = sheet.read(folder / (name + ".pdf"))
    require(
        sha(data) == flags.cohort.P383[name][0] and sha(pdf) == flags.CAM_PDF[name],
        "different centered publication",
    )
    scheme = sheet.ET.fromstring(data).find("drawing/schematic")
    landscape = name == flags.cohort.CAM12
    rows = captions(scheme, landscape)
    with pdfplumber.open(io.BytesIO(pdf)) as book:
        page, _board = book.pages
        _, convert, scale = flags.registration(
            scheme.find("sheets/sheet"), page, landscape=landscape
        )
        used = set()
        for row in rows:
            read_word(row, page.chars, convert((row.x, row.y)), scale, landscape, used)
    return {
        "centered_names": len(rows),
        "vertical_names": sum(row.vertical for row in rows),
        "explicit_names": len(rows) if landscape else 0,
        "matched_glyphs": len(used),
        "review_only": True,
    }


def validate(space, rows, *, native):
    for label in rows:
        hits = [t.dxf for t in space.query("TEXT") if t.dxf.text == label.name]
        require(len(hits) == 1, "missing or ambiguous centered text")
        d = hits[0]
        anchor = label.x, label.y, 0
        require(
            d.layer == "REF"
            and d.style.casefold() == "standard"
            and d.halign == 1
            and d.valign == 0
            and d.hasattr("align_point")
            and math.dist(d.align_point, anchor) < 1e-7
            and abs(d.rotation - int(label.vertical) * 90) < 1e-7
            and d.color == 256
            and not d.invisible
            and d.text_generation_flag == d.oblique == d.thickness == 0
            and tuple(d.extrusion) == (0, 0, 1)
            and abs(d.height - 1.778 * 0.82) < 1e-8
            and abs(d.width - 0.81) < 1e-8
            and not d.hasattr("true_color")
            and not d.hasattr("transparency"),
            "changed centered text",
        )
        along, across = label.project(d.insert, anchor)
        require(
            abs(d.insert.z) < 1e-8
            and abs(across) < 1e-7
            and abs(
                along + (advance(label.name) * d.height * d.width / 12 if native else 0)
            )
            < 1e-7,
            "unexpected centered insertion",
        )


# TXT.SHX as emitted in the pinned monochrome prints. Units below are
# relative to the cap height of six. Counts distinguish the strokes of the
# individual characters, including multi-stroke numerals and underscores.
PATH_LENGTHS = {
    "R": (2, 7),
    "C": (8,),
    "D": (2, 6),
    "_": (2,),
    "S": (8,),
    "E": (2, 2, 3),
    "L": (3,),
    "V": (3,),
    "-": (2,),
    "I": (2, 2, 2),
    "O": (5,),
    "1": (2, 3),
    "2": (10,),
    "3": (6, 7),
    "4": (4,),
    "5": (9,),
    "6": (10,),
    "7": (3,),
}


def units(c):
    require(c in PATH_LENGTHS, "unregistered SHX character")
    return 2 if c in "1I" else 6 if c == "V" else 4


def advance(word):
    return sum(units(c) + 2 for c in word) - 2


def _interaction(a, b, c, d):
    """Classify center-line intersections on the PDF's millipoint grid."""

    def point(v):
        return tuple(round(x * 1000) for x in v)

    def side(u, v, w):
        return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])

    a, b, c, d = map(point, (a, b, c, d))
    if any(
        max(min(a[i], b[i]), min(c[i], d[i])) > min(max(a[i], b[i]), max(c[i], d[i]))
        for i in (0, 1)
    ):
        return None
    first = side(a, b, c) * side(a, b, d)
    second = side(c, d, a) * side(c, d, b)
    if max(first, second) > 0:
        return None
    return "cross" if max(first, second) < 0 else "touch"


def _inspect_print(label, view, paths, annotations, used, *, centered=True):
    scale = min(view.width / 287, view.height / 204)
    unit = scale * 1.778 * 0.82 * 0.81 / 6
    span = unit * advance(label.name)
    origin = (
        (label.x - 131.5) * scale + view.width / 2,
        (label.y - 90) * scale + view.height / 2,
    )
    start = -span / 2 if centered else 0
    # Work in coordinates parallel and normal to the label's own baseline.
    boxes = []
    for word, (x, y, u, v) in annotations:
        a, b = label.project((x, y), origin)
        c, d = label.project((u, v), origin)
        if (
            abs((a + c) / 2 - (start + span / 2)) <= 1.25
            and abs((b + d) / 2 - 3.0) <= 1.35
        ):
            require(
                word == label.name
                and 11 <= abs(b - d) <= 14
                and 4 <= abs(c - a) - span <= 7,
                "shifted or competing SHX annotation",
            )
            boxes.append((min(x, u), max(x, u)))
    require(len(boxes) == 1, "missing or duplicate centered SHX annotation")
    lower = -1.5 if "_" in label.name else -0.5
    selected = []
    adjacent = []
    for i, obj in enumerate(paths):
        if obj["linewidth"] != 0.48:
            continue
        a, b = label.project((obj["x0"], obj["y0"]), origin)
        c, d = label.project((obj["x1"], obj["y1"]), origin)
        if (
            max(a, c) < start - 0.6
            or min(a, c) > start + span + 0.6
            or max(b, d) < lower
            or min(b, d) > 6.5
        ):
            continue
        # A frame may contain the entire caption without any of its four
        # sides entering the glyph window.
        if (
            obj["object_type"] == "rect"
            and not obj["fill"]
            and min(a, c) < start - 0.6
            and max(a, c) > start + span + 0.6
            and min(b, d) < lower
            and max(b, d) > 6.5
        ):
            continue
        ops = obj["path"]
        require(
            i not in used
            and obj["stroke"]
            and not obj["fill"]
            and not obj["dash"]
            and obj["stroking_color"] == (0, 0, 0)
            and len(ops) >= 2
            and ops[0][0] == "m"
            and all(op[0] == "l" for op in ops[1:]),
            "ambiguous text stroke",
        )
        pts = tuple(label.project((x, view.height - y), origin) for _, (x, y) in ops)
        # Keep neighboring values and symbol outlines separate. A stroke
        # spanning the caption can intersect it without belonging to the text.
        if not all(
            start - 0.6 <= x <= start + span + 0.6 and lower <= y <= 6.5 for x, y in pts
        ):
            adjacent.append(pts)
            continue
        used.add(i)
        selected.append(pts)
    # Never rely on the SHX note to conclude that a glyph was actually drawn.
    # Every selected path must belong to exactly one expected glyph envelope.
    offset = start
    occupied = set()
    for char in label.name:
        stop = offset + units(char) * unit
        indices = [
            i
            for i, pts in enumerate(selected)
            if all(offset - 0.45 < x < stop + 0.45 for x, _ in pts)
        ]
        require(
            not occupied.intersection(indices)
            and tuple(sorted(len(selected[i]) for i in indices)) == PATH_LENGTHS[char],
            "missing or extra SHX strokes",
        )
        occupied.update(indices)
        xs, ys = zip(*(p for i in indices for p in selected[i]), strict=True)
        bottom, top = {"_": (-1, -1), "-": (3, 3)}.get(char, (0, 6))
        require(
            abs(min(xs) - offset) < 0.45
            and abs(max(xs) - stop) < 0.45
            and abs(min(ys) - bottom) < 0.45
            and abs(max(ys) - top) < 0.45,
            "displaced SHX glyph",
        )
        offset = stop + 2 * unit
    require(len(occupied) == len(selected), "unassigned printed strokes")
    xs = [x + origin[0] for pts in selected for x, _ in pts]
    contacts = tuple(
        kind
        for p in selected
        for q in adjacent
        for a, b in pairwise(p)
        for c, d in pairwise(q)
        if (kind := _interaction(a, b, c, d))
    )
    return boxes[0], (min(xs), max(xs)), tuple(selected), contacts


def _stroke_digest(items):
    # Check interior vertices too. The per-character envelopes alone cannot
    # detect a rerouted stroke that keeps the same width and height.
    lines = {
        name: sorted(
            tuple((round(x * 1000), round(y * 1000)) for x, y in path)
            for path in rec[2]
        )
        for name, rec in items.items()
    }
    return sha(json.dumps(lines, sort_keys=True, separators=(",", ":")).encode("ascii"))


def _measure(view, rows):
    require(
        (view.width, view.height) == (1191, 842) and view.rotation == 0,
        "unexpected print geometry",
    )
    paths = view.lines + view.curves + view.rects
    annotations = [
        (a["contents"], a["data"]["Rect"])
        for a in view.annots
        if "SHX" in (a["title"] or "").upper() and a["contents"]
    ]
    used = set()
    items = {
        row.name: _inspect_print(row, view, paths, annotations, used) for row in rows
    }
    # The neighboring horizontal supply VALUE is baseline-left on both editions.
    right = Caption("VCCIO", 123.19, 76.2, False)
    items[right.name] = _inspect_print(
        right, view, paths, annotations, used, centered=False
    )
    (a, b), (_, end), _, left_contacts = items["VCC-VIO"]
    (c, d), (start, _), _, right_contacts = items[right.name]
    require(not left_contacts and not right_contacts, "obstructed supply captions")
    require(a < end < b < c < start < d, "overlapping supply annotations or strokes")
    # The separate resistor caption still crosses the symbol outline.
    # Preserve that review finding. Do not transfer it to a different label.
    require(
        {name for name, item in items.items() if item[3]} == {"R5"},
        "different neighboring conflicts",
    )
    require(
        _stroke_digest(items)
        == "089d4d77b1c6507a9fc67ea7e414313b0fe745b65a0c56316e016f67b041eb36",
        "changed CAM stroke vertices",
    )
    return items, {
        "annotation_gap_pt": round(c - b, 3),
        "stroke_axis_gap_pt": round(start - end, 3),
        "checked_strokes": len(used),
        "other_labels_with_contacts": sum(bool(item[3]) for item in items.values()),
        "crossing_segment_pairs": sum(
            item[3].count("cross") for item in items.values()
        ),
        "touching_segment_pairs": sum(
            item[3].count("touch") for item in items.values()
        ),
    }


def grade(folder, name, proofs):
    import pdfplumber

    report = witness(folder, name)
    data = sheet.read(folder / (name + ".sch"))
    require(sha(data) == flags.cohort.P383[name][0], "changed centered schematic")
    rows = captions(
        sheet.ET.fromstring(data).find("drawing/schematic"), name == flags.cohort.CAM12
    )
    require(
        set(proofs) == {"before", "clean", "fixed", "undo"},
        "incomplete centered prints",
    )
    measurements = []
    for _, pdf, _ in proofs.values():
        with pdfplumber.open(pdf) as book:
            (view,) = book.pages
            measurements.append(_measure(view, rows))
    require(
        all(v == measurements[0] for v in measurements),
        "inconsistent text across repair states",
    )
    return {**report, **measurements[0][1], "verified_prints": len(measurements)}
