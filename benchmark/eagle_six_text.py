"""Source-derived text checks for the two P399 six-terminal memory states.

The nominal advance and cap-height factors describe this offline projection.
They do not measure a font, ink clearance, line weight or the function marker.
"""

from collections import Counter

import eagle_display_inventory as source
import walrus_sheet as sheet
from eagle_symbols import canonical, flat, pair
from walrus_sheet import require


def _row(text, point, height, angle, anchor, layer, flags=0):
    return (
        text,
        tuple(map(canonical, point)),
        canonical(height),
        angle,
        anchor,
        layer,
        flags,
    )


def _observed(entity):
    d = entity.dxf
    align, point, end = entity.get_placement()
    # Every set_placement call in this memory format stores both anchor fields.
    both_fields = d.layer in ("REF", "NET") or align.name != "LEFT"
    require(
        end is None
        and (d.halign, d.valign) in ((0, 0), (1, 0), (2, 0), (1, 2))
        and flat(d.insert) == flat(point)
        and d.hasattr("align_point") == both_fields
        and (not both_fields or flat(d.align_point) == flat(point))
        and d.rotation in (0, 90)
        and d.text_generation_flag in (0, 2, 4, 6),
        "invalid text anchor or angle",
    )
    return _row(
        d.text,
        flat(point),
        d.height,
        d.rotation,
        align.name,
        d.layer,
        d.text_generation_flag,
    )


def _model_row(text, node, layer):
    rotation = node.get("rot", "R0")
    turn = int(rotation.split("R")[1])
    anchor = "LEFT"
    if node.get("align") == "center":
        anchor = "MIDDLE_CENTER"
    elif turn >= 180 or (rotation.startswith("M") and turn == 0):
        anchor = "RIGHT"
    return _row(
        text, pair(node), float(node.attrib["size"]) * 0.82, turn % 180, anchor, layer
    )


def _model(scheme, page, space):
    # Enumerate every explicit override directly, without following the writer's
    # template order. A missing template must never suppress a source attribute.
    expected = Counter()
    roles = Counter()
    parts = sheet.index(scheme.findall("parts/part"))
    for inst in page.findall("instances/instance"):
        owner = inst.attrib["part"]
        part = parts[owner]
        for attr in inst.findall("attribute"):
            key = attr.attrib["name"]
            if key == "NAME":
                text = owner
            elif key == "VALUE":
                text = part.get("value") or part.attrib["deviceset"]
            else:
                require(attr.get("display") == "name", "ambiguous custom name")
                text, key = key, "custom"
            roles[key] += 1
            expected[_model_row(text, attr, "REF")] += 1
    for net in page.findall("nets/net"):
        for label in net.findall("segment/label"):
            expected[_model_row(net.attrib["name"], label, "NET")] += 1
    for note in page.findall("plain/text"):
        expected[_model_row(note.text, note, "NOTES")] += 1
    actual = Counter(_observed(e) for e in space.query("TEXT"))
    require(
        roles == {"NAME": 103, "VALUE": 160, "custom": 1}
        and actual == expected
        and len(expected) == expected.total() == 340,
        "model label mismatch",
    )
    directions = Counter(row[3] for row in actual)
    layers = Counter(row[5] for row in actual)
    require(directions == {0: 243, 90: 97}, "model text directions")
    return {
        "model_visible": actual.total(),
        "refs": layers["REF"],
        "names": roles["NAME"],
        "values": roles["VALUE"],
        "custom_names": roles["custom"],
        "net_labels": layers["NET"],
        "model_notes": layers["NOTES"],
        "model_horizontal": directions[0],
        "model_vertical": directions[90],
    }


def _basis(inst, dx, dy):
    x, y = sheet.transform(inst, (dx, dy))
    a, b = sheet.xy(inst)
    return int(x - a), int(y - b)


def _local(inst, text, pos, size, vertical, layer, *, right=False, center=False):
    """Recover the local anchor using the two XML basis vectors before mirroring."""
    dx, dy = (0, 1) if vertical else (1, 0)
    height = size * 0.82
    advance = len(text) * height * 0.73
    a = _basis(inst, dx, dy)
    b = _basis(inst, -dy, dx)
    flags = 2 if sum(a) < 0 else 0
    if b != ((0, 1) if a[0] else (-1, 0)):
        flags |= 4
    x, y = pos
    anchor = "CENTER" if center else "LEFT"
    if right:
        x -= advance * dx
        y -= advance * dy
    if flags:
        require(not center, "unsupported reflected caption")
        anchor = "MIDDLE_CENTER"
        x += (dx * advance - dy * height) / 2
        y += (dy * advance + dx * height) / 2
    return _row(text, (x, y), height, 90 * int(vertical), anchor, layer, flags)


def _block_rows(inst, symbol, physical):
    for pin in symbol.findall("pin"):
        mode = pin.get("visible", "both")
        x, y = pair(pin)
        dx, dy = {"R0": (1, 0), "R90": (0, 1), "R180": (-1, 0), "R270": (0, -1)}[
            pin.get("rot", "R0")
        ]
        length = {"short": 2.54, "middle": 5.08, "point": 0}[pin.attrib["length"]]
        name = pin.attrib["name"]
        if mode in ("both", "pin"):
            pos = x + dx * (length + 0.7), y + dy * (length + 0.7)
            yield _local(inst, name, pos, 1.15, bool(dy), "PINS", right=dx + dy < 0)
        if mode in ("both", "pad"):
            (pad,) = physical[inst.attrib["part"], inst.attrib["gate"], name]
            pos = (
                x + (dx * length / 2 if dx else 0.35),
                y + (dy * length / 2 if dy else 0.35),
            )
            yield _local(inst, pad, pos, 0.93, bool(dy), "PINS")
    for note in symbol.findall("text"):
        if not note.text.startswith(">"):
            yield _local(
                inst,
                note.text,
                pair(note),
                float(note.attrib["size"]),
                note.get("rot") == "R90",
                "NOTES",
                center=note.get("align") == "bottom-center",
            )


def _direction(matrix, entity):
    """Check actual transformed text and normal, including both reflection bits."""
    d = entity.dxf
    x, y = (1, 0) if d.rotation == 0 else (0, 1)
    a = matrix.transform_direction((x, y, 0))
    b = matrix.transform_direction((-y, x, 0))
    if d.text_generation_flag & 2:
        a = -a
    if d.text_generation_flag & 4:
        b = -b
    u, v = flat(a), flat(b)
    require(u in ((1, 0), (0, 1)) and v == (-u[1], u[0]), "reversed block label")
    return "horizontal" if u[0] else "vertical"


def _blocks(scheme, page, devices, doc):
    _, physical, _ = sheet.ports(scheme, page, devices)
    refs = {r.dxf.name: r for r in doc.modelspace().query("INSERT")}
    layers, directions = Counter(), Counter()
    centered = 0
    for n, (inst, _, symbol) in enumerate(source._placed(scheme, page), 1):
        name = f"SYMBOL_{n}"
        matrix = refs[name].matrix44()
        for dx, dy in ((1, 0), (0, 1)):
            require(
                flat(matrix.transform_direction((dx, dy, 0))) == _basis(inst, dx, dy),
                "different instance basis",
            )
        actual = Counter()
        for e in doc.blocks[name]:
            if e.dxftype() != "TEXT":
                require(
                    e.dxf.layer == "0"
                    and e.dxftype()
                    in {"CIRCLE", "LINE", "SOLID", "POINT", "LWPOLYLINE"},
                    "unexpected symbol primitive",
                )
                continue
            actual[_observed(e)] += 1
            layers[e.dxf.layer] += 1
            directions[_direction(matrix, e)] += 1
            centered += e.get_align_enum().name == "CENTER"
        require(
            actual == Counter(_block_rows(inst, symbol, physical)),
            "different symbol labels",
        )
    require(
        layers == {"PINS": 199, "NOTES": 9}
        and centered == 2
        and directions == {"horizontal": 187, "vertical": 21},
        "block display counts",
    )
    return {
        "block_visible": layers.total(),
        "pin_labels": layers["PINS"],
        "block_notes": layers["NOTES"],
        "block_horizontal": directions["horizontal"],
        "block_vertical": directions["vertical"],
        "centered_captions": centered,
    }
