"""Count observed EAGLE contacts on damaged sheets. No repair or net inference.

The CLI recreates controlled defects on pinned public inputs in memory. Only
the damaged XML and independently checked device and pad inventories reach
inspect(). A counted case can still fail the existing four-arm contact check.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import eagle_four_arm as crosses
import eagle_holdout as boards
import eagle_multi as multi
import walrus_sheet as sheet
from walrus_sheet import require

LIMIT = sheet.D("0.6")


def crossing(a, b, pins, marks):
    """Classify a wire pair without assigning an electrical relationship."""
    if not sheet.intersects(a, b):
        return "clear"
    if a[0] == a[1] or b[0] == b[1]:
        return "endpoint"
    if a[0][1] == a[1][1] and b[0][0] == b[1][0]:
        p = b[0][0], a[0][1]
    elif a[0][0] == a[1][0] and b[0][1] == b[1][1]:
        p = a[0][0], b[0][1]
    else:
        return "overlap_or_bend"
    if p in a or p in b:
        return "endpoint"
    if p in pins or p in marks:
        return "pin_or_mark"
    return "unmarked_interior"


def _approaches(wires, segment, center):
    """Measure near ends before a clearance filter could erase a local risk."""
    for i in segment[1]:
        a, b = wires[i]
        if a == b or (a[0] != b[0] and a[1] != b[1]):
            continue
        axis = int(a[0] == b[0])
        if a[1 - axis] != center[1 - axis]:
            continue
        for side, tip in enumerate((a, b)):
            length = tip[axis] - wires[i][1 - side][axis]
            gap = center[axis] - tip[axis]
            if length * gap > 0 and abs(gap) <= min(LIMIT, abs(length) / 4):
                yield i, side, axis, center


def _areas(wires, segments, points, selected, found):
    """Count inter-segment wire pairs once per area, including same-net pairs."""
    net, ids, *_ = segments[selected]
    owner = {i: k for k, seg in enumerate(segments) for i in seg[1]}
    marks = {p for _, _, _, entries, dots in segments for p in entries | dots}
    heads = {i for i, *_ in found}
    supplies = [
        indices
        for k, (name, indices, _, entries, _) in enumerate(segments)
        if k != selected and name == net and entries.supplies
    ]

    def count(parts):
        kinds = Counter()
        for i, part in parts.items():
            for j, edge in enumerate(wires):
                if owner[j] == owner[i] or (j in parts and j < i):
                    continue
                kind = crossing(part, edge, points, marks)
                if kind != "clear":
                    other = segments[owner[j]][0]
                    relation = "same_net" if other == net else "other_net"
                    kinds[f"{relation}_{kind}"] += 1
        return dict(kinds)

    areas = {
        "proposed": count({i: (wires[i][side], p) for i, side, _, p in found}),
        "incident": count({i: wires[i] for i in heads}),
        "branch": count({i: wires[i] for i in ids if i not in heads}),
        "external_supply": count({i: wires[i] for ids in supplies for i in ids}),
    }
    return areas, len(supplies)


def _mapping(damaged, devices, pads, selected, segment):
    """Only explicit pinref/connect mappings can establish a multi-pad pin."""
    net, _, pins, _, _ = segment
    scheme = sheet.ET.fromstring(damaged).find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    positions, physical, supply = sheet.ports(scheme, page, devices)
    element = page.findall("nets/net/segment")[selected]
    mapped, seen = {}, set()
    for ref in element.findall("pinref"):
        key = tuple(ref.attrib[x] for x in ("part", "gate", "pin"))
        if key in supply:
            continue
        require(key not in mapped and key in physical, "invalid pin reference")
        actual = [(key[0], pad) for pad in physical[key]]
        require(
            actual
            and len(set(actual)) == len(actual)
            and not seen.intersection(actual)
            and all(pads[pad] == net and pins[pad] == positions[key] for pad in actual),
            "unverified pin mapping",
        )
        seen.update(actual)
        mapped[key] = len(actual)
    require(seen == pins.keys(), "unaccounted pad")
    locations = Counter(positions[key] for key in mapped)
    return {
        "devices": len({key[0] for key in mapped}),
        "pins": len(mapped),
        "pads": len(seen),
        "pin_pad_count": sorted(mapped.values()),
        "multi_pad_pins": sum(n > 1 for n in mapped.values()),
        "coincident_pin_locations": sum(n > 1 for n in locations.values()),
    }


def _diagnose(damaged, devices, pads):
    proof, wires, segments, points = sheet.inspect_sheet(damaged, devices, pads)
    require(not proof["unexpected"], "unexpected continuity")
    if len(proof["faults"]) != 1:
        return {"status": "not_applicable", "reason": "expected one affected segment"}
    selected = proof["faults"][0]["segment"]
    segment = segments[selected]
    _, ids, _, entries, marks = segment
    degree = Counter(p for i in ids for p in wires[i])
    loose = marks - degree.keys()
    if len(loose) != 1 or loose & (points | entries):
        return {"status": "not_applicable", "reason": "expected one detached bare mark"}
    center = next(iter(loose))
    found = list(_approaches(wires, segment, center))
    if len(found) < 4:
        return {"status": "not_applicable", "reason": "fewer than four approaches"}
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, _, _ in found]
    sheet.validate_joint(arms, center, LIMIT, count=4)
    require(entries.chain_clear, "ambiguous junction marks")
    components = sheet.components(wires, ids)
    heads = {i for i, *_ in found}
    require(
        len(components) == 4 and all(len(c & heads) == 1 for c in components),
        "non-independent approaches",
    )
    areas, external = _areas(wires, segments, points, selected, found)
    # This is a necessary predicate from the unchanged solver, never an
    # instruction to extend a wire. In particular, blocked tips stay counted.
    strict = list(sheet.candidates(wires, segment, points, LIMIT))
    supported = strict == found and sheet.four_arm_contact(
        wires, segment, points, strict, center
    )
    return {
        "status": "counted",
        "areas": areas,
        "secondary_junctions": sum(degree[p] >= 3 for p in marks),
        "external_supply_segments": external,
        "missing_pairs": len(proof["missing"]),
        "contact_check_passed": supported,
        **_mapping(damaged, devices, pads, selected, segment),
    }


def inspect(damaged, devices, pads):
    """Read one damaged schematic. Return aggregate observations only."""
    try:
        require(0 < len(damaged) < 2**21, "invalid input size")
        result = _diagnose(damaged, devices, pads)
    except (sheet.ET.ParseError, KeyError, AttributeError, ArithmeticError):
        result = {"status": "refused", "reason": "invalid schematic or inventory"}
    except ValueError as exc:
        result = {"status": "refused", "reason": str(exc)}
    return {
        **result,
        "review_only": True,
        "write_authorized": False,
        "electrical_verified": False,
        "portable": False,
    }


def _trials(source, devices, pads, snapshot, multi_mark):
    if multi_mark:
        groups = multi.groups(list(multi.fixtures(snapshot)))
    else:
        groups = ([{"arms": arms}] for _, arms in crosses.bare_crosses(snapshot))
    options = multi._shortfalls(source, devices, pads)
    for group in groups:
        injected = multi._injection(group, options)
        require(injected, "missing frozen trial")
        damaged = sheet.patch(source, injected)
        yield {"digest": sheet.sha(damaged), **inspect(damaged, devices, pads)}


def measure(folder, cases, *, multi_mark=False):
    """Replay already revealed controls, keeping baseline failures separate."""
    rejected, results = {}, {}
    for name, source, board in boards._frozen_inputs(folder, cases):
        try:
            prediction = boards.predict(source)
            devices, pads, _ = boards._inventory(source, board)
            require(
                not any(boards.compare_prediction(prediction, devices, pads).values()),
                "reference disagreement",
            )
            snapshot = sheet.inspect_sheet(source, devices, pads)
            require(
                not any(snapshot[0][k] for k in ("faults", "missing", "unexpected")),
                "invalid baseline",
            )
        except (ValueError, KeyError, sheet.ET.ParseError) as exc:
            rejected[name] = str(exc)
            continue
        results[name] = list(_trials(source, devices, pads, snapshot, multi_mark))
    trials = [t for group in results.values() for t in group]
    return {
        "supported_drawings": len(results),
        "rejected_drawings": rejected,
        "counts": dict(Counter(t["status"] for t in trials)),
        "trials": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="P3.67 public folder")
    parser.add_argument("output", type=Path, help="new local JSON file")
    parser.add_argument("--p366", type=Path, help="P3.66 public folder")
    parser.add_argument("--p352", type=Path, help="P3.52 holdout folder")
    args = parser.parse_args()
    reports = {"p367": measure(args.source, multi.P367, multi_mark=True)}
    if args.p366:
        reports["p366"] = measure(args.p366, crosses.P366)
    if args.p352:
        motion = {
            k: v for k, v in boards.GENERALIZATION.items() if k.startswith("motion/")
        }
        reports["p352"] = measure(args.p352, motion)
    with args.output.open("x", encoding="utf8") as out:
        json.dump(reports, out, indent=2)
    for label, report in reports.items():
        print(
            label,
            report["counts"],
            "baseline refusals",
            len(report["rejected_drawings"]),
        )
