"""Explicit R180 reference attributes in the isolated Robo-Badge v10 copy.

These anchors belong to the placed instance, independent of the library
orientation. Preserve the vertical supply, centered resistors and notes.
"""

import io
import math
from dataclasses import dataclass
from itertools import pairwise

import eagle_published as paper
import eagle_robo as robo
import eagle_robo_labels as labels
import walrus_sheet as sheet
from eagle_symbols import flat, pair
from walrus_sheet import require, sha

SIZE = 1.778
HEIGHT = SIZE * 0.82
WIDTH = 0.81
SUPPLIES = {
    "P+11": (34.29, 118.11),
    "P+16": (114.3, 100.33),
    "P+10": (166.37, 140.97),
    "P+2": (129.54, 148.59),
    "P+3": (170.18, 74.93),
    "P+1": (203.2, 153.67),
    "P+4": (58.42, 87.63),
    "P+5": (99.06, 48.26),
}
DIODES = {"D5": (195.58, 109.22), "D6": (177.8, 66.04)}
# TXT.SHX character advances in sixths of the scaled cap height. These
# widths affect the check only. CAD calculates the origin from the anchor.
ADVANCE = {"D5": 10, "D6": 10, "BAS3010": 36, "+5V": 18}


@dataclass(frozen=True)
class Caption:
    owner: str
    word: str
    upper: tuple

    @property
    def anchor(self):
        x, y = self.upper
        return x, y - SIZE

    @property
    def original(self):
        # Identify the previous approximation before changing any entity.
        x, y = self.upper
        return x - len(self.word) * HEIGHT * 0.73, y


def expected():
    """The two explicit diode rows and a single value per supply."""
    rows = []
    for name, (x, y) in DIODES.items():
        rows.append(Caption(name, name, (x + 3.556, y - 1.905)))
        rows.append(Caption(name, "BAS3010", (x + 3.556, y - 4.191)))
    rows.extend(
        Caption(name, "+5V", (x + 1.905, y + 2.54)) for name, (x, y) in SUPPLIES.items()
    )
    return rows


def _fields(scheme):
    parts = sheet.index(scheme.findall("parts/part"))
    inventory = {}
    placements = DIODES | SUPPLIES
    for inst in scheme.findall("sheets/sheet/instances/instance"):
        name = inst.get("part")
        attrs = inst.findall("attribute")
        if name not in placements:
            require(all(t.get("rot") != "R180" for t in attrs), "extra half-turn owner")
            continue
        require(name in parts, "missing half-turn part")
        part = parts[name]
        diode = name in DIODES
        require(
            inst.get("smashed") == "yes"
            and inst.get("rot", "R0") == ("R180" if diode else "R0")
            and inst.get("gate") == ("D" if diode else "1")
            and pair(inst) == placements[name]
            and part.get("library") == ("we-rcl" if diode else "supply1")
            and part.get("deviceset") == ("D_SCHOTTKY" if diode else "+5V")
            and part.get("device") == ("-SOD323" if diode else "")
            and part.get("value") == ("BAS3010" if diode else None),
            "different half-turn instance",
        )
        by_name = sheet.index(attrs)
        require(
            by_name.keys() == ({"NAME", "VALUE"} if diode else {"VALUE"}),
            "different instance attributes",
        )
        for field, attr in by_name.items():
            require(
                set(attr.attrib) == {"name", "x", "y", "size", "layer", "rot"}
                and attr.get("layer") == ("95" if field == "NAME" else "96")
                and attr.get("rot") == "R180"
                and attr.get("size") == "1.778",
                "unsupported half-turn display",
            )
            word = (
                name if field == "NAME" else part.get("value") or part.get("deviceset")
            )
            require((name, word) not in inventory, "duplicate half-turn attribute")
            inventory[name, word] = pair(attr)
    rows = expected()
    require(
        inventory == {(r.owner, r.word): labels._coord(r.upper) for r in rows},
        "different half-turn source positions",
    )
    return rows


def _board(board):
    elements = sheet.index(board.findall("elements/element"))
    for name in DIODES:
        require(name in elements, "missing diode on board")
        part = elements[name]
        require(
            (part.get("library"), part.get("package"), part.get("value"))
            == ("we-rcl", "SOD323", "BAS3010"),
            "different board diode",
        )
    require(not SUPPLIES.keys() & elements.keys(), "supply interpreted as a component")


def _publication(rows, chars, origin, scale):
    x, y = origin
    used = set()
    errors = []
    text = "".join(c["text"] for c in chars)
    require(len(text) == len(chars), "ambiguous character run")
    for row in rows:
        candidates = []
        for i in range(len(chars)):
            if not text.startswith(row.word, i):
                continue
            run = chars[i : i + len(row.word)]
            end = (run[-1]["y1"] - x) / scale, (-run[0]["matrix"][4] - y) / scale
            gap = math.dist(row.anchor, end)
            if gap < 0.03:
                candidates.append((i, run, gap))
        require(len(candidates) == 1, "missing or ambiguous half-turn glyphs")
        i, run, gap = candidates[0]
        indices = set(range(i, i + len(run)))
        require(indices.isdisjoint(used), "reused half-turn glyph")
        for c in run:
            a, b, u, d, tx, _ = c["matrix"]
            require(
                a == d == 0
                and b > 0 > u
                and abs((-tx - y) / scale - row.anchor[1]) < 0.01
                and abs((c["x1"] - c["x0"]) / scale - 2.508) < 0.01
                and c["non_stroking_color"] == labels.GREY,
                "different half-turn character",
            )
        require(
            all(
                abs(left["y1"] - right["matrix"][5]) / scale < 0.03
                and 1 < (right["matrix"][5] - left["matrix"][5]) / scale < 2
                for left, right in pairwise(run)
            ),
            "different half-turn spacing",
        )
        used.update(indices)
        errors.append(gap)
    require(len(used) == 42, "missing published attributes")
    return {
        "attributes": len(rows),
        "supply_values": len(SUPPLIES),
        "diode_pairs": len(DIODES),
        "distinct_glyphs": len(used),
        "max_anchor_error_mm": round(max(errors), 6),
    }


def witness(folder):
    raw, board, pdf = (
        sheet.read(folder / (robo.NAME + ext)) for ext in (".sch", ".brd", ".pdf")
    )
    require(
        (sha(raw), sha(board), sha(pdf)) == (*robo.PAIR, robo.PDF),
        "different half-turn edition",
    )
    scheme = sheet.ET.fromstring(raw).find("drawing/schematic")
    rows = _fields(scheme)
    _board(sheet.ET.fromstring(board).find("drawing/board"))
    import pdfplumber

    with pdfplumber.open(io.BytesIO(pdf)) as book:
        view = book.pages[0]
        lines, printed = paper._lines(scheme.find("sheets/sheet"), view)
        convert, scale, error = paper._fit(lines, printed)
        require(len(lines) == 101 and error < 0.07, "different sheet registration")
        return _publication(rows, view.chars, convert((0, 0)), scale) | {
            "registered_wires": len(lines),
            "max_wire_error_pt": round(error, 6),
        }


def _style(item):
    labels.display._visible(item)
    d = item.dxf
    require(
        d.layer == "REF"
        and d.style.casefold() == "standard"
        and d.lineweight == -1
        and d.linetype.casefold() == "bylayer"
        and d.valign == d.thickness == 0
        and d.oblique == d.text_generation_flag == 0
        and abs(d.height - HEIGHT) < 1e-8
        and abs(d.width - WIDTH) < 1e-8,
        "modified half-turn lettering",
    )


def _items(space):
    labels.display.check_layers(space.doc)
    layer = space.doc.layers.get("REF")
    require(
        not layer.is_off()
        and not layer.is_frozen()
        and layer.dxf.plot == 1
        and layer.dxf.color == 2
        and layer.dxf.lineweight == 18
        and layer.transparency == 0
        and not layer.dxf.hasattr("true_color"),
        "hidden half-turn layer",
    )
    candidates = []
    other = []
    for item in space.query('TEXT[layer=="REF"]'):
        d = item.dxf
        if d.text not in ADVANCE:
            require(d.halign != 2, "unexpected right-aligned reference")
            continue
        _style(item)
        if d.rotation:
            other.append(item)
        else:
            candidates.append(item)
    require(len(candidates) == 12 and len(other) == 1, "wrong half-turn count")
    control = other[0].dxf
    require(
        control.text == "+5V"
        and control.rotation == 90
        and not control.halign
        and not control.hasattr("align_point")
        and flat(control.insert) == (179.07, 107.9320676),
        "different vertical supply",
    )
    return candidates


def _read(space, rows, *, native, original):
    items = _items(space)
    ordered = []
    for row in rows:
        x, y = row.original if original else row.anchor
        hits = []
        for item in items:
            d = item.dxf
            if (
                d.text != row.word
                or d.halign != (0 if original else 2)
                or d.hasattr("align_point") == original
            ):
                continue
            point = d.insert if original else d.align_point
            if math.dist(point, (x, y, 0)) < 1e-7:
                hits.append(item)
        require(len(hits) == 1, "missing or ambiguous half-turn anchor")
        item = hits[0]
        if native:
            x -= ADVANCE[row.word] * HEIGHT * WIDTH / 6
        require(
            math.dist(item.dxf.insert, (x, y, 0)) < 1e-7,
            "different half-turn insertion",
        )
        ordered.append(item)
    require(len({t.dxf.handle for t in ordered}) == 12, "reused half-turn text")
    return ordered


def update(space, scheme):
    """Run once after the connector callback, before saving the new copy."""
    from ezdxf.enums import TextEntityAlignment as Align

    rows = _fields(scheme)
    items = _read(space, rows, native=False, original=True)
    for item, row in zip(items, rows, strict=True):
        item.set_placement(row.anchor, align=Align.RIGHT)


def validate(space, scheme, *, native):
    """Only these handles may be normalized in the caller's isolated legacy view."""
    items = _read(space, _fields(scheme), native=native, original=False)
    return tuple(item.dxf.handle for item in items)
