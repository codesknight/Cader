"""Score original-resolution CAD line proposals outside prior OCR coverage."""

import cv2
import numpy as np

from . import cad_text_detector as detector
from .sheet_native import window_key

REGION_LIMIT = 2400
FEATURE_LIMIT = 16000


def mask_known(shape, prior):
    mask = np.zeros(shape, np.uint8)
    for key in ("labels", "local", "discovery", "rereads", "second"):
        for t in prior.get(key, ()):
            x, y, r, b, _ = window_key(t)
            mask[max(0, y) : max(0, b + 1), max(0, x) : max(0, r + 1)] = 1
    return mask


def isolate_rules(ink):
    # Odd kernels preserve the original line endpoints.
    thin = ink.copy()
    for h, w in ((1, 37), (37, 1)):
        line = cv2.morphologyEx(
            ink,
            cv2.MORPH_OPEN,
            np.ones((h, w), np.uint8),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        thin[line != 0] = 0
    return thin


def proposals(clean, known, ink):
    height, width = clean.shape
    seen = set()
    for dh, dw in ((3, 7), (7, 3), (3, 15), (15, 3), (3, 3), (3, 27), (27, 3)):
        # Always join the original line-free strokes. Never crop at an OCR edge.
        layer = cv2.dilate(clean, np.ones((dh, dw), np.uint8))
        layer[ink != clean] = 0
        contours, _ = cv2.findContours(layer, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            x, y, w, h = cv2.boundingRect(c)
            if not 4 <= min(w, h) <= 110 or max(w, h) > 540:
                continue
            a, b, w, h = cv2.boundingRect(clean[y : y + h, x : x + w])
            x += a
            y += b
            r = x + w
            bottom = y + h
            if (
                min(w, h) < 4
                or min(w, h) > 88
                or max(w, h) < 8
                or max(w, h) > min(530, 16 * min(w, h))
                or min(x, y, width - r, height - bottom) < 2
            ):
                continue
            box = (x, y, r, bottom)
            if box in seen:
                continue
            seen.add(box)
            if len(seen) > 64000:
                return
            if cv2.countNonZero(known[y:bottom, x:r]) > w * h * 0.12:
                continue
            roi = clean[y:bottom, x:r]
            if not 0.035 * w * h <= cv2.countNonZero(roi) <= 0.72 * w * h:
                continue
            if not np.array_equal(roi, ink[y:bottom, x:r]):
                continue
            yield box


def detect(ink, prior, model=None):
    """Return disjoint measured ink extents, independent of transcription."""
    if ink.ndim != 2 or not 0 < ink.size <= 64_000_000 or ink.dtype != np.uint8:
        raise ValueError("invalid instance input")
    model = detector.current() if model is None else model
    if model is None:
        return []
    known = mask_known(ink.shape, prior)
    clean = isolate_rules(ink)
    pool = []
    vectors = []
    indices = {}
    for x, y, r, b in proposals(clean, known, ink):
        crop = clean[y:b, x:r]
        h, w = crop.shape
        options = []
        for angle in (0, 90, 270):
            cap, length = (w, h) if angle else (h, w)
            if not (8 <= cap <= 88 and 0.24 * cap <= length <= 16 * cap):
                continue
            sample = np.rot90(crop, -(angle // 90)) if angle else crop
            key = (sample.shape, np.packbits(sample).tobytes())
            if key not in indices:
                indices[key] = len(vectors)
                vectors.append(detector.features(sample))
            options.append((angle, indices[key]))
        if options:
            pool.append(((x, y, r, b), options))
        if len(vectors) >= FEATURE_LIMIT:
            break
    if not vectors:
        return []
    scores = detector.predict(np.stack(vectors), model)
    ranked = []
    for box, options in pool:
        x, y, r, b = box
        scores_by_turn = sorted(((float(scores[i]), a) for a, i in options), key=lambda v: -v[0])
        best = scores_by_turn[0][0]
        if best < 0.65:
            continue
        # Keep a full line in preference to a strict subcomponent with a similar score.
        area = (r - x) * (b - y)
        weight = best + 0.075 * min(1, max(r - x, b - y) / 54) + 0.04 * min(1, area / 800)
        ranked.append((weight, box, scores_by_turn))
    known.fill(0)
    result = []
    for _, box, options in sorted(ranked, reverse=True):
        x, y, r, b = box
        if known[y:b, x:r].any():
            continue
        result.append(dict(box=list(box), turns=[[a, round(s, 5)] for s, a in options]))
        known[y:b, x:r] = 1
        if len(result) >= REGION_LIMIT:
            break
    return result


def locate(ink, prior):
    from .sheet_spot_read import choose, read_turns

    model = detector.current()
    if model is None:
        return
    regions = detect(ink, prior, model)
    records, views = read_turns(ink, regions)
    prior["detected"] = regions
    prior["detector_views"] = views
    prior["instances"] = choose(regions, records)
