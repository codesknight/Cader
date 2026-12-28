"""Audit real four-way EAGLE contacts separately from isolated board-derived fixtures."""

import argparse
import json
import xml.etree.ElementTree as ET
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import eagle_holdout as boards
import walrus_sheet as sheet
from walrus_sheet import require

# Input order from the original lock. Keep both members of the overlapping
# BMP280 family for replay, but outside the held-out project count.
P366 = {
    "Adafruit-BMP280-Breakout-PCB/Adafruit BMP280 STEMMA QT": (
        "b4f4a4beaea8bb8c213b3b7cb3859e43d0cb7a149cb11014a18f0f1bfc1de8e3",
        "298fc9dc2b29183778cda4863d27a83792e84cfe282ea07e38645042f2c15427",
    ),
    "Adafruit-BMP280-Breakout-PCB/Adafruit BMP280": (
        "76af03eeb6b1b9805baa656ed900d6f3a7d160bdcb2f5bcc7aab9898859148fa",
        "f650a378fb72d7fd2b663ca2927d57374bdb3327df3be2a07c0bd2f1d1284bc1",
    ),
    "Adafruit-BNO055-Breakout-PCB/Adafruit BNO055 STEMMA QT": (
        "656dfc3fe09ee88c0e04bc03816494d07e971745dccd528c87cda2c7ce25e71c",
        "f3beeaba3b9b8b36b72486bb36e5402a7707927164a0961747fd45bdb1ec0404",
    ),
    "Adafruit-BNO055-Breakout-PCB/Adafruit BNO055": (
        "8cd9131adb78c1a137b493672f08d3adcb1f0bfd5d062b327bec11c270560a9b",
        "52ad6a1b1521c4b4de9cc72a8d316cc08c6cd63a64ed77e590fc846be0e076ba",
    ),
    "Adafruit-LIS3MDL-PCB/Adafruit LIS3MDL": (
        "e94dd4a8167bb0fe7ac568f55d7558c211ceecad412a74f35fa6e3cc624427b8",
        "f523605d96d38dfca2605413e568af36d6d32d1b53cb8780d04d1a0aa01a6749",
    ),
    "Adafruit-LSM303AGR-PCB/Adafruit_LSM303AGR": (
        "ee5b49e3cde73fd1596dabeff17c934013b1c6f97a01f6675d17b238b02db7b8",
        "9e4e8f4c25a8cdc2f8bb6cd137884f7ac3b3fc2137ef8bc276b28c3da9d1f2a2",
    ),
    "Adafruit-LSM6DS33-LIS3MDL-PCB/Adafruit LIS3MDL + LSM6DS33": (
        "892ef977f46778b6484fd3163b13872242aa46da6d167c0a459daf7b3fdedd15",
        "7c38ae3340107fc2d1c2b26d0dc028ce1cc9aed3af3307dd81974b4e0357c812",
    ),
    "Adafruit-LSM6DS3TR-C-LIS3MDL-PCB/LIS3MDL + LSM6DS3 rev A": (
        "ba24b84692fffab5e2643d7a7a6469c7a33c0c70a3f0c258b9ca140528cecd0c",
        "ee24a927d28f4b8f32c421e1af1916290d0959ec86a1152a39fbe8a3cf98cd4c",
    ),
    "Adafruit-LSM6DS3TR-C-PCB/Adafruit_LSM6DS3": (
        "4c05b83553367f097f99aea295e414ac8c511bd1209206f387c2e4f4e3bbd499",
        "7a51838fd1cd4c5454fbd59fff928d67bd5fff31385b1db71daac461e2c5344d",
    ),
    "Adafruit-LSM6DSOX-PCB/Adafruit LSM6DSOW Rev B": (
        "358b77972a7556b381cf56a2690b27cd64616d427021a598e481969154407bab",
        "d16223ef75dc49571c2a944d615288d6b01729bc9ca44c1755056b229aa95d52",
    ),
    "Adafruit-LSM6DSOX-PCB/Adafruit_LSM6DSOX": (
        "7fe13187c92c2170aa739ca57b0ee3c0541cc95609738b708574141811c1302c",
        "42b56029ffb6dddc04ed11b2173ebecbe7d558b3489007661546e2276abea58a",
    ),
    "Adafruit-MPU6050-PCB/Adafruit MPU6050": (
        "f9d0515ad7abb345f690007beb38886ee34b8c311c03923efe23ba95c0169d0c",
        "2eca3567d03ae5cff840d511415049840be8f25184811bfd1c2ccdb69cf835c8",
    ),
}


def first_network(pads):
    nets = defaultdict(list)
    for pad, net in pads.items():
        nets[net].append(pad)
    for name, terminals in sorted(nets.items()):
        if len(terminals) == len({p[0] for p in terminals}) == 4:
            return name, sorted(terminals)
    return None


def isolated_fixture(source, devices, pads):
    """Reuse the original parts and pin mappings, deliberately change the layout."""
    choice = first_network(pads)
    if choice is None:
        return None
    name, terminals = choice
    selected = {pin[0]: devices[pin[0]] for pin in terminals}
    netlist = {pin: name for pin in terminals}
    root = ET.fromstring(source)
    scheme = root.find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    _, mappings, _ = sheet.ports(scheme, page, devices)
    parts = sheet.index(scheme.findall("parts/part"))
    libs = sheet.library_index(scheme)
    part_list = scheme.find("parts")
    part_list[:] = [parts[k] for k in selected]
    page.clear()
    instances = ET.SubElement(page, "instances")
    net = ET.SubElement(ET.SubElement(page, "nets"), "net", name=name)
    segment = ET.SubElement(net, "segment")
    ET.SubElement(segment, "junction", x="130", y="90")
    ends = [(80, 90, 180), (130, 40, 270), (180, 90, 0), (130, 140, 90)]
    for (owner, pad), (x, y, angle) in zip(terminals, ends, strict=True):
        matching = [
            key for key, links in mappings.items() if key[0] == owner and pad in links
        ]
        require(len(matching) == 1 and mappings[matching[0]] == [pad], "shared pin")
        _, gate, pin = matching[0]
        part = parts[owner]
        lib = sheet.resolve_library(libs, part)
        model = sheet.index(lib.findall("devicesets/deviceset"))[part.get("deviceset")]
        symbol = sheet.index(model.findall("gates/gate"))[gate].get("symbol")
        graphic = sheet.index(lib.findall("symbols/symbol"))[symbol]
        anchor = sheet.index(graphic.findall("pin"))[pin]
        turn = int(anchor.get("rot", "R0").removeprefix("R"))
        inst = ET.SubElement(
            instances,
            "instance",
            part=owner,
            gate=gate,
            x="0",
            y="0",
            rot=f"R{(angle - turn) % 360}",
        )
        dx, dy = sheet.transform(inst, sheet.xy(anchor))
        inst.set("x", str(x - dx))
        inst.set("y", str(y - dy))
        ET.SubElement(segment, "pinref", part=owner, gate=gate, pin=pin)
        ET.SubElement(
            segment,
            "wire",
            x1=str(x),
            y1=str(y),
            x2="130",
            y2="90",
            width="0.1524",
            layer="91",
        )
    ET.indent(root, space="")
    projected = ET.tostring(root)
    diff = boards.compare_prediction(boards.predict(projected), selected, netlist)
    require(not any(diff.values()), "projection changed terminals")
    return projected, selected, netlist


def four_gap_trial(source, devices, pads, arms):
    """Inject simultaneously and pass only the damaged XML and inventory to repair."""
    candidates = sheet.shortfalls(source, devices, pads)
    lookup = {
        (i, int(change[0][-1]) - 1): change
        for group in candidates.values()
        for i, change in group
    }
    require(len(arms) == len({i for i, _ in arms}) == 4, "expected four leads")
    require(all(tuple(arm) in lookup for arm in arms), "unavailable endpoint")
    changes = {i: lookup[i, side] for i, side in arms}
    damaged = sheet.patch(source, changes)
    fixed, edits, before, after = sheet.repair(damaged, devices, pads, Decimal("0.6"))
    inverse = {i: (key, b, a) for i, (key, a, b) in changes.items()}
    if fixed != source or edits != inverse or sheet.patch(fixed, changes) != damaged:
        raise AssertionError("incorrect recovery or rollback")
    return damaged, fixed, devices, pads, edits, before, after


def bare_crosses(snapshot):
    """Enumerate all explicit unoccupied marks with four distinct incoming rays."""
    _, wires, segments, points = snapshot
    for segment, (_, indices, _, entries, marks) in enumerate(segments):
        for center in sorted(marks - points - entries):
            arms = []
            rays = set()
            for i in indices:
                if center not in wires[i]:
                    continue
                side = wires[i].index(center)
                arms.append((i, side))
                other = wires[i][1 - side]
                axis = int(other[0] == center[0])
                if other[1 - axis] == center[1 - axis] and other != center:
                    rays.add((axis, other[axis] > center[axis]))
            if len(arms) == len(rays) == 4:
                yield segment, arms


def _trial(inputs, arms):
    try:
        damaged, _, _, _, edits, before, after = four_gap_trial(*inputs, arms)
    except ValueError as exc:
        return {"status": "refused", "reason": str(exc)}
    return {
        "status": "recovered",
        "damaged": sheet.sha(damaged),
        "changes": len(edits),
        "missing": len(before["missing"]),
        "restored": after["matched_pairs"],
    }


def _score(source, devices, pads):
    inputs = source, devices, pads
    snapshot = sheet.inspect_sheet(*inputs)
    require(
        not any(snapshot[0][k] for k in ("faults", "missing", "unexpected")),
        "invalid baseline",
    )
    natural = [
        {"segment": ordinal, "arms": arms, **_trial(inputs, arms)}
        for ordinal, arms in bare_crosses(snapshot)
    ]
    try:
        sample = isolated_fixture(*inputs)
        derived = (
            _trial(sample, [(i, 1) for i in range(4)])
            if sample
            else {"status": "no_four_owner_net"}
        )
    except (ValueError, KeyError, ET.ParseError) as exc:
        derived = {"status": "unsupported", "reason": str(exc)}
    return {"status": "checked", "natural": natural, "derived": derived}


def measure(folder, cases, output):
    """Save all schematic-only predictions before examining the first PCB."""
    output.mkdir(parents=True, exist_ok=False)
    predictions = {}
    results = {}
    for key, (digest, _) in cases.items():
        data = sheet.read(folder / (key + ".sch"))
        require(sheet.sha(data) == digest, "unfrozen input")
        try:
            devices, pads = boards.predict(data)
            predictions[key] = devices, sorted(pads.items())
        except (ValueError, KeyError, ET.ParseError) as exc:
            results[key] = {"status": "unsupported", "reason": str(exc)}
    (output / "predictions.json").write_text(
        json.dumps({"predicted": predictions, "failed": results}, indent=2),
        encoding="utf8",
    )
    for key, source, board in boards._frozen_inputs(folder, cases):
        if key in results:
            continue
        devices, pads = predictions[key]
        try:
            physical, actual, _ = boards._inventory(source, board)
            difference = boards.compare_prediction(
                (devices, dict(pads)), physical, actual
            )
            if any(difference.values()):
                results[key] = {"status": "unsupported", "comparison": difference}
                continue
            results[key] = _score(source, physical, actual)
        except (ValueError, KeyError, ET.ParseError) as exc:
            results[key] = {"status": "unsupported", "reason": str(exc)}
    (output / "results.json").write_text(json.dumps(results, indent=2), encoding="utf8")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = measure(args.source, P366, args.output)
    for name, row in report.items():
        cohort = (
            "overlap" if name.startswith("Adafruit-BMP280-Breakout-PCB/") else "holdout"
        )
        print(
            name,
            cohort,
            row["status"],
            [v["status"] for v in row.get("natural", [])],
            row.get("derived", {}).get("status", "untested"),
        )
