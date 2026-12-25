"""Evaluate the same per-sheet OCR window limits and a detector ranking ablation."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from .corpus_audit import digest
from .corpus_benchmark import verify
from .small_assess import _read, pair
from .small_read import select


def compare(base, prior, cache, predicted, model):
    verify(base)
    totals = Counter()
    score_model = _read(model)["model"]
    signature = digest(model)
    # Force a constant probability in the ablation. Multi-scale voting and NMS stay active.
    flat = dict(score_model, weight=[0] * len(score_model["weight"]))
    for item in map(json.loads, (base / "inputs/manifest.jsonl").read_bytes().splitlines()):
        file = item["id"] + ".json"
        before = _read(prior / file)
        after = _read(predicted / file)
        with gzip.open(cache / (file + ".gz"), "rb") as stream:
            pool = json.load(stream)
        if any(d["source"] != item for d in (before, after, pool)):
            raise ValueError("wrong source")
        if after["model"] != signature:
            raise ValueError("wrong ranker")
        budget = min(len(before["rows"]), len(after["rows"]))
        totals["per_method"] += budget
        if not budget:
            continue
        ref = _read(base / "reference" / file)
        for tag, packet in (("prior", before), ("current", after)):
            for i, row in pair(ref, packet["rows"][:budget]):
                if row is not None:
                    totals[tag + "_matched"] += 1
                    totals[tag + "_exact"] += int(row["binary"][0] == ref["labels"][i]["value"])
        for tag, m in (("unranked", flat), ("ranked", score_model)):
            # Before text recognition, compare the original 0 / 90 degree hypotheses.
            rows = select(pool["rows"], m, budget)
            totals[tag + "_windows"] += len(rows)
            totals[tag + "_matched"] += sum(row is not None for _, row in pair(ref, rows))
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("base", "prior", "cache", "predicted", "model"):
        parser.add_argument(key, type=Path)
    print(json.dumps(compare(**vars(parser.parse_args()))))
