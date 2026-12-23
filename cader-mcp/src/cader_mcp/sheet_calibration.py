"""Measure text scale and rule-removal tradeoffs on P2 masks without storing literals."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def separate(mixed, length):
    lines = np.zeros_like(mixed)
    for shape in ((1, length), (length, 1)):
        lines |= cv2.morphologyEx(mixed, cv2.MORPH_OPEN, np.ones(shape, np.uint8))
    return mixed & (1 - lines)


def calibrate(folder):
    samples = {
        s["id"]: s for s in map(json.loads, (folder / "samples.jsonl").read_bytes().splitlines())
    }
    sizes = []
    errors = {n: [0, 0, 0, 0] for n in (20, 28, 36, 48, 64, 80, 96)}
    checked = set()
    for row in map(json.loads, (folder / "ocr.jsonl").read_bytes().splitlines()):
        item = samples[row["id"]]
        if item["family"] != row["family"] or item["id"] in checked:
            raise ValueError("inconsistent P2 pair")
        checked.add(item["id"])
        layers = []
        for key in ("input", "text_mask", "geometry_mask"):
            path = (folder / row[key]).resolve(strict=True)
            if not path.is_relative_to(folder.resolve()):
                raise ValueError("nonlocal P2 mask")
            layers.append(
                (cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 0) > 0).astype(np.uint8)
            )
        mixed, text, wire = layers
        if not np.array_equal(mixed, text | wire):
            raise ValueError("wrong layers")
        _, _, w, h = cv2.boundingRect(text)
        vertical = round(item["label"]["rotation"]) % 180 == 90
        sizes.append(w if vertical else h)
        for length, counts in errors.items():
            out = separate(mixed, length)
            counts[0] += int((out & text).sum())
            counts[1] += int(text.sum())
            counts[2] += int(out.sum())
            counts[3] += int(mixed.sum())
    if not sizes or len(checked) != len(samples):
        raise ValueError("missing P2 masks")
    scores = {
        n: dict(recall=a / b, f1=2 * a / (b + c), unfiltered=2 * b / (b + d))
        for n, (a, b, c, d) in errors.items()
    }
    return dict(
        samples=len(checked),
        families=len({s["family"] for s in samples.values()}),
        height=np.percentile(sizes, [1, 10, 50, 90, 99]).tolist(),
        scores=scores,
        length=max(scores, key=lambda k: scores[k]["f1"]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    opts = parser.parse_args()
    print(json.dumps(calibrate(opts.dataset), indent=2))
