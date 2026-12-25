"""Compare rankers on frozen pixel proposals under identical per-sheet window budgets."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

import cv2

from .corpus_audit import digest
from .corpus_benchmark import verify
from .native_text_catalog_split import rows
from .sheet_benchmark import load_gray
from .small_assess import _read, pair
from .small_read import recognize, select, without_rules


def _cache(before, readings):
    cache = {}
    for proposal, result in zip(before, readings, strict=True):
        if (
            proposal["box"] != result["box"]
            or proposal["hits"] != result["hits"]
            or abs(proposal["detector"] - result["detector"]) > 1e-9
        ):
            raise ValueError("old ranking mismatch")
        cache[tuple(proposal["box"]), proposal["rotation"]] = result
    return cache


def _predict(item, old, new, region, observed, limit, gray):
    if any(packet["source"] != item for packet in (region, observed, limit)):
        raise ValueError("wrong page")
    if observed["model"] != old["digest"] or observed["limit"] != 1440:
        raise ValueError("unknown reading model or limit")
    baseline, candidate = (select(region["rows"], x["values"], 1440) for x in (old, new))
    cache = _cache(baseline, observed["rows"])
    budget = min(len(limit["rows"]), len(baseline), len(candidate))
    expanded = min(len(baseline), len(candidate))
    options = [dict(r) for r in candidate[:budget]]
    missing = []
    for row in options:
        key = tuple(row["box"]), row["rotation"]
        result = cache.get(key)
        if result is None:
            missing.append(row)
        else:
            row.update({k: result[k] for k in ("binary", "rotation")})
    if missing:
        recognize(gray, without_rules((gray < 224).astype("uint8")), missing)
    return dict(
        source=item,
        budget=budget,
        expanded=expanded,
        uncached=len(missing),
        before=baseline[:expanded],
        after=candidate[:expanded],
        previous=observed["rows"][:budget],
        current=options,
    )


def predict(inputs, previous, budget, model, dest):
    cv2.setNumThreads(1)
    dest.mkdir()

    def rank(path):
        return dict(digest=digest(path), values=_read(path)["model"])

    old = rank(previous / "aligned/ranker.json")
    new = rank(model)
    with (dest / "manifest.jsonl").open("x") as f:
        for item in rows(inputs / "manifest.jsonl"):
            gray = load_gray(inputs, item)
            name = item["id"] + ".json"
            with gzip.open(previous / "regions" / (name + ".gz"), "rb") as region:
                packet = json.load(region)
            data = _predict(
                item,
                old,
                new,
                packet,
                _read(previous / "extended" / name),
                _read(budget / name),
                gray,
            )
            file = dest / name
            with file.open("x") as result:
                json.dump(data, result, allow_nan=False)
            receipt = dict(source=item, old=old["digest"], new=new["digest"], sha256=digest(file))
            f.write(json.dumps(receipt) + "\n")


def measure(reference, data):
    n, m = data["budget"], data["expanded"]
    if not 0 <= n <= m <= 1440 or any(
        len(data[tag]) != size
        for tag, size in (("before", m), ("after", m), ("previous", n), ("current", n))
    ):
        raise ValueError("window budget mismatch")
    totals = Counter(budget=n, expanded=m, pages=1, uncached=data["uncached"])
    for key in ("before", "after"):
        totals[key] = sum(entry is not None for _, entry in pair(reference, data[key][:n]))
        totals[key + "_expanded"] = sum(
            entry is not None for _, entry in pair(reference, data[key])
        )
    for key in ("previous", "current"):
        for i, row in pair(reference, data[key]):
            if row is not None:
                totals[key + "_matched"] += 1
                totals[key + "_exact"] += int(row["binary"][0] == reference["labels"][i]["value"])
    totals["improved"] = int(totals["current_exact"] > totals["previous_exact"])
    totals["regressed"] = int(totals["current_exact"] < totals["previous_exact"])
    return totals


def score(base, previous, model, dest):
    verify(base)
    result = Counter()
    for item, witness in zip(
        rows(base / "inputs/manifest.jsonl"), rows(dest / "manifest.jsonl"), strict=True
    ):
        file = item["id"] + ".json"
        source = dest / file
        if (
            item != witness["source"]
            or witness["old"] != digest(previous / "aligned/ranker.json")
            or witness["new"] != digest(model)
            or witness["sha256"] != digest(source)
        ):
            raise ValueError("unbound trial")
        data = _read(source)
        if data["source"] != item:
            raise ValueError("prediction source")
        result.update(measure(_read(base / "reference" / file), data))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="command", required=True)
    for command, args in (
        ("predict", ("inputs", "previous", "budget", "model", "dest")),
        ("score", ("base", "previous", "model", "dest")),
    ):
        mode = cli.add_parser(command)
        for arg in args:
            mode.add_argument(arg, type=Path)
    options = vars(parser.parse_args())
    if options.pop("command") == "predict":
        predict(**options)
    else:
        print(json.dumps(score(**options)))
