"""Switch 35: generate a fresh projection with two translated TEXT insertions.

No edit to an existing drawing is authorized here. The linked wiring trial and
its undo are unchanged. Copy 34 remains the reference with its two crossings.
"""

from copy import deepcopy

import eagle_switch as switch
import eagle_switch_labels as labels
import walrus_sheet as sheet
from eagle_symbols import flat, pair
from walrus_sheet import require

KEY = "p396-35"
TITLE = "P3.96"
NAME = switch.NAME
INPUTS = switch.INPUTS
DAMAGE = switch.DAMAGE
replay = switch.replay
check_plans = switch.check_plans

# Coordinates in their actual DXF owners. S1 is a block definition; the
# connector name is already in world coordinates, despite JP1 being R180.
_PAD = (-11.43, -2.19)
_NAME = (172.0670676, 88.138)
_NEW_PAD = (-12.192, -2.063)
_NEW_NAME = (172.0670676, 86.995)
_TITLE_POINT = (162.814, 17.78)


def _one(items):
    hits = list(items)
    require(len(hits) == 1, "missing or ambiguous switch layout owner")
    return hits[0]


def _owner(space, page, number, owner, origin, rotation):
    instances = page.findall("instances/instance")
    inst = _one(t for t in instances if t.get("part") == owner)
    require(
        instances.index(inst) + 1 == number
        and inst.get("gate") == "G$1"
        and pair(inst) == origin
        and inst.get("rot", "R0") == f"R{rotation}"
        and not inst.findall("attribute"),
        "different switch layout source",
    )
    block = f"SYMBOL_{number}"
    ref = _one(
        r
        for r in space.query("INSERT")
        if r.dxf.name == block or r.get_attrib_text("REF") == owner
    )
    d = ref.dxf
    require(
        d.name == block
        and d.layer == "DEVICE"
        and flat(d.insert) == origin
        and d.rotation == rotation
        and d.xscale == d.yscale == d.zscale == 1
        and d.row_count == d.column_count == 1
        and ref.get_attrib_text("REF") == owner
        and tuple(space.doc.blocks[block].block.dxf.base_point) == (0, 0, 0),
        "different switch layout transform",
    )
    labels._style(ref)
    # A block edit at generation time would affect every occurrence, even a
    # nested or paper-space INSERT outside this sheet's top-level inventory.
    uses = [
        item
        for b in space.doc.blocks
        for item in b.query("INSERT")
        if item.dxf.name.casefold() == block.casefold()
    ]
    require(uses == [ref], "reused switch block")
    return ref


def _targets(space, page, *, moved):
    _owner(space, page, 3, "S1", (86.36, 99.06), 0)
    _owner(space, page, 9, "JP1", (170.18, 101.6), 180)
    ground = [
        t for t in space.doc.blocks["SYMBOL_3"].query("TEXT") if t.dxf.text == "GND"
    ]
    pad = _one(t for t in ground if abs(t.dxf.height - 0.7626) < 1e-8)
    require(
        len(ground) == 2
        and labels._observed(_one(t for t in ground if t is not pad))
        == ("GND", (-9.46, -2.54), 0.943, 0, "PINS"),
        "changed switch pin name",
    )
    name = _one(t for t in space.query("TEXT") if t.dxf.text == "JP1")
    title = _one(
        t
        for t in space.query("TEXT")
        if t.dxf.text.startswith("P3.") or flat(t.dxf.insert) == _TITLE_POINT
    )
    require(
        labels._observed(pad) == ("GND", _NEW_PAD if moved else _PAD, 0.7626, 0, "PINS")
        and labels._observed(name)
        == ("JP1", _NEW_NAME if moved else _NAME, 1.45796, 0, "REF")
        and labels._observed(title) == (TITLE, _TITLE_POINT, 2.249424, 0, "REF"),
        "different switch layout text",
    )
    items = pad, name, title
    require(
        len({t.dxf.handle for t in items}) == 3
        and all(space.doc.entitydb[t.dxf.handle] is t for t in items),
        "ambiguous layout handles",
    )
    return items


def draw(space, page):
    """Only the projection callback, with the new title and before WIREs."""
    require(not space.query('*[layer=="WIRE"]'), "switch layout already drawn")
    pad, name, _ = _targets(space, page, moved=False)
    labels.draw(space, page)
    pad.dxf.insert = _NEW_PAD
    name.dxf.insert = _NEW_NAME


def _source(scheme, page, devices, pads):
    points, physical, _ = sheet.ports(scheme, page, devices)
    key = ("S1", "G$1", "GND")
    require(
        physical.get(key) == ["GND"]
        and pads.get(("S1", "GND")) == "GND"
        and points[key] == (sheet.D("73.66"), sheet.D("96.52")),
        "different ground pad identity",
    )
    part = _one(p for p in scheme.findall("parts/part") if p.get("name") == "JP1")
    lib = sheet.resolve_library(sheet.library_index(scheme), part)
    model = sheet.index(lib.findall("devicesets/deviceset"))[part.attrib["deviceset"]]
    symbol = sheet.index(model.findall("gates/gate"))["G$1"].attrib["symbol"]
    owner = sheet.index(lib.findall("symbols/symbol"))[symbol]
    field = _one(t for t in owner.findall("text") if t.text == ">NAME")
    require(
        pair(field) == (-5.08, 13.462)
        and field.get("layer") == "95"
        and field.get("size") == "1.778",
        "different JP1 field",
    )


def _clearance(space, pad, name):
    # Cap extents use the fixed TXT advances, in sixths of the scaled height.
    # Keep every other word and all device geometry in the obstacle inventory.
    subjects = {}
    obstacles = []

    def place(item, matrix=None):
        d = item.dxf
        if item is pad or item is name:
            units = 16 if item is pad else 14
            x, y = flat(d.insert)
            rect = x, y, x + units * d.width * d.height / 6, y + d.height
        else:
            rect = labels._box(item)
        if matrix is not None:
            x, y, u, v = rect
            rect = labels._bounds(
                matrix.transform((a, b, 0)) for a in (x, u) for b in (y, v)
            )
        record = rect, labels.WEIGHTS.get(d.layer, 18)
        if item is pad or item is name:
            subjects[d.handle] = record
        else:
            obstacles.append(record)

    for item in space:
        if item.dxftype() == "INSERT":
            matrix = item.matrix44()
            for entity in space.doc.blocks[item.dxf.name]:
                place(entity, matrix)
        else:
            place(item)
    require(len(subjects) == 2, "unplaced switch field")
    result = {}
    for item, key in [
        (pad, "ground_pad_clearance_um"),
        (name, "connector_name_clearance_um"),
    ]:
        rect, weight = subjects[item.dxf.handle]
        others = [v for k, v in subjects.items() if k != item.dxf.handle]
        gap = min(
            labels._distance(rect, box) - (weight + w) / 200
            for box, w in obstacles + others
        )
        require(gap >= 0.2, "insufficient switch layout clearance")
        result[key] = round(gap * 1000)
    return result


def _legacy(doc, items):
    """Undo only the three verified fields in an independent copy."""
    view = deepcopy(doc)
    old = tuple(view.entitydb[t.dxf.handle] for t in items)
    require(
        all(a is not b and a.dxf is not b.dxf for a, b in zip(old, items, strict=True)),
        "shared switch layout entities",
    )
    pad, name, title = old
    pad.dxf.insert = _PAD
    name.dxf.insert = _NAME
    title.dxf.text = switch.TITLE
    return view


def check(doc, schematic, devices, pads, handles, *, native=False):
    """Verify the new edition independently before invoking the strict 34 check."""
    require(
        sheet.sha(schematic) in (INPUTS[0], DAMAGE), "different switch layout source"
    )
    scheme = sheet.ET.fromstring(schematic).find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    space = doc.modelspace()
    _source(scheme, page, devices, pads)
    labels._layers(doc)
    labels._hidden_refs(space, page)
    items = _targets(space, page, moved=True)
    view = _legacy(doc, items)
    previous = labels.check(view, schematic, devices, pads, handles, native=native)
    return previous | _clearance(space, items[0], items[1])
