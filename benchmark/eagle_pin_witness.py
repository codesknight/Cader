"""Post-reveal comparison of two gates of the same Watterott part.

Only the registered RedFly-Shield v14 triple is accepted. Measure the
published strokes before reading the declared function into the comparison.
The range calculation is a sensitivity check, not a dimensional standard.
"""

import io
import math
from collections import Counter
from dataclasses import dataclass

import eagle_blind as blind
import eagle_five_tree as tree
import eagle_holdout as boards
import eagle_lands as lands
import eagle_offset_labels as red
import eagle_pin_paper as paper
import eagle_published as publication
import walrus_sheet as sheet
from walrus_sheet import require

NAME = red.NAME
PINNED = (*blind.P378[NAME], publication.SHEET_ONE[NAME])
_UNIT = {"R0": (1, 0), "R90": (0, 1), "R180": (-1, 0), "R270": (0, -1)}
_LENGTH = {"middle": sheet.D("5.08"), "short": sheet.D("2.54")}


@dataclass(frozen=True)
class _Pin:
    key: tuple
    span: tuple
    declaration: object
    symbol: object
    placement: str


def _pin_spans(doc, page):
    libraries = sheet.library_index(doc)
    parts = sheet.index(doc.findall("parts/part"))
    for instance in page.findall("instances/instance"):
        name, gate = instance.attrib["part"], instance.attrib["gate"]
        part = parts[name]
        library = sheet.resolve_library(libraries, part)
        family = sheet.index(library.findall("devicesets/deviceset"))[
            part.attrib["deviceset"]
        ]
        target = sheet.index(family.findall("gates/gate"))[gate]
        symbol = sheet.index(library.findall("symbols/symbol"))[target.attrib["symbol"]]
        for pin in symbol.findall("pin"):
            external = sheet.xy(pin)
            direction = _UNIT[pin.get("rot", "R0")]
            length = _LENGTH[pin.attrib["length"]]
            body = tuple(
                x + v * length for x, v in zip(external, direction, strict=True)
            )
            yield _Pin(
                (name, gate, pin.attrib["name"]),
                tuple(sheet.transform(instance, p) for p in (external, body)),
                pin,
                symbol,
                instance.get("rot", "R0"),
            )


def _cross_check(items, observed, page, physical, pads):
    # A PDF circle alone cannot tell a pin function from an explicit symbol
    # decoration. Require independent source declarations and board anchors.
    declared = {
        i for i, p in enumerate(items) if p.declaration.get("function") == "dot"
    }
    require(
        observed.keys() == declared
        and len(declared) == 2
        and all(
            p.declaration.get("function", "none") in ("none", "dot") for p in items
        ),
        "pin role mismatch",
    )
    pins = [items[i] for i in declared]
    require(
        len({p.key[0] for p in pins}) == 1
        and len({p.key[1] for p in pins}) == 2
        and pins[0].declaration is pins[1].declaration
        and pins[0].symbol is pins[1].symbol
        and Counter(x.tag for x in pins[0].symbol) == {"pin": 9, "wire": 4, "text": 2},
        "different source roles",
    )
    segments = page.findall("nets/net/segment")
    keys = set()
    for pin in pins:
        refs = [
            seg
            for seg in segments
            for ref in seg.findall("pinref")
            if tuple(ref.get(k) for k in ("part", "gate", "pin")) == pin.key
        ]
        require(len(refs) == 1 and len(physical[pin.key]) == 1, "ambiguous terminal")
        segment = refs[0]
        tip = pin.span[0]
        require(
            pin.placement == "MR0"
            and pin.declaration.get("length") == "middle"
            and pin.declaration.get("rot", "R0") == "R0"
            and pin.declaration.get("visible", "both") == "both"
            and pin.declaration.get("direction") == "in"
            and [sheet.xy(j) for j in segment.findall("junction")].count(tip) == 1
            and sum(
                tip in (sheet.xy(w, "1"), sheet.xy(w, "2"))
                for w in segment.findall("wire")
            )
            == 2,
            "different anchor",
        )
        keys.add((pin.key[0], physical[pin.key][0]))
    require(len(keys) == len({pads[k] for k in keys}) == 2, "different pad references")


def _profiles(spans, dots, lines):
    # Both gates face left after placement. Test a family of tangent circles
    # on a 1 um grid in schematic coordinates. Keep both measured ends of the
    # shortened stroke distinct from the cubic endpoints.
    require(len(dots) == 2, "expected two outlines")
    tests = []
    walls = set()
    for index, trace in dots.items():
        (a, v), (b, w) = spans[index]
        scale = (a - b) / 5.08
        require(v == w and 3 < scale < 3.1, "different orientation")
        hits = [
            i
            for i, line in enumerate(lines)
            if abs(line.width - 1.26) < 1e-5
            and abs(line.a[0] - line.b[0]) < 1e-5
            and abs(line.a[0] - b) <= paper.LIMIT
            and min(line.a[1], line.b[1]) < w < max(line.a[1], line.b[1])
        ]
        require(len(hits) == 1 and hits[0] not in walls, "missing body edge")
        walls.add(hits[0])
        x, y = trace.ring.center
        radius = trace.ring.radius
        near = (x + radius, y)
        far = (x - radius, y)
        require(
            abs(radius - 3) < 1e-5
            and abs(trace.length - 9.42) < 1e-5
            and abs(math.dist(near, trace.tip) - 0.06) < 1e-5
            and abs(lines[hits[0]].a[0] - far[0]) <= paper.LIMIT,
            "different published profile",
        )
        tests.append((scale, b, w, trace, near, far))

    def residual(um):
        errors = []
        for scale, b, w, trace, near, far in tests:
            r = um * scale / 1000
            end = (b + 2 * r, w)
            errors.extend(
                (
                    abs(trace.ring.radius - r),
                    math.dist(trace.ring.center, (b + r, w)),
                    math.dist(end, near),
                    math.dist(end, trace.tip),
                    math.dist((b, w), far),
                )
            )
        return max(errors)

    errors = [residual(i) for i in range(1, 2540)]
    fits = [i for i, v in enumerate(errors, 1) if v <= paper.LIMIT]
    require(len(fits) > 1, "unsupported radius hypothesis")
    return {
        "tested_radii": len(errors),
        "within_120_mpt": len(fits),
        "min_um": min(fits),
        "max_um": max(fits),
        "within_150_mpt": sum(v <= 0.15 for v in errors),
        "one_mm_residual_mpt": round(residual(1000) * 1000),
        "unique_radius": False,
    }


def _compare(source, board, view):
    audit = lands.audit(source, board)
    devices, pads = boards.predict(source)
    actual, contacts, _ = boards._inventory(source, board)
    require(
        not any(boards.compare_prediction((devices, pads), actual, contacts).values())
        and audit["connected_pads"] == 154,
        "unmatched pair",
    )
    doc = sheet.ET.fromstring(source).find("drawing/schematic")
    (page,) = doc.findall("sheets/sheet")
    ports, physical, _ = sheet.ports(doc, page, devices)
    raw = list(_pin_spans(doc, page))
    require(
        len(raw) == len(ports) == 195
        and {pin.key: pin.span[0] for pin in raw} == ports
        and Counter(p.declaration.get("length") for p in raw)
        == {"short": 102, "middle": 93},
        "different terminal set",
    )
    reference, wires = publication._lines(page, view)
    transform, _, error = publication._fit(reference, wires)
    lines, rings, marks = paper.strokes(view)
    require(
        len(reference) == 97
        and len(lines) == 692
        and len(marks) == 48
        and len(rings) == 2,
        "different page inventory",
    )

    def place(p):
        return transform(tuple(map(float, p)))

    paper.verify_marks([place(sheet.xy(v)) for v in page.iter("junction")], marks)
    spans = [tuple(map(place, row.span)) for row in raw]
    dots = paper.classify(spans, lines, rings)
    _cross_check(raw, dots, page, physical, pads)
    return {
        "status": "registered_pin_strokes_only",
        "registered_wires": len(wires),
        "max_wire_error_mpt": round(error * 1000),
        "junctions": len(marks),
        "pin_strokes": len(raw),
        "distinct_anchors": len(set(ports.values())),
        "full_length": len(raw) - len(dots),
        "outlined": len(dots),
        "distinct_definitions": 1,
        "outline_diameter_mpt": round(2000 * min(v.ring.radius for v in dots.values())),
        "stem_mpt": round(1000 * min(v.length for v in dots.values())),
        "radii": _profiles(spans, dots, lines),
        "review_only": True,
        "other_editions_verified": False,
        "physical_continuity_verified": False,
        "engineering_verified": False,
        "projection_authorized": False,
        "write_authorized": False,
    }


def inspect(source: bytes, board: bytes, publication_bytes: bytes) -> dict:
    """Read in-memory bytes only. Verify all three editions before parsing."""
    try:
        require(
            all(
                type(v) is bytes and 0 < len(v) < 2**21 and sheet.sha(v) == h
                for v, h in zip((source, board, publication_bytes), PINNED, strict=True)
            ),
            "wrong edition",
        )
        import pdfplumber

        with tree._validation(), pdfplumber.open(io.BytesIO(publication_bytes)) as book:
            page = book.pages[0]
            require(
                len(book.pages) == 3
                and not page.images
                and (page.width, page.height, page.rotation) == (595, 842, 0),
                "different edition",
            )
            return _compare(source, board, page)
    except ValueError:
        raise ValueError("unverified pin publication") from None
