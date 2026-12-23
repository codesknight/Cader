"""Re-detect small labels in a bounded number of high-density native image crops."""

from collections import Counter

import cv2
import numpy as np

from .sheet_calibration import separate

STRIDE = 352
MARGIN = 64
SIDE = STRIDE + 2 * MARGIN
TILE_LIMIT = 16
READ_LIMIT = 180


def tiles(clean):
    """Vote for patches containing many short character-like strokes, not long wires."""
    votes = Counter()
    contours, _ = cv2.findContours(clean, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if min(w, h) < 2 or not 5 <= max(w, h) <= 48 or max(w, h) > 7 * min(w, h):
            continue
        if len(contour) <= 4 or not 0.075 <= clean[y : y + h, x : x + w].mean() <= 0.78:
            continue
        cell = ((x + w // 2) // STRIDE, (y + h // 2) // STRIDE)
        votes[cell] += 2 if max(w, h) <= 22 else 1
    for col, row in sorted(votes, key=lambda p: (-votes[p], p))[:TILE_LIMIT]:
        if votes[col, row] >= 6:
            yield col * STRIDE - MARGIN, row * STRIDE - MARGIN


def detect(patch):
    """Use the existing local detector only, with native pixels enlarged before detection."""
    from .sheet_ocr import engine

    view = cv2.resize(255 - patch * 255, (736, 736), interpolation=cv2.INTER_LINEAR)
    detector = engine()._load_det_model()
    result = detector(cv2.cvtColor(view, cv2.COLOR_GRAY2BGR))
    if result.boxes is not None:
        for quad in result.boxes:
            yield np.rint(np.asarray(quad) * (SIDE / 736)).astype(int)


def crop_windows(clean, covered):
    height, width = clean.shape
    for left, top in tiles(clean):
        x, y = max(0, left), max(0, top)
        r, b = min(width, left + SIDE), min(height, top + SIDE)
        patch = np.zeros((SIDE, SIDE), np.uint8)
        patch[y - top : b - top, x - left : r - left] = clean[y:b, x:r]
        for quad in detect(patch):
            lo, hi = quad.min(0), quad.max(0) + 1
            # Each position has just one owner. Context near a seam may
            # complete a word, but never accept a word cut at the crop edge.
            center = (lo + hi) * 0.5
            if (
                (lo < 1).any()
                or (hi >= SIDE).any()
                or (center < MARGIN).any()
                or (center >= SIDE - MARGIN).any()
            ):
                continue
            a, c, d, e = cv2.boundingRect(patch[lo[1] : hi[1], lo[0] : hi[0]])
            if not 6 <= min(d, e) <= 60 or max(d, e) > min(350, 16 * min(d, e)):
                continue
            u, v = left + int(lo[0]) + a, top + int(lo[1]) + c
            right, bottom = u + d, v + e
            if min(u, v, width - right, height - bottom) < 3 or covered[v:bottom, u:right].any():
                continue
            glyph = clean[v:bottom, u:right]
            density = float(glyph.mean())
            if not 0.055 < density < 0.70:
                continue
            angle = 90 if e > 1.35 * d else 0
            length, cap = (e, d) if angle else (d, e)
            # Rank multi-glyph runs first. No raw detector score can bypass
            # the separate recognition and native entity checks.
            quality = min(1, length / (2 * cap)) + (cap <= 24) * 0.25 - abs(density - 0.26)
            yield quality, [u, v, right, bottom], angle


def dense_windows(ink, covered):
    clean = separate(ink, 43)
    clean[covered != 0] = 0
    candidates = []
    for _, box, angle in sorted(crop_windows(clean, covered), reverse=True):
        x, y, r, b = box
        if covered[y:b, x:r].any():
            continue
        covered[y:b, x:r] = 1
        candidates.append((box, angle))
        if len(candidates) == READ_LIMIT:
            break
    return clean, candidates
