"""Re-run the audited P3.51 same-net subset and additional BME280 failures."""

import argparse
import hashlib
import json
from collections import Counter
from itertools import chain
from pathlib import Path

import eagle_campaign as campaign
import walrus_sheet as sheet

BASELINE = "5a83c3548b8e0dcea54cf4ddcd7c7800b02afa1b46832d7345473c67eed93b91"
REMAINING = "957d3f515866266f54a301bd723917363512b346caa2639184022948bff7eded"


def remaining(reports):
    """Read a frozen export of all P3.52 refusals, independent of current rules."""
    cases = {}
    for report in reports:
        with report.open(encoding="utf8") as stream:
            for line in stream:
                row = json.loads(line)
                digest = row["input_sha256"]
                sheet.require(
                    row["status"] == "refused"
                    and digest not in cases
                    and len(digest) == 64,
                    "invalid refusal record",
                )
                cases[digest] = row
    signature = hashlib.sha256("".join(sorted(cases)).encode()).hexdigest()
    sheet.require(len(cases) == 7969 and signature == REMAINING, "wrong P3.52 cohort")
    return cases


def selected(reports):
    cases = {}
    identities = []
    for report in reports:
        with report.open(encoding="utf8") as stream:
            for line in stream:
                row = json.loads(line)
                name, size, digest = row["sheet"], row["size"], row["input_sha256"]
                nets, status = row["nets"], row["status"]
                if nets != 1 and not (name.startswith("q280/") and size >= 7):
                    continue
                sheet.require(digest not in cases, "duplicate damaged input")
                cases[digest] = row
                identities.append(repr((name, size, digest, status, nets)) + "\n")
    signature = hashlib.sha256("".join(sorted(identities)).encode()).hexdigest()
    sheet.require(signature == BASELINE, "wrong P3.51 cohort or prior outcomes")
    return cases


def replay(sources, cases, output):
    lookup = {}
    for name, sch, devices, pads in sources:
        options = sheet.shortfalls(sch, devices, pads)
        by_tip = {
            (i, e[0]): (net, i, e)
            for net, changes in options.items()
            for i, e in changes
        }
        lookup[name] = sch, devices, pads, by_tip
    transitions = Counter()
    with output.open("x", encoding="utf8") as out:
        for digest, row in cases.items():
            name = row["sheet"]
            sch, devices, pads, by_tip = lookup[name]
            group = tuple(by_tip[i, key] for i, key in row["changes"])
            sheet.require(
                len(group) == len({i for _, i, _ in group}) == row["size"],
                "invalid wire selection",
            )
            result = campaign.trial(sch, devices, pads, group)
            sheet.require(
                result["input_sha256"] == digest and result["nets"] == row["nets"],
                "different damaged input",
            )
            sheet.require(result["status"] != "wrong", "incorrect acceptance")
            cohort = "same_net" if row["nets"] == 1 else "multi_net"
            transitions[cohort, row["status"], result["status"]] += 1
            result.update(sheet=name, size=row["size"], previous=row["status"])
            print(json.dumps(result, separators=(",", ":")), file=out)
    return transitions


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("walrus", "adafruit", "sparkfun", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("reports", type=Path, nargs="+")
    parser.add_argument("--remaining", action="store_true")
    args = parser.parse_args()
    sources = chain(
        campaign.sources(args.walrus, args.adafruit),
        campaign.sources(None, args.sparkfun),
    )
    select = remaining if args.remaining else selected
    print(replay(sources, select(args.reports), args.output))
