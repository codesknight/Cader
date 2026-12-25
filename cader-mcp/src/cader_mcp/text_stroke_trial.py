"""Optional local print trials. Do not widen the final two-pixel proof window."""

import cv2
import numpy as np


def flat_envelope(pts, width, glyph):
    """Bound the swept segments and miter joins of a constant-width open polyline."""
    if not 3 < width <= 12 or not 2 <= len(pts) <= 16:
        return False
    delta = np.diff(pts.astype(float), axis=0)
    lengths = np.linalg.norm(delta, axis=1)
    if not np.all(lengths > 0):
        return False
    normals = delta[:, ::-1] * [-1, 1] / lengths[:, None]
    radius = width / 2
    offsets = radius * np.abs(normals)
    extent = np.maximum(np.vstack(([0, 0], offsets)), np.vstack((offsets, [0, 0])))
    if len(pts) > 2:
        cosine = (normals[:-1] * normals[1:]).sum(axis=1)
        if (cosine <= -0.95).any():
            return False
        join = radius * (normals[:-1] + normals[1:]) / (1 + cosine[:, None])
        extent[1:-1] = np.maximum(extent[1:-1], np.abs(join))
    if (pts - extent < 0).any() or (pts + extent > np.array(glyph.shape[::-1]) - 1).any():
        return False
    center = np.zeros_like(glyph)
    cv2.polylines(center, [pts], False, 1, 1)
    return bool(center.any() and not (center & (1 - glyph)).any())


def weight_vote(clean, row, decision):
    """Demand a stable nonnumeric word, high contrast and a measured advantage over its rival."""
    from .text_corroborate import _fit, corroborate

    text, turn = decision["value"], row["rotation"]
    if decision["score"] < 0.985 or text.isdigit() or len(text) < 3:
        return False
    rival = {row["binary"][0], row["grayscale"][0]} - {text}
    if len(rival) != 1:
        return False
    other = rival.pop()
    if not other.isalnum() or len(other) > 12:
        return False
    label = dict(value=text, rotation=turn)
    if corroborate(clean, label, row["box"], "uncertain") != "supported":
        return False
    x, y, r, b = row["box"]
    patch = np.rot90(clean[y:b, x:r], -turn // 90)
    source = cv2.GaussianBlur(patch.astype(np.float32), (3, 3), 0.6)
    selected = _fit(source, text)
    alternative = _fit(source, other)
    return bool(selected and alternative and selected[0] - alternative[0] >= 0.04 / len(text))


def cap_preview(ink, old, new, before, edits):
    """Explain only excess round caps on blank paper, after independent local replay.

    This does not override the DXF guard or constitute a print pass. Only a
    separately reopened frozen print can tell if any original pixels moved.
    """
    from .local_vectors import _index, _owned
    from .sheet_spotter import isolate_rules

    preview = np.zeros_like(ink)
    outside = old != new
    clean = isolate_rules(ink)
    rows = before["entities"]
    index = _index(rows)
    for edit in edits:
        x, y, r, b = edit["box"]
        outside[y - 2 : b + 2, x - 2 : r + 2] = False
        if not edit.get("arbitration", {}).get("weight_checked"):
            continue
        status, ids = _owned(ink, clean, rows, index, edit["box"], dense=True, flat=True)
        if status != "trial":
            return False
        for i in ids:
            e = rows[i]
            if e["width"] <= 3 or e["closed"]:
                continue
            pts = np.array(e["points"]) * [1, -1]
            if not np.array_equal(pts, np.rint(pts)):
                continue
            pts = pts.astype(np.int32)
            if flat_envelope(pts - [x - 2, y - 2], e["width"], ink[y - 2 : b + 2, x - 2 : r + 2]):
                cv2.polylines(preview, [pts], False, 1, round(e["width"]))
    return bool(
        outside.any() and np.all(preview[outside]) and not (ink[outside] | new[outside]).any()
    )
