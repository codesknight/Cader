"""Offline, board-checked four-arm experiment after grading the original holdout.

The ordinary solver still refuses foreign intersections. This experiment tests
whether *existing*, unmarked, remote crossings are unchanged by a local repair.
Only aggregate results are saved. No editing plan is published.
"""

import argparse
import json
from pathlib import Path

import eagle_crossings as contacts
import eagle_lands as lands
import walrus_sheet as sheet
from eagle_p369 import P369
from walrus_sheet import require

LIMIT = contacts.LIMIT


def _intersection(a, b, points, marks):
    require(
        contacts.crossing(a, b, points, marks) == "unmarked_interior",
        "unresolved crossing",
    )
    point = (a[0][0], b[0][1]) if a[0][0] == a[1][0] else (b[0][0], a[0][1])
    for end in (*a, *b):
        distance = sum(abs(u - v) for u, v in zip(point, end, strict=True))
        require(distance > LIMIT, "crossing near an endpoint")
    return point


def _existing(wires, segments, selected, points, pads, heads):
    """Collect foreign intersections with a witness on each crossing net."""
    name, ids, *_ = segments[selected]
    marks = {p for _, _, _, entries, dots in segments for p in entries | dots}
    found = set()
    for ordinal, (net, other, owners, _, _) in enumerate(segments):
        if ordinal == selected:
            continue
        for i in ids:
            for k in other:
                if not sheet.intersects(wires[i], wires[k]):
                    continue
                require(i in heads and net != name, "same net or secondary contact")
                point = _intersection(wires[i], wires[k], points, marks)
                require(
                    len(set(owners.values())) >= 2
                    and all(pads[p] == net for p in owners)
                    and len(sheet.components(wires, other)) == 1,
                    "foreign path not witnessed",
                )
                require(
                    {j for j, wire in enumerate(wires) if sheet.contains(wire, point)}
                    == {i, k},
                    "more than two conductors",
                )
                found.add((i, k, net, point))
    require(found, "no existing crossing")
    return found


def _plan(snapshot, pads):
    proof, wires, segments, points = snapshot
    require(
        len(proof["faults"]) == 1 and proof["missing"] and not proof["unexpected"],
        "expected one broken segment",
    )
    selected = proof["faults"][0]["segment"]
    segment = segments[selected]
    net, ids, pins, entries, marks = segment
    require(
        entries.verified
        and entries.distinct_pins
        and entries.single_mark
        and entries.chain_clear
        and len(marks) == len(entries.supplies) == 1
        and len(pins) == len({p[0] for p in pins}) == 3
        and all(pads[p] == net for p in pins),
        "unverified supply cross",
    )
    (center,) = marks
    require(
        center not in points | entries and all(center not in wires[i] for i in ids),
        "occupied mark",
    )
    found = list(sheet.candidates(wires, segment, points, LIMIT))
    heads = {i for i, *_ in found}
    require(
        len(heads) == len(found) == 4
        and all(dest == center for *_, dest in found)
        and all(len(g & heads) == 1 for g in sheet.components(wires, ids))
        and found == list(contacts._approaches(wires, segment, center)),
        "ambiguous approaches",
    )
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, _, _ in found]
    sheet.validate_joint(arms, center, LIMIT, count=4)
    spans = sheet.supply_spans(wires, segment, points, found, center)
    require(spans and len(spans) == len(ids), "unsupported supply path")
    require(
        not sheet.four_arm_contact(wires, segment, points, found, center),
        "already supported",
    )
    original = _existing(wires, segments, selected, points, pads, heads)
    edits = []
    for i, side, axis, _ in found:
        tip = wires[i][side]
        extension = (tip, center)
        require(
            not any(
                sheet.intersects(extension, line)
                for j, line in enumerate(wires)
                if j != i
            )
            and not any(
                sheet.contains(extension, p) for p in points | entries.foreign_marks
            ),
            "obstructed extension",
        )
        change = ("xy"[axis] + str(side + 1), str(tip[axis]), str(center[axis]))
        edits.append((i, tip, center, change))
    return sheet.combine([(selected, edits)]), selected, original


def simulate(damaged, board):
    """Only the damaged schematic and its independent PCB are available here."""
    mapping = lands.audit(damaged, board)
    devices, pads, _ = lands.boards._inventory(damaged, board)
    require(
        not any(
            lands.boards.compare_prediction(
                lands.boards.predict(damaged), devices, pads
            ).values()
        ),
        "schematic and board differ",
    )
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    changes, selected, original = _plan(snapshot, pads)
    fixed = sheet.patch(damaged, changes)
    result, lines, segments, points = sheet.inspect_sheet(fixed, devices, pads)
    require(
        not any(result[field] for field in ("faults", "missing", "unexpected")),
        "incomplete recovery",
    )
    require(lands.audit(fixed, board) == mapping, "mapping changed")
    require(
        _existing(lines, segments, selected, points, pads, changes.keys()) == original,
        "changed crossing set",
    )
    reverse = {i: (key, b, a) for i, (key, a, b) in changes.items()}
    require(sheet.patch(fixed, reverse) == damaged, "inverse failed")
    return (
        fixed,
        changes,
        dict(
            contacts=len(original),
            missing=len(snapshot[0]["missing"]),
            matched=result["matched_pairs"],
        ),
    )


def measure(root):
    first = json.loads((root / "first/audit.json").read_bytes())
    require(set(first) == set(P369), "incomplete first grading")
    trials = []
    for name, source, board in lands.boards._frozen_inputs(root / "public", P369):
        if not first[name]["admitted"] or not first[name]["natural"]:
            continue
        devices, pads, _ = lands.boards._inventory(source, board)
        snapshot = sheet.inspect_sheet(source, devices, pads)
        options = contacts.multi._shortfalls(source, devices, pads)
        for (_, arms), old in zip(
            contacts.crosses.bare_crosses(snapshot), first[name]["natural"], strict=True
        ):
            inject = contacts.multi._injection([{"arms": arms}], options)
            damaged = sheet.patch(source, inject)
            require(sheet.sha(damaged) == old["digest"], "different damage")
            require(old["recovery"] == "refused", "unexpected first result")
            trial = dict(
                source=name,
                digest=old["digest"],
                first=old["recovery"],
                write_authorized=False,
                electrical_verified=False,
            )
            try:
                restored, changes, stats = simulate(damaged, board)
            except ValueError as error:
                trial.update(status="refused", reason=str(error))
            else:
                expected = {
                    i: (field, new, start) for i, (field, start, new) in inject.items()
                }
                if changes != expected or restored != source:
                    raise AssertionError("different from sealed reference")
                trial.update(status="exact_replay", **stats)
            trials.append(trial)
    require(len(trials) == 23, "missing natural cases")
    return trials


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = measure(args.campaign)
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(report, stream, indent=2)
    print(
        "exact", sum(v["status"] == "exact_replay" for v in report), "of", len(report)
    )
