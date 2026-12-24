"""Measure text instances and character boxes using only source ink."""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Instance:
    """A half-open image box and a tight mask, never including separated rules."""

    box: list[int]
    glyph: np.ndarray
    separated: bool
    crossed: bool


def _runs(active):
    return np.flatnonzero(np.diff(np.r_[0, active, 0])).reshape(-1, 2).tolist()


def _bounds(mask):
    x, y, w, h = cv2.boundingRect(mask)
    return [x, y, x + w, y + h]


def extract(ink, region=None):
    """Read one supplied word crop, or a local proposal within a larger sheet.

    A long line separated through the glyph is useful for inspection but
    disqualifies the instance from automatic native writing.
    """
    if ink.ndim != 2 or not ink.size:
        return
    h, w = ink.shape
    x, y, r, b = region if region is not None else (0, 0, w, h)
    if not (0 <= x < r <= w and 0 <= y < b <= h and (r - x) * (b - y) <= 1_000_000):
        return
    cap = min(r - x, b - y)
    if cap < 5:
        return
    pad = min(64, max(12, cap)) if region is not None else 0
    left, top = max(0, x - pad), max(0, y - pad)
    raw = (ink[top : b + pad, left : r + pad] > 0).astype(np.uint8)
    u, v = x - left, y - top
    a, c = u + r - x, v + b - y
    rules = np.zeros_like(raw)
    length = max(11, round((1.4 if pad else 0.45) * cap)) | 1
    for axis in (0, 1):
        lines, start, stop = (raw, u, a) if not axis else (raw.T, v, c)
        long = cv2.morphologyEx(
            lines,
            cv2.MORPH_OPEN,
            np.ones((1, length), np.uint8),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        target = rules.T if axis else rules
        for j in np.flatnonzero(long.any(axis=1)):
            for lo, hi in _runs(long[j]):
                if not pad or lo <= start - 3 or hi >= stop + 3:
                    target[j, lo:hi] = 1
    residual = raw & (1 - rules)
    _, ids, parts, _ = cv2.connectedComponentsWithStats(residual)
    if len(parts) > 512:
        return
    selected = []
    for i, (p, q, width, height, n) in enumerate(parts[1:].tolist(), 1):
        if n < 2 or not (u <= p + width / 2 < a and v <= q + height / 2 < c):
            continue
        if not pad:
            if abs(q + height / 2 - h / 2) > h * 0.3 or abs(p + width / 2 - w / 2) > w * 0.47:
                continue
        elif min(p - u, q - v, a - p - width, c - q - height) < -min(5, cap * 0.15):
            return
        selected.append(i)
    if not selected:
        return
    mask = np.isin(ids, selected).astype(np.uint8)
    start_x, t, e, d = _bounds(mask)
    if min(e - start_x, d - t) < 5:
        return
    if pad and (e - start_x < 0.50 * (r - x) or d - t < 0.48 * (b - y)):
        return
    glyph = mask[t:d, start_x:e]
    if not 0.035 < glyph.mean() < 0.78 or (residual[t:d, start_x:e] - glyph).any():
        return
    return Instance(
        [left + start_x, top + t, left + e, top + d],
        glyph,
        bool(rules[v:c, u:a].any()),
        bool(rules[t:d, start_x:e].any()),
    )


def _necks(line, start_x, r, h):
    """Accept a narrow join only when there is tall ink on both sides."""
    if r - start_x <= 1.45 * h:
        return [r]
    region = line[:, start_x:r]
    counts = region.sum(axis=0)
    # A short cross-stroke touches both letters. A uniform wide glyph
    # has no isolated neck and stays together.
    cuts = []
    for start, end in _runs(counts <= max(1, h // 12)):
        p = (start + end) // 2
        if p < 0.35 * h or r - start_x - p < 0.35 * h:
            continue
        if (
            min(
                counts[max(0, start - h // 3) : start].max(initial=0),
                counts[end : end + h // 3].max(initial=0),
            )
            < h * 0.45
        ):
            continue
        cuts.append(p + start_x)
    if len(cuts) > 24:
        return [r]
    bounds = [start_x, *cuts, r]
    if any(w < 0.3 * h or w > 1.4 * h for w in np.diff(bounds)):
        return [r]
    return bounds[1:]


def split(line):
    """Infer tight character boxes from a single upright word, without a transcript."""
    if line.ndim != 2 or not line.size or line.size > 1_000_000:
        return []
    word = (line > 0).astype(np.uint8)
    x, y, r, b = _bounds(word)
    h = b - y
    if h < 5:
        return []
    runs = _runs(word.any(axis=0))
    if len(runs) > 144:
        return []
    gaps = [a - c for (_, c), (a, _) in zip(runs, runs[1:], strict=False)]
    space = sorted(gaps)[len(gaps) * 2 // 3] if gaps else 0
    groups = []
    for start_x, end in runs:
        if groups:
            a, c = groups[-1]
            gap = start_x - c
            # Reconnect a narrow radical separated by a short internal gap.
            if (
                gap <= max(1, h * 0.09)
                and end - a <= 1.14 * h
                and min(c - a, end - start_x) < 0.4 * h
                and (gap * 2 <= space or min(c - a, end - start_x) < 0.15 * h)
            ):
                groups[-1][1] = end
                continue
        groups.append([start_x, end])
    boxes = []
    for left, right in groups:
        for stop in _necks(word, left, right, h):
            a, c, d, e = _bounds(word[:, left:stop])
            if e > c:
                boxes.append([a + left, c, d + left, e])
            left = stop
    return boxes if len(boxes) <= 48 else []


def adjacent(ink, box, angle, *, wide=False):
    """Look for same-line ink beyond a singleton, stopping at cell walls."""
    x, y, r, b = box
    h = r - x if angle else b - y
    dx = round((5.0 if wide else 1.55) * h)
    pad = max(3, round(0.25 * h))
    a, c = (pad, dx) if angle else (dx, pad)
    if min(x - a, y - c, ink.shape[1] - r - a, ink.shape[0] - b - c) < 0:
        # Clip safely at sheet edges and retain the singleton's local origin.
        px, py = max(0, a - x), max(0, c - y)
        crop = ink[max(0, y - c) : b + c, max(0, x - a) : r + a]
        crop = np.pad(
            crop,
            ((py, b - y + 2 * c - py - crop.shape[0]), (px, r - x + 2 * a - px - crop.shape[1])),
        )
    else:
        crop = ink[y - c : b + c, x - a : r + a]
    patch = np.rot90(crop, -int(angle) // 90)
    for side in (patch[:, :dx][:, ::-1], patch[:, -dx:]):
        walls = np.flatnonzero(side.mean(axis=0) >= 0.94)
        side = side[:, : int(walls[0]) if len(walls) else dx]
        if not side.size:
            continue
        body = side[pad : pad + h].copy()
        # Remove frame edges while retaining the aligned stroke extent.
        body[body.mean(axis=1) > 0.9] = 0
        for u, v in _runs(body.any(axis=0)):
            if u > (4.5 if wide else 0.48) * h or not 0.22 * h <= v - u <= 1.35 * h:
                continue
            _, top, _, bottom = _bounds(body[:, u:v])
            if top <= 0.2 * h and bottom >= 0.8 * h and body[:, u:v].mean() >= 0.045:
                return True
    return False
