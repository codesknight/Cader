"""Pixel-only inference with a bounded, source-digest bound set of proposals."""

import argparse
import gzip
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from .small_regions import character_boxes, score_rows, upright, without_rules
from .small_transfer import scores


def _claim(occupied, box, *, check=True):
    """Index occupied pixels by 32 px tiles, suppressing overlapping proposals."""
    x, y, r, b = box
    cells = [
        (a, c) for a in range(x // 32, (r - 1) // 32 + 1) for c in range(y // 32, (b - 1) // 32 + 1)
    ]
    if check and any(
        max(0, min(r, d) - max(x, a)) * max(0, min(b, e) - max(y, c))
        > 0.34 * min((r - x) * (b - y), (d - a) * (e - c))
        for cell in cells
        for a, c, d, e in occupied.get(cell, ())
    ):
        return False
    for cell in cells:
        occupied.setdefault(cell, []).append(box)
    return True


def select(rows, model, limit):
    if not rows:
        return []
    likelihood = scores([region["features"] for region in rows], model)
    ranked = []
    for i, (row, quality) in enumerate(zip(rows, likelihood, strict=True)):
        if quality < 0.18:
            continue
        x, y, r, b = row["box"]
        h, w = (b - y, r - x) if not row["rotation"] else (r - x, b - y)
        if h > 19 or h < 7:
            continue
        # Repeated support across gap scales is useful, but neither a long wire
        # nor a single thin tick should displace an entire word.
        priority = (
            float(quality) + 0.055 * row["hits"] + 0.19 * min(1.0, w / h / 2) - 0.018 * abs(h - 12)
        )
        priority += 0.05 * (not row["rotation"])
        ranked.append((-priority, i))
    # Sparse occupancy by cell, since full engineering pages can reach 64 MP.
    occupied = {}
    selected = []
    for _, i in sorted(ranked):
        row = rows[i]
        if not _claim(occupied, row["box"]):
            continue
        selected.append(
            dict(
                box=row["box"],
                rotation=row["rotation"],
                detector=float(likelihood[i]),
                hits=row["hits"],
            )
        )
        if len(selected) >= limit:
            break
    return selected


def _read(images):
    from rapidocr.ch_ppocr_rec.typings import TextRecInput

    from .sheet_ocr import engine

    # Reuse identical pixel crops only. No spelling or file-level answer cache.
    cache = {}
    keys = []
    todo = []
    for im in images:
        key = im.shape, im.tobytes()
        if key not in cache:
            cache[key] = None
            todo.append(key)
        keys.append(key)
    todo.sort(key=lambda t: t[0][1] / t[0][0])
    rec = engine()._load_rec_model()
    for i in range(0, len(todo), 32):
        batch = todo[i : i + 32]
        views = [
            cv2.cvtColor(np.frombuffer(raw, np.uint8).reshape(shape), cv2.COLOR_GRAY2BGR)
            for shape, raw in batch
        ]
        results = rec(TextRecInput(img=views))
        for k, t, s in zip(batch, results.txts, results.scores, strict=True):
            cache[k] = [t.strip(), float(s)]
    return [cache[k] for k in keys]


def recognize(gray, clean, selected):
    raw = []
    options = []
    for row in selected:
        original = row["rotation"]
        x, y, r, b = row["box"]
        turns = [original]
        if original == 90:
            turns.append(270)
        if min(r - x, b - y) > 0.6 * max(r - x, b - y):
            turns.append(0 if original else 90)
        options.append(turns)
        for angle in turns:
            view = 255 - 255 * upright(clean, row["box"], angle)
            raw.append(np.pad(view, 2, constant_values=255))
    words = iter(_read(raw))
    second = []
    for row, turns in zip(selected, options, strict=True):
        trials = []
        for angle in turns:
            label, score = next(words)
            shape = upright(clean, row["box"], angle).shape
            plausibility = len(label) * shape[0] / max(1, shape[1])
            weight = (
                (score if label else 0) - 0.025 * (angle != turns[0]) - 0.14 * (plausibility > 3.4)
            )
            trials.append((weight, angle, label, score))
        winner = max(trials, key=lambda t: t[0])
        _, row["rotation"], label, score = winner
        row["ambiguity"] = any(s > winner[0] - 0.045 and t != label for s, _, t, _ in trials)
        row["binary"] = [label, score]
        row["characters"], row["weak_cuts"] = character_boxes(clean, row["box"], row["rotation"])
        roi = upright(gray, row["box"], row["rotation"])
        view = np.pad(roi, 2, constant_values=255)
        second.append(cv2.resize(view, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC))
    for row, result in zip(selected, _read(second), strict=True):
        row["grayscale"] = result
    return selected


def tall_windows(rows, selected, model, remaining):
    """Spend only spare OCR slots on visibly tall ink. Never rerank the primary list."""
    if remaining <= 0:
        return []
    candidates = []
    for row in rows:
        x, y, r, b = row["box"]
        h, w = (r - x, b - y) if row["rotation"] else (b - y, r - x)
        if 20 <= h <= 21 and w >= 1.15 * h:
            candidates.append((row, min(1.0, w / h / 2)))
    if not candidates:
        return []
    likelihood = scores([row["features"] for row, _ in candidates], model)
    ranked = sorted(
        (-(float(q) + 0.055 * row["hits"] + 0.19 * aspect), i)
        for i, ((row, aspect), q) in enumerate(zip(candidates, likelihood, strict=True))
        if q >= 0.18
    )
    occupied = {0: {}, 90: {}}
    for row in selected:
        _claim(occupied[row["rotation"] % 180], row["box"], check=False)
    result = []
    for _, i in ranked:
        row = candidates[i][0]
        if _claim(occupied[row["rotation"] % 180], row["box"]):
            result.append(
                dict(
                    box=row["box"],
                    rotation=row["rotation"],
                    detector=float(likelihood[i]),
                    hits=row["hits"],
                    review_only=True,
                    kind="tall_ink",
                )
            )
            if len(result) >= min(96, remaining):
                break
    return result


def _detect(gray, model, limit, cached, tall):
    if (
        gray.ndim != 2
        or not 0 < gray.size <= 64000000
        or gray.dtype != np.uint8
        or type(limit) is not int
        or not 0 < limit <= 2400
    ):
        raise ValueError("invalid small-text request")
    clean = without_rules((gray < 224).astype("uint8"))
    rows = cached if cached is not None else list(score_rows(clean))
    primary = recognize(gray, clean, select(rows, model, limit))
    extra = tall_windows(rows, primary, model, limit - len(primary)) if tall else []
    return primary, recognize(gray, clean, extra) if extra else []


def detect(gray, model, limit=960, cached=None):
    return _detect(gray, model, limit, cached, False)[0]


def detect_review(gray, model, *, limit):
    """Keep supplementary rows out of regular observations and downstream writers."""
    return _detect(gray, model, limit, None, True)


def one(job):
    from .sheet_benchmark import load_gray

    inputs, item, out, model_path, cache, limit = job
    cv2.setNumThreads(1)
    gray = load_gray(inputs, item)
    key = item["id"]
    raw = model_path.read_bytes()
    model = json.loads(raw)["model"]
    cached = None
    if cache:
        with gzip.open(cache / (key + ".json.gz"), "rb") as f:
            packet = json.load(f)
        if packet["source"] != item:
            raise ValueError("different source")
        cached = packet["rows"]
    rows = detect(gray, model, limit, cached)
    data = dict(source=item, rows=rows, limit=limit, model=hashlib.sha256(raw).hexdigest())
    with (out / (key + ".json")).open("x") as f:
        json.dump(data, f, allow_nan=False)
    return len(rows)


def run(inputs, out, model, cache=None, limit=960, workers=2):
    items = list(map(json.loads, (inputs / "manifest.jsonl").read_bytes().splitlines()))
    out.mkdir()
    with ProcessPoolExecutor(workers) as pool:
        futures = [pool.submit(one, (inputs, item, out, model, cache, limit)) for item in items]
        for i, future in enumerate(futures):
            print(i, future.result(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "out", "model"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--limit", type=int, default=960)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    run(**vars(parser.parse_args()))
