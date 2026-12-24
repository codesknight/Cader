"""Fit spherical class prototypes using P2 clean training words and private CAD glyphs."""

import argparse
import json
from collections import Counter, defaultdict

import cv2
import numpy as np

from .cad_ocr import Classifier, encode, feature, join, segments, valid_symbol
from .cad_ocr_dataset import digest, file_digest, panels, unpack_mask, write


def rows(folder, split):
    frozen = json.loads((folder / "frozen.json").read_bytes())
    part = folder / split
    meta = frozen["parts"][split]
    if (
        file_digest(folder / "split.json") != frozen["plan"]
        or file_digest(part / "records.jsonl") != meta["rows"]
        or file_digest(part / "images.bin") != meta["images"]
    ):
        raise ValueError("changed frozen corpus")
    with (part / "images.bin").open("rb") as stream:
        for raw in (part / "records.jsonl").read_bytes().splitlines():
            row = json.loads(raw)
            if stream.tell() != row["offset"]:
                raise ValueError("wrong row offset")
            data = stream.read(row["size"])
            if digest(data) != row["sha256"]:
                raise ValueError("wrong sample digest")
            if row["tag"] == "font":
                yield row, [unpack_mask(data, row["shape"])]
            else:
                yield row, [np.rot90(p, -row["turn"]) for p in panels(data)]


def vectors(folder):
    for row, images in rows(folder, "train"):
        value = row["value"]
        if row["tag"] == "font":
            if row["unique"]:
                yield value, images[0], "font"
        elif row["unique"]["clean"] and all(valid_symbol(c) for c in value):
            glyphs = segments(images[1])
            if len(glyphs) == len(value):
                for char, glyph in zip(value, glyphs, strict=True):
                    yield char, glyph, "p2"


def prototypes(features, limit):
    """Farthest-first initialisation followed by within-class spherical k-means."""
    x = np.stack(features)
    centers = [x[0]]
    best = x @ x[0]
    for _ in range(min(len(x), limit) - 1):
        i = int(best.argmin())
        if best[i] >= 0.998:
            break
        centers.append(x[i])
        best = np.maximum(best, x @ x[i])
    centers = np.stack(centers)
    for _ in range(6):
        assignment = np.einsum("ik,jk->ij", x, centers).argmax(1)
        groups = np.zeros_like(centers)
        np.add.at(groups, assignment, x)
        norms = np.linalg.norm(groups, axis=1)
        keep = norms > 0
        updated = groups[keep] / norms[keep, None]
        if np.array_equal(centers, updated):
            break
        centers = updated
    return centers


def fit(folder):
    features = defaultdict(list)
    counts = Counter()
    seen = set()
    for c, image, origin in vectors(folder):
        v = feature(image)
        if v is not None and (c, v.tobytes()) not in seen:
            seen.add((c, v.tobytes()))
            features[c].append(v)
            counts[origin] += 1
    labels = []
    centers = []
    for c, group in sorted(features.items()):
        values = prototypes(group, 24 if c.isascii() else 10)
        labels.extend([c] * len(values))
        centers.extend(values)
    return Classifier(labels, np.stack(centers), 0.9, 0.05), dict(
        features=counts, classes=len(features), prototypes=len(centers)
    )


def predictions(model, folder, split):
    records = []
    glyphs = []
    for row, images in rows(folder, split):
        if row["tag"] == "font":
            if not row["unique"]:
                continue
            variants = [("font", [images[0]])]
        else:
            variants = [
                (name, segments(images[i]))
                for name, i in (("clean", 1), ("mixed", 3), ("source", 0))
                if row["unique"][name]
            ]
        for name, pieces in variants:
            records.append((name, row, len(glyphs), len(glyphs) + len(pieces)))
            glyphs.extend(pieces)
    results = model.classify(glyphs)
    for name, row, i, j in records:
        yield name, row, join(results[i:j])


def choose(dev):
    # Maximise coverage under a predeclared 98% precision target on both
    # clean P2 words and independently rendered development-font characters.
    choices = []
    values = {}
    for kind in ("font", "clean"):
        values[kind] = np.asarray(
            [
                (r["score"], r["margin"], r["text"] == row["value"])
                for name, row, r in dev
                if name == kind and r
            ]
        ).reshape(-1, 3)
    for score in (0.75, 0.80, 0.84, 0.87, 0.89, 0.91, 0.93, 0.95, 0.97):
        for margin in (0.01, 0.02, 0.03, 0.04, 0.06, 0.08, 0.10, 0.12, 0.15):
            info = {}
            for key, arr in values.items():
                passed = arr[(arr[:, 0] >= score) & (arr[:, 1] >= margin)]
                if len(passed) < (20 if key == "clean" else 100) or passed[:, 2].mean() < 0.98:
                    break
                info[key] = dict(kept=len(passed), correct=int(passed[:, 2].sum()))
            if len(info) == 2:
                choices.append((sum(s["kept"] for s in info.values()), score, margin, info))
    if not choices:
        raise ValueError("insufficient development precision")
    return max(choices)


def train(folder, out):
    model, stats = fit(folder)
    print(stats, flush=True)
    dev = list(predictions(model, folder, "development"))
    _, model.score, model.margin, held = choose(dev)
    fingerprint = file_digest(folder / "frozen.json")
    raw = encode(model, fingerprint)
    out.mkdir(exist_ok=False, parents=True)
    (out / "characters.bin").write_bytes(raw)
    write(
        out / "training.json",
        dict(
            **stats,
            selected=held,
            score=model.score,
            margin=model.margin,
            sha256=digest(raw),
            corpus=fingerprint,
        ),
    )
    print(model.score, model.margin, held, digest(raw), flush=True)


if __name__ == "__main__":
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    train(args.folder, args.output)
