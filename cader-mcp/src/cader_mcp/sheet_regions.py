"""Native pixel word windows, directional OCR and optional aligned OCR tool evidence."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from .sheet_benchmark import load_sheet
from .sheet_calibration import separate

# P2 sweep of 2,972 mixed masks selected 96 px, glyph height p01/50/99 = 15/39/90.
RULE_LENGTH = 96


def words(ink, vertical, limit):
    kernel = np.ones((9, 3) if vertical else (3, 9), np.uint8)
    joined = cv2.dilate(ink, kernel)
    contours, _ = cv2.findContours(joined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    found = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        dx, dy = kernel.shape[1] // 2, kernel.shape[0] // 2
        x += dx
        y += dy
        w -= 2 * dx
        h -= 2 * dy
        length, height = (h, w) if vertical else (w, h)
        if not (9 <= height <= 90 and 1.25 * height <= length <= min(580, 16 * height)):
            continue
        if x < 5 or y < 5 or x + w + 5 >= ink.shape[1] or y + h + 5 >= ink.shape[0]:
            continue
        patch = ink[y : y + h, x : x + w]
        if vertical:
            patch = np.rot90(patch, -1)
        density = patch.mean()
        if not 0.065 < density < 0.58:
            continue
        trace = patch.sum(axis=0)
        if patch.sum(axis=1).max() >= 0.94 * length or trace.max() >= height and height > 50:
            continue
        starts = np.flatnonzero(np.diff(np.r_[0, trace > 0, 0]) == 1)
        if len(starts) < 2 and length < 2.1 * height:
            continue
        quality = min(1, length / (2 * height)) + min(1, len(starts) / 4) - abs(density - 0.23)
        found.append((quality, [x, y, x + w, y + h]))
    return [b for _, b in sorted(found, reverse=True)[:limit]]


def read_words(job):
    from rapidocr.ch_ppocr_rec.typings import TextRecInput

    from .sheet_ocr import engine

    inputs, item, out, limit = job
    cv2.setNumThreads(1)
    clean = separate(load_sheet(inputs, item), RULE_LENGTH)
    windows = []
    for vertical in (True, False):
        for box in words(clean, vertical, limit):
            windows.append((box, 90 if vertical else 0))
    rec = engine()._load_rec_model()
    candidates = []
    for i in range(0, len(windows), 32):
        group = windows[i : i + 32]
        patches = []
        for (x, y, r, b), angle in group:
            word = clean[y:b, x:r]
            if angle:
                word = np.rot90(word, -1)
            pad = max(2, round(word.shape[0] * 0.12))
            patches.append(cv2.cvtColor(255 - 255 * np.pad(word, pad), cv2.COLOR_GRAY2BGR))
        result = rec(TextRecInput(img=patches))
        for (box, angle), text, score in zip(group, result.txts, result.scores, strict=True):
            if score >= 0.65 and 2 <= len(text.strip()) <= 60:
                candidates.append(dict(box=box, angle=angle, text=text.strip(), score=float(score)))
    (out / (item["id"] + ".json")).write_text(
        json.dumps(dict(source=item, words=candidates)), encoding="utf8"
    )
    return item["id"], len(windows), len(candidates), sum(t["score"] >= 0.94 for t in candidates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--limit", type=int, default=160)
    args = parser.parse_args()
    items = list(map(json.loads, (args.inputs / "manifest.jsonl").read_bytes().splitlines()))
    args.out.mkdir(exist_ok=False)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(read_words, [(args.inputs, t, args.out, args.limit) for t in items]):
            print(*result, flush=True)


if __name__ == "__main__":
    main()
