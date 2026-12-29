"""Project-specific projection for visual review. Native EAGLE remains the design master."""

import argparse
import json
import math
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment
from walrus_sheet import (
    ET,
    ORIGINAL,
    PREFIX,
    D,
    collect,
    index,
    inspect_sheet,
    library_index,
    read,
    reference,
    repair,
    require,
    resolve_library,
    sha,
    transform,
    xy,
)


def text(space, value, pos, size, rotation=0, align="", layer="NOTES"):
    if not value or not value.strip():
        return
    x, y = map(float, pos)
    for n, line in enumerate(value.splitlines()):
        line = line.strip()
        if not line:
            continue
        height = size * 0.82
        width = len(line) * height * 0.73
        dx = (
            -width
            if "right" in align
            else -width / 2
            if align in ("center", "top-center")
            else 0
        )
        dy = -n * size * 1.45 - (
            height if "top" in align else height / 2 if align == "center" else 0
        )
        angle = math.radians(rotation)
        pt = (
            x + dx * math.cos(angle) - dy * math.sin(angle),
            y + dx * math.sin(angle) + dy * math.cos(angle),
        )
        space.add_text(
            line,
            dxfattribs={
                "insert": pt,
                "rotation": rotation % 360,
                "height": height,
                "width": 0.81,
                "layer": layer,
            },
        )


def angle(e):
    return int(e.get("rot", "R0").split("R")[1])


def point(e, side=""):
    return tuple(map(float, xy(e, side)))


def symbol_geometry(block, symbol, variant, gate, *, supply_review=False):
    pads = {
        e.get("pin"): e.get("pad")
        for e in variant.findall("connects/connect")
        if e.get("gate") == gate
    }
    for obj in symbol:
        if obj.tag == "wire":
            start, end = point(obj, "1"), point(obj, "2")
            if obj.get("curve"):
                bulge = math.tan(math.radians(float(obj.attrib["curve"])) / 4)
                block.add_lwpolyline([(*start, bulge), (*end, 0)], format="xyb")
            else:
                block.add_line(start, end)
        elif obj.tag == "pin":
            x, y = point(obj)
            dx, dy = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[angle(obj)]
            length = {"point": 0, "short": 2.54, "middle": 5.08}[obj.attrib["length"]]
            if length:
                block.add_line((x, y), (x + dx * length, y + dy * length))
            else:
                block.add_point((x, y))
            visible = obj.get("visible", "both")
            name = obj.attrib["name"]
            if visible in ("both", "pin"):
                text(
                    block,
                    name,
                    (x + dx * (length + 0.7), y + dy * (length + 0.7)),
                    1.15,
                    90 if dy else 0,
                    "right" if dx + dy < 0 else "",
                    layer="PINS",
                )
            if visible in ("both", "pad") and name in pads:
                text(
                    block,
                    pads[name],
                    (
                        x + dx * length / 2 + abs(dy) * 0.35,
                        y + dy * length / 2 + abs(dx) * 0.35,
                    ),
                    0.93,
                    90 if dy else 0,
                    layer="PINS",
                )
        elif obj.tag == "circle":
            block.add_circle(point(obj), float(obj.attrib["radius"]))
        elif obj.tag == "rectangle":
            x, y = point(obj, "1")
            a, b = point(obj, "2")
            corners = [(x, y), (a, y), (x, b), (a, b)]
            # A half turn about the center preserves an axis-aligned filled area.
            if supply_review and obj.get("rot", "R0") not in ("R0", "R180"):
                require(obj.get("rot") == "R90", "unsupported rotated fill")
                # EAGLE rotates a rectangle around its own center, in symbol
                # coordinates. The block reference applies its transform later.
                cx, cy = (x + a) / 2, (y + b) / 2
                corners = [(cx - (v - cy), cy + (u - cx)) for u, v in corners]
            block.add_solid(corners)
        elif obj.tag == "polygon":
            vertices = [
                (*point(v), math.tan(math.radians(float(v.get("curve", "0"))) / 4))
                for v in obj.findall("vertex")
            ]
            block.add_lwpolyline(vertices, format="xyb", close=True)
        elif obj.tag == "frame":
            x, y = point(obj, "1")
            a, b = point(obj, "2")
            block.add_lwpolyline([(x, y), (x, b), (a, b), (a, y)], close=True)
        elif obj.tag == "text" and not obj.text.startswith(">"):
            text(
                block,
                obj.text,
                point(obj),
                float(obj.attrib["size"]),
                angle(obj),
                obj.get("align", ""),
            )
        else:
            require(obj.tag in ("text", "description"), "unsupported symbol")


def upright_text(block, rotation, sign):
    """Make block lettering read left to right or bottom to top after INSERT."""
    for label in block.query("TEXT"):
        angle_local = label.dxf.rotation
        angle_world = (
            rotation + (180 - angle_local if sign < 0 else angle_local)
        ) % 360
        backwards = angle_world in (180, 270)
        upside_down = backwards != (sign < 0)
        if not backwards and not upside_down:
            continue
        # Reflect the glyphs around their own centers. Keep TEXT inside its block.
        height = label.dxf.height
        half = len(label.dxf.text) * height * 0.73 / 2
        turn = math.radians(angle_local)
        center = label.dxf.insert + (
            half * math.cos(turn) - height / 2 * math.sin(turn),
            half * math.sin(turn) + height / 2 * math.cos(turn),
            0,
        )
        label.set_placement(center, align=TextEntityAlignment.MIDDLE_CENTER)
        label.dxf.text_generation_flag = (2 if backwards else 0) | (
            4 if upside_down else 0
        )


def net_label(space, label, name, *, supply_review=False):
    """Keep a mirrored horizontal flag on the same side of its wire tip."""
    mirrored = "M" in label.get("rot", "")
    right_aligned = (angle(label) == 180) != mirrored
    x, y = point(label)
    offset = 0.5 if label.get("xref") == "yes" else 0
    if supply_review:
        require(
            label.get("rot", "R0") in ("R0", "R90", "R180"), "unexpected label rotation"
        )
        if angle(label) == 90:
            text(
                space,
                name,
                (x, y + offset),
                float(label.attrib["size"]),
                90,
                layer="NET",
            )
            return
    text(
        space,
        name,
        (x - offset if right_aligned else x + offset, y),
        float(label.attrib["size"]),
        0,
        "right" if right_aligned else "",
        "NET",
    )


def display_overrides(inst, symbol):
    """Only a repeated, identical, visible instance NAME may be drawn once."""
    attrs = inst.findall("attribute")
    names = [e for e in attrs if e.get("name") == "NAME"]
    if len(names) == 2:
        a, b = names
        require(
            inst.get("smashed") == "yes"
            and a.attrib == b.attrib
            and set(a.attrib) == {"name", "x", "y", "size", "layer", "font", "rot"}
            and a.get("layer") == "95"
            and a.get("font") == "vector"
            and a.get("rot") in {"R0", "R90", "R180", "R270"}
            and not len(a)
            and not len(b)
            and not a.text
            and not b.text
            and not (a.tail or "").strip()
            and not (b.tail or "").strip()
            and sum(t.text == ">NAME" for t in symbol.findall("text")) == 1
            and all(math.isfinite(float(a.get(k))) for k in ("x", "y", "size"))
            and float(a.get("size")) > 0,
            "conflicting NAME overrides",
        )
        attrs.remove(b)
    return index(attrs)


def project(
    data,
    devices,
    pads,
    path,
    *,
    drawing_name=PREFIX,
    supply_review=False,
    upright_captions=False,
    flag_drawer=None,
    center_names=False,
):
    doc, mapping = _build_drawing(
        data,
        devices,
        pads,
        drawing_name=drawing_name,
        supply_review=supply_review,
        upright_captions=upright_captions,
        flag_drawer=flag_drawer,
        center_names=center_names,
    )
    doc.saveas(path)
    return mapping


def _build_drawing(
    data,
    devices,
    pads,
    *,
    drawing_name=PREFIX,
    supply_review=False,
    upright_captions=False,
    flag_drawer=None,
    center_names=False,
):
    """Construct a new isolated document without touching a path or a CAD host."""
    sch = ET.fromstring(data).find("drawing/schematic")
    wires, _, _ = collect(sch, devices, pads)
    page = sch.find("sheets/sheet")
    doc = ezdxf.new("R2018", units=4)
    doc.set_modelspace_vport(height=230, center=(139.7, 107.95))
    for name, color, weight in [
        ("WIRE", 4, 25),
        ("DEVICE", 7, 18),
        ("PINS", 7, 13),
        ("REF", 2, 18),
        ("NOTES", 7, 13),
        ("NET", 3, 15),
    ]:
        doc.layers.new(name, dxfattribs={"color": color, "lineweight": weight})
    ms = doc.modelspace()
    libs = library_index(sch)
    parts = index(sch.findall("parts/part"))
    for i, inst in enumerate(page.findall("instances/instance")):
        name, gate = inst.attrib["part"], inst.attrib["gate"]
        p = parts[name]
        lib = resolve_library(libs, p)
        model = index(lib.findall("devicesets/deviceset"))[p.attrib["deviceset"]]
        variant = index(model.findall("devices/device"))[p.attrib["device"]]
        symbol = index(lib.findall("symbols/symbol"))[
            index(model.findall("gates/gate"))[gate].attrib["symbol"]
        ]
        block = doc.blocks.new("SYMBOL_" + str(i + 1))
        symbol_geometry(block, symbol, variant, gate, supply_review=supply_review)
        sign = -1 if "M" in inst.get("rot", "") else 1
        ref = ms.add_blockref(
            block.name,
            point(inst),
            dxfattribs={
                "layer": "DEVICE",
                "rotation": (angle(inst) * sign) % 360,
                "xscale": sign,
            },
        )
        upright_text(block, ref.dxf.rotation, sign)
        ref.add_attrib(
            "REF",
            name,
            point(inst),
            dxfattribs={"height": 1, "flags": 1, "layer": "REF"},
        )
        values = {e.get("name"): e.get("value") for e in p.findall("attribute")}
        values.update(
            NAME=name,
            VALUE=p.get("value") or p.get("deviceset"),
            SHEET="1/1",
            DRAWING_NAME=drawing_name,
            LAST_DATE_TIME="CAD REVIEW",
        )
        overrides = display_overrides(inst, symbol)
        for label in symbol.findall("text"):
            if not label.text.startswith(">"):
                continue
            key = label.text[1:]
            attr = overrides.get(key)
            if attr is None and inst.get("smashed") == "yes":
                continue
            if attr is not None:
                pos, turn = xy(attr), angle(attr)
                if attr.get("display") == "off":
                    continue
            else:
                pos = transform(inst, xy(label))
                turn = angle(label) + angle(inst)
                attr = label
            value = values.get(key)
            if key == "VALUE" and name not in devices:
                value = p.get("deviceset")
            if turn % 360 in (180, 270):
                turn = (turn + 180) % 360
                align = "right"
            else:
                align = attr.get("align", "")
            if center_names and align == "bottom-center" and key == "NAME":
                # Preserve the baseline anchor. The CAD text engine resolves
                # the actual SHX advance when it reads the centered entity.
                from ezdxf.enums import TextEntityAlignment

                require(turn in (0, 90) and value == name, "unexpected centered name")
                item = ms.add_text(
                    value,
                    dxfattribs={
                        "layer": "REF",
                        "height": float(attr.attrib["size"]) * 0.82,
                        "rotation": turn,
                        "width": 0.81,
                    },
                )
                item.set_placement(
                    tuple(map(float, pos)), align=TextEntityAlignment.CENTER
                )
            else:
                text(
                    ms, value, pos, float(attr.get("size", "1.27")), turn, align, "REF"
                )
    for obj in page.findall("plain/wire"):
        start, end = point(obj, "1"), point(obj, "2")
        if obj.get("curve"):
            bulge = math.tan(math.radians(float(obj.attrib["curve"])) / 4)
            ms.add_lwpolyline(
                [(*start, bulge), (*end, 0)],
                format="xyb",
                dxfattribs={"layer": "NOTES"},
            )
        else:
            ms.add_line(start, end, dxfattribs={"layer": "NOTES"})
    for obj in page.findall("plain/text"):
        if (
            upright_captions
            and obj.get("layer") == "97"
            and obj.get("align") == "center-left"
        ):
            # A non-spinning half turn swaps the anchor side. Do not inherit a
            # reversed baseline or replace a source string with publication text.
            require(
                obj.get("rot", "R0") in ("R0", "R180"), "unsupported caption transform"
            )
            align = (
                TextEntityAlignment.MIDDLE_RIGHT
                if obj.get("rot") == "R180"
                else TextEntityAlignment.MIDDLE_LEFT
            )
            item = ms.add_text(
                obj.text,
                dxfattribs={
                    "layer": "NOTES",
                    "width": 0.81,
                    "height": float(obj.attrib["size"]) * 0.82,
                },
            )
            item.set_placement(point(obj), align=align)
            continue
        text(
            ms,
            obj.text,
            point(obj),
            float(obj.get("size")),
            angle(obj),
            obj.get("align", ""),
        )
    if flag_drawer is not None:
        flag_drawer(ms, page)
    for net in page.findall("nets/net"):
        if flag_drawer is None:
            for label in net.findall("segment/label"):
                net_label(ms, label, net.get("name"), supply_review=supply_review)
        for mark in net.findall("segment/junction"):
            ms.add_circle(point(mark), 0.4, dxfattribs={"layer": "NET"})
    mapping = []
    for a, b in wires:
        e = ms.add_line(
            tuple(map(float, a)), tuple(map(float, b)), dxfattribs={"layer": "WIRE"}
        )
        mapping.append(e.dxf.handle)
    return doc, mapping


def verify_copy(projection, saved, schematic, devices, pads):
    """Match every wire on the reopened native sheet to a checked EAGLE version."""
    dwg = saved / "result.dwg"
    receipt = json.loads((saved / "dwg-read/receipt.json").read_bytes())
    database = saved / "dwg-read/database.dxf"
    require(receipt["source"] == sha(dwg.read_bytes()), "wrong DWG")
    require(receipt["dxf"] == sha(database.read_bytes()), "stale readback")
    reopened = ezdxf.readfile(database)
    handles = json.loads((projection / "wire-order.json").read_bytes())
    require(len(handles) == len(set(handles)) == 133, "incomplete wire inventory")
    ms = reopened.modelspace()
    wires = ms.query('LINE[layer=="WIRE"]')
    require({e.dxf.handle for e in wires} == set(handles), "wire handles changed")
    require(len(ms.query("INSERT")) == 62, "unexpected instance count")
    require(len(ms.query('CIRCLE[layer=="NET"]')) == 10, "unexpected junction count")
    proof, expected, _, _ = inspect_sheet(schematic, devices, pads)
    for handle, pair in zip(handles, expected, strict=True):
        entity = reopened.entitydb[handle].dxf
        for p, coord in zip((entity.start, entity.end), pair, strict=True):
            require(tuple(p) == (*map(float, coord), 0), "different wire geometry")
    print(
        "matched 133 conductors to EAGLE version with", proof["matched_pairs"], "pairs"
    )
    return receipt


def bind_copy(projection, saved, damaged, devices, pads):
    """Bind the DXF plan only to its own exported and independently reopened native copy."""
    raw = (projection / "before.dxf").read_bytes()
    plan = json.loads((projection / "edits.json").read_bytes())
    require(sha(raw) == plan["sha256"], "changed projection")
    require((saved / "source.dxf").read_bytes() == raw, "different DXF export")
    receipt = verify_copy(projection, saved, damaged, devices, pads)
    plan["sha256"] = receipt["source"]
    with (projection / "dwg-edits.json").open("x", encoding="utf8") as stream:
        json.dump(plan, stream, indent=2)


def run(folder, trial, output, saved=None, check=None, version=None):
    devices, pads = reference(folder)
    damaged = read(trial / "before.sch")
    require(
        sha(damaged)
        == "a14e555e0cd8885e71dc02e295d24f980ea33396387c4ee569430fae8910bf59",
        "unexpected test snapshot",
    )
    fixed, edits, _, _ = repair(damaged, devices, pads, D(".6"))
    require(sha(fixed) == ORIGINAL and fixed == read(trial / "fixed.sch"), "wrong case")
    original = read(folder / (PREFIX + ".sch"))
    require(original == fixed, "unexpected original")
    require(bool(check) == bool(version), "specify a copy and its EAGLE state")
    if check:
        verify_copy(
            output, check, fixed if version == "fixed" else damaged, devices, pads
        )
        return
    if saved:
        require(
            json.loads((output / "edits.json").read_bytes())["edits"]
            == plans_for(
                damaged,
                devices,
                pads,
                edits,
                json.loads((output / "wire-order.json").read_bytes()),
            ),
            "plan mismatch",
        )
        bind_copy(output, saved, damaged, devices, pads)
        return
    output.mkdir(parents=True, exist_ok=False)
    dxf = output / "before.dxf"
    handles = project(damaged, devices, pads, dxf)
    plans = plans_for(damaged, devices, pads, edits, handles)
    report = {"sha256": sha(dxf.read_bytes()), "edits": plans}
    (output / "edits.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    (output / "wire-order.json").write_text(json.dumps(handles), encoding="utf8")


def plans_for(damaged, devices, pads, edits, handles):
    wires = collect(ET.fromstring(damaged).find("drawing/schematic"), devices, pads)[0]
    plans = []
    for i, (key, _, new) in edits.items():
        expected = [[float(x), float(y), 0] for x, y in wires[i]]
        point = expected[int(key[1]) - 1].copy()
        point["xy".index(key[0])] = float(new)
        plans.append(
            {
                "handle": handles[i],
                "expected": expected,
                "endpoint": {"start" if key[1] == "1" else "end": point},
            }
        )
    return plans


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "trial", "new_directory"):
        parser.add_argument(name, type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--bind-copy", type=Path)
    action.add_argument("--check-copy", type=Path)
    parser.add_argument("--version", choices=("before", "fixed", "restored"))
    args = parser.parse_args()
    run(
        args.source,
        args.trial,
        args.new_directory,
        args.bind_copy,
        args.check_copy,
        args.version,
    )
