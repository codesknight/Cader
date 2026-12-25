"""Fit a visual binary verifier on isolated AutoCAD print data, separated by source word."""

import argparse
import json
import math
import random
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .cad_print_data import crop, inventory
from .text_verifier import features


def alternatives(value, rng):
    i = rng.randrange(len(value))
    group = next(
        (
            s
            for s in (
                "0OQD",
                "I1L7",
                "2Z",
                "B8R3",
                "5S6",
                "9GP",
                "UVW",
                "KHNX",
                "EF",
                "CTJ",
                "YV",
                "口日目",
                "工王干",
                "电申田",
                "人入大",
            )
            if value[i] in s
        ),
        None,
    )
    if not group:
        group = (
            "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            if value[i].isascii()
            else "开关断路电气控制柜设备"
        )
    yield value[:i] + rng.choice(group.replace(value[i], "")) + value[i + 1 :]
    if len(value) > 1:
        yield value[:-1] if rng.random() < 0.5 else value[1:]


def collect(root):
    items, signature = inventory(root)
    rng = random.Random(327)
    data = []
    counts = Counter()
    for part, row in items:
        text = row["text"]
        if len(text) == 1 and rng.random() > 0.16:
            continue
        raw = crop(root, row)
        for h in (11, 16, 22):
            h = min(h, raw.shape[0])
            w = round(raw.shape[1] * h / raw.shape[0])
            if not 1 < w <= 300:
                continue
            line = (
                cv2.resize(raw * 255, (w, h), interpolation=cv2.INTER_AREA)
                > rng.choice((65, 100, 130))
            ).astype(np.uint8)
            for p, word in enumerate((text, *alternatives(text, rng))):
                entry = features(line, word)
                if entry:
                    counts[part] += 1
                    data.append((part, int(not p), entry[0]))
    return data, signature, counts


def train(data):
    pairs = [(y, x) for part, y, x in data if part == "fit"]
    x = np.asarray([x for y, x in pairs], dtype=np.float64)
    y = np.asarray([y for y, x in pairs])
    mean = x.mean(axis=0)
    scale = x.std(axis=0).clip(0.001)
    design = np.column_stack([np.ones(len(y)), (x - mean) / scale])
    coef = np.zeros(design.shape[1])
    for _ in range(25):
        prob = 1 / (1 + np.exp(-np.clip(design @ coef, -25, 25)))
        grad = design.T @ (prob - y) + coef
        hess = (design.T * (prob * (1 - prob))) @ design + np.eye(len(coef))
        step = np.linalg.solve(hess, grad)
        coef -= step
        if np.linalg.norm(step) < 1e-8:
            break
    weights = coef[1:] / scale
    bias = coef[0] - mean @ weights
    return [round(float(v), 8) for v in (bias, *weights)]


def run(root, output):
    cv2.setNumThreads(1)
    data, signature, counts = collect(root)
    model = train(data)
    print(signature, counts, flush=True)
    for split in ("fit", "development", "validation"):
        stats = Counter()
        for part, label, vec in data:
            if split != part:
                continue
            score = 1 / (1 + math.exp(-min(30, max(-30, model[0] + np.dot(model[1:], vec)))))
            stats[label] += 1
            for cut in (0.2, 0.5, 0.75, 0.9, 0.95, 0.98):
                stats[label, cut] += score >= cut
        print(split, dict(stats), flush=True)
    with output.open("x") as f:
        json.dump(dict(corpus=signature, weights=model), f)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.corpus, args.output)
