"""Replay audited endpoint campaigns using independent segment XML inspections."""

import argparse
import json
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import groupby
from pathlib import Path

import eagle_campaign as campaign
import walrus_sheet as sheet
from eagle_audit import Population, check_group
from walrus_sheet import require

LIMIT = sheet.D("0.6")


def isolation(wires, segments, tokens):
    """A removed interval must be outside every other repair's search area."""
    owner = {i: k for k, segment in enumerate(segments) for i in segment[1]}
    active = {owner[i] for i, _ in tokens}
    for (i, key), (_, _, (_, old, new)) in tokens.items():
        tip = wires[i][int(key[-1]) - 1]
        axis = "xy".index(key[0])
        delta = abs(sheet.D(old) - sheet.D(new))
        require(tip[axis] == sheet.D(old) and delta > 0, "invalid change")
        for k in active - {owner[i]}:
            for j in segments[k][1]:
                if all(
                    min(pair) - LIMIT - delta <= x <= max(pair) + LIMIT + delta
                    for x, pair in zip(tip, zip(*wires[j], strict=True), strict=True)
                ):
                    raise ValueError("dependent segments: use full XML replay")
    return owner


class Replay:
    def __init__(self, source):
        data, devices, pads = self.source = source
        options = sheet.shortfalls(*source)
        self.population = Population(data, options)
        self.tokens = {
            (i, e[0]): (net, i, e) for net, items in options.items() for i, e in items
        }
        _, wires, segments, _ = sheet.inspect_sheet(*source)
        self.owner = isolation(wires, segments, self.tokens)
        self.solve = lru_cache(maxsize=4096)(self._solve)

    def _solve(self, k, selection):
        # Parse the damaged XML. No injected coordinates, expected repairs or
        # previous results are passed to the planner.
        data, devices, pads = self.source
        edits = {i: self.tokens[i, key][2] for i, key in selection}
        damaged = sheet.patch(data, edits)
        try:
            proof, wires, segments, points = sheet.inspect_sheet(damaged, devices, pads)
            require(not proof["unexpected"], "invalid limit or short")
            faults = [f["segment"] for f in proof["faults"]]
            if not faults:
                return [], None
            if faults != [k]:
                raise AssertionError("nonlocal fault")
            plan = sheet.segment_edits(wires, segments[k], points, LIMIT)
        except ValueError as err:
            return [], str(err)
        # Check byte identity separately, outside the solver. This is a property
        # of disjoint replacements; a mismatch must abort, never become refusal.
        changes = {i: change for i, _, _, change in plan}
        if len(changes) == len(plan) and sheet.patch(damaged, changes) != data:
            raise AssertionError("local XML mismatch")
        return plan, None

    def run(self, row):
        parts = defaultdict(list)
        for i, key in sorted(row["changes"]):
            parts[self.owner[i]].append((i, key))
        plans = []
        for k, selection in sorted(parts.items()):
            edits, reason = self.solve(k, tuple(selection))
            if reason:
                return "refused", reason
            plans.append((k, edits))
        try:
            actual = sheet.combine(plans)
        except ValueError as err:
            return "refused", str(err)
        inverse = {}
        for i, key in row["changes"]:
            _, old, new = self.tokens[i, key][2]
            inverse[i] = key, new, old
        if actual != inverse:
            raise AssertionError("incorrect acceptance")
        return "recovered", None

    def replay(self, rows, size, sample):
        counts, reasons = Counter(), Counter()
        checks = set()

        def checked():
            for row in rows:
                yield row  # check_group validates the digest before resuming.
                status, reason = self.run(row)
                transition = row["status"] + "->" + status
                counts[transition] += 1
                if reason:
                    reasons[reason] += 1
                key = transition, reason, row["nets"] == 1
                if key not in checks:
                    group = [self.tokens[i, field] for i, field in row["changes"]]
                    full = campaign.trial(*self.source, group)
                    require(
                        full["input_sha256"] == row["input_sha256"]
                        and full["status"] == status
                        and full.get("reason") == reason,
                        "XML cross-check mismatch",
                    )
                    checks.add(key)

        old = check_group(self.population, size, sample, checked())
        return dict(
            tested=old["tested"],
            transitions=counts,
            reasons=reasons,
            xml_checks=len(checks),
        )


def run(sources, batches):
    solvers = {name: Replay((data, dev, pads)) for name, data, dev, pads in sources}
    results = []
    for files, sizes, sample in batches:
        pending = {
            (name, size)
            for name, s in solvers.items()
            for size in sizes
            if s.population.counts[size]
        }
        for path in files:
            with path.open(encoding="utf8") as stream:
                for (name, size), rows in groupby(
                    map(json.loads, stream), key=lambda r: (r["sheet"], r["size"])
                ):
                    require(
                        type(size) is int and (name, size) in pending,
                        "unexpected group",
                    )
                    pending.remove((name, size))
                    stats = solvers[name].replay(rows, size, sample)
                    print(
                        name,
                        size,
                        stats["tested"],
                        dict(stats["transitions"]),
                        flush=True,
                    )
                    results.append(dict(sheet=name, size=size, **stats))
        require(not pending, "incomplete batch")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("walrus", "adafruit", "sparkfun", "reports", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    root = args.reports
    results = run(
        campaign.sources(args.walrus, args.adafruit),
        [
            ([root / "expanded.jsonl"], range(2, 6), None),
            ([root / "sample678.jsonl"], range(6, 9), 10000),
        ],
    )
    results += run(
        campaign.sources(None, args.sparkfun),
        [
            (
                [root / f"{file}.jsonl" for file in ("fourprojects", "seven", "eight")],
                range(2, 9),
                None,
            )
        ],
    )
    require(sum(row["tested"] for row in results) == 926971, "unexpected total")
    with args.output.open("x", encoding="utf8") as out:
        json.dump(results, out, indent=2)
