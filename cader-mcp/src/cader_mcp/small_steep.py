"""Local review of inclined Chinese labels near a prominent grid of long lines.

Estimate one angle from geometry, rectify overlapping tiles independently and
map each detected word back into the original page. The results are not masks.
"""

import math
import re
from collections import Counter

import cv2
import numpy as np

from .sheet_ocr import engine
from .small_read import _read
from .source_index import tiles

MAX_WINDOWS = 104
MAX_TILES = 20
SCALE = 1.4


def _pose(segments):
    votes = []
    bins = Counter()
    for x, y, u, v in segments.reshape(-1, 4).tolist():
        # Perpendicular lines support the same grid orientation.
        angle = (round(math.degrees(math.atan2(y - v, u - x))) + 45) % 90 - 45
        length = math.hypot(u - x, v - y)
        if 4 < abs(angle) <= 20 and length > 0:
            bins[angle] += round(length)
            votes.append((angle, [x, y, u, v]))
    if not bins:
        return None
    angle, total = bins.most_common(1)[0]
    lines = [line for turn, line in votes if abs(turn - angle) <= 1]
    if total < 1000 or not 5 <= len(lines) <= 1500:
        return None
    return angle, np.asarray(lines, dtype=np.float64).reshape(-1, 2, 2)


def direction(gray):
    if min(gray.shape) < 110 or max(gray.shape) > 32000:
        return None
    ink = (gray < 130).astype(np.uint8)
    density = ink.mean()
    if not 0 < density <= 0.055:
        return None
    lines = cv2.HoughLinesP(ink, 1, np.pi / 720, threshold=90, minLineLength=110, maxLineGap=8)
    return _pose(lines) if lines is not None else None


def _close(x, y, lines, radius):
    delta = lines[:, 1] - lines[:, 0]
    p = [x, y] - lines[:, 0]
    ratio = np.clip((delta * p).sum(1) / (delta * delta).sum(1), 0, 1)
    distance = p - delta * ratio[:, None]
    return np.min((distance * distance).sum(1)) <= radius * radius


def _line_free(aligned):
    ink = (aligned < 148).astype(np.uint8)
    clean = ink.copy()
    for h, w in ((1, 27), (27, 1)):
        stroke = cv2.morphologyEx(clean, cv2.MORPH_OPEN, np.ones((h, w), np.uint8))
        clean[stroke > 0] = 0
    view = aligned.copy()
    view[clean != ink] = 255
    return view, clean


def _tile_words(page, clean, cell, lines, inverse, angle, size):
    x, y, u, v = cell["view"]
    left, top, right, bottom = cell["owner"]
    width, height = size
    view = cv2.resize(page, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)
    result = engine()(
        view, use_det=True, use_cls=False, use_rec=False, box_thresh=0.40, unclip_ratio=1.50
    )
    if result.boxes is None:
        return
    for poly in result.boxes:
        if np.shape(poly) != (4, 2) or not np.isfinite(poly).all():
            continue
        xy = poly / SCALE + [x, y]
        cx, cy = xy.mean(axis=0)
        if not (left <= cx < right and top <= cy < bottom and _close(cx, cy, lines, 200)):
            continue
        a, b, w, h = cv2.boundingRect(np.rint(xy).astype(np.int32))
        i, j = a - x, b - y
        if (
            not (7 <= h <= 42 and h * 0.7 <= w <= 380)
            or min(i, j, u - x - i - w, v - y - j - h) < 2
        ):
            continue
        p = np.array([[a, b, 1], [a + w, b, 1], [a + w, b + h, 1], [a, b + h, 1]]) @ inverse.T
        sx, sy = np.floor(p.min(axis=0)).astype(int).tolist()
        eu, ev = np.ceil(p.max(axis=0)).astype(int).tolist()
        if not (0 <= sx < eu <= width and 0 <= sy < ev <= height):
            continue
        row = dict(
            box=[sx, sy, eu, ev],
            polygon=p.round(4).tolist(),
            rotation=angle % 360,
            kind="steep_local",
            review_only=True,
        )
        binary = np.pad(255 - 255 * clean[j : j + h, i : i + w], 2, constant_values=255)
        gray = np.pad(page[j : j + h, i : i + w], 2, constant_values=255)
        yield row, binary, cv2.resize(gray, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)


def detect(gray, *, limit=MAX_WINDOWS):
    """Return retained suggestions and count every attempted reading, including rejects."""
    if (
        not isinstance(gray, np.ndarray)
        or gray.ndim != 2
        or gray.dtype != np.uint8
        or not 0 < gray.size <= 64_000_000
        or type(limit) is not int
        or not 0 <= limit <= MAX_WINDOWS
    ):
        raise ValueError("invalid inclined review")
    pose = direction(gray) if limit else None
    if pose is None:
        return [], dict(angle=None, tiles=0, attempts=0, lines=0)
    angle, lines = pose
    h, w = gray.shape
    affine = cv2.getRotationMatrix2D((w / 2, h / 2), -angle, 1.0)
    target = np.ceil(np.abs(affine[:, :2]) @ [w, h]).astype(int)
    affine[:, 2] += (target - [w, h]) / 2
    inverse = cv2.invertAffineTransform(affine)
    lines = lines @ affine[:, :2].T + affine[:, 2]
    binary = []
    smooth = []
    found = []
    seen = 0
    for cell in tiles(int(target[0]), int(target[1]), round(768 / SCALE), round(80 / SCALE)):
        if seen >= MAX_TILES or len(found) >= limit:
            break
        left, top, right, bottom = cell["owner"]
        radius = 200 + math.hypot(right - left, bottom - top) / 2
        if not _close((left + right) / 2, (top + bottom) / 2, lines, radius):
            continue
        x, y, u, v = cell["view"]
        transform = affine.copy()
        transform[:, 2] -= [x, y]
        patch = cv2.warpAffine(
            gray, transform, (u - x, v - y), flags=cv2.INTER_LINEAR, borderValue=255
        )
        page, clean = _line_free(patch)
        if np.count_nonzero(page < 150) < 220:
            continue
        seen += 1
        for row, mask, view in _tile_words(page, clean, cell, lines, inverse, angle, (w, h)):
            found.append(row)
            binary.append(mask)
            smooth.append(view)
            if len(found) >= limit:
                break
    kept = []
    if found:
        for row, first, second in zip(found, _read(binary), _read(smooth), strict=True):
            word, score = second
            if 0.80 <= score <= 1 and len(re.findall("[\u3400-\u9fff]", word)) >= 2:
                kept.append(dict(row, grayscale=second, binary=first))
    return kept, dict(angle=angle, tiles=seen, attempts=len(found), lines=len(lines))
