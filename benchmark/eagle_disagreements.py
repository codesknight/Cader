"""Negative controls on frozen sheets: two wire gaps plus a board disagreement."""

import argparse
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import eagle_campaign
import walrus_sheet as sheet


def cross_pairs(pads):
    return ((a, b) for a, b in combinations(sorted(pads), 2) if pads[a] != pads[b])


def assignments(pads, a, b):
    return {**pads, a: pads[b], b: pads[a]}


def disagree(damaged, devices, pads, original_gaps, a, b):
    """Change the board copy only. The planner must reject it before any edit."""
    changed = assignments(pads, a, b)
    try:
        sheet.repair(damaged, devices, changed, sheet.D("0.6"))
    except ValueError as err:
        if str(err) != "schematic pad assignments disagree with board":
            raise
    else:
        raise AssertionError("repair ignored conflicting pad assignments")

    proof = sheet.diagnose_sheet(damaged, devices, changed)
    expected = [
        dict(terminal=pad, board=changed[pad], schematic=pads[pad])
        for pad in sorted((a, b))
    ]
    if proof["assignments"] != expected:
        raise AssertionError("incorrect pad disagreement")
    if "unresolved" in proof and "partial" not in proof:
        return dict(
            repair="refused", unresolved=proof["unresolved"], assignments=expected
        )
    known = proof.get("partial", proof)
    uncertain = set(proof.get("uncertain_pairs", []))
    if known["faults"] != original_gaps["faults"]:
        raise AssertionError("wrong break evidence")
    # Compare all unordered terminal pairs independently of the solver's grouping.
    missed = set(original_gaps["missing"])
    missing, unexpected = [], []
    for pair in combinations(sorted(pads), 2):
        p, q = pair
        should = changed[p] == changed[q]
        actual = pads[p] == pads[q] and pair not in missed
        if pair in uncertain:
            if not actual:
                raise AssertionError("unverified pair outside original contact")
            continue
        if should and not actual:
            missing.append(pair)
        if actual and not should:
            unexpected.append(pair)
    if missing != known["missing"] or unexpected != known["unexpected"]:
        raise AssertionError("wrong pair counts or locations")
    if uncertain:
        return dict(
            repair="refused",
            unresolved=proof["unresolved"],
            assignments=expected,
            uncertain_pairs=sorted(uncertain),
            partial=dict(
                splits=len(known["faults"]),
                missing=len(missing),
                unexpected=len(unexpected),
            ),
        )
    return dict(
        assignments=expected,
        splits=len(proof["faults"]),
        missing=len(missing),
        unexpected=len(unexpected),
        repair="refused",
    )


def examples(source, devices, pads):
    baseline = sheet.inspect_sheet(source, devices, pads)[0]
    sheet.require(
        not any(baseline[k] for k in ("faults", "missing", "unexpected")),
        "bad baseline",
    )
    for net, choices in sheet.shortfalls(source, devices, pads).items():
        for a, b in combinations(choices, 2):
            if a[0] == b[0]:
                continue
            edits = dict((a, b))
            damaged = sheet.patch(source, edits)
            proof = sheet.inspect_sheet(damaged, devices, pads)[0]
            sheet.require(
                proof["faults"] and not proof["unexpected"], "unverified gaps"
            )
            yield (net, list(edits), damaged, proof)


def check_inventory(source, devices, pads):
    """Negative controls on the reference copy, one signal-bearing part at a time."""
    sheet.inspect_sheet(source, devices, pads)
    parts = sheet.index(
        sheet.ET.fromstring(source).findall("drawing/schematic/parts/part")
    )
    names = sorted({ref for ref, _ in pads})

    def reject(expected, edited):
        try:
            sheet.inspect_sheet(source, edited, pads)
        except ValueError as err:
            if str(err) != expected:
                raise
        else:
            raise AssertionError("inventory disagreement accepted")

    for name in names:
        remaining = devices.copy()
        del remaining[name]
        reject("unlisted physical device", remaining)
        yield dict(reference=name, case="absent", status="refused")
        row = devices[name]
        for field, reason in (
            ("Package", "schematic package mismatch"),
            ("Value", "part value mismatch"),
        ):
            # A derived library default is not an independently stated part value.
            if field == "Value" and not parts[name].get("value"):
                yield dict(reference=name, case=field, status="not_declared")
                continue
            alternate = next(
                (
                    devices[k].get(field)
                    for k in names
                    if devices[k].get(field) and devices[k][field] != row.get(field)
                ),
                None,
            )
            if not alternate:
                yield dict(reference=name, case=field, status="no_contrast")
                continue
            reject(reason, {**devices, name: {**row, field: alternate}})
            yield dict(reference=name, case=field, status="refused")

    extra = "UNPLACED_CONTROL"
    sheet.require(
        extra not in devices and extra not in parts, "reserved reference collision"
    )
    reject("missing device", {**devices, extra: devices[names[0]]})
    yield dict(reference=extra, case="extra", status="refused")


def run(folder, report, walrus=None, *, inventory=False):
    with report.open("x", encoding="utf8") as out:
        for name, source, devices, pads in eagle_campaign.sources(walrus, folder):
            if inventory:
                rows = list(check_inventory(source, devices, pads))
                for row in rows:
                    print(
                        json.dumps(dict(sheet=name, **row), separators=(",", ":")),
                        file=out,
                    )
                print(name, dict(Counter(r["status"] for r in rows)), flush=True)
                continue
            options = list(examples(source, devices, pads))
            sheet.require(options, "no double gaps")
            counts = Counter()
            for i, (a, b) in enumerate(cross_pairs(pads)):
                net, indices, damaged, proof = options[i % len(options)]
                row = disagree(damaged, devices, pads, proof, a, b)
                row.update(
                    sheet=name,
                    input_sha256=sheet.sha(damaged),
                    gap_net=net,
                    wires=indices,
                )
                counts["refused"] += 1
                if "unresolved" in row:
                    counts["unresolved"] += 1
                else:
                    counts["both_pair_errors"] += bool(
                        row["missing"] and row["unexpected"]
                    )
                counts["shares_gap_net"] += net in {pads[a], pads[b]}
                print(json.dumps(row, separators=(",", ":")), file=out)
            out.flush()
            print(name, dict(counts), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument(
        "--walrus",
        type=Path,
        help="use Walrus and the nine Adafruit designs instead of SparkFun",
    )
    parser.add_argument(
        "--inventory",
        action="store_true",
        help="exercise reference inventory disagreements without injecting wire gaps",
    )
    args = parser.parse_args()
    run(args.folder, args.report, args.walrus, inventory=args.inventory)
