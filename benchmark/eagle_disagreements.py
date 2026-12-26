"""Negative controls on frozen sheets: two wire gaps plus a board disagreement."""

import argparse
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import eagle_holdout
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
    if proof["assignments"] != expected or proof["faults"] != original_gaps["faults"]:
        raise AssertionError("wrong assignment or break evidence")
    # Compare all unordered terminal pairs independently of the solver's grouping.
    missed = set(original_gaps["missing"])
    missing, unexpected = [], []
    for pair in combinations(sorted(pads), 2):
        p, q = pair
        should = changed[p] == changed[q]
        actual = pads[p] == pads[q] and pair not in missed
        if should and not actual:
            missing.append(pair)
        if actual and not should:
            unexpected.append(pair)
    if missing != proof["missing"] or unexpected != proof["unexpected"]:
        raise AssertionError("wrong pair counts or locations")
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


def run(folder, report):
    with report.open("x", encoding="utf8") as out:
        for name, source, devices, pads, _ in eagle_holdout.inputs(
            folder, eagle_holdout.SPARKFUN
        ):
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
                counts["both_pair_errors"] += bool(row["missing"] and row["unexpected"])
                counts["shares_gap_net"] += net in {pads[a], pads[b]}
                print(json.dumps(row, separators=(",", ":")), file=out)
            out.flush()
            print(name, dict(counts), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    run(args.folder, args.report)
