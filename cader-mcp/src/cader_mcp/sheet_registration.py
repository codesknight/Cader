"""Optional plot drift diagnostic. Never feeds CAD edits or the strict text metric."""

import cv2
import numpy as np

from .sheet_feedback import coverage


def control_shift(source, plot, targets, box, *, radius=220, limit=8):
    """Estimate the plot offset using surrounding ink, excluding all predicted text."""
    if source.shape != plot.shape or source.ndim != 2 or limit < 1 or limit >= radius:
        raise ValueError("invalid sheet pair")
    x, y, r, b = box
    h, w = source.shape
    left, top = max(limit, x - radius), max(limit, y - radius)
    right, bottom = min(w - limit, r + radius), min(h - limit, b + radius)
    if min(right - left, bottom - top) < 32:
        return
    region = np.s_[top:bottom, left:right]
    keep = np.ones_like(source[region], dtype=np.uint8)
    for a, c, d, e in [*targets, box]:
        u, v = max(0, a - left - 2 * limit), max(0, c - top - 2 * limit)
        z, t = min(right, d + 2 * limit) - left, min(bottom, e + 2 * limit) - top
        if z > u and t > v:
            keep[v:t, u:z] = 0
    ref = source[region] * keep
    if ref.sum() < 200:
        return
    # Demand independent ink in both directions, rejecting lone bus lines.
    ys, xs = np.nonzero(ref)
    if min(np.ptp(xs), np.ptp(ys)) < 48:
        return
    field = plot[top - limit : bottom + limit, left - limit : right + limit]
    cross = cv2.matchTemplate(field, ref, cv2.TM_CCORR)
    score = 2 * cross / (ref.sum() + cv2.matchTemplate(field, keep, cv2.TM_CCORR))
    _, peak, _, (u, v) = cv2.minMaxLoc(score)
    score[max(0, v - 1) : v + 2, max(0, u - 1) : u + 2] = 0
    if (
        peak < 0.42
        or peak - float(score.max()) < 0.05
        or max(abs(u - limit), abs(v - limit)) == limit
    ):
        return
    return u - limit, v - limit


def measure(source, plot, targets, box):
    x, y, r, b = box
    pad = 4
    h, w = source.shape
    if min(x, y, w - r, h - b) < pad:
        return
    ref = source[y - pad : b + pad, x - pad : r + pad]

    def score(dx, dy):
        patch = plot[y + dy - pad : b + dy + pad, x + dx - pad : r + dx + pad]
        if ref.shape != patch.shape:
            return None
        return coverage(ref, patch)["f1"] if ref.any() and patch.any() else 0

    delta = control_shift(source, plot, targets, box)
    result = dict(raw=score(0, 0), control_shift=delta)
    if delta is not None:
        result["registered"] = score(*delta)
    return result
