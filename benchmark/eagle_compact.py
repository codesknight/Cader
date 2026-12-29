"""Robo-Badge v10 pad captions for the isolated DC projection only.

Keep all XML contacts. The compact text is a printing convention witnessed
on this edition, including one non-numeric pair. It is not a net label.
"""

import io
import math
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

import eagle_published as paper
import eagle_robo as robo
import eagle_robo_labels as labels
import eagle_shield as shield
import walrus_sheet as sheet
from eagle_symbols import canonical, flat, pair, verify_contours
from walrus_sheet import require, sha

HEIGHT = 0.7626
WIDTH = 0.81
# The separate middle-length IC1 pin uses its measured publication endpoint.
# Short pins put the text on the readable side of the line, 0.35 from its end.
ORIGINS = {
    "USB": (7, (213.36, 109.22)),
    "IC1": (22, (72.39, 121.92)),
    "RST": (34, (137.16, 97.79)),
    "ISP": (38, (213.36, 138.43)),
    "SW": (45, (137.16, 80.01)),
}
# Ordered pad list and independently checked board net.
TARGETS = {
    ("USB", "SHIELD"): (shield.EXPANDED, "GND"),
    ("USB", "GND"): ("GND", "GND"),
    ("USB", "VBUS"): ("VBUS", "VBUS"),
    ("USB", "D+"): ("D+", "D_P"),
    ("USB", "D-"): ("D-", "D_N"),
    ("IC1", "GND"): ("8 TP", "GND"),
    ("RST", "P1"): ("1 2", "PB3"),
    ("RST", "S1"): ("3 4", "GND"),
    ("SW", "P1"): ("1 2", "SW"),
    ("SW", "S1"): ("3 4", "GND"),
}
# Measured in the first reopened copy, in sixths of scaled TXT.SHX height.
ADVANCE = {
    "D+": 10,
    "D-": 10,
    "VBUS": 24,
    "GND": 16,
    "SHLD1*8": 38,
    "8*2": 16,
    "1*2": 14,
}


@dataclass(frozen=True)
class Pad:
    key: tuple
    source: str
    word: str
    old: tuple
    anchor: tuple
    angle: int
    right: bool

    def world(self):
        x, y = ORIGINS[self.key[0]][1]
        return x + self.anchor[0], y + self.anchor[1]


def _pad(key, pin, source):
    require(source == TARGETS[key][0], "different pad sequence")
    values = source.split()
    word = values[0] if len(values) == 1 else f"{values[0]}*{len(values)}"
    rotation = pin.get("rot", "R0")
    x, y = pair(pin)
    middle = key == ("IC1", "GND")
    vertical = key == ("USB", "SHIELD")
    reverse = key[1] == "S1"
    require(
        pin.get("visible", "both")
        == ("pad" if len(values) > 1 and not middle else "both")
        and pin.get("length") == ("middle" if middle else "short")
        and rotation == ("R90" if vertical else "R180" if reverse else "R0"),
        "different pad presentation",
    )
    if vertical:
        old, anchor = (x + 0.35, y + 1.27), (x - 0.35, y + 2.19)
        require(pair(pin) == (-2.54, -7.62), "shifted shield terminal")
    elif middle:
        require(pair(pin) == (-33.02, -15.24), "shifted middle terminal")
        old, anchor = (x + 2.54, y + 0.35), (x + 2.72, y + 0.35)
    else:
        direction = -1 if reverse else 1
        old = (x + direction * 1.27, y + 0.35)
        anchor = (x + direction * 2.19, y + 0.35)
    return Pad(key, source, word, old, anchor, 90 if vertical else 0, not reverse)


def _profile(scheme):
    """Resolve symbols as mounted. Include hidden multi-pads as negative controls."""
    parts = sheet.index(scheme.findall("parts/part"))
    libs = sheet.library_index(scheme)
    blocks, rows, hidden = {}, {}, set()
    for index, inst in enumerate(scheme.findall("sheets/sheet/instances/instance"), 1):
        name = inst.get("part")
        part = parts[name]
        lib = sheet.resolve_library(libs, part)
        model = sheet.index(lib.findall("devicesets/deviceset"))[part.get("deviceset")]
        gate = sheet.index(model.findall("gates/gate"))[inst.get("gate")]
        symbol = sheet.index(lib.findall("symbols/symbol"))[gate.get("symbol")]
        device = sheet.index(model.findall("devices/device"))[part.get("device")]
        links = sheet.index(
            [
                c
                for c in device.findall("connects/connect")
                if c.get("gate") == inst.get("gate")
            ],
            "pin",
        )
        controls = []
        for label, pin in sheet.index(symbol.findall("pin")).items():
            key = (name, label)
            source = links[label].get("pad") if label in links else ""
            mode = pin.get("visible", "both")
            if key in TARGETS:
                require(key not in rows, "reused pad")
                rows[key] = _pad(key, pin, source)
            elif len(source.split()) > 1:
                require(mode == "off" and source == "1 2 3", "unexpected multi-pad")
                hidden.add(index)
            if name in ORIGINS:
                controls.extend(_controls(pin, source, key in TARGETS))
        if name in ORIGINS:
            require(
                ORIGINS[name] == (index, pair(inst)) and inst.get("rot", "R0") == "R0",
                "different pad owner",
            )
            blocks[name] = (symbol, controls)
    require(
        rows.keys() == TARGETS.keys()
        and blocks.keys() == ORIGINS.keys()
        and len(hidden) == 16
        and sum(len(v[1]) for v in blocks.values()) == 37,
        "different contact inventory",
    )
    return blocks, rows, hidden


def _controls(pin, source, replaced):
    """Unmodified pin names and ordinary IC1 numbers in these five blocks."""
    x, y = pair(pin)
    mode = pin.get("visible", "both")
    if mode in ("both", "pin"):
        word = pin.get("name")
        direction = pin.get("rot", "R0")
        require(direction in ("R0", "R180"), "unexpected pin direction")
        length = 5.08 if pin.get("length") == "middle" else 2.54
        pos = (
            x + length + 0.7
            if direction == "R0"
            else x - length - 0.7 - len(word) * 0.943 * 0.73
        )
        yield labels._record(word, (pos, y), 0.943)
    if not replaced and source and mode in ("both", "pad"):
        require(pin.get("length") == "middle", "unexpected ordinary pad")
        dx = 2.54 if pin.get("rot", "R0") == "R0" else -2.54
        yield labels._record(source, (x + dx, y + 0.35), HEIGHT)


def _board(rows, pads):
    contacts = set()
    for key, row in rows.items():
        for pad in row.source.split():
            ident = (key[0], pad)
            require(
                ident not in contacts and pads.get(ident) == TARGETS[key][1],
                "different board contacts",
            )
            contacts.add(ident)
    require(len(contacts) == 22, "missing pad contacts")
    return len(contacts)


def _edge(group, row, origin, scale):
    x, y = origin
    if row.angle:
        if not all(
            c["matrix"][1] == c["matrix"][2] == 0
            and c["matrix"][0] < 0
            and c["matrix"][3] < 0
            for c in group
        ):
            return None
        baseline = [(c["matrix"][5] - x) / scale for c in group]
        starts = [(-c["matrix"][4] - y) / scale for c in group]
        edge = baseline[0], (-min(c["x0"] for c in group) - y) / scale
    else:
        if not all(
            c["matrix"][0] == c["matrix"][3] == 0
            and c["matrix"][1] > 0 > c["matrix"][2]
            for c in group
        ):
            return None
        baseline = [(-c["matrix"][4] - y) / scale for c in group]
        starts = [(c["matrix"][5] - x) / scale for c in group]
        end = max(c["y1"] for c in group) if row.right else min(c["y0"] for c in group)
        edge = (end - x) / scale, baseline[0]
    if max(baseline) - min(baseline) > 0.001 or not all(
        0.5 < b - a < 2 for a, b in pairwise(starts)
    ):
        return None
    return math.dist(edge, row.world())


def _published(chars, rows, origin, scale):
    text = "".join(c["text"] for c in chars)
    require(
        len(text) == len(chars) and text.count("SHLD") == 1 and "SHIELD" not in text,
        "unexpected publication inventory",
    )
    used = set()
    errors = {}
    for key, row in rows.items():
        hits = []
        for i in range(len(chars)):
            if text.startswith(row.word, i):
                group = chars[i : i + len(row.word)]
                gap = _edge(group, row, origin, scale)
                if gap is not None and gap < 0.04:
                    hits.append((i, gap))
        require(len(hits) == 1, "missing or duplicate pad caption")
        i, errors[key] = hits[0]
        ids = set(range(i, i + len(row.word)))
        require(
            ids.isdisjoint(used)
            and all(chars[j]["non_stroking_color"] == labels.GREY for j in ids),
            "shared or recoloured pad glyph",
        )
        used.update(ids)
    stars = {i for i, c in enumerate(text) if c == "*"}
    require(
        len(stars) == 6 and stars <= used and len(used) == 33, "unaccounted pad glyphs"
    )
    middle = errors.pop(("IC1", "GND"))
    return {
        "pad_glyphs": len(used),
        "compact_labels": len(stars),
        "short_pads": len(errors),
        "max_short_error_mm": round(max(errors.values()), 6),
        "middle_error_mm": round(middle, 6),
    }


def witness(folder):
    """Check XML, paired board and the publisher's separate rendering."""
    raw, board, pdf = (
        sheet.read(folder / (robo.NAME + ext)) for ext in (".sch", ".brd", ".pdf")
    )
    require(
        (sha(raw), sha(board), sha(pdf)) == (*robo.PAIR, robo.PDF),
        "different pad edition",
    )
    scheme = sheet.ET.fromstring(raw).find("drawing/schematic")
    _, rows, hidden = _profile(scheme)
    _, pads, _ = robo.blind.boards._inventory(raw, board)
    contacts = _board(rows, pads)
    import pdfplumber

    with pdfplumber.open(io.BytesIO(pdf)) as book:
        view = book.pages[0]
        reference, printed = paper._lines(scheme.find("sheets/sheet"), view)
        convert, scale, error = paper._fit(reference, printed)
        require(len(reference) == 101 and error < 0.07, "different wire registration")
        origin = convert((0, 0))
        count = shield.published_word(view.chars, origin, scale)
        require(count == 7, "different shield abbreviation")
        return _published(view.chars, rows, origin, scale) | {
            "shield_glyphs": count,
            "board_contacts": contacts,
            "hidden_multi_pads": len(hidden),
            "registered_wires": len(reference),
            "max_wire_error_pt": round(error, 6),
        }


def _placement(text, row, *, native, original):
    d = text.dxf
    aligned = row.right and not original
    anchor = row.old if original else row.anchor
    require(
        d.text == (row.source if original else row.word)
        and d.halign == (2 if aligned else 0)
        and d.valign == 0
        and d.rotation == row.angle
        and d.hasattr("align_point") == aligned,
        "different pad content or alignment",
    )
    if aligned:
        require(flat(d.align_point) == labels._coord(anchor), "different pad anchor")
    x, y = anchor
    if native and aligned:
        require(row.word in ADVANCE, "unmeasured pad advance")
        offset = ADVANCE[row.word] * HEIGHT * WIDTH / 6
        if row.angle:
            y -= offset
            require(y + ORIGINS["USB"][1][1] > 97, "shield overruns bottom conductor")
        else:
            x -= offset
    require(flat(d.insert) == labels._coord((x, y)), "different pad origin")


def _inspect(doc, scheme, *, native, original):
    labels.display.check_layers(doc)
    require("PINS" in doc.layers, "missing pin layer")
    layer = doc.layers.get("PINS")
    require(
        not layer.is_off()
        and not layer.is_frozen()
        and layer.dxf.plot == 1
        and layer.dxf.color == 7
        and layer.dxf.lineweight == 13
        and layer.transparency == 0
        and not layer.dxf.hasattr("true_color"),
        "hidden pin layer",
    )
    blocks, rows, hidden = _profile(scheme)
    refs = list(doc.modelspace().query("INSERT"))
    for i in hidden:
        require(
            not doc.blocks[f"SYMBOL_{i}"].query('TEXT[layer=="PINS"]'),
            "exposed hidden pad",
        )
    pending = []
    for name, (symbol, controls) in blocks.items():
        index, position = ORIGINS[name]
        block_name = f"SYMBOL_{index}"
        hits = [
            r
            for r in refs
            if r.dxf.name == block_name or r.get_attrib_text("REF") == name
        ]
        require(len(hits) == 1, "ambiguous pin owner")
        ref = hits[0]
        d = ref.dxf
        require(
            d.name == block_name
            and ref.get_attrib_text("REF") == name
            and d.layer == "DEVICE"
            and flat(d.insert) == position
            and d.rotation == 0
            and d.xscale == d.yscale == d.zscale == 1,
            "displaced pad owner",
        )
        block = doc.blocks[block_name]
        verify_contours(block, symbol, supply_review=True)
        actual = Counter()
        for item in block.query("TEXT"):
            d = item.dxf
            labels.display._visible(item)
            require(
                d.layer == "PINS"
                and d.style.casefold() == "standard"
                and canonical(d.width) == WIDTH
                and d.text_generation_flag == d.oblique == d.thickness == 0
                and d.lineweight == -1
                and d.linetype.casefold() == "bylayer",
                "modified pin text style",
            )
            selected = [
                row
                for key, row in rows.items()
                if key[0] == name
                and d.text == (row.source if original else row.word)
                and canonical(d.height) == HEIGHT
            ]
            if selected:
                require(len(selected) == 1, "ambiguous pad text")
                _placement(item, selected[0], native=native, original=original)
                pending.append((item, selected[0]))
            else:
                require(not d.hasattr("align_point"), "unexpected pin alignment")
                actual[labels._read_text(item)] += 1
        require(actual == Counter(controls), "different original pin names")
    require(
        Counter(row.key for _, row in pending) == Counter(rows.keys()),
        "different pad inventory",
    )
    return pending


def draw(space, scheme):
    """After the mixed labels callback, replace only ten audited block texts."""
    from ezdxf.enums import TextEntityAlignment as Align

    pending = _inspect(space.doc, scheme, native=False, original=True)
    for item, row in pending:
        item.dxf.text = row.word
        if row.right:
            item.set_placement(row.anchor, align=Align.RIGHT)
        else:
            item.dxf.insert = row.anchor


def check(doc, scheme, *, native):
    pending = _inspect(doc, scheme, native=native, original=False)
    return {
        "pad_labels": len(pending),
        "compact_labels": sum("*" in row.word for _, row in pending),
        "right_aligned_pads": sum(row.right for _, row in pending),
    }
