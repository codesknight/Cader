"""Offline cross-net fault injection on the frozen public sheets. Never writes a drawing."""

import argparse
import json
import random
from collections import Counter
from itertools import combinations, islice
from pathlib import Path

import eagle_holdout
import walrus_sheet as sheet


def sources(walrus, boards):
    if walrus is None:
        for name, sch, devices, pads, _ in eagle_holdout.inputs(
            boards, eagle_holdout.SPARKFUN
        ):
            yield name, sch, devices, pads
        return
    devices, pads = sheet.reference(walrus)
    original = sheet.read(walrus / (sheet.PREFIX + ".sch"))
    sheet.require(sheet.sha(original) == sheet.ORIGINAL, "unknown Walrus source")
    yield "Walrus", original, devices, pads
    for name, sch, devices, pads, _ in eagle_holdout.inputs(
        boards, eagle_holdout.CASES | eagle_holdout.HOLDOUT
    ):
        yield name, sch, devices, pads


def cases(options, size, sample):
    """Sample distinct endpoint sets without privileging the first nets in XML order."""
    choices = [
        (net, wire, edit) for net, items in options.items() for wire, edit in items
    ]
    pool = (
        group
        for group in combinations(choices, size)
        if len({item[1] for item in group}) == size
    )
    if sample is None:
        yield from pool
        return
    rng = random.Random(344 + size)
    selected = list(islice(pool, sample))
    for count, group in enumerate(pool, start=sample + 1):
        i = rng.randrange(count)
        if i < sample:
            selected[i] = group
    yield from selected


def trial(original, devices, pads, group):
    edits = {i: entry for _, i, entry in group}
    damaged = sheet.patch(original, edits)
    record = dict(
        input_sha256=sheet.sha(damaged),
        changes=[(i, entry[0]) for i, entry in edits.items()],
        nets=len({n for n, _, _ in group}),
    )
    try:
        result, actions, before, _ = sheet.repair(
            damaged, devices, pads, sheet.D("0.6")
        )
    except ValueError as e:
        record.update(status="refused", reason=str(e))
    else:
        inverse = {i: (key, new, old) for i, (key, old, new) in edits.items()}
        record.update(
            status="recovered"
            if result == original and actions == inverse
            else "wrong",
            missing=len(before["missing"]),
        )
    return record


def run(walrus, boards, dest, sizes, sample):
    with dest.open("x", encoding="utf8") as out:
        for size in sizes:
            for name, original, devices, pads in sources(walrus, boards):
                counts = Counter()
                options = sheet.shortfalls(original, devices, pads)
                for group in cases(options, size, sample):
                    row = trial(original, devices, pads, group)
                    print(
                        json.dumps(
                            dict(sheet=name, size=size, **row), separators=(",", ":")
                        ),
                        file=out,
                    )
                    counts[row["status"]] += 1
                    if row["status"] == "wrong":
                        raise AssertionError(
                            "accepted drawing or edit set differs from original"
                        )
                out.flush()
                print(name, size, dict(counts), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("walrus", type=Path, nargs="?")
    parser.add_argument(
        "--sparkfun",
        action="store_true",
        help="only the four frozen SparkFun projects, omit the Walrus path",
    )
    parser.add_argument("boards", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument(
        "--sizes", type=int, nargs="+", choices=range(2, 9), required=True
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--sample", type=int, help="maximum per sheet and size")
    mode.add_argument(
        "--all", action="store_true", help="exhaustive, may run for many hours"
    )
    args = parser.parse_args()
    if (args.walrus is None) != args.sparkfun:
        parser.error("supply a Walrus path or --sparkfun, not both")
    if args.sample is not None and args.sample < 1:
        parser.error("sample must be positive")
    if len(set(args.sizes)) != len(args.sizes):
        parser.error("duplicate size")
    run(args.walrus, args.boards, args.report, args.sizes, args.sample)
