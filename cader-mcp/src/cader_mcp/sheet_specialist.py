"""Bounded local OCR escalation. Inputs are pixels and previous readings only."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from .sheet_benchmark import load_sheet
from .sheet_calibration import separate
from .sheet_regions import RULE_LENGTH, words


def glyph_boxes(ink, box, angle, text):
    """Split at valleys near proportional character advances. Never sever joined ink."""
    x, y, r, b = box
    word = ink[y:b, x:r]
    if angle:
        word = np.rot90(word, -1)
    lengths = [1 if ord(c) < 128 else 2 for c in text]
    if len(text) < 2 or len(text) > 18 or " " in text or not word.size:
        return []
    width = word.shape[1]
    trace = word.sum(0)
    cuts = [0]
    for f in np.cumsum(lengths)[:-1] / sum(lengths):
        pos = int(round(width * f))
        radius = max(2, int(width / len(text) * 0.4))
        gaps = [
            j
            for j in range(max(cuts[-1] + 2, pos - radius), min(width - 1, pos + radius + 1))
            if trace[j] == 0
        ]
        if not gaps:
            return []
        cuts.append(min(gaps, key=lambda j: abs(j - pos)))
    out = []
    for i, j in zip(cuts, cuts[1:] + [width], strict=True):
        a, c, w, h = cv2.boundingRect(word[:, i:j])
        if not w or not h:
            return []
        out.append(
            [x + c, b - i - a - w, x + c + h, b - i - a]
            if angle
            else [x + i + a, y + c, x + i + a + w, y + c + h]
        )
    return out


def recognize(ink, windows):
    from rapidocr.ch_ppocr_rec.typings import TextRecInput

    from .sheet_ocr import engine

    model = engine()._load_rec_model()
    for first in range(0, len(windows), 32):
        group = windows[first : first + 32]
        inputs = []
        for (x, y, r, b), angle in group:
            roi = ink[y:b, x:r]
            if angle:
                roi = np.rot90(roi, -1)
            pad = max(2, round(roi.shape[0] * 0.16))
            image = np.pad(roi, ((pad, pad), (2 * pad, 2 * pad)))
            inputs.append(cv2.cvtColor(255 - 255 * image, cv2.COLOR_GRAY2BGR))
        result = model(TextRecInput(img=inputs))
        for (box, angle), value, score in zip(group, result.txts, result.scores, strict=True):
            yield dict(box=box, angle=angle, text=value.strip(), score=float(score))


def hard(word):
    return (
        0.72 <= word["score"] < 0.97
        and 2 <= len(word["text"]) <= 14
        and any(ch.isalnum() for ch in word["text"])
    )


def scan(inputs, item, local):
    if local["source"] != item:
        raise ValueError("wrong local OCR")
    cv2.setNumThreads(1)
    ink = separate(load_sheet(inputs, item), RULE_LENGTH)
    known = {(tuple(t["box"]), t["angle"]) for t in local["words"]}
    more = [
        (box, angle)
        for angle in [0, 90]
        for box in words(ink, bool(angle), 540)
        if (tuple(box), angle) not in known
    ]
    added = [t for t in recognize(ink, more) if t["score"] >= 0.72 and 2 <= len(t["text"]) <= 48]
    rows = local["words"] + added
    chars = []
    for i, t in enumerate(rows):
        boxes = glyph_boxes(ink, t["box"], t["angle"], t["text"])
        t["glyphs"] = boxes
        if hard(t) and len(chars) + len(boxes) <= 120:
            chars.extend((i, box, t["angle"]) for box in boxes)
    for (i, _, _), t in zip(chars, recognize(ink, [(b, a) for _, b, a in chars]), strict=True):
        rows[i].setdefault("readings", []).append([t["text"], t["score"]])
    return dict(source=item, words=rows, extended=len(added), character_reads=len(chars))


def work(job):
    inputs, item, local, out = job
    name = item["id"] + ".json"
    data = scan(inputs, item, json.loads((local / name).read_bytes()))
    (out / name).write_text(json.dumps(data), encoding="utf8")
    return item["id"], data["extended"], data["character_reads"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("inputs", "local", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    items = list(map(json.loads, (args.inputs / "manifest.jsonl").read_bytes().splitlines()))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(work, [(args.inputs, t, args.local, args.out) for t in items]):
            print(*result, flush=True)
