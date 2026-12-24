"""Train a proposal classifier on P2 layers, engineering glyphs and synthetic linework."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .cad_ocr_train import rows
from .cad_text_detector import decode, encode, features, predict


def drawings(rng):
    h = int(rng.integers(10, 55))
    w = int(rng.integers(8, h * 4))
    img = np.zeros((h, w), np.uint8)
    t = int(rng.integers(1, 4))
    for _ in range(int(rng.integers(1, 6))):
        x, r = sorted(map(int, rng.integers(0, w, 2)))
        y, b = sorted(map(int, rng.integers(0, h, 2)))
        kind = rng.integers(6)
        if kind == 0:
            cv2.rectangle(img, (x, y), (r, b), 1, t)
        elif kind == 1:
            cv2.circle(img, (x, y), max(3, (r - x) // 2), 1, t)
        elif kind == 2:
            cv2.line(img, (x, y), (r, b), 1, t)
        elif kind == 3:
            cv2.line(img, (0, b), (w - 1, b), 1, t)
        elif kind == 4:
            cv2.line(img, (x, 0), (x, h - 1), 1, t)
        else:
            cv2.line(img, (r, y), (x, b), 1, t)
    return img


def dataset(folder, part, seen):
    train = part == "train"
    rng = np.random.default_rng({"train": 71, "development": 72, "test": 73}[part])
    records = []
    kinds = []
    pool = []

    def add(image, kind):
        x, y, w, h = cv2.boundingRect(image)
        if min(w, h) < 4 or max(w, h) > 640:
            return
        sample = image[y : y + h, x : x + w]
        sig = hashlib.sha256(f"{h}/{w}".encode() + np.packbits(sample).tobytes()).digest()
        if sig in seen:
            return
        seen.add(sig)
        records.append(features(sample))
        kinds.append(kind)

    for row, images in rows(folder, part):
        if row["tag"] == "p2":
            if row["unique"]["clean"]:
                add(images[1], "label")
            add(images[2], "rules")
        elif row["unique"]:
            pool.append(images[0])
            if len(pool) <= 2400:
                add(images[0], "glyph")

    for _ in range(3400 if train else 500):
        h = int(rng.integers(9, 45))
        parts = []
        for _ in range(int(rng.integers(1, 8))):
            img = pool[int(rng.integers(len(pool)))]
            ratio = img.shape[1] / img.shape[0]
            w = max(3, round(h * rng.uniform(0.46, 1.15) * ratio))
            part = cv2.resize(img.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA)
            parts.extend(
                [
                    (part > rng.uniform(0.21, 0.63)).astype(np.uint8),
                    np.zeros((h, int(rng.integers(0, h // 3 + 1))), np.uint8),
                ]
            )
        add(np.hstack(parts), "composed")
    for _ in range(7600 if train else 2600):
        add(drawings(rng), "linework")
    return (
        np.stack(records),
        np.asarray(kinds),
        np.array([k not in ("linework", "rules") for k in kinds], np.float32),
    )


def fit(x, y):
    rng = np.random.default_rng(317)
    mean = x.mean(0)
    scale = 1 / np.maximum(x.std(0), 0.12)
    x = (x - mean) * scale
    p = [
        rng.normal(0, 0.08, (208, 48)).astype(np.float32),
        np.zeros(48, np.float32),
        rng.normal(0, 0.1, (48, 1)).astype(np.float32),
        np.zeros(1, np.float32),
    ]
    u, v = ([np.zeros_like(w) for w in p] for _ in range(2))
    for _ in range(32):
        order = rng.permutation(len(x))
        for start in range(0, len(y), 128):
            i = order[start : start + 128]
            a = x[i]
            hidden = np.maximum(0, a @ p[0] + p[1])
            prob = 1 / (1 + np.exp(-np.clip(hidden @ p[2] + p[3], -25, 25)))
            delta = (prob - y[i, None]) / len(i)
            dh = (delta @ p[2].T) * (hidden > 0)
            for j, g in enumerate([a.T @ dh, dh.sum(0), hidden.T @ delta, delta.sum(0)]):
                u[j] = 0.9 * u[j] + 0.1 * g
                v[j] = 0.999 * v[j] + 0.001 * g * g
                p[j] -= 0.001 * u[j] / (np.sqrt(v[j]) + 1e-7)
    return mean, scale, *p


def evaluate(scores, kinds, threshold):
    return {
        str(k): dict(
            total=int((kinds == k).sum()), detected=int((scores[kinds == k] >= threshold).sum())
        )
        for k in sorted(set(kinds))
    }


def train(folder, out):
    seen = set()
    x, groups, y = dataset(folder, "train", seen)
    model = fit(x, y)
    raw = encode(model)
    digest = hashlib.sha256(raw).hexdigest()
    model = decode(raw, digest)
    dev, dev_k, target = dataset(folder, "development", seen)
    scores = predict(dev, model)
    # Prefer the lowest cutoff that rejects 97% of the held-out negatives.
    threshold = next(
        (i / 100 for i in range(50, 101) if (scores[target == 0] >= i / 100).mean() <= 0.03), 1.0
    )
    summary = dict(
        sha256=digest,
        train=dict(Counter(groups)),
        threshold=threshold,
        development=evaluate(scores, dev_k, threshold),
    )
    out.mkdir(exist_ok=False, parents=True)
    (out / "regions.bin").write_bytes(raw)
    (out / "development.json").write_text(json.dumps(summary, indent=2))
    test, test_k, _ = dataset(folder, "test", seen)
    summary["test"] = evaluate(predict(test, model), test_k, threshold)
    (out / "report.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    train(args.folder, args.out)
