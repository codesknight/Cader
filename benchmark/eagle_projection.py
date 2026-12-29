"""Bind public engineering replays to new CAD copies. Never write a source DWG."""

import argparse
import json
from collections import Counter
from itertools import combinations
from math import isclose, isfinite
from pathlib import Path

import eagle_backpack as backpack
import eagle_blind as blind
import eagle_branches as branches
import eagle_centered as centered
import eagle_connectors as connectors
import eagle_fanout as fanout
import eagle_folded as folded
import eagle_four_arm as crosses
import eagle_holdout as boards
import eagle_lands as lands
import eagle_multi as multi
import eagle_net_flags as flags
import eagle_offset_labels as offsets
import eagle_p369 as watterott
import eagle_p370 as supply
import eagle_p372 as mic
import eagle_p377 as dual
import eagle_published as published
import eagle_switch as switch
import eagle_switch_labels as switch_labels
import eagle_switch_layout as layout
import ezdxf
import walrus_cad as cad
import walrus_sheet as sheet
from eagle_symbols import verify_contours
from walrus_sheet import require, sha

SWITCHES = {switch.KEY: switch, layout.KEY: layout}
SWITCH_TITLES = {switch.TITLE: switch_labels, layout.TITLE: layout}

# Known recoverable four-gap examples. See README for selection criteria.
EXAMPLES = {
    "tmp102": (
        [[0, "x2"], [1, "y1"], [7, "x2"], [8, "y1"]],
        "5887b05abb0a3270bb691b70eb8ff60a3c6477bc625f454ce8a0ed0afdebc4b0",
    ),
    "bme680": (
        [[0, "y2"], [1, "x1"], [14, "y2"], [15, "x1"]],
        "433070f90baa66712c1bc3d3e16feb6b7981cc8ac0f1ec12f67d8495d937d5b4",
    ),
    "bme680-joint": (
        [[54, "x2"], [55, "x2"], [56, "y1"], [57, "y1"]],
        "72b407737e41b9459647a6361e8ab2c7fa08799a03370fd03cb93e741398a599",
    ),
    "tmp117": (
        [[28, "x1"], [29, "y1"], [35, "x1"], [36, "y1"]],
        "5f6a241a625e3a06c0f9accc16a3fc1b11772519c8ddb05bde623b0ec67ffbc4",
    ),
    "q280": (
        [[32, "x1"], [33, "y1"], [44, "x1"], [46, "y2"]],
        "963a729bd4d6d06da0f0f2d6670dd56b7e9d0f5fcf48ff8101e0f6eea5e4ae19",
    ),
}


# Original zero-based batch positions, with gaps for both rejected sources.
P365_EXAMPLES = {
    "p365-1": (
        "probe/Adafruit_MAX31855 v2",
        "ac52ec9d50dcf1c3b2f6807260d32575b7801666686de555065fa0203671ede3",
    ),
    "p365-2": (
        "sensor/Adafruit SHT31 Breakout",
        "4c2dd09b64097e4d6289f5b278cd43fa0accc35d66198d0bdb4ef190e03c0947",
    ),
    "p365-3": (
        "sensor/Adafruit SHT31-D STEMMA QT Breakout",
        "26561011f36cf5077a1e2082778ddcd5b1a52751cd8716cffa0eafcae4d8a246",
    ),
    "p365-5": (
        "temperature/Adafruit MCP9808 STEMMA QT",
        "9af135bfff1b5bc34fc1801ab2a52790f47609da073f2d57906d1248b6f6c74d",
    ),
}


P366_EXAMPLES = {
    "p366-6": (
        "Adafruit-BNO055-Breakout-PCB/Adafruit BNO055 STEMMA QT",
        [(20, 1), (21, 0), (23, 1), (25, 1)],
        "b8648a6cea3a99553721eafe5f06124bc0a89d35993ad0b594e7cec1a47e64c0",
    ),
    "p366-7": (
        "Adafruit-BNO055-Breakout-PCB/Adafruit BNO055",
        [(15, 1), (16, 0), (18, 1), (20, 1)],
        "03ef88f4e72ced3f175c582c6667ad99a3569e1952cccf8f453f4ea36a9f949d",
    ),
    "p366-8": (
        "Adafruit-BNO055-Breakout-PCB/Adafruit BNO055",
        [(72, 1), (73, 0), (74, 1), (75, 1)],
        "acd45b82abde3ed30b30b2bda735f73a099e18b1854fc81ad5dbcc486573b392",
    ),
}


# Derived stars only. Both XML snapshots are pinned separately from the input pair.
P369_EXAMPLES = {
    "p369-9": (
        "Level-Shifter/Level-Shifter-74244_v10",
        "1c864293d705475223eb7188d1f470db5a94368f9e00924ae1c7d8f800c9563b",
        "d7ae09959a36fdac74087314ce6fa04c9db3349d8c56cab6993584031027d7ad",
    ),
    "p369-10": (
        "SilentStepStick/StepStick-Tester_v10",
        "0dea2758dbdf9e11a5ded89f6ec6e58cbdb173245925d55234d873d650c98d65",
        "e956794bd394e3a8398525edf47a89e9995549c44d44da1e79db26a95010094f",
    ),
}


def _derived_star(folder, key):
    name, damaged, clean = P369_EXAMPLES[key]
    cases = {name: watterott.P369[name]}
    _, source, board = next(boards._frozen_inputs(folder, cases))
    lands.audit(source, board)
    devices, pads, _ = boards._inventory(source, board)
    require(
        not any(
            boards.compare_prediction(boards.predict(source), devices, pads).values()
        ),
        "reference disagreement",
    )
    proof = sheet.inspect_sheet(source, devices, pads)[0]
    require(
        not any(proof[k] for k in ("faults", "missing", "unexpected")),
        "invalid original schematic",
    )
    sample = crosses.isolated_fixture(source, devices, pads)
    require(sample and sha(sample[0]) == clean, "different derived schematic")
    trial = crosses.four_gap_trial(*sample, [(i, 1) for i in range(4)])
    bad, fixed, selected, netlist, edits, before, after = trial
    require(
        sha(bad) == damaged
        and sha(fixed) == clean
        and len(selected) == len(netlist) == len(edits) == 4
        and len(before["missing"]) == after["matched_pairs"] == 6,
        "different derived trial",
    )
    return trial


def first_same_net(options):
    """First lexical net with two distinct wires, preserving XML order within it."""
    for _, group in sorted(options.items()):
        for a, b in combinations(group, 2):
            if a[0] != b[0]:
                return dict((a, b))
    raise ValueError("no same-net pair")


def replay(folder, key):
    if key in SWITCHES:
        return SWITCHES[key].replay(folder)
    if key == backpack.KEY:
        return backpack.replay(folder)
    if key in connectors.EDITIONS:
        connectors.witness(folder)
        if key == connectors.TURN_KEY:
            import eagle_halfturn

            eagle_halfturn.witness(folder)
        return folded.replay(folder)
    if key == folded.KEY:
        return folded.replay(folder)
    if key in offsets.EXAMPLES:
        return offsets.replay(folder)
    if key in flags.EXAMPLES:
        return flags.replay(folder, key)
    if key in published.EXAMPLES:
        published.witness(folder)
        return blind.replay(folder, "p378-20")
    if key in blind.EXAMPLES:
        return blind.replay(folder, key)
    if key in dual.EXAMPLES:
        return dual.replay(folder, key)
    if key in branches.EXAMPLES:
        return branches.replay(folder, key)
    if key in mic.EXAMPLES:
        return mic.replay(folder, key)
    if key in fanout.EXAMPLES:
        return fanout.replay(folder, key)
    if key in supply.P370_EXAMPLES:
        return supply.replay(folder, key)
    if key in P369_EXAMPLES:
        return _derived_star(folder, key)
    if key in multi.P367_EXAMPLES:
        return multi.replay(folder, key)
    if key in P366_EXAMPLES:
        name, arms, expected = P366_EXAMPLES[key]
        _, source, devices, pads, _ = next(
            boards.inputs(folder, {name: crosses.P366[name]})
        )
        trial = crosses.four_gap_trial(source, devices, pads, arms)
        require(sha(trial[0]) == expected, "different four-arm snapshot")
        return trial
    if key in P365_EXAMPLES:
        name, expected = P365_EXAMPLES[key]
        cases = {name: boards.P365[name]}
    else:
        board = key.removesuffix("-joint")
        (name,) = [n for n in boards.SPARKFUN if n.split("/")[0] == board]
        cases = {name: boards.SPARKFUN[name]}
    _, source, devices, pads, _ = next(boards.inputs(folder, cases))
    options = sheet.shortfalls(source, devices, pads)
    if key in P365_EXAMPLES:
        injected = first_same_net(options)
    else:
        choices, expected = EXAMPLES[key]
        lookup = {(i, edit[0]): edit for group in options.values() for i, edit in group}
        injected = {i: lookup[i, axis] for i, axis in choices}
    damaged = sheet.patch(source, injected)
    require(sha(damaged) == expected, "different input snapshot")
    fixed, edits, before, after = sheet.repair(damaged, devices, pads, sheet.D("0.6"))
    require(
        fixed == source
        and edits == {i: (axis, new, old) for i, (axis, old, new) in injected.items()},
        "recovery mismatch",
    )
    return damaged, fixed, devices, pads, edits, before, after


def near(a, b):
    return len(a) == len(b) and all(
        isclose(x, y, rel_tol=0, abs_tol=1e-8) for x, y in zip(a, b, strict=True)
    )


def xyz(node):
    return (*cad.point(node), 0.0)


def _verify_repeated_name(space, inst, symbol):
    if len(inst.findall("attribute[@name='NAME']")) < 2:
        return
    name = inst.attrib["part"]
    override = cad.display_overrides(inst, symbol)["NAME"]
    labels = [e for e in space.query('TEXT[layer=="REF"]') if e.dxf.text == name]
    require(len(labels) == 1, "expected one visible instance name")
    rendered = labels[0].dxf
    x, y = cad.point(override)
    height = float(override.get("size")) * 0.82
    rotation = cad.angle(override)
    width = len(name) * height * 0.73
    if rotation == 180:
        x -= width
    if rotation == 270:
        y -= width
    _visible_ref(space, rendered, x, y, height, rotation, "repeated instance name")


def _visible_ref(space, rendered, x, y, height, rotation, label):
    # A matching insertion point does not guarantee either a visible label
    # or its placement. Only accept the baseline-left TEXT emitted for NAME.
    require("REF" in space.doc.layers, "missing " + label + " layer")
    layer = space.doc.layers.get("REF")
    require(
        not layer.is_off() and not layer.is_frozen() and layer.dxf.plot == 1,
        "hidden or nonprinting " + label + " layer",
    )
    require(
        rendered.style.casefold() == "standard" and rendered.style in space.doc.styles,
        "unexpected " + label + " style",
    )
    style = space.doc.styles.get(rendered.style).dxf
    require(
        style.font.casefold() == "txt"
        and not style.bigfont
        and not style.flags
        and not style.generation_flags
        and style.oblique == style.height == 0
        and style.width == 1,
        "modified " + label + " style",
    )
    require(
        near(rendered.insert, (x, y, 0))
        and near((rendered.height, rendered.width), (height, 0.81))
        and isclose((rendered.rotation - rotation % 180 + 180) % 360, 180, abs_tol=1e-8)
        and rendered.halign == rendered.valign == 0
        and tuple(rendered.extrusion) == (0, 0, 1)
        and rendered.oblique == rendered.thickness == 0
        and rendered.color == 256
        and not rendered.hasattr("true_color")
        and not rendered.hasattr("transparency")
        and not rendered.invisible
        and not rendered.text_generation_flag,
        label + " mismatch",
    )


def mic_title(key):
    if key in SWITCHES:
        return SWITCHES[key].TITLE
    if key in connectors.EDITIONS:
        return connectors.EDITIONS[key]
    if key == folded.KEY:
        return folded.TITLE
    if key in offsets.EXAMPLES:
        return offsets.TITLE
    if key in flags.EXAMPLES:
        return flags.TITLES[key]
    if key in published.EXAMPLES:
        return "P3.79"
    if key in blind.EXAMPLES:
        return "P3.78"
    if key in dual.EXAMPLES:
        return "P3.77"
    if key in branches.EXAMPLES:
        return "P3.75"
    if key in mic.EXAMPLES and mic.EXAMPLES[key] in branches.EXAMPLES.values():
        return "P3.72"
    return None


def _verify_mic_title(space, title):
    # Both frozen Mic sheets use the same unrotated DRAWING_NAME field.
    # After repair their XML is identical to the corresponding P3.72 sheet.
    x, y = 217.17, 15.24
    # The XBee frame uses the same origin with a smaller title field.
    size, label = (1.778, "XBee") if title == "P3.77" else (2.032, "Mic")
    if title in ("P3.78", "P3.79"):
        label = "Wattuino"
    if title == offsets.TITLE:
        label = "RedFly"
    if title in flags.TITLES.values():
        size, label = 1.27, "Bee"
    if title in (flags.TITLES["p383-26"], flags.TITLES["p384-28"]):
        size, label = 1.27, "CAM"
    if title in (flags.TITLES["p383-27"], flags.TITLES["p384-29"]):
        size, label = 1.778, "CAM"
    if title in (folded.TITLE, *connectors.EDITIONS.values()):
        size, label = 1.778, "Robo-Badge"
    if title in SWITCH_TITLES:
        x, y, size, label = 162.814, 17.78, 2.7432, "5-way switch"
    titles = [
        t.dxf
        for t in space.query("TEXT")
        if t.dxf.text
        in (
            "P3.72",
            "P3.75",
            "P3.77",
            "P3.78",
            "P3.79",
            offsets.TITLE,
            folded.TITLE,
            *connectors.EDITIONS.values(),
            *SWITCH_TITLES,
            *flags.TITLES.values(),
        )
        or near(t.dxf.insert, (x, y, 0))
    ]
    require(
        len(titles) == 1 and titles[0].text == title and titles[0].layer == "REF",
        f"wrong {label} drawing title",
    )
    _visible_ref(space, titles[0], x, y, size * 0.82, 0, f"{label} drawing title")


def verify_geometry(
    doc,
    schematic,
    devices,
    pads,
    handles,
    *,
    supply_review=False,
    title=None,
    native=False,
):
    """Recompute expected records from XML, without trusting any sidecar counts."""
    scheme = sheet.ET.fromstring(schematic).find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    if title in (folded.TITLE, *connectors.EDITIONS.values()):
        require(supply_review, "folded contours required")
        supply.check_layers(doc)
        if title == folded.TITLE:
            folded.check(doc, schematic, devices, pads, handles, native=native)
        else:
            connectors.check(
                doc,
                schematic,
                devices,
                pads,
                handles,
                native=native,
                halfturn=title == connectors.TURN_TITLE,
            )
    elif title in SWITCH_TITLES:
        require(supply_review, "switch contours required")
        supply.check_layers(doc)
        SWITCH_TITLES[title].check(
            doc, schematic, devices, pads, handles, native=native
        )
    elif title == offsets.TITLE:
        supply.check_layers(doc)
        offsets.check_display(doc.modelspace(), scheme, page, devices, pads)
    elif title in flags.TITLES.values():
        supply.check_layers(doc)
        flags.check_flags(doc.modelspace(), page)
        if title in flags.CENTERED:
            name = flags.CENTERED[title]
            require(
                sha(schematic) in (flags.cohort.P383[name][0], flags.DAMAGE[name]),
                "wrong centered edition",
            )
            centered.validate(
                doc.modelspace(),
                centered.captions(scheme, name == flags.cohort.CAM12),
                native=native,
            )
    elif supply_review:
        supply.check_display(doc, page)
    proof, expected, _, _ = sheet.inspect_sheet(schematic, devices, pads)
    ms = doc.modelspace()
    if title is not None:
        _verify_mic_title(ms, title)
    if title == "P3.79":
        published._caption_check(ms, page)
    wires = ms.query('LINE[layer=="WIRE"]')
    require(
        len(handles) == len(set(handles)) == len(expected)
        and {e.dxf.handle for e in wires} == set(handles)
        and len(ms.query('*[layer=="WIRE"]')) == len(expected),
        "wire inventory",
    )
    for handle, pair in zip(handles, expected, strict=True):
        wire = doc.entitydb[handle]
        for pt, coord in zip((wire.dxf.start, wire.dxf.end), pair, strict=True):
            require(near(pt, (*map(float, coord), 0.0)), "wire mismatch")
    dots = ms.query('CIRCLE[layer=="NET"]')
    marks = Counter(xyz(m) for m in page.findall("nets/net/segment/junction"))
    require(
        Counter(tuple(e.dxf.center) for e in dots) == marks
        and all(isclose(e.dxf.radius, 0.4) for e in dots),
        "junction mismatch",
    )
    refs = {e.dxf.name: e for e in ms.query("INSERT")}
    instances = page.findall("instances/instance")
    require(len(refs) == len(ms.query("INSERT")) == len(instances), "instance count")
    libs = sheet.library_index(scheme)
    parts = sheet.index(scheme.findall("parts/part"))
    checked = 0
    contours = 0
    for i, inst in enumerate(instances, 1):
        name = inst.attrib["part"]
        block = "SYMBOL_" + str(i)
        ref = refs.get(block)
        require(
            ref is not None
            and ref.dxf.layer == "DEVICE"
            and len(ref.attribs) == 1
            and ref.get_attrib_text("REF") == name
            and near(ref.dxf.insert, xyz(inst)),
            "device mismatch",
        )
        sign = -1 if "M" in inst.get("rot", "") else 1
        require(
            near((ref.dxf.xscale, ref.dxf.yscale, ref.dxf.zscale), (sign, 1, 1))
            and isclose(
                (ref.dxf.rotation - cad.angle(inst) * sign + 180) % 360,
                180,
                abs_tol=1e-8,
            )
            and tuple(ref.dxf.extrusion) == (0, 0, 1),
            "device transform mismatch",
        )
        part = parts[name]
        lib = sheet.resolve_library(libs, part)
        model = sheet.index(lib.findall("devicesets/deviceset"))[
            part.attrib["deviceset"]
        ]
        gate = sheet.index(model.findall("gates/gate"))[inst.attrib["gate"]]
        symbol = sheet.index(lib.findall("symbols/symbol"))[gate.attrib["symbol"]]
        contours += verify_contours(
            doc.blocks[block], symbol, supply_review=supply_review
        )
        _verify_repeated_name(ms, inst, symbol)
        matrix = ref.matrix44()
        starts = [
            matrix.transform(line.dxf.start) for line in doc.blocks[block].query("LINE")
        ]
        contacts = [
            matrix.transform(pt.dxf.location) for pt in doc.blocks[block].query("POINT")
        ]
        for pin in symbol.findall("pin"):
            position = (*map(float, sheet.transform(inst, sheet.xy(pin))), 0.0)
            anchors = contacts if pin.get("length") == "point" else starts
            require(any(near(pt, position) for pt in anchors), "pin position mismatch")
            checked += 1
    return {
        "wires": len(wires),
        "instances": len(refs),
        "pins": checked,
        "contours": contours,
        "junctions": len(dots),
        "pairs": proof["matched_pairs"],
        "missed": len(proof["missing"]),
        "extra": len(proof["unexpected"]),
    }


def _plan_point(point):
    return (
        type(point) is list
        and len(point) == 3
        and all(
            (type(v) is float and isfinite(v)) or (type(v) is int and abs(v) <= 2**53)
            for v in point
        )
        and point[2] == 0
    )


def bind_endpoints(doc, plans):
    """Check the original plan before reconciling native round-off."""
    require(type(plans) is list and plans, "empty endpoint plan")
    bound = []
    seen = set()
    for plan in plans:
        require(
            type(plan) is dict
            and plan.keys() == {"handle", "expected", "endpoint"}
            and type(plan["handle"]) is str
            and plan["handle"] not in seen
            and type(plan["expected"]) is list
            and len(plan["expected"]) == 2
            and all(_plan_point(p) for p in plan["expected"])
            and type(plan["endpoint"]) is dict
            and len(plan["endpoint"]) == 1,
            "invalid endpoint plan",
        )
        side, goal = next(iter(plan["endpoint"].items()))
        require(side in ("start", "end") and _plan_point(goal), "invalid endpoint")
        handle = plan["handle"]
        entity = doc.entitydb.get(handle)
        require(
            entity is not None
            and entity.is_alive
            and entity.dxf.handle == handle
            and entity.dxf.owner == doc.modelspace().layout_key
            and entity.dxftype() == "LINE"
            and entity.dxf.layer == "WIRE",
            "unexpected wire",
        )
        seen.add(handle)
        native = [list(entity.dxf.start), list(entity.dxf.end)]
        require(
            all(near(a, b) for a, b in zip(native, plan["expected"], strict=True)),
            "changed native endpoint",
        )
        index = 0 if side == "start" else 1
        tip = plan["expected"][index]
        axes = [i for i in range(3) if goal[i] != tip[i]]
        require(axes in ([0], [1]), "expected one axis")
        target = native[index].copy()
        target[axes[0]] = goal[axes[0]]
        require(target not in native, "unchanged or collapsed wire")
        bound.append({"handle": handle, "expected": native, "endpoint": {side: target}})
    return bound


def read_copy(saved):
    receipt = json.loads((saved / "dwg-read/receipt.json").read_bytes())
    database = saved / "dwg-read/database.dxf"
    digest = sha((saved / "result.dwg").read_bytes())
    require(
        receipt["source"] == digest and receipt["dxf"] == sha(database.read_bytes()),
        "stale copy",
    )
    return ezdxf.readfile(database), digest


def run(folder, key, output, *, bind=None, check=None, version=None):
    require(bool(check) == bool(version) and not (check and bind), "invalid check mode")
    damaged, fixed, devices, pads, edits, before, after = replay(folder, key)
    source = output / "before.dxf"
    mapping = output / "wire-order.json"
    paired = key in (backpack.KEY, *SWITCHES, folded.KEY, *connectors.EDITIONS) or any(
        key in m.EXAMPLES
        for m in (fanout, mic, branches, dual, blind, published, flags, offsets)
    )
    experimental = key in supply.P370_EXAMPLES or paired
    review_title = mic_title(key)
    summary = output / "summary.json"

    def metadata():
        return json.dumps(
            {
                "source": sha(source.read_bytes()),
                "damaged": sha(damaged),
                "fixed": sha(fixed),
                "before": before,
                "after": after,
            },
            indent=2,
        )

    if not check and not bind:
        output.mkdir(parents=True, exist_ok=False)
        title = "P3.65" if key in P365_EXAMPLES else key.upper() + " - REVIEW"
        if key in P366_EXAMPLES:
            title = "P3.66"
        if key in multi.P367_EXAMPLES:
            title = "P3.67"
        if key in P369_EXAMPLES:
            title = "P3.69"
        if experimental:
            title = "P3.71" if paired else "P3.70"
        if key == backpack.KEY:
            title = backpack.TITLE
        if key in mic.EXAMPLES:
            title = "P3.72"
        if review_title:
            title = review_title
        settings = {"drawing_name": title, "supply_review": experimental}
        if key in SWITCHES:
            settings["flag_drawer"] = SWITCH_TITLES[review_title].draw
        if key in published.EXAMPLES:
            settings["upright_captions"] = True
        if key in flags.EXAMPLES:
            settings["flag_drawer"] = flags.draw
            if review_title in flags.CENTERED:
                centered.witness(folder, flags.EXAMPLES[key])
                settings["center_names"] = True
        if key in offsets.EXAMPLES:
            settings["flag_drawer"] = offsets.draw
        if key in connectors.EDITIONS:
            settings.update(
                connectors.settings(damaged, halfturn=key == connectors.TURN_KEY)
            )
        if key == folded.KEY:
            settings.update(folded.labels.settings(damaged))
        handles = cad.project(damaged, devices, pads, source, **settings)
        counts = verify_geometry(
            ezdxf.readfile(source),
            damaged,
            devices,
            pads,
            handles,
            supply_review=experimental,
            title=review_title,
        )
        if (
            key in P365_EXAMPLES
            or key in P366_EXAMPLES
            or key in multi.P367_EXAMPLES
            or key in P369_EXAMPLES
            or experimental
        ):
            clean = output / "clean.dxf"
            require(
                cad.project(fixed, devices, pads, clean, **settings) == handles,
                "different clean wire order",
            )
            verify_geometry(
                ezdxf.readfile(clean),
                fixed,
                devices,
                pads,
                handles,
                supply_review=experimental,
                title=review_title,
            )
        mapping.write_text(json.dumps(handles), encoding="utf8")
        summary.write_text(metadata(), encoding="utf8")
    else:
        handles = json.loads(mapping.read_bytes())
        if experimental:
            require(
                json.loads(summary.read_bytes()) == json.loads(metadata()),
                "different supply metadata",
            )
            for file, data in ((source, damaged), (output / "clean.dxf", fixed)):
                verify_geometry(
                    ezdxf.readfile(file),
                    data,
                    devices,
                    pads,
                    handles,
                    supply_review=True,
                    title=review_title,
                )
        doc, digest = read_copy(check or bind)
        state = fixed if version == "fixed" else damaged
        counts = verify_geometry(
            doc,
            state,
            devices,
            pads,
            handles,
            supply_review=experimental,
            title=review_title,
            native=True,
        )
        if bind:
            require(
                source.read_bytes() == (bind / "source.dxf").read_bytes()
                and sha(source.read_bytes())
                == json.loads(summary.read_bytes())["source"],
                "different projection",
            )
            plans = bind_endpoints(
                doc, cad.plans_for(damaged, devices, pads, edits, handles)
            )
            if key in SWITCHES:
                SWITCHES[key].check_plans(edits, handles, plans, damaged=damaged)
            elif key == backpack.KEY:
                backpack.check_plans(edits, handles, plans, damaged=damaged)
            elif paired:
                fanout.check_plans(edits, handles, plans)
            elif experimental:
                supply.check_plans(key, handles, plans)
            with (output / "dwg-edits.json").open("x", encoding="utf8") as out:
                json.dump({"sha256": digest, "edits": plans}, out, indent=2)
    print(key, version or ("bind" if bind else "project"), json.dumps(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument(
        "key",
        choices=(
            *EXAMPLES,
            *P365_EXAMPLES,
            *P366_EXAMPLES,
            *multi.P367_EXAMPLES,
            *P369_EXAMPLES,
            *supply.P370_EXAMPLES,
            *fanout.EXAMPLES,
            *mic.EXAMPLES,
            *branches.EXAMPLES,
            *dual.EXAMPLES,
            *blind.EXAMPLES,
            *published.EXAMPLES,
            *flags.EXAMPLES,
            *offsets.EXAMPLES,
            folded.KEY,
            backpack.KEY,
            *SWITCHES,
            *connectors.EDITIONS,
        ),
    )
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--bind", type=Path)
    mode.add_argument("--check", type=Path)
    parser.add_argument("--version", choices=("before", "fixed", "restored"))
    args = parser.parse_args()
    run(
        args.source,
        args.key,
        args.output,
        bind=args.bind,
        check=args.check,
        version=args.version,
    )
