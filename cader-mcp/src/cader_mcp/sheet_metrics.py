"""Measure visible ink separately from the TrueType advance and baseline."""

from functools import lru_cache
from typing import NamedTuple

import cv2
import numpy as np

from .sheet_fonts import face_for


class Bounds(NamedTuple):
    left: float
    descent: float
    width: int
    height: int
    cap: int
    advance: float


@lru_cache(maxsize=2048)
def bounds(style, value):
    """Measure the glyph run from a left-baseline origin, retaining side bearings."""
    if style not in ("CADER", "CADER_SONG") or not value or len(value) > 48:
        return
    face = face_for(style)
    if not face:
        return
    bitmap, (dx, dy) = face.getmask2(value, mode="L", anchor="ls")
    if not min(bitmap.size):
        return
    alpha = np.asarray(bitmap, dtype=np.uint8).reshape(bitmap.size[::-1])
    x, y, w, h = cv2.boundingRect(alpha)
    _, top, _, bottom = face.getbbox("H", anchor="ls")
    if w and h and top < bottom:
        return Bounds(dx + x, dy + y + h, w, h, bottom - top, face.getlength(value))


def refit(row, box, metrics):
    x, y, r, b = box
    w, h = r - x, b - y
    sx, sy = w / metrics.width, h / metrics.height
    factor = sx / sy
    height = sy * metrics.cap
    if (
        not 0.31 <= factor <= 1.75
        or not 0.88 <= factor / row["factor"] <= 1.14
        or not 0.91 <= height / row["height"] <= 1.1
    ):
        return
    dx, dy = sx * metrics.left, sy * metrics.descent
    if max(abs(dx), abs(dy)) > h * 0.26 or dx >= w * 0.45:
        return
    # An OCR font is a substitute. Bound its effect on the original placement
    # when glyphs extend below the baseline or have a large leading bearing.
    guard = min(3.5, h * 0.16)
    distance = (dx**2 + dy**2) ** 0.5
    if distance > guard:
        dx, dy = dx * guard / distance, dy * guard / distance
    at = [round(x - dx, 4), round(1 - b + dy, 4)]
    if at[0] < 0 or at[1] > 0:
        return
    return dict(at=at, height=round(height, 4), factor=round(factor, 5))


def calibrate(rows, boxes):
    edits = []
    for i, (row, box) in enumerate(zip(rows, boxes, strict=True)):
        x, y, r, b = box
        if (
            row["type"] != "TEXT"
            or row.get("align")
            or row.get("rotation")
            or b - y < 16
            or r - x < 10
            or row["at"] != [x, 1 - b]
        ):
            continue
        m = bounds(row.get("style", "CADER"), row["value"])
        if not m:
            continue
        update = refit(row, box, m)
        if not update or all(row[k] == v for k, v in update.items()):
            continue
        edits.append(
            dict(
                index=i,
                prior={k: row[k] for k in update},
                **update,
                advance=round(m.advance * (r - x) / m.width, 4),
            )
        )
        row.update(update)
    return edits


def paint(canvas, row):
    """Project the stored CAD baseline and scale back to a tight preview."""
    from .sheet_fonts import raster

    style = row.get("style", "CADER")
    m = bounds(style, row["value"])
    if not m:
        return False
    sy = row["height"] / m.cap
    sx = sy * row["factor"]
    w, h = max(1, round(sx * m.width)), max(1, round(sy * m.height))
    x, y = row["at"]
    left = round(x + sx * m.left)
    top = round(-y + 1 - h + sy * m.descent)
    u, v = max(0, left), max(0, top)
    if u >= min(canvas.shape[1], left + w) or v >= min(canvas.shape[0], top + h):
        return True
    target = canvas[v : top + h, u : left + w]
    bitmap = raster(style, row["value"], w, h)
    target |= bitmap[v - top : v - top + target.shape[0], u - left : u - left + target.shape[1]]
    return True
