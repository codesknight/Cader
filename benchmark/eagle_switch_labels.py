"""Paired horizontal labels on the two pinned states of the 5-way switch.

The wire tip is the EAGLE anchor. Lift the cap baseline by 0.2 grid steps,
not the tip. MR0 chooses a right anchor without reversing the lettering.
The clearance check uses conservative design envelopes, not printed ink.
"""

import math
from collections import Counter
from dataclasses import dataclass

import eagle_p370 as display
import walrus_sheet as sheet
from eagle_symbols import canonical, flat, pair
from walrus_sheet import require

LIFT = 0.508
HEIGHT = 1.778 * 0.82
WIDTH = 0.81
# TXT.SHX advances in sixths of the width-scaled cap height.
ADVANCE = {"LEFT": 22, "RIGHT": 26, "CENTER": 34}
NAMES = {"UP", "DOWN", *ADVANCE}
WEIGHTS = {"DEVICE": 18, "NET": 15, "WIRE": 25, "NOTES": 13, "REF": 18, "PINS": 13}
SWITCH = {"S1": (76.2, 104.902), "5-WAY-TACTILE-SWITCH": (76.2, 91.44)}


@dataclass(frozen=True)
class Label:
    name: str
    tip: tuple
    right: bool
    wire: int

    @property
    def anchor(self):
        x, y = self.tip
        return x, canonical(y + LIFT)


def _rows(page):
    nets = sheet.index(page.findall("nets/net"))
    require(nets.keys() == NAMES | {"VCC", "GND"}, "different switch networks")
    wires = page.findall("nets/net/segment/wire")
    edges = [(sheet.xy(w, "1"), sheet.xy(w, "2")) for w in wires]
    result = []
    for name, net in nets.items():
        segments = net.findall("segment")
        if name not in NAMES:
            require(not net.findall("segment/label"), "unexpected supply label")
            continue
        require(len(segments) == 2, "different network segments")
        for seg in segments:
            labels = seg.findall("label")
            require(len(labels) == 1, "expected one switch label per segment")
            node = labels[0]
            rot = node.get("rot", "R0")
            require(
                set(node.attrib) <= {"rot", "x", "y", "layer", "size"}
                and node.get("size") == "1.778"
                and node.get("layer") == "95"
                and rot in ("R0", "MR0")
                and not len(node)
                and not node.text,
                "unsupported switch label",
            )
            p = sheet.xy(node)
            hits = [i for i, edge in enumerate(edges) if sheet.contains(edge, p)]
            require(
                len(hits) == 1 and wires[hits[0]] in seg,
                "ambiguous switch label contact",
            )
            i = hits[0]
            a, b = edges[i]
            right = rot == "MR0"
            require(
                p in (a, b)
                and a[1] == b[1]
                and a != b
                and (max(a, b) if right else min(a, b)) == p,
                "incorrect switch label endpoint",
            )
            result.append(Label(name, pair(node), right, i))
    require(
        len({t.tip for t in result})
        == len({t.wire for t in result})
        == len(page.findall(".//label"))
        == 10
        and Counter(t.name for t in result if t.right) == Counter(ADVANCE.keys()),
        "different switch label pairs",
    )
    return result


def draw(space, page):
    """Projection callback; WIRE entities do not exist at this point."""
    from ezdxf.enums import TextEntityAlignment as Align

    rows = _rows(page)
    require(not space.query('TEXT[layer=="NET"]'), "duplicate switch labels")
    for row in rows:
        attrs = {"layer": "NET", "height": HEIGHT, "width": WIDTH, "insert": row.anchor}
        item = space.add_text(row.name, dxfattribs=attrs)
        if row.right:
            item.set_placement(row.anchor, align=Align.RIGHT)
    # Only this pinned switch uses the mixed-case >Name and >Value fields.
    # Validate them independently against the original symbol on readback.
    require(
        not any(t.dxf.text in SWITCH for t in space.query("TEXT")),
        "duplicate switch fields",
    )
    for word, pos in SWITCH.items():
        space.add_text(
            word,
            dxfattribs={
                "layer": "REF",
                "height": HEIGHT,
                "width": WIDTH,
                "insert": pos,
            },
        )


def _style(entity):
    display._visible(entity)
    d = entity.dxf
    require(
        d.lineweight == -1
        and d.linetype.casefold() == "bylayer"
        and (not d.is_supported("thickness") or not d.thickness),
        "switch appearance override",
    )
    if entity.dxftype() == "TEXT":
        require(
            d.style.casefold() == "standard"
            and d.oblique == 0
            and canonical(d.width) == WIDTH
            and d.height > 0,
            "switch text style",
        )


def _net_labels(space, rows, native):
    labels = list(space.query('TEXT[layer=="NET"]'))
    require(len(labels) == len(rows) == 10, "switch label count")
    for row in rows:
        point = (*row.anchor, 0)
        hits = []
        for entity in labels:
            d = entity.dxf
            if d.text != row.name or d.hasattr("align_point") != row.right:
                continue
            if math.dist(d.align_point if row.right else d.insert, point) < 1e-7:
                hits.append(entity)
        require(len(hits) == 1, "missing or ambiguous switch label")
        entity = hits[0]
        labels.remove(entity)
        _style(entity)
        d = entity.dxf
        shift = ADVANCE[row.name] * HEIGHT * WIDTH / 6 if native and row.right else 0
        require(
            d.halign == (2 if row.right else 0)
            and d.valign == d.rotation == d.text_generation_flag == 0
            and canonical(d.height) == canonical(HEIGHT)
            and math.dist(d.insert, (point[0] - shift, point[1], 0)) < 1e-7,
            "different switch text origin or direction",
        )


def _layers(doc):
    display.check_layers(doc)
    for name, color in zip(WEIGHTS, (7, 3, 4, 7, 2, 7), strict=True):
        require(name in doc.layers, "missing switch layer")
        layer = doc.layers.get(name)
        d = layer.dxf
        require(
            not layer.is_off()
            and not layer.is_frozen()
            and d.plot == 1
            and d.color == color
            and d.lineweight == WEIGHTS[name]
            and d.linetype.casefold() == "continuous"
            and not d.hasattr("true_color")
            and layer.transparency == 0,
            "hidden or modified switch layer",
        )


def _record(word, xy, height, angle=0, layer="REF"):
    return word, tuple(map(canonical, xy)), canonical(height), angle, layer


def _observed(item, *, centered=False, native=False):
    _style(item)
    d = item.dxf
    require(d.hasattr("align_point") == centered, "wrong switch device text anchor")
    if centered:
        require(
            d.text in tuple("1234567")
            and (d.halign, d.valign, d.text_generation_flag) == (1, 2, 6),
            "different connector pad text",
        )
        x, y = flat(d.align_point)
        dx = (2 if d.text == "1" else 4) * WIDTH * d.height / 12
        expected = (x + dx, y + d.height / 2, 0) if native else d.align_point
        require(math.dist(d.insert, expected) < 1e-7, "different connector pad origin")
        pos = d.align_point
    else:
        require(
            d.halign == d.valign == d.text_generation_flag == 0, "flipped switch text"
        )
        pos = d.insert
    return _record(d.text, flat(pos), d.height, d.rotation, d.layer)


def _pins(symbol, variant, gate, connector):
    pads = {
        p.get("pin"): p.get("pad")
        for p in variant.findall("connects/connect")
        if p.get("gate") == gate
    }
    for pin in symbol.findall("pin"):
        if pin.get("visible") == "off":
            continue
        name = pin.attrib["name"]
        x, y = pair(pin)
        h = 0.93 * 0.82
        if connector:
            # R180 block. Pin pad lettering is turned about the nominal cell center.
            yield _record(
                pads[name], (x - 2.54 + h * 0.73 / 2, y + 0.35 + h / 2), h, layer="PINS"
            )
        else:
            sign = -1 if pin.get("rot") == "R180" else 1
            yield _record(pads[name], (x + sign * 1.27, y + 0.35), h, layer="PINS")
            h = 1.15 * 0.82
            left = x + sign * 3.24 - (len(name) * 0.73 * h if sign < 0 else 0)
            yield _record(name, (left, y), h, layer="PINS")


def _hidden_refs(space, page):
    """The REF metadata must stay hidden at each original device origin.

    ATTRIB visibility is bit 1 of the attribute flags, separate from the
    common DXF entity visibility field. A visible duplicate would add ink
    that is not included in the model-space TEXT inventory.
    """
    instances = page.findall("instances/instance")
    items = space.query("INSERT")
    refs = {e.dxf.name: e for e in items}
    require(len(refs) == len(items) == len(instances), "switch reference count")
    for i, inst in enumerate(instances, 1):
        ref = refs.get(f"SYMBOL_{i}")
        require(ref is not None and len(ref.attribs) == 1, "ambiguous switch metadata")
        tag = ref.attribs[0]
        d = tag.dxf
        _style(tag)
        require(
            d.tag == d.layer == "REF"
            and d.text == inst.attrib["part"]
            and d.flags == 1
            and tag.is_invisible
            and flat(d.insert) == flat(ref.dxf.insert) == pair(inst)
            and d.style.casefold() == "standard"
            and d.height == d.width == 1
            and d.rotation == d.oblique == d.text_generation_flag == 0
            and d.halign == d.valign == 0
            and not d.hasattr("align_point"),
            "moved or visible switch metadata",
        )


def _captions(doc, scheme, page, title, native):
    expected = []
    for label in page.findall("plain/text"):
        expected.append(
            _record(
                label.text,
                pair(label),
                float(label.attrib["size"]) * 0.82,
                layer="NOTES",
            )
        )
    libraries = sheet.library_index(scheme)
    parts = sheet.index(scheme.findall("parts/part"))
    count = 0
    for i, inst in enumerate(page.findall("instances/instance"), 1):
        name = inst.attrib["part"]
        gate = inst.attrib["gate"]
        part = parts[name]
        lib = sheet.resolve_library(libraries, part)
        model = sheet.index(lib.findall("devicesets/deviceset"))[
            part.attrib["deviceset"]
        ]
        variant = sheet.index(model.findall("devices/device"))[part.attrib["device"]]
        sym = sheet.index(model.findall("gates/gate"))[gate].attrib["symbol"]
        symbol = sheet.index(lib.findall("symbols/symbol"))[sym]
        attrs = sheet.index(inst.findall("attribute"))
        values = {
            "NAME": name,
            "VALUE": part.get("value") or part.get("deviceset"),
            "SHEET": "1/1",
            "LAST_DATE_TIME": "CAD REVIEW",
            "DRAWING_NAME": title,
        }
        block = list(_pins(symbol, variant, gate, name == "JP1"))
        for t in symbol.findall("text"):
            if not t.text.startswith(">"):
                block.append(
                    _record(
                        t.text, pair(t), float(t.attrib["size"]) * 0.82, layer="NOTES"
                    )
                )
                continue
            key = t.text[1:].upper()
            source = attrs.get(key, t)
            h = float(source.attrib["size"]) * 0.82
            xy = (
                pair(source)
                if key in attrs
                else tuple(map(float, sheet.transform(inst, sheet.xy(t))))
            )
            angle = int(inst.get("rot", "R0")[1:])
            if angle == 180:
                xy = (xy[0] - len(values[key]) * h * 0.73, xy[1])
            expected.append(_record(values[key], xy, h, angle % 180))
        observed = doc.blocks[f"SYMBOL_{i}"].query("TEXT")
        require(
            Counter(
                _observed(t, centered=name == "JP1", native=native) for t in observed
            )
            == Counter(block),
            "switch block lettering mismatch",
        )
        count += len(block)
    actual = Counter(
        _observed(t) for t in doc.modelspace().query("TEXT") if t.dxf.layer != "NET"
    )
    require(
        count == 29 and len(expected) == 23 and actual == Counter(expected),
        "switch captions or drawing title mismatch",
    )


def _bounds(points):
    xs, ys = zip(*((p[0], p[1]) for p in points), strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def _box(item):
    """Bound each short NET word by one cap per letter, other fields by 1.2.

    The longest six-letter NET has a 34-unit TXT advance, under 4.6 caps.
    Even DOWN (including the wide W) fits in four caps with width 0.81.
    """
    d = item.dxf
    kind = item.dxftype()
    if kind == "TEXT":
        span = (1 if d.layer == "NET" else 1.2) * d.height * len(d.text)
        x, y = flat(d.align_point if d.halign else d.insert)
        if d.halign == 1:
            return x - span / 2, y - d.height / 2, x + span / 2, y + d.height / 2
        if d.halign == 2:
            return x - span, y, x, y + d.height
        if d.rotation == 90:
            return x - d.height, y, x, y + span
        return x, y, x + span, y + d.height
    if kind == "LINE":
        return _bounds((d.start, d.end))
    if kind == "CIRCLE":
        x, y = flat(d.center)
        return x - d.radius, y - d.radius, x + d.radius, y + d.radius
    if kind == "SOLID":
        return _bounds((d.vtx0, d.vtx1, d.vtx2, d.vtx3))
    require(kind == "LWPOLYLINE", "unknown switch obstacle")
    from ezdxf import bbox

    bounds = bbox.extents([item], fast=True)
    require(bounds.has_data, "unknown switch polygon")
    return _bounds((bounds.extmin, bounds.extmax))


def _distance(a, b):
    x, y, u, v = a
    p, q, r, s = b
    return math.hypot(max(0, x - r, p - u), max(0, y - s, q - v))


def _clearance(space):
    obstacles = []
    subjects = []
    for item in space:
        _style(item)
        d = item.dxf
        if item.dxftype() == "INSERT":
            matrix = item.matrix44()
            for entity in space.doc.blocks[d.name]:
                e = entity.dxf
                if entity.dxftype() != "TEXT":
                    require(e.layer == "0", "unexpected symbol layer")
                    _style(entity)
                x, y, u, v = _box(entity)
                box = _bounds(
                    matrix.transform((a, b, 0)) for a in (x, u) for b in (y, v)
                )
                obstacles.append((box, WEIGHTS.get(e.layer, 18)))
        else:
            record = (_box(item), WEIGHTS[d.layer])
            if item.dxftype() == "TEXT" and (d.layer == "NET" or d.text in SWITCH):
                subjects.append(record)
            else:
                obstacles.append(record)
    require(len(subjects) == 12, "missing switch clearance subjects")
    margins = {15: math.inf, 18: math.inf}
    for i, (box, w) in enumerate(subjects):
        for other, v in obstacles + subjects[:i] + subjects[i + 1 :]:
            margins[w] = min(margins[w], _distance(box, other) - (w + v) / 200)
    require(min(margins.values()) >= 0.2, "switch text clearance")
    return {
        "net_clearance_um": round(margins[15] * 1000),
        "switch_clearance_um": round(margins[18] * 1000),
    }


def check(doc, schematic, devices, pads, handles, *, native=False):
    """Verify this label branch before the common full-sheet geometry checks."""
    import eagle_switch as switch

    require(
        sheet.sha(schematic) in (switch.INPUTS[0], switch.DAMAGE),
        "unrecognized switch source",
    )
    scheme = sheet.ET.fromstring(schematic).find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    rows = _rows(page)
    _layers(doc)
    space = doc.modelspace()
    require(
        Counter((t.dxftype(), t.dxf.layer) for t in space)
        == {
            ("INSERT", "DEVICE"): 23,
            ("TEXT", "REF"): 21,
            ("TEXT", "NOTES"): 2,
            ("TEXT", "NET"): 10,
            ("CIRCLE", "NET"): 8,
            ("LINE", "WIRE"): 36,
        },
        "different switch model space",
    )
    wires, _, _ = sheet.collect(scheme, devices, pads)
    require(
        len(wires) == len(handles) == 36
        and set(handles) == {e.dxf.handle for e in space.query("LINE")},
        "different switch wire inventory",
    )
    for handle, (a, b) in zip(handles, wires, strict=True):
        line = doc.entitydb[handle].dxf
        require(
            flat(line.start) == tuple(map(float, a))
            and flat(line.end) == tuple(map(float, b)),
            "switch wire or label anchor mismatch",
        )
    _net_labels(space, rows, native)
    _hidden_refs(space, page)
    _captions(doc, scheme, page, switch.TITLE, native)
    return {
        "labels": len(rows),
        "mirrored": sum(t.right for t in rows),
        "switch_fields": len(SWITCH),
        **_clearance(space),
    }
