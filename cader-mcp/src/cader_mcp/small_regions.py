"""Small CAD ink regions in page pixels. No CAD labels or benchmark paths are inputs."""

import math

import cv2
import numpy as np


def without_rules(ink):
    from .sheet_spotter import isolate_rules

    return isolate_rules(ink)


def upright(image, box, rotation):
    x, y, r, b = box
    pixels = image[y:b, x:r]
    return np.rot90(pixels, -(rotation // 90)) if rotation else pixels


def boundaries(mask):
    """Find separated characters and weak links in upright ink. Report ambiguous cuts."""
    height, width = mask.shape
    if not 4 <= height <= 36 or not 1 <= width <= 400 or not mask.any():
        return [], []
    # Work on the original mask to retain a one-pixel neck. Blank columns
    # alone would split detached radicals and punctuation or join touching digits.
    count = np.count_nonzero(mask, axis=0)
    runs = np.flatnonzero(np.diff(np.r_[0, count > 0, 0])).reshape(-1, 2)
    cuts = []
    weak = []
    start, end = map(int, runs[0])
    for a, b in runs[1:].tolist():
        if (
            a - end <= 1
            and b - start <= height * 1.03
            and min(end - start, b - a) < height * 0.25
            and max(count[start:end].max(), count[a:b].max()) < height * 0.94
        ):
            end = b
            continue
        cuts.append((start, end))
        start, end = a, b
    cuts.append((start, end))
    result = []
    for a, b in cuts:
        if b - a < height * 1.18:
            result.append([a, b])
            continue
        # Keep complete square ideographs. A split requires ink on both sides, a
        # deep valley and few foreground edges crossing the boundary.
        prev = a
        span = max(3, round(0.31 * height))
        end = b - span
        while b - prev >= height * 1.18:
            candidates = []
            for at in range(prev + span, min(prev + int(1.12 * height), end) + 1):
                links = int(np.count_nonzero(mask[:, at - 1] & mask[:, at]))
                level = min(count[at], count[at - 1])
                if links > 1 or level > max(2, height * 0.21):
                    continue
                if min(count[prev:at].max(), count[at : min(b, at + height)].max()) < height * 0.53:
                    continue
                candidates.append((links + level * 0.3 + abs((at - prev) / height - 0.62), at))
            if not candidates:
                break
            pos = min(candidates)[1]
            result.append([prev, pos])
            weak.append(pos)
            prev = pos
        result.append([prev, b])
    return result, weak


def character_boxes(mask, box, rotation):
    """Map upright half-open segmentation intervals back to half-open page boxes."""
    x, y, r, b = box
    roi = upright(mask, box, rotation)
    parts, weak = boundaries(roi)
    chars = []
    for i, j in parts:
        a, c, w, h = cv2.boundingRect(roi[:, i:j])
        if not w:
            continue
        s = i + a
        if rotation == 0:
            point = [x + s, y + c, x + s + w, y + c + h]
        elif rotation == 90:
            point = [x + c, b - s - w, x + c + h, b - s]
        elif rotation == 270:
            point = [r - c - h, y + s, r - c, y + s + w]
        elif rotation == 180:
            point = [r - s - w, b - c - h, r - s, b - c]
        else:
            raise ValueError("non-orthogonal")
        chars.append(point)
    return chars, weak


def candidates(clean):
    """At three gap scales, measure bounds on undilated ink. Keep inner table contours."""
    h, w = clean.shape
    votes = {}
    for turn in [0, 90]:
        for gap in (3, 7, 13):
            k = np.ones((gap, 3) if turn else (3, gap), np.uint8)
            joined = cv2.dilate(clean, k)
            contours, _ = cv2.findContours(joined, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
            del joined
            for contour in contours:
                x, y, a, b = cv2.boundingRect(contour)
                width, height = (b - gap + 1, a - 2) if turn else (a - gap + 1, b - 2)
                if not 6 <= height <= 21 or not 2 <= width <= min(242, 17 * height):
                    continue
                x += k.shape[1] // 2
                y += k.shape[0] // 2
                r = x + a - k.shape[1] + 1
                bottom = y + b - k.shape[0] + 1
                if min(x, y, w - r, h - bottom) < 2 or width < height * 0.16:
                    continue
                key = (x, y, r, bottom, turn)
                votes[key] = votes.get(key, 0) + 1
                if len(votes) > 90000:
                    raise ValueError("too many small regions")
    for key, hits in votes.items():
        x, y, r, b, turn = key
        word = upright(clean, (x, y, r, b), turn)
        height, width = word.shape
        pixels = cv2.countNonZero(word)
        if not 0.042 * height * width <= pixels <= 0.82 * height * width:
            continue
        if cv2.boundingRect(word) != (0, 0, width, height):
            continue
        yield (x, y, r, b), turn, hits


def describe(clean, box, turn, hits):
    """Fixed-size visual features. No source identity, absolute position or content."""
    x, y, r, b = box
    word = upright(clean, box, turn)
    h, w = word.shape
    rows = word.sum(axis=1) / w
    cols = word.sum(axis=0) / h
    inner = float(word.sum())
    outer = cv2.countNonZero(clean[y - 2 : b + 2, x - 2 : r + 2]) - inner
    breaks = int(np.count_nonzero(np.diff((cols > 0).astype("int8")) == 1))
    ratio = w / h
    return [
        hits / 3,
        h / 16,
        math.log(ratio),
        min(ratio, 2),
        inner / (w * h),
        min(outer / inner, 1.0),
        float(rows.max()),
        float(cols.max()),
        float(rows.min()),
        float(cols.min()),
        float(rows.std()),
        float(cols.std()),
        (rows[0] + rows[-1]) / 2,
        (cols[0] + cols[-1]) / 2,
        min(1.0, breaks / ratio),
        float(np.mean(cols == 0)),
        float(np.mean(rows == 0)),
        float(np.mean(cols > 0.85)),
        float(np.mean(rows > 0.85)),
        float(np.mean(word[:, 1:] != word[:, :-1]) * h),
        float(np.mean(word[1:] != word[:-1]) * h),
    ]


def score_rows(clean, features=True):
    for box, turn, hits in candidates(clean):
        yield dict(
            box=list(box),
            rotation=turn,
            hits=hits,
            **({"features": describe(clean, box, turn, hits)} if features else {}),
        )
