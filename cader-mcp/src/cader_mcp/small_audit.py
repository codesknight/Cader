"""Score only completed local trial files. Never import benchmark data in the writer."""

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2

from .corpus_benchmark import verify as benchmark
from .small_assess import _linked, compare
from .small_guard import verify
from .small_replay import read


def check(base, prior, predictions, folder, item):
    cv2.setNumThreads(1)
    stats = verify(base / "inputs", prior, predictions, folder, item)
    key = item["id"]
    file = key + ".cad.json"
    ref = read(base / "reference" / (key + ".json"))
    rows, links, old = _linked(read(prior / file), ref, item)
    current = folder if stats["added"] else prior
    after, final, new = _linked(read(current / file), ref, item)
    if after[: len(rows)] != rows:
        raise ValueError("changed existing text")
    extra = Counter(s for s, j in final.values() if j >= len(rows))
    extra["no_reference"] = stats["added"] - sum(extra.values())
    groups = compare(ref, read(predictions / (key + ".json"))["rows"], links, final)
    return dict(
        stats=stats, extra=extra, groups=groups, strict_change=new["strict"] - old["strict"]
    )


def summarize(details):
    from collections import defaultdict

    totals = Counter()
    extra = Counter()
    groups = defaultdict(Counter)
    for d in details.values():
        stats = d["stats"]
        totals.update(
            pages=1,
            strict_change=d["strict_change"],
            unsafe=int(not stats["safe"]),
            reopened=int(stats["added"] > 0),
            lower=int(stats.get("preview_delta", 0) < 0),
        )
        totals.update("issue_" + key for key in stats["issues"])
        totals.update({k: v for k, v in stats.items() if k not in ("issues", "safe")})
        extra.update(d["extra"])
        for k, v in d["groups"].items():
            groups[k].update(v)
    return dict(totals=totals, extra=extra, groups=groups, details=details)


def run(base, prior, predictions, folder, dest, subset=False):
    benchmark(base)
    items = list(map(json.loads, (base / "inputs/manifest.jsonl").read_bytes().splitlines()))
    if subset:
        items = [v for v in items if (folder / (v["id"] + ".receipt.json")).is_file()]
    if not items:
        raise ValueError("missing receipts")
    with ProcessPoolExecutor(2) as pool:
        jobs = {v["id"]: pool.submit(check, base, prior, predictions, folder, v) for v in items}
        details = {k: future.result() for k, future in jobs.items()}
    report = summarize(details)
    with dest.open("x") as stream:
        json.dump(report, stream, indent=2)
    print(report["totals"], report["extra"], report["groups"]["all"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "prior", "predictions", "folder", "dest"):
        cli.add_argument(arg, type=Path)
    cli.add_argument("--subset", action="store_true")
    run(**vars(cli.parse_args()))
