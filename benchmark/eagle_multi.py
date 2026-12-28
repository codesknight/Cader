"""Reproduce P3.67 with the pinned SparkFun hardware pairs, including refusals."""

import argparse
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import eagle_four_arm as crosses
import eagle_holdout as boards
import walrus_sheet as sheet
from walrus_sheet import require

# Registration order. The four GPS and u-blox projects form one GNSS family.
P367 = {
    "SparkFun_Qwiic_9DoF_IMU_Breakout/SparkFun_IMU_Breakout_ICM-20948": (
        "caefa94527f2b667a11b733e7828953c326cb615393c10f0992cf7d04fd3794a",
        "3fdca7506f48ef9819019bc106351cb0692795d905796faf6e20f663440819e2",
    ),
    "Qwiic_Magnetometer_MLX90393/Qwiic_MLX90393_Magnetometer": (
        "acba7b6ce666b33f419dc1fc0ddf62176113bbf2099a5b473f66e02aa4ff70a1",
        "7abddbb07fe1208bada10c2d68c684235389f156c33723e4ed917e093b3c0f5f",
    ),
    "Qwiic_Proximity_Sensor/Qwiic Proximity Sensor - VCNL4040": (
        "60b745cf4decafb6cf0bd4e8c1a22d5e97432769f42d3311d27dc9a86e5aaaf9",
        "cc03e494959d2951093f3621fd7b1702219af076d48c596a0a11a0c274ed9baa",
    ),
    "SparkFun_Ultrasonic_Distance_Sensor-Qwiic/SparkFun_Ultrasonic_Sensor": (
        "6edaf953412ce834bbf5dbd0001bfb5006f46f342f82d2af6681fa485e821eec",
        "52f5e1e92b8293ff1d6c5f93dbe74a16b91eac8ec5a7a27ff568be3810111dd3",
    ),
    "Qwiic_Spectral_Sensor_AS726X/Qwiic_Spectral_Sensor-AS726x": (
        "375c6e1d2e246c9328b6afd6083170efa6fb880ca77074373310dc00be06e65d",
        "79532581816523d002253a8a430ca3d5a56e1a4dd77a368ae01511feb737a086",
    ),
    "SparkFun_Qwiic_LED_Stick/Qwiic LED Stick": (
        "fcc58cd2888e6f480095d3e6cddf84cc824a6582f98dcd7bcaa1eff32ffef76c",
        "5609c98f553685b5d20b874b901c6047f1bd00317b64add089b332634487c0d4",
    ),
    "SparkFun_u-blox_SAM-M8Q/SparkFun_Ublox SAM-M8Q": (
        "1b06a86bbe45720bb95ddf743d37f6baf57ebe337414037e1f94f3c29830ca0a",
        "4431873f81ea046acd942db06d3cc2c7cde8d36b63e752214ec567116cda6e69",
    ),
    "SparkFun_u-blox_ZOE-M8Q/SparkFun_ZOE-M8Q GPS": (
        "76cde6aeab7652a25298c433c476465dc41907798a9d030203cc4bf748adeb38",
        "ebe2b241bf6eecbc5147b9eaa1e84ae71f13dc91346ee827e77da30fa9480ee7",
    ),
    "SparkFun_GPS_Breakout_XA1110_Qwiic/Qwiic GPS - Titan X1": (
        "154919f01d9d4d0fbc2bd7733c17f331ba146d558ba300710de0c0c54bb600c8",
        "3753c16fd7129f6125843b9f9582aeee52ef8de1bdaa4cb00a30df06a130bd72",
    ),
    "Qwiic_GPS-RTK2/Qwiic GPS-RTK2 - ublox ZED-F9P": (
        "07a8af85ce0608ebf143d2958efff88c25de08f2baa251dd6682a029eb038b7d",
        "1cb88be8984942835f81bb83f78aab4d97c9b51927139990c6632aa20d75f259",
    ),
    "OpenLog_Artemis/SparkFun_Artemis_OpenLog": (
        "8eba99f8c440298df9b2c5b8b5af55034636d8ca0e9ad5910fc0ecde76352531",
        "acb64b1740929b7ff3453dc98cabefc7bee8ed11e751bb80d11fca922bcfee61",
    ),
}

# First two wire-disjoint double tees in the registered order. The first
# initially failed projection because of repeated display-only NAME overrides.
P367_EXAMPLES = {
    "p367-1": (
        "SparkFun_Qwiic_9DoF_IMU_Breakout/SparkFun_IMU_Breakout_ICM-20948",
        "1f2046b3dc252db7b3c6348d7412c2422355ed7de247f029b99f27e29111faa4",
    ),
    "p367-2": (
        "SparkFun_Ultrasonic_Distance_Sensor-Qwiic/SparkFun_Ultrasonic_Sensor",
        "924c6fb36b6594fffa0287533375d0170d21337580ae061eeecef72cfb2732e9",
    ),
}


def fixtures(snapshot):
    """Explicit unoccupied three/four-way marks on multi-mark segments."""
    _, wires, segments, points = snapshot
    for pos, (_, indices, pins, entries, marks) in enumerate(segments):
        if len(marks) < 2:
            continue
        for center in sorted(marks - points - entries):
            arms = [(i, wires[i].index(center)) for i in indices if center in wires[i]]
            rays = set()
            for i, side in arms:
                end = wires[i][1 - side]
                axis = int(center[0] == end[0])
                if center != end and center[1 - axis] == end[1 - axis]:
                    rays.add((axis, end[axis] > center[axis]))
            if len(arms) == len(rays) and len(arms) in (3, 4):
                yield {
                    "segment": pos,
                    "center": list(map(str, center)),
                    "arms": arms,
                    "owners": len({x[0] for x in pins}),
                    "pins": len(pins),
                    "marks": len(marks),
                }


def groups(contacts):
    """All single marks, then up to four same-segment pairs per drawing."""
    yield from ([contact] for contact in contacts)
    count = 0
    for a, b in combinations(contacts, 2):
        if a["segment"] != b["segment"] or {i for i, _ in a["arms"]} & {
            i for i, _ in b["arms"]
        }:
            continue
        yield [a, b]
        count += 1
        if count == 4:
            break


def _shortfalls(source, devices, pads):
    return {
        (i, int(change[0][-1]) - 1): change
        for group in sheet.shortfalls(source, devices, pads).values()
        for i, change in group
    }


def _injection(group, options):
    arms = [edge for mark in group for edge in mark["arms"]]
    require(len({i for i, _ in arms}) == len(arms) <= 8, "repeated incident wire")
    if any(edge not in options for edge in arms):
        return None
    return {i: options[i, n] for i, n in arms}


def _recover(damaged, devices, pads, source, inj):
    # The repair function never receives the clean XML or injection keys.
    fixed, changes, before, after = sheet.repair(damaged, devices, pads, sheet.D("0.6"))
    inverse = {i: (axis, b, a) for i, (axis, a, b) in inj.items()}
    if fixed != source or changes != inverse or sheet.patch(fixed, inj) != damaged:
        raise AssertionError("incorrect recovery or rollback")
    return damaged, fixed, devices, pads, changes, before, after


def probe(source, devices, pads, group, options):
    inj = _injection(group, options)
    if inj is None:
        return {"group": group, "status": "unsupported"}
    damaged = sheet.patch(source, inj)
    record = {"group": group, "edit": inj, "digest": sheet.sha(damaged)}
    try:
        *_, before, after = _recover(damaged, devices, pads, source, inj)
    except ValueError as exc:
        return dict(**record, status="refused", reason=str(exc))
    return dict(
        **record,
        status="recovered",
        missing=len(before["missing"]),
        expected=after["matched_pairs"],
    )


def replay(folder, key):
    name, digest = P367_EXAMPLES[key]
    _, source, devices, pads, _ = next(boards.inputs(folder, {name: P367[name]}))
    require(
        not any(
            boards.compare_prediction(boards.predict(source), devices, pads).values()
        ),
        "invalid reference",
    )
    contacts = list(fixtures(sheet.inspect_sheet(source, devices, pads)))
    pair = next((g for g in groups(contacts) if len(g) == 2), None)
    require(pair and all(len(m["arms"]) == 3 for m in pair), "expected a double tee")
    inj = _injection(pair, _shortfalls(source, devices, pads))
    require(inj and len(inj) == 6, "expected six leads")
    damaged = sheet.patch(source, inj)
    require(sheet.sha(damaged) == digest, "different double-tee snapshot")
    result = _recover(damaged, devices, pads, source, inj)
    before = result[-2]
    require(
        before["missing"]
        and not before["unexpected"]
        and len(before["faults"]) == 1
        and before["faults"][0]["segment"] == pair[0]["segment"]
        and before["faults"][0]["detached_marks"] == 2,
        "different double-tee faults",
    )
    return result


def measure(folder, cases, output):
    # Saves all schematic predictions before opening any reference board.
    rows = crosses.measure(folder, cases, output)
    results = {}
    for key, row in rows.items():
        if row["status"] != "checked":
            continue
        _, source, devices, pads, _ = next(boards.inputs(folder, {key: cases[key]}))
        snapshot = sheet.inspect_sheet(source, devices, pads)
        options = _shortfalls(source, devices, pads)
        trials = [
            probe(source, devices, pads, g, options)
            for g in groups(list(fixtures(snapshot)))
        ]
        results[key] = {"proof": snapshot[0], "trials": trials}
    (output / "multi.json").write_text(
        json.dumps(results, indent=2), encoding="utf8", newline="\n"
    )
    return rows, results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    reports, multi = measure(args.source, P367, args.output)
    print("sources", Counter(r["status"] for r in reports.values()))
    print(
        "natural four-way",
        Counter(t["status"] for r in reports.values() for t in r.get("natural", [])),
    )
    print(
        "derived",
        Counter(r["derived"]["status"] for r in reports.values() if "derived" in r),
    )
    print(
        "multi-mark (includes any matching natural four-way trials)",
        Counter(
            (len(t["group"]), len(t.get("edit", {})), t["status"])
            for result in multi.values()
            for t in result["trials"]
        ),
    )
