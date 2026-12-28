"""Two post-reveal supply experiments. Never use this path for ordinary repair."""

from collections import Counter

import eagle_holdout as boards
import eagle_supply_review as review
import walrus_sheet as sheet
from eagle_p369 import P369
from eagle_symbols import canonical, flat
from walrus_sheet import require, sha

# Original schematic and board digests are pinned in P369. Each row below
# additionally binds the exact damaged bytes and ordered inverse edits. These
# controls are from one family and both failed the original round.
P370_EXAMPLES = {
    "p370-11": (
        "SilentStepStick/SilentStepStick-TMC2100_v10",
        "a15ca77a9c85e737e3b4a5cb69b472952244c212c787dd6575732cebd811b40a",
        {
            77: ("y2", "136.76", "137.16"),
            78: ("x1", "67.71", "67.31"),
            79: ("x1", "66.91", "67.31"),
            80: ("y1", "137.56", "137.16"),
        },
    ),
    "p370-12": (
        "SilentStepStick/SilentStepStick-TMC2100_v11",
        "67a5345a89baa47b5d35688138ce4d4ef2b6a4c230a3a406383b6c23d6b2963c",
        {
            79: ("y2", "136.76", "137.16"),
            80: ("x1", "67.71", "67.31"),
            81: ("x1", "66.91", "67.31"),
            82: ("y1", "137.56", "137.16"),
        },
    ),
}


def replay(folder, key):
    """Only damaged XML and its paired PCB may reach the simulation."""
    name, digest, inverse = P370_EXAMPLES[key]
    _, source, board = next(boards._frozen_inputs(folder, {name: P369[name]}))
    damage = {i: (field, b, a) for i, (field, a, b) in inverse.items()}
    damaged = sheet.patch(source, damage)
    require(sha(damaged) == digest, "different supply damage")
    fixed, edits, stats = review.simulate(damaged, board)
    require(
        fixed == source
        and list(edits.items()) == list(inverse.items())
        and stats["contacts"] == 2
        and sheet.patch(fixed, damage) == damaged,
        "different supply recovery",
    )
    devices, pads, _ = boards._inventory(source, board)
    before = sheet.inspect_sheet(damaged, devices, pads)[0]
    after = sheet.inspect_sheet(fixed, devices, pads)[0]
    return damaged, fixed, devices, pads, edits, before, after


def check_plans(key, handles, plans):
    """Bind the four edits to their own wire, end, axis and original coordinate."""
    inverse = P370_EXAMPLES[key][2]
    require(
        len(inverse) == len(plans) == len({p["handle"] for p in plans}) == 4,
        "expected four supply leads",
    )
    targets = {field[0]: float(goal) for field, _, goal in inverse.values()}
    center = (targets["x"], targets["y"], 0)
    for (i, (field, start, goal)), plan in zip(inverse.items(), plans, strict=True):
        end = int(field[1]) - 1
        axis = "xy".index(field[0])
        aim = plan["expected"][end].copy()
        require(
            plan["handle"] == handles[i] and canonical(aim[axis]) == float(start),
            "different supply lead",
        )
        aim[axis] = float(goal)
        require(
            tuple(map(canonical, aim)) == center
            and plan["endpoint"] == {("start", "end")[end]: aim},
            "different target",
        )


def _visible(entity):
    d = entity.dxf
    require(
        not d.invisible
        and d.color == 256
        and not d.hasattr("true_color")
        and not d.hasattr("transparency")
        and tuple(d.extrusion) == (0, 0, 1),
        "hidden or overridden review entity",
    )


def _expected_labels(page):
    for net in page.findall("nets/net"):
        name = net.attrib["name"]
        for label in net.findall("segment/label"):
            angle = label.get("rot", "R0")
            require(angle in ("R0", "R90", "R180"), "unknown network label angle")
            x, y = float(label.attrib["x"]), float(label.attrib["y"])
            height = float(label.attrib["size"]) * 0.82
            offset = 0.5 if label.get("xref") == "yes" else 0
            if angle == "R90":
                y += offset
            elif angle == "R180":
                x -= offset + len(name) * height * 0.73
            else:
                x += offset
            yield (
                name,
                (canonical(x), canonical(y)),
                canonical(height),
                90 if angle == "R90" else 0,
            )


def _observed_label(entity):
    d = entity.dxf
    require(
        d.style.casefold() == "standard"
        and d.halign == d.valign == d.text_generation_flag == 0
        and d.oblique == d.thickness == 0
        and canonical(d.width) == 0.81,
        "modified network label",
    )
    return d.text, flat(d.insert), canonical(d.height), canonical(d.rotation)


def check_layers(doc):
    """Supplement contour checks for the two pinned drawings, including plotting."""
    for name, color in (("0", 7), ("DEVICE", 7), ("NET", 3), ("WIRE", 4)):
        require(name in doc.layers, "missing review layer")
        layer = doc.layers.get(name)
        require(
            not layer.is_off()
            and not layer.is_frozen()
            and layer.dxf.plot == 1
            and layer.dxf.color == color
            and layer.transparency == 0
            and not layer.dxf.hasattr("true_color"),
            "hidden review layer",
        )
    require("Standard" in doc.styles, "missing label style")
    style = doc.styles.get("Standard").dxf
    require(
        style.font.casefold() == "txt"
        and not any(doc.styles.get("Standard").get_extended_font_data())
        and not style.bigfont
        and not style.flags
        and not style.generation_flags
        and style.oblique == style.height == 0
        and style.width == 1,
        "modified network label style",
    )
    ms = doc.modelspace()
    for item in ms:
        if item.dxf.layer in ("NET", "WIRE", "DEVICE"):
            _visible(item)
        if item.dxftype() != "INSERT":
            continue
        block = doc.blocks[item.dxf.name]
        require(
            tuple(block.block.dxf.base_point) == (0, 0, 0)
            and item.dxf.row_count == item.dxf.column_count == 1,
            "displaced or repeated device",
        )
        for solid in block.query("SOLID"):
            _visible(solid)
            require(
                solid.dxf.layer == "0" and solid.dxf.thickness == 0,
                "modified symbol fill",
            )


def check_display(doc, page):
    check_layers(doc)
    ms = doc.modelspace()
    labels = Counter(_observed_label(e) for e in ms.query('TEXT[layer=="NET"]'))
    require(labels == Counter(_expected_labels(page)), "network label mismatch")
