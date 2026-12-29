"""Post-reveal connector labels for one fixed Robo-Badge edition.

The part name and the component value are distinct. Only the two library
variants confirmed independently by the placement list and the printed
sheet may use the fallback derived from the device set and variant below.
"""

import io
import math
from copy import deepcopy
from functools import partial

import eagle_centered as centered
import eagle_folded as folded
import eagle_published as paper
import eagle_robo as robo
import eagle_robo_labels as labels
import walrus_sheet as sheet
from walrus_sheet import require, sha

KEY = "p386-31"
TITLE = "P3.86"
TURN_KEY = "p387-32"
TURN_TITLE = "P3.87"
EDITIONS = {KEY: TITLE, TURN_KEY: TURN_TITLE}
CASES = {key.split("-")[1]: key for key in EDITIONS}
HEIGHT = 1.778 * 0.82
USB = "USB-MICROB-2"
ISP = "ISP-SMD"


def _label(symbol, key, expected, **extra):
    (item,) = [t for t in symbol.findall("text") if (t.text or "").upper() == key]
    require(
        item.text == expected
        and not len(item)
        and set(item.attrib) == {"x", "y", "size", "layer", *extra}
        and item.get("size") == "1.778"
        and item.get("layer") == "95"
        and all(item.get(k) == v for k, v in extra.items()),
        "unsupported connector field",
    )
    return item


def _part(scheme, name):
    part = sheet.index(scheme.findall("parts/part"))[name]
    lib = sheet.resolve_library(sheet.library_index(scheme), part)
    model = sheet.index(lib.findall("devicesets/deviceset"))[part.get("deviceset")]
    variant = sheet.index(model.findall("devices/device"))[part.get("device")]
    (inst,) = scheme.findall(f"sheets/sheet/instances/instance[@part='{name}']")
    gate = sheet.index(model.findall("gates/gate"))[inst.get("gate")]
    symbol = sheet.index(lib.findall("symbols/symbol"))[gate.get("symbol")]
    require(
        set(part.attrib) == {"name", "library", "deviceset", "device"}
        and part.get("deviceset") == name
        and not part.findall("attribute")
        and model.get("uservalue", "no") == "no"
        and inst.get("gate") == "J"
        and set(inst.attrib) == {"part", "gate", "x", "y"}
        and not len(inst),
        "connector has override or transform",
    )
    title = _label(symbol, ">NAME", ">NAME", align="top-left")
    if name == "USB":
        value = _label(symbol, ">VALUE", ">VALUE", rot="R90", align="bottom-center")
    else:
        value = _label(symbol, ">VALUE", ">Value")
    word = part.attrib["deviceset"] + variant.attrib["name"]
    return (
        word,
        part.get("library"),
        variant.attrib["package"],
        tuple(map(float, sheet.transform(inst, sheet.xy(title)))),
        tuple(map(float, sheet.transform(inst, sheet.xy(value)))),
    )


def fields(scheme):
    usb, isp = (_part(scheme, k) for k in ("USB", "ISP"))
    require(
        usb
        == (USB, "we-con", "USB-MICROB-10118194", (208.28, 119.38), (220.98, 110.49))
        and isp == (ISP, "we-board", "ISP-2X3_SMD", (208.28, 151.13), (208.28, 128.27)),
        "wrong connector variant or anchor",
    )
    return usb, isp


def _board(inputs, elements):
    for name, (word, lib, package, _, _) in zip(("USB", "ISP"), inputs, strict=True):
        e = elements[name]
        require(
            (e.get("value"), e.get("library"), e.get("package"))
            == (word, lib, package),
            "connector placement mismatch",
        )


def _read(inputs, page, view):
    convert, scale, _ = paper._fit(*paper._lines(page, view))
    used = set()
    for name, (word, _, _, (x, y), anchor) in zip(("USB", "ISP"), inputs, strict=True):
        title, _ = labels._line(view.chars, convert((x, y - 1.778)), False, used)
        require(title == name, "different printed connector name")
        if name == "USB":
            centered.read_word(
                centered.Caption(word, *anchor, True),
                view.chars,
                convert(anchor),
                scale,
                False,
                used,
            )
        else:
            text, _ = labels._line(view.chars, convert(anchor), False, used)
            require(text == word, "different printed connector value")
    require(
        len(used) == 25
        and all(view.chars[i]["non_stroking_color"] == labels.GREY for i in used),
        "unverified connector characters",
    )
    return len(used)


def witness(folder):
    import eagle_compact as compact
    import pdfplumber

    source, board, pdf = (
        sheet.read(folder / (robo.NAME + ext)) for ext in (".sch", ".brd", ".pdf")
    )
    require(
        (sha(source), sha(board), sha(pdf)) == (*robo.PAIR, robo.PDF),
        "wrong connector publication",
    )
    scheme = sheet.ET.fromstring(source).find("drawing/schematic")
    inputs = fields(scheme)
    _board(
        inputs,
        sheet.index(
            sheet.ET.fromstring(board).findall("drawing/board/elements/element")
        ),
    )
    with pdfplumber.open(io.BytesIO(pdf)) as book:
        require(len(book.pages) == 4, "incomplete publication")
        glyphs = _read(inputs, scheme.find("sheets/sheet"), book.pages[0])
    return {"connector_glyphs": glyphs, "pads": compact.witness(folder)}


def _texts(space):
    return [
        t
        for t in space.query("TEXT")
        if t.dxf.text.casefold() in {s.casefold() for s in ("USB", "ISP", USB, ISP)}
    ]


def _require_text(item, word, anchor, *, vertical=False, center=False, native=False):
    labels.display._visible(item)
    d = item.dxf
    require(
        d.text == word
        and d.layer == "REF"
        and d.style.casefold() == "standard"
        and abs(d.height - HEIGHT) < 1e-8
        and abs(d.width - 0.81) < 1e-8
        and d.rotation == 90 * int(vertical)
        and d.halign == int(center)
        and not d.valign
        and d.oblique == d.thickness == d.text_generation_flag == 0,
        "modified connector text",
    )
    x, y = anchor
    if center:
        require(
            word == USB
            and vertical
            and d.hasattr("align_point")
            and math.dist(d.align_point, (x, y, 0)) < 1e-7,
            "misplaced connector center",
        )
        if native:
            # First isolated TXT.SHX readback, 68 half-advance units.
            y -= 68 * HEIGHT * 0.81 / 12
    else:
        require(not d.hasattr("align_point"), "unexpected connector alignment")
    require(math.dist(d.insert, (x, y, 0)) < 1e-7, "misplaced connector insertion")


def _names(items, inputs):
    for name, (_, _, _, (x, y), _) in zip(("USB", "ISP"), inputs, strict=True):
        (label,) = [e for e in items if e.dxf.text == name and not e.dxf.rotation]
        _require_text(label, name, (x, y - HEIGHT))


def update(space, inputs):
    from ezdxf.enums import TextEntityAlignment as Align

    items = _texts(space)
    require(len(items) == 3, "different initial connector inventory")
    _names(items, inputs)
    (old,) = [t for t in items if t.dxf.rotation]
    _require_text(old, "USB", inputs[0][4], vertical=True)
    old.dxf.text = inputs[0][0]
    old.set_placement(inputs[0][4], align=Align.CENTER)
    space.add_text(
        inputs[1][0],
        dxfattribs={
            "insert": inputs[1][4],
            "height": HEIGHT,
            "width": 0.81,
            "layer": "REF",
        },
    )


def _draw(space, page, *, scheme, prior, halfturn):
    import eagle_compact as compact

    prior(space, page)
    update(space, fields(scheme))
    compact.draw(space, scheme)
    if halfturn:
        import eagle_halfturn

        eagle_halfturn.update(space, scheme)


def settings(raw, *, halfturn=False):
    require(sha(raw) in (robo.PAIR[0], labels.DC), "unknown connector edition")
    scheme = sheet.ET.fromstring(raw).find("drawing/schematic")
    options = labels.settings(raw)
    options["flag_drawer"] = partial(
        _draw, scheme=scheme, prior=options["flag_drawer"], halfturn=halfturn
    )
    return options


def validate(space, inputs, *, native):
    items = _texts(space)
    require(len(items) == 4, "different connector inventory")
    _names(items, inputs)
    for vertical, (word, _, _, _, point) in zip((True, False), inputs, strict=True):
        (item,) = [e for e in items if e.dxf.text == word]
        _require_text(
            item, word, point, vertical=vertical, center=vertical, native=native
        )
    (center,) = [e for e in items if e.dxf.halign]
    return center.dxf.handle


def check(doc, raw, devices, pads, handles, *, native, halfturn=False):
    import eagle_compact as compact

    require(sha(raw) in (robo.PAIR[0], labels.DC), "unknown connector state")
    scheme = sheet.ET.fromstring(raw).find("drawing/schematic")
    space = doc.modelspace()
    require(
        len(space.query("TEXT")) == 139 and len(space) == 443, "different model space"
    )
    key = validate(space, fields(scheme), native=native)
    compact.check(doc, scheme, native=native)
    # The old reader permits only the 24 centered resistor captions. Remove
    # the independently verified additional center from an isolated view.
    view = deepcopy(doc)
    extra = view.entitydb[key]
    require(
        extra is not doc.entitydb[key] and extra.dxf.text == USB, "wrong isolated value"
    )
    view.modelspace().delete_entity(extra)
    if halfturn:
        import eagle_halfturn

        corrected = eagle_halfturn.validate(space, scheme, native=native)
        require(
            len(set(corrected)) == len(corrected) == 12, "incomplete R180 inventory"
        )
        # The older baseline reader does not recognize right-aligned REF.
        # Normalize just the checked subset in its private view.
        for handle in corrected:
            item = view.entitydb[handle]
            require(
                item is not doc.entitydb[handle] and item.dxf.halign == 2,
                "unexpected R180 alignment",
            )
            item.dxf.halign = 0
            item.dxf.discard("align_point")
    return folded.check(view, raw, devices, pads, handles, native=native)


def evidence(folder, trial, *, halfturn=False):
    inspection = folded.evidence(folder, trial)
    source = witness(folder)
    inspection.update(source)
    # The plotter separately binds the seven-character run to each sheet.
    inspection["plotted_shield_characters"] = source["pads"]["shield_glyphs"]
    if halfturn:
        import eagle_halfturn

        inspection["halfturn_source"] = eagle_halfturn.witness(folder)
    return inspection
