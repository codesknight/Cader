"""Audit completeness and damaged-file identity of offline EAGLE campaign reports."""

import argparse
import hashlib
import json
from collections import Counter
from itertools import groupby
from pathlib import Path

import eagle_campaign
import walrus_sheet as sheet
from walrus_sheet import require


class Population:
    """Index possible coordinate replacements once, outside the repair solver."""

    def __init__(self, data, options):
        self.options = options
        self.tokens = {}
        self.data = data
        wires = list(sheet.WIRE.finditer(data))
        counts = Counter()
        for net, choices in options.items():
            for i, (axis, old, new) in choices:
                token = (i, axis)
                require(
                    token not in self.tokens and 0 <= i < len(wires),
                    "ambiguous injection",
                )
                wire = wires[i]
                previous = f'{axis}="{old}"'.encode()
                require(wire[0].count(previous) == 1 and old != new, "stale coordinate")
                start = wire.start() + wire[0].index(previous)
                self.tokens[token] = (
                    net,
                    start,
                    start + len(previous),
                    f'{axis}="{new}"'.encode(),
                    1 << len(self.tokens),
                )
                counts[i] += 1
        # [z^k] product(1 + endpoints_on_wire * z). One choice per distinct wire.
        self.counts = [1] + [0] * 8
        for n in counts.values():
            for k in range(8, 0, -1):
                self.counts[k] += n * self.counts[k - 1]
        self.offset = min((t[1] for t in self.tokens.values()), default=0)
        self.prefix = hashlib.sha256(data[: self.offset])

    def identify(self, row, size):
        changes = row["changes"]
        require(
            len(changes) == size and len({i for i, _ in changes}) == size,
            "wrong wire count",
        )
        digest = self.prefix.copy()
        offset = self.offset
        nets = set()
        mask = 0
        for i, axis in sorted(changes):
            require(type(i) is int and (i, axis) in self.tokens, "unexpected wire")
            net, start, end, bits, bit = self.tokens[i, axis]
            nets.add(net)
            digest.update(self.data[offset:start])
            digest.update(bits)
            offset = end
            mask |= bit
        digest.update(self.data[offset:])
        require(row["input_sha256"] == digest.hexdigest(), "damaged hash mismatch")
        require(
            type(row["nets"]) is int and row["nets"] == len(nets), "wrong net count"
        )
        return mask


def check_group(population, size, sample, rows):
    expected = population.counts[size]
    quota = expected if sample is None else min(sample, expected)
    selected = None
    if quota < expected:
        selected = {
            sum(population.tokens[i, edit[0]][4] for _, i, edit in group)
            for group in eagle_campaign.cases(population.options, size, sample)
        }
    seen = set()
    by_nets = {}
    reasons = Counter()
    for row in rows:
        mask = population.identify(row, size)
        require(mask not in seen, "duplicate case")
        seen.add(mask)
        status = row["status"]
        require(status in ("refused", "recovered"), "incorrect or unknown outcome")
        if status == "refused":
            require(
                isinstance(row.get("reason"), str) and row["reason"], "missing reason"
            )
            reasons[row["reason"]] += 1
        else:
            require(
                type(row.get("missing")) is int and row["missing"] >= 0,
                "bad pair count",
            )
        by_nets.setdefault(row["nets"], Counter())[status] += 1
    require(
        len(seen) == quota and (selected is None or seen == selected),
        "incomplete or different sample",
    )
    return dict(
        population=expected,
        tested=len(seen),
        recovered=len(seen) - reasons.total(),
        refused=reasons.total(),
        by_nets=by_nets,
        reasons=reasons,
    )


def audit(sources, files, sizes, sample):
    populations = {
        n: Population(data, sheet.shortfalls(data, dev, pads))
        for n, data, dev, pads in sources
    }
    pending = {
        (name, k) for name, pop in populations.items() for k in sizes if pop.counts[k]
    }
    results = []
    for path in files:
        with path.open(encoding="utf8") as stream:
            for key, group in groupby(
                map(json.loads, stream), key=lambda r: (r["sheet"], r["size"])
            ):
                name, k = key
                require(key in pending and type(k) is int, "unknown or repeated group")
                stats = check_group(populations[name], k, sample, group)
                pending.remove(key)
                results.append(dict(sheet=name, size=k, **stats))
    require(not pending and results, "missing report groups")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boards", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("reports", type=Path, nargs="+")
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--walrus", type=Path)
    sources.add_argument("--sparkfun", action="store_true")
    count = parser.add_mutually_exclusive_group(required=True)
    count.add_argument("--sample", type=int)
    count.add_argument("--all", action="store_true")
    parser.add_argument(
        "--sizes", type=int, nargs="+", required=True, choices=range(2, 9)
    )
    args = parser.parse_args()
    if args.sample is not None and args.sample < 1:
        parser.error("sample must be positive")
    if len(args.sizes) != len(set(args.sizes)):
        parser.error("repeated size")
    rows = audit(
        eagle_campaign.sources(args.walrus, args.boards),
        args.reports,
        args.sizes,
        args.sample,
    )
    with args.output.open("x", encoding="utf8") as f:
        json.dump(rows, f, indent=2)
    for size in args.sizes:
        print(
            size,
            {
                key: sum(r[key] for r in rows if r["size"] == size)
                for key in ("population", "tested", "recovered", "refused")
            },
        )
