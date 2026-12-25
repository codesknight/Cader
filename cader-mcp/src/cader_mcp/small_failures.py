"""After scoring only: locate the last surviving geometric evidence for missed small labels."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

import numpy as np

from .corpus_benchmark import digest, projected, verify
from .small_assess import _linked, _read, pair
from .small_read import select


def _bounds(rows):
    return np.asarray([(*row["box"], row["rotation"]) for row in rows], int).reshape(-1, 5)


def _near(boxes, point):
    x, y = point
    a, b, r, d, angle = boxes.T
    return angle[(a <= x + 5) & (r >= x - 5) & (b <= y + 5) & (d >= y - 5)]


def explain(point, angle, candidates, selected, limited, readings):
    """Nearest surviving stage, regardless of content. Nearby boxes can be unrelated ink."""
    if angle in _near(readings, point):
        return "already_assigned"
    if angle % 180 in _near(limited, point):
        return "orientation"
    if angle % 180 in _near(selected, point):
        return "window_limit"
    possible = _near(candidates, point)
    if angle % 180 in possible:
        return "threshold_or_overlap"
    return "axis" if len(possible) else "no_region"


def audit(base, prior, cache, predicted, model):
    verify(base)
    ranker = _read(model)["model"]
    signature = digest(model)
    stats = Counter()
    for item in map(json.loads, (base / "inputs/manifest.jsonl").read_bytes().splitlines()):
        key = item["id"]
        with gzip.open(cache / (key + ".json.gz"), "rb") as f:
            raw = json.load(f)
        frozen = _read(predicted / (key + ".json"))
        if raw["source"] != item or frozen["source"] != item or signature != frozen["model"]:
            raise ValueError("unverified observations")
        original = raw["rows"]
        selected = select(original, ranker, len(original))
        limited = selected[: frozen["limit"]]
        outputs = frozen["rows"]
        if [v["box"] for v in limited] != [v["box"] for v in outputs]:
            raise ValueError("ranking drift")
        stages = [_bounds(arr) for arr in (original, selected, limited, outputs)]
        ref = _read(base / "reference" / (key + ".json"))
        cad = _read(prior / (key + ".cad.json"))
        _, linked, _ = _linked(cad, ref, item)
        for i, row in pair(ref, outputs):
            if i in linked:
                continue
            label = ref["labels"][i]
            if row is not None:
                matched = label["value"] in (row["binary"][0], row["grayscale"][0])
                stats["exact_in_view" if matched else "paired_no_exact"] += 1
            else:
                xy = projected(label["anchor"], ref["transform"])
                stats[explain(xy, round(label["rotation"]) % 360, *stages)] += 1
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "prior", "cache", "predicted", "model"):
        parser.add_argument(arg, type=Path)
    print(json.dumps(audit(**vars(parser.parse_args()))))
