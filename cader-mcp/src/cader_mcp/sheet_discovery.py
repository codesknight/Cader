"""Find additional native text windows using grid barriers and multiscale clustering."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from .sheet_benchmark import load_sheet
from .sheet_calibration import separate
from .sheet_specialist import recognize

LIMIT = 120
SUPPLEMENT = 160


def excluded(shape, prior):
    covered = np.zeros(shape, np.uint8)
    for group in ("labels", "local", "discovery"):
        for t in prior.get(group, []):
            cv2.fillConvexPoly(covered, np.asarray(t["quad"], dtype=np.int32), 1)
    return covered


def clusters(clean, grid, covered, angle, spread):
    """Group close strokes without bridging a grid boundary or an existing reading."""
    kernel = np.ones((3, spread), np.uint8)
    joined = cv2.dilate(clean, kernel.T if angle else kernel)
    joined[grid != 0] = 0
    contours, _ = cv2.findContours(joined, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if min(w, h) < 6 or max(w, h) > 500:
            continue
        a, c, d, e = cv2.boundingRect(clean[y : y + h, x : x + w])
        x += a
        y += c
        r, b = x + d, y + e
        length, height = (e, d) if angle else (d, e)
        if not 7 <= height <= 86 or not 0.38 * height <= length <= 15 * height:
            continue
        if min(x, y, clean.shape[1] - r, clean.shape[0] - b) < 6:
            continue
        if covered[y:b, x:r].any() or grid[y:b, x:r].any():
            continue
        word = clean[y:b, x:r]
        if angle:
            word = word.T
        trace = word.sum(0)
        density = trace.sum() / word.size
        if not 0.065 < density < 0.6 or word.sum(1).max() >= 0.94 * length:
            continue
        runs = np.flatnonzero(np.diff(np.r_[0, trace > 0, 0])).reshape(-1, 2)
        single = length < 1.3 * height
        if single:
            if angle or length < 0.46 * height or length > 62 or density < 0.12:
                continue
            score = 1 - abs(length / height - 0.89) - abs(density - 0.27)
        else:
            # Multiple upright components aligned to a common cap line are strong evidence.
            if len(runs) < 2 or len(runs) > 18:
                continue
            tall = sum(cv2.boundingRect(word[:, i:j])[3] >= 0.66 * height for i, j in runs)
            if tall < max(2, len(runs) * 0.5):
                continue
            score = tall / len(runs) + min(len(runs), 5) * 0.09 - abs(density - 0.24)
        yield (float(score), [x, y, r, b], angle, single)


def windows(clean, grid, covered):
    found = {}
    for spread in (5, 15):
        for angle in (0, 90):
            for item in clusters(clean, grid, covered, angle, spread):
                found[tuple(item[1])] = item
    selected = []
    counts = {0: 0, 90: 0, "single": 0}
    # Keep a quota for each orientation and isolated glyphs. Fill unused slots in score order.
    ranked = sorted(found.values(), reverse=True)
    for spare in (False, True):
        for _, box, angle, single in ranked:
            key = "single" if single else angle
            if not spare and counts[key] >= (24 if single else 48):
                continue
            x, y, r, b = box
            if covered[y:b, x:r].any():
                continue
            covered[y:b, x:r] = 1
            counts[key] += 1
            selected.append((box, angle))
            if len(selected) == LIMIT:
                return selected
    return selected


def read_candidates(clean, candidates):
    result = []
    if not candidates:
        return result
    for t in recognize(clean, candidates):
        text = t["text"]
        if (
            not 1 <= len(text) <= 48
            or not text.isprintable()
            or not any(ch.isalnum() for ch in text)
            or any(ch in '{}\\%"<>' or ord(ch) > 65535 for ch in text)
            or not (0.96 if len(text) == 1 else 0.82) <= t["score"] <= 1
        ):
            continue
        x, y, r, b = t["box"]
        result.append(
            dict(
                text=text,
                score=t["score"],
                angle=t["angle"],
                confirmed=False,
                quad=[[x, y], [r - 1, y], [r - 1, b - 1], [x, b - 1]],
            )
        )
    return result


def supplement(ink, covered):
    """Cluster strokes between rules after removing the already-read text areas."""
    # Separate short table edges, then stop the dilation at each edge. A narrow
    # kernel along the cap axis keeps rows apart even with a one-pixel gap.
    clean = separate(ink, 39)
    rules = ink - clean
    mask = clean.copy()
    mask[covered > 0] = 0
    pool = {}
    for angle in (0, 90):
        for height, width in ((1, 7), (5, 23)):
            kernel = np.ones((height, width), np.uint8)
            joined = cv2.dilate(mask, kernel.T if angle else kernel)
            joined[rules > 0] = 0
            contours, _ = cv2.findContours(joined, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                x, y, w, h = cv2.boundingRect(contour)
                if min(w, h) < 7 or max(w, h) > 460:
                    continue
                a, c, d, e = cv2.boundingRect(mask[y : y + h, x : x + w])
                x += a
                y += c
                r, b = x + d, y + e
                length, cap = (e, d) if angle else (d, e)
                if min(d, e) < 7 or cap > 70 or not 0.5 * cap < length <= 12 * cap:
                    continue
                if min(x, y, ink.shape[1] - r, ink.shape[0] - b) < 3:
                    continue
                if covered[y:b, x:r].any() or rules[y:b, x:r].any():
                    continue
                sample = mask[y:b, x:r]
                if angle:
                    sample = sample.T
                density = sample.mean()
                if not 0.075 < density < 0.62:
                    continue
                lengths = sample.sum(1)
                if lengths.max() > 0.90 * length and length > 1.5 * cap:
                    continue
                trace = sample.sum(0)
                runs = np.flatnonzero(np.diff(np.r_[0, trace > 0, 0])).reshape(-1, 2)
                # Keep connected script and single glyphs as candidates. Avoid
                # promoting isolated thin lines on either axis to a reading.
                single = length <= 1.20 * cap
                if single and angle:
                    continue
                if len(runs) > 20 or not np.any(trace >= 0.40 * cap):
                    continue
                tall = sum(cv2.boundingRect(sample[:, i:j])[3] > 0.55 * cap for i, j in runs)
                if tall < 0.45 * len(runs):
                    continue
                rank = (
                    tall / len(runs)
                    + min(0.32, len(runs) * 0.08)
                    + 0.18 * (cap <= 20)
                    - abs(float(density) - 0.25)
                )
                key = (x, y, r, b)
                pool[key] = max((rank, angle, single), pool.get(key, (-1, 0, False)))
    candidates = []
    ranked = sorted(pool, key=pool.get, reverse=True)
    counts = {0: 0, 90: 0, "single": 0}
    for fill in (False, True):
        for box in ranked:
            x, y, r, b = box
            _, angle, single = pool[box]
            key = "single" if single else angle
            if not fill and counts[key] >= (32 if single else 64):
                continue
            if covered[y:b, x:r].any():
                continue
            covered[y:b, x:r] = 1
            candidates.append((list(box), angle))
            counts[key] += 1
            if len(candidates) >= SUPPLEMENT:
                return read_candidates(clean, candidates)
    return read_candidates(clean, candidates)


def discover(inputs, item, prior):
    if prior["source"] != item:
        raise ValueError("wrong OCR source")
    cv2.setNumThreads(1)
    ink = load_sheet(inputs, item)
    if "discovery" in prior:
        original = prior["discovery"]
    else:
        clean = separate(ink, 61)
        candidates = windows(clean, ink - clean, excluded(ink.shape, prior))
        original = read_candidates(clean, candidates)
    covered = excluded(ink.shape, dict(prior, discovery=original))
    return original + supplement(ink, covered)


def work(job):
    inputs, prior, out, item = job
    name = item["id"] + ".json"
    rows = discover(inputs, item, json.loads((prior / name).read_bytes()))
    with (out / name).open("x", encoding="utf8") as stream:
        json.dump(dict(source=item, local=rows), stream)
    return (
        item["id"],
        len(rows),
        sum(len(t["text"]) == 1 for t in rows),
        sum(t["angle"] == 90 for t in rows),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "prior", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    items = list(map(json.loads, (args.inputs / "manifest.jsonl").read_bytes().splitlines()))
    args.out.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(work, [(args.inputs, args.prior, args.out, t) for t in items]):
            print(*result, flush=True)
