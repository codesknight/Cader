"""P399 third four-arm case only. Build and check a disposable in-memory drawing.

Layer weights and glyph placement are projection conventions. No physical
stroke width or shape for the functional dot is inferred. The separate
geometry and edition checks are still required for the four-state review.
"""

from collections import Counter

import eagle_display_inventory as inventory
import eagle_five_tree as tree
import eagle_holdout as boards
import eagle_p370 as display
import eagle_p399 as edition
import eagle_six_text as labels
import eagle_switch_labels as styles
import walrus_cad as cad
import walrus_sheet as sheet
from eagle_symbols import canonical, flat, pair
from ezdxf.enums import TextEntityAlignment as Align
from walrus_sheet import require

__all__ = ["create", "validate"]


def _source(raw, devices, pads):
    require(
        type(raw) is bytes
        and 0 < len(raw) < 2**21
        and sheet.sha(raw) in (edition.SOURCE_SHA256, edition.DAMAGE[2]),
        "wrong six-terminal state",
    )
    predicted, terms = boards.predict(raw)
    require(
        type(devices) is dict
        and type(pads) is dict
        and pads == terms
        and devices == predicted,
        "different inventory",
    )
    scheme = sheet.ET.fromstring(raw).find("drawing/schematic")
    return scheme, scheme.find("sheets/sheet"), predicted, terms


def _place(entity, node):
    rot = node.get("rot", "R0")
    require(
        rot in ("R0", "MR0", "R90", "MR90", "R180", "R270")
        and node.get("align") in (None, "center"),
        "unsupported label placement",
    )
    anchor = Align.LEFT
    if node.get("align") == "center":
        anchor = Align.MIDDLE_CENTER
    elif rot in ("MR0", "R180", "R270"):
        anchor = Align.RIGHT
    entity.dxf.rotation = 90 if rot in ("R90", "MR90", "R270") else 0
    entity.dxf.width = 0.81
    entity.dxf.height = float(node.attrib["size"]) * 0.82
    entity.set_placement(pair(node), align=anchor)


def _net_labels(space, page):
    for net in page.findall("nets/net"):
        for label in net.findall("segment/label"):
            require("xref" not in label.attrib, "unexpected cross-reference")
            _place(
                space.add_text(net.attrib["name"], dxfattribs={"layer": "NET"}), label
            )


def _references(doc, scheme, page):
    """Keep the 261 existing handles and account for all three template misses."""
    space = doc.modelspace()
    existing = iter(space.query('TEXT[layer=="REF"]'))
    seen = centered = 0
    added = Counter()
    for n, (inst, part, symbol) in enumerate(inventory._placed(scheme, page), 1):
        attrs = sheet.index(inst.findall("attribute"))
        values = {
            "NAME": inst.attrib["part"],
            "VALUE": part.get("value") or part.attrib["deviceset"],
        }
        for template in symbol.findall("text"):
            if not template.text.startswith(">"):
                continue
            key = template.text[1:]
            if key in attrs:
                item = next(existing, None)
                require(
                    item is not None and item.dxf.text == values[key], "unexpected REF"
                )
                _place(item, attrs.pop(key))
                seen += 1
        for key, attr in attrs.items():
            require(
                key in values or attr.get("display") == "name", "unverified override"
            )
            _place(
                space.add_text(values.get(key, key), dxfattribs={"layer": "REF"}), attr
            )
            added[key if key in values else "custom"] += 1
        block = doc.blocks[f"SYMBOL_{n}"]
        notes = [t for t in symbol.findall("text") if not t.text.startswith(">")]
        for note, e in zip(notes, block.query('TEXT[layer=="NOTES"]'), strict=True):
            require(e.dxf.text == note.text, "unexpected caption")
            if note.get("align") == "bottom-center":
                require(
                    not e.dxf.text_generation_flag and not e.dxf.rotation,
                    "rotated caption",
                )
                e.set_placement(pair(note), align=Align.CENTER)
                centered += 1
    require(
        next(existing, None) is None
        and (seen, centered) == (261, 2)
        and added == {"NAME": 1, "VALUE": 1, "custom": 1},
        "different override count",
    )


def create(raw, devices, pads):
    """Build an isolated drawing and its ordered model wire handle list."""
    with tree._validation():
        scheme, page, expected, terms = _source(raw, devices, pads)
        doc, handles = cad._build_drawing(
            raw,
            expected,
            terms,
            drawing_name="P3.102",
            supply_review=True,
            flag_drawer=_net_labels,
        )
        _references(doc, scheme, page)
        return doc, handles


def _appearance(doc, page):
    display.check_layers(doc)
    space = doc.modelspace()
    styles._hidden_refs(space, page)
    require(
        doc.units == 4
        and doc.dxfversion == "AC1032"
        and len(doc.layouts) == 2
        and len(doc.blocks) == 178
        and not len(doc.blocks["*Paper_Space"])
        and len(doc.styles) == 1
        and len(doc.layers) == 8
        and "Defpoints" in doc.layers
        and doc.layers.get("0").dxf.lineweight == -3
        and doc.layers.get("0").dxf.linetype.casefold() == "continuous"
        and doc.header["$ATTMODE"] == 1
        and doc.header["$QTEXTMODE"] == 0
        and doc.header["$FILLMODE"] == 1
        and doc.header["$PDMODE"] == doc.header["$PDSIZE"] == 0
        and doc.header["$LTSCALE"] == 1
        and doc.header["$LWDISPLAY"] == 0,
        "different document display",
    )
    layers = {"WIRE": 4, "DEVICE": 7, "PINS": 7, "REF": 2, "NOTES": 7, "NET": 3}
    for name, color in layers.items():
        layer = doc.layers.get(name)
        d = layer.dxf
        require(
            d.name == name
            and not d.flags
            and d.plot == 1
            and d.color == color
            and d.lineweight == styles.WEIGHTS[name]
            and d.linetype.casefold() == "continuous"
            and not d.hasattr("true_color")
            and layer.transparency == 0,
            "unexpected display layer",
        )
    for block in doc.blocks:
        require(
            block.block.dxf.layer == "0" and not block.block.dxf.flags, "block override"
        )
        for e in block:
            styles._style(e)
            require(
                e.dxf.ltscale == 1 and not e.dxf.hasattr("color_name"),
                "line type or named color override",
            )
    counts = Counter((e.dxftype(), e.dxf.layer) for e in space)
    require(
        counts
        == {
            ("LINE", "WIRE"): 325,
            ("LINE", "NOTES"): 8,
            ("CIRCLE", "NET"): 85,
            ("INSERT", "DEVICE"): 176,
            ("TEXT", "REF"): 264,
            ("TEXT", "NET"): 71,
            ("TEXT", "NOTES"): 5,
        },
        "different model inventory",
    )
    return {
        "model_items": len(space),
        "hidden_refs": counts["INSERT", "DEVICE"],
        "display_layers": len(layers),
    }


def _linework(space, page, handles):
    """Bind text review to its exact wire state and retain both coincident marks."""
    wires = space.query('LINE[layer=="WIRE"]')
    require(
        type(handles) in (list, tuple)
        and len(handles) == len(set(handles)) == len(wires) == 325
        and list(handles) == [e.dxf.handle for e in wires],
        "wire handle order",
    )
    for nodes, lines in (
        (page.findall("nets/net/segment/wire"), wires),
        (page.findall("plain/wire"), space.query('LINE[layer=="NOTES"]')),
    ):
        for node, line in zip(nodes, lines, strict=True):
            require(
                pair(node, "1") == flat(line.dxf.start)
                and pair(node, "2") == flat(line.dxf.end),
                "moved line",
            )
    # These are explicit junction circles, unrelated to a pin function.
    marks = page.findall("nets/net/segment/junction")
    circles = space.query('CIRCLE[layer=="NET"]')
    identities = {e.dxf.handle for e in circles}
    require(
        len(identities) == len(marks)
        and all(identities)
        and identities.isdisjoint(handles),
        "reused junction identity",
    )
    for node, circle in zip(marks, circles, strict=True):
        require(
            pair(node) == flat(circle.dxf.center)
            and canonical(circle.dxf.radius) == 0.4,
            "different junction",
        )
    counts = Counter(Counter(map(pair, marks)).values())
    require(counts == {1: 83, 2: 1}, "coincident junctions changed")
    return 2 * counts[2]


def validate(raw, devices, pads, doc, handles):
    """Compare the in-memory reread with the source, with no drawing export."""
    with tree._validation():
        scheme, page, expected, _ = _source(raw, devices, pads)
        space = doc.modelspace()
        return {
            **_appearance(doc, page),
            "duplicate_marks": _linework(space, page, handles),
            **labels._model(scheme, page, space),
            **labels._blocks(scheme, page, expected, doc),
            "review_only": True,
            "dot_geometry_verified": False,
            "stroke_widths_verified": False,
            "engineering_verified": False,
            "write_authorized": False,
        }
