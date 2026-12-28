"""Post-reveal experiment on the FabScan supply junction, separate from first scores.

One side ends at an occupied, marked corner and continues to one two-pad pin.
Only the damaged schematic and independent board enter simulate(). No CAD access.
"""

import argparse
import json
from collections import Counter, defaultdict
from decimal import InvalidOperation
from itertools import combinations
from pathlib import Path

import eagle_crossings as contacts
import eagle_holdout as boards
import eagle_lands as lands
import eagle_supply_review as supply
import walrus_sheet as sheet
from eagle_p371 import P371, read_locked
from walrus_sheet import require, sha

LIMIT = supply.LIMIT
PREFIX = "RPi-FabScan-HAT/RPi-FabScan-HAT_v"

# All three sealed failures. Only the first two have distinct whole-sheet line layouts.
DAMAGE = {
    PREFIX + "10": "d2bf047b56da5563cbff86eb87f482bf100ff7fbce522d017c107467772ba8ab",
    PREFIX + "11": "945305567fcc0cec2cdaebc24e4b60dfec77c79cc1a7e540d2c5ac578f4ff9e6",
    PREFIX + "12": "5f736790c5c5aaf2108f756d238119e5c268d570f3af2d2b377a4dd1e61e716e",
}
EXAMPLES = {"p371-13": PREFIX + "10", "p371-14": PREFIX + "11"}


def _dual_pad(schematic, board, key, pads):
    """Require two distinct, non-overlapping copper lands in both package libraries."""
    owner, gate, pin = key
    part = sheet.index(schematic.findall("parts/part"))[owner]
    lib = sheet.resolve_library(sheet.library_index(schematic), part)
    model = sheet.index(lib.findall("devicesets/deviceset"))[part.attrib["deviceset"]]
    device = sheet.index(model.findall("devices/device"))[part.attrib["device"]]
    links = [
        item
        for item in device.findall("connects/connect")
        if (item.get("gate"), item.get("pin")) == (gate, pin)
    ]
    require(len(links) == 1 and links[0].get("route", "all") == "all", "optional pad")
    pcb = sheet.ET.fromstring(board).find("drawing/board")
    item = sheet.index(pcb.findall("elements/element"))[owner]
    actual = sheet.resolve_library(sheet.library_index(pcb), item)

    def locations(library):
        package = sheet.index(library.findall("packages/package"))[
            device.attrib["package"]
        ]
        copper = sheet.index(package.findall("smd"))
        rows = []
        for pad in pads:
            require(pad in copper, "expected surface-mount land")
            node = copper[pad]
            require(
                node.get("rot", "R0") == "R0" and node.get("layer") == "1",
                "unsupported land",
            )
            try:
                row = tuple(sheet.D(node.attrib[k]) for k in ("x", "y", "dx", "dy"))
            except (KeyError, InvalidOperation) as error:
                raise ValueError("invalid land") from error
            require(
                all(v.is_finite() for v in row) and min(row[2:]) > 0, "invalid land"
            )
            rows.append(row)
        return rows

    pair = locations(lib)
    require(pair == locations(actual), "different copper geometry")
    a, b = pair
    require(
        any(abs(a[i] - b[i]) * 2 > a[i + 2] + b[i + 2] for i in (0, 1)),
        "indistinct copper pads",
    )


def _anchors(schematic, board, devices, pads, selected, segment, wires, segments):
    net, _, pins, entries, marks = segment
    require(
        entries.verified
        and entries.chain_clear
        and entries.distinct_pins
        and len(marks) == 2
        and not entries.label_count
        and len(entries) == len(entries.supplies) == 1
        and len(pins) == 5
        and len({p[0] for p in pins}) == 3
        and all(pads[p] == net for p in pins),
        "unsupported junction inventory",
    )
    page = schematic.find("sheets/sheet")
    positions, physical, supplies = sheet.ports(schematic, page, devices)
    at = Counter(positions.values())
    element = page.findall("nets/net/segment")[selected]
    owners = defaultdict(list)
    for ref in element.findall("pinref"):
        key = tuple(ref.attrib[k] for k in ("part", "gate", "pin"))
        point = positions[key]
        require(at[point] == 1, "coincident pins")
        if key in supplies:
            require(point in entries.supplies, "different supply")
            continue
        if len(physical[key]) == 2:
            _dual_pad(schematic, board, key, physical[key])
        for pad in physical[key]:
            terminal = key[0], pad
            require(pins[terminal] == point, "different pad location")
            owners[point].append(terminal)
    require(
        sorted(map(len, owners.values())) == [1, 1, 1, 2]
        and {p for group in owners.values() for p in group} == pins.keys(),
        "unverified two-pad pin",
    )
    witnesses = sheet.supply_witnesses(net, segments, wires, at)
    require(witnesses - {p[0] for p in pins}, "no independent supply path")
    return owners


def _arms(snapshot, selected, owners):
    _, wires, segments, points = snapshot
    segment = segments[selected]
    _, ids, _, entries, marks = segment
    loose = marks - {pt for i in ids for pt in wires[i]}
    require(len(loose) == 1 and not loose & (points | entries), "ambiguous center")
    (center,) = loose
    (occupied,) = marks - loose
    require(occupied in owners and len(owners[occupied]) == 1, "unverified corner")
    found = list(sheet.candidates(wires, segment, points, LIMIT))
    heads = {i for i, *_ in found}
    groups = sheet.components(wires, ids)
    require(
        len(found) == len(heads) == 4
        and all(dest == center for *_, dest in found)
        and found == list(contacts._approaches(wires, segment, center))
        and sorted(map(len, groups)) == [1, 1, 2, 2]
        and all(len(group & heads) == 1 for group in groups),
        "ambiguous arms",
    )
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, _, _ in found]
    sheet.validate_joint(arms, center, LIMIT, count=4)
    foreign = {
        p
        for k, (_, _, _, ports, dots) in enumerate(segments)
        if k != selected
        for p in ports | dots
    }
    spans = []
    ends, edits = set(), []
    power = direct = paired = None
    for i, side, axis, _ in found:
        fixed, tip = wires[i][1 - side], wires[i][side]
        group = next(g for g in groups if i in g)
        span = fixed, center
        spans.append(span)
        if len(group) == 1:
            if fixed in entries.supplies:
                power = i
            else:
                direct = fixed
            ends.add(fixed)
        else:
            (other,) = group - {i}
            edge = wires[other]
            require(fixed in edge and fixed not in entries, "unverified corner path")
            end = edge[1 - edge.index(fixed)]
            require(
                end != fixed and end[axis] == fixed[axis] and end in owners,
                "invalid bend",
            )
            spans.append(edge)
            ends.add(end)
            if fixed == occupied:
                paired = end
                ends.add(fixed)
            else:
                require(fixed not in points, "unexpected corner pin")
        require(
            not any(
                j != i and sheet.intersects((tip, center), w)
                for j, w in enumerate(wires)
            ),
            "obstructed gap",
        )
        change = ("xy"[axis] + str(side + 1), str(tip[axis]), str(center[axis]))
        edits.append((i, tip, center, change))
    require(
        power is not None
        and direct in owners
        and paired in owners
        and ends == owners.keys() | entries.supplies
        and len(owners[paired]) == 2
        and len(owners[direct]) == 1
        and {part for part, _ in owners[paired]} == {owners[direct][0][0]},
        "unverified arm ownership",
    )
    for span in spans:
        blocked = (points | entries | marks) - set(span)
        require(
            not any(sheet.contains(span, p) for p in blocked | foreign), "blocked span"
        )
    require(
        all(
            not sheet.intersects(a, b) or set(a) & set(b)
            for a, b in combinations(spans, 2)
        ),
        "intersecting branches",
    )
    return sheet.combine([(selected, edits)]), power


def simulate(damaged, board):
    """Verify one explicitly placed multi-pad pin and one pre-existing foreign crossing."""
    mapping = lands.audit(damaged, board)
    devices, pads, _ = boards._inventory(damaged, board)
    require(
        not any(
            boards.compare_prediction(boards.predict(damaged), devices, pads).values()
        ),
        "schematic and board differ",
    )
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    proof, wires, segments, points = snapshot
    require(
        len(proof["faults"]) == 1 and proof["missing"] and not proof["unexpected"],
        "expected one broken segment",
    )
    selected = proof["faults"][0]["segment"]
    schematic = sheet.ET.fromstring(damaged).find("drawing/schematic")
    owners = _anchors(
        schematic, board, devices, pads, selected, segments[selected], wires, segments
    )
    changes, power = _arms(snapshot, selected, owners)
    crossing = supply._existing(wires, segments, selected, points, pads, {power})
    require(len(crossing) == 1, "expected one remote crossing")
    ((_, other, _, _),) = crossing
    foreign = next(item for item in segments if other in item[1])
    require(
        len(foreign[2]) == len({p[0] for p in foreign[2]}) == 2
        and not foreign[3]
        and not foreign[4],
        "unverified foreign endpoints",
    )
    fixed = sheet.patch(damaged, changes)
    after, wires, segments, points = sheet.inspect_sheet(fixed, devices, pads)
    require(
        not any(after[k] for k in ("faults", "missing", "unexpected")),
        "incomplete repair",
    )
    require(lands.audit(fixed, board) == mapping, "changed pad mapping")
    require(
        supply._existing(wires, segments, selected, points, pads, {power}) == crossing,
        "different crossing",
    )
    reverse = {i: (attr, end, start) for i, (attr, start, end) in changes.items()}
    require(sheet.patch(fixed, reverse) == damaged, "inverse failed")
    return (
        fixed,
        changes,
        {
            "missing": len(proof["missing"]),
            "matched": after["matched_pairs"],
            "contacts": len(crossing),
        },
    )


def _trial(name, source, board):
    devices, pads, _ = boards._inventory(source, board)
    snapshot = sheet.inspect_sheet(source, devices, pads)
    ((_, arms),) = contacts.crosses.bare_crosses(snapshot)
    injected = contacts.multi._injection(
        [{"arms": arms}], contacts.multi._shortfalls(source, devices, pads)
    )
    damaged = sheet.patch(source, injected)
    require(sha(damaged) == DAMAGE[name], "different trial")
    try:
        supply.simulate(damaged, board)
    except ValueError as exc:
        require(str(exc) == "unverified supply cross", "unexpected earlier refusal")
    else:
        raise AssertionError("earlier solver unexpectedly accepted")
    fixed, changes, _ = simulate(damaged, board)
    expected = {i: (attr, end, start) for i, (attr, start, end) in injected.items()}
    if (
        fixed != source
        or changes != expected
        or sheet.patch(fixed, injected) != damaged
    ):
        raise AssertionError("different from sealed reference")
    return (
        damaged,
        fixed,
        devices,
        pads,
        changes,
        sheet.inspect_sheet(damaged, devices, pads)[0],
        snapshot[0],
    )


def replay(folder, key):
    name = EXAMPLES[key]
    return _trial(
        name, read_locked(folder, name, ".sch"), read_locked(folder, name, ".brd")
    )


def check_plans(edits, handles, plans):
    require(
        len(edits) == len(plans) == len({p["handle"] for p in plans}) == 4,
        "expected four distinct leads",
    )
    for (i, (field, old, new)), plan in zip(edits.items(), plans, strict=True):
        index = int(field[1]) - 1
        axis = "xy".index(field[0])
        tip = plan["expected"][index].copy()
        require(
            plan["handle"] == handles[i] and abs(tip[axis] - float(old)) <= 1e-8,
            "different lead",
        )
        tip[axis] = float(new)
        require(
            plan["endpoint"] == {("start", "end")[index]: tip}, "different endpoint"
        )


def measure(folder):
    rows = []
    for name in P371:
        row = {
            "digest": DAMAGE[name],
            "review_only": True,
            "write_authorized": False,
            "engineering_verified": False,
            "signoff_verified": False,
        }
        source = read_locked(folder, name, ".sch")
        board = read_locked(folder, name, ".brd")
        try:
            *_, edits, before, after = _trial(name, source, board)
        except ValueError as error:
            row.update(status="refused", reason=str(error))
        else:
            row.update(
                status="exact_replay",
                earlier="refused",
                edits=len(edits),
                missing=len(before["missing"]),
                matched=after["matched_pairs"],
            )
        rows.append(row)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = measure(args.source)
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(rows, stream, indent=2)
    print(
        "Exact post-reveal replays",
        sum(r["status"] == "exact_replay" for r in rows),
        "of",
        len(rows),
    )
