"""Compare actual inclined TEXT pilot prints against one oriented observation.

This diagnostic uses existing pixels only. The integer translation search gives
a local upper bound at the sampled size. It neither proves text correctness nor
establishes ownership of any strokes in a drawing.
"""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class RegistrationScore:
    exact: float
    tolerant: float
    offset: tuple[int, int]
    at_limit: bool


def reference(gray, row):
    """Take just the original ink inside a checked inclined quadrilateral."""
    if (
        not isinstance(gray, np.ndarray)
        or gray.ndim != 2
        or gray.dtype != np.uint8
        or not 0 < gray.size <= 64_000_000
        or row.get("review_only") is not True
        or row.get("kind") not in ("paragraph", "callout")
    ):
        raise ValueError("invalid inclined observation")
    x, y, r, b = row["box"]
    polygon = np.asarray(row["polygon"], dtype=float)
    if (
        not all(type(v) is int for v in (x, y, r, b))
        or not (0 <= x < r <= gray.shape[1] and 0 <= y < b <= gray.shape[0])
        or r - x > 1100
        or b - y > 220
        or polygon.shape != (4, 2)
        or not np.isfinite(polygon).all()
        or not np.allclose(polygon.min(axis=0), [x, y], atol=1, rtol=0)
        or not np.allclose(polygon.max(axis=0), [r, b], atol=1, rtol=0)
    ):
        raise ValueError("invalid inclined bounds")
    pts = np.rint((polygon - [x, y]) * 16).astype(np.int32)
    if (
        not cv2.isContourConvex(pts)
        or np.any(pts < 0)
        or np.any(pts > np.array([r - x, b - y]) * 16)
    ):
        raise ValueError("invalid inclined polygon")
    region = np.zeros((b - y, r - x), np.uint8)
    cv2.fillConvexPoly(region, pts, 1, shift=4)
    region &= gray[y:b, x:r] < 224
    if not region.any():
        raise ValueError("blank inclined ink")
    return region


def _mask(value):
    return (
        isinstance(value, np.ndarray)
        and value.ndim == 2
        and value.dtype == np.uint8
        and 0 < value.shape[0] <= 240
        and 0 < value.shape[1] <= 1200
        and value.max() == 1
    )


def _hits(frame, stamp):
    return np.rint(cv2.matchTemplate(frame, stamp, cv2.TM_CCORR)).astype(int)


def compare(source, pilot, *, radius=8):
    """Align tight bounding boxes by center, then maximize exact pixel F1.

    Score tolerant F1 at that very same offset. Keep the entire pilot in the
    denominator, including any ink that falls outside the source polygon.
    """
    if not _mask(source) or not _mask(pilot) or type(radius) is not int or not 0 <= radius <= 16:
        raise ValueError("invalid binary pilot comparison")
    x, y, w, h = cv2.boundingRect(source)
    a, b, u, v = cv2.boundingRect(pilot)
    stamp = pilot[b : b + v, a : a + u]
    # The common padding keeps the full one-pixel dilation on both sides.
    pad_x, pad_y = u // 2 + radius + 2, v // 2 + radius + 2
    dx = x + (w - u) // 2
    dy = y + (h - v) // 2
    padded = np.pad(source, ((pad_y, pad_y), (pad_x, pad_x)))
    k = np.ones((3, 3), np.uint8)
    dilated = cv2.dilate(padded, k)
    i, j = dy + pad_y - radius - 1, dx + pad_x - radius - 1
    crop = np.s_[i : i + v + 2 * (radius + 1), j : j + u + 2 * (radius + 1)]
    region = padded[crop]
    glyph = np.pad(stamp, 1)
    common = _hits(region, glyph)
    soft = _hits(dilated[crop], glyph) + _hits(region, cv2.dilate(glyph, k))
    offset = min(
        (
            (int(col) - radius, int(row) - radius)
            for row, col in np.argwhere(common == common.max())
        ),
        key=lambda p: (-soft[p[1] + radius, p[0] + radius], p[0] ** 2 + p[1] ** 2, p),
    )
    mass = int(source.sum() + stamp.sum())
    return RegistrationScore(
        2 * int(common.max()) / mass,
        int(soft[offset[1] + radius, offset[0] + radius]) / mass,
        offset,
        max(map(abs, offset)) == radius,
    )
