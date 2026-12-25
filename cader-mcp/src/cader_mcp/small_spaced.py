"""Read widely tracked Chinese labels without modifying the primary observations.

Pitch is measured from compact words on the current sheet. Only a string of
Han glyphs can receive a proposed gap. The raw OCR stays available separately.
"""

import re
from statistics import median

import cv2
import numpy as np

from .small_read import _read
from .small_regions import upright

MAX_WINDOWS = 96
_WORD = re.compile(r"[\u3400-\u9fff]{2,12}")
_HAN = re.compile(r"[\u3400-\u9fff]")


def _runs(crop):
    # Use the original image here: removing a separator could make two table
    # cells look like one caption.
    columns = np.any(crop < 224, axis=0)
    return np.flatnonzero(np.diff(np.r_[0, columns, 0])).reshape(-1, 2).tolist()


def _groups(crop, max_internal_gap):
    groups = []
    for a, b in _runs(crop):
        if groups and a - groups[-1][1] < max_internal_gap:
            groups[-1][1] = b
        else:
            groups.append([a, b])
    return groups


def _witnesses(gray, rows):
    """Distinct tight words set the full-width advance, never their spelling."""
    samples = []
    for index, row in enumerate(rows):
        text, confidence = row["grayscale"]
        if not _WORD.fullmatch(text) or not 0.96 <= confidence <= 1:
            continue
        crop = upright(gray, row["box"], row["rotation"])
        h, w = crop.shape
        pitch = w / len(text)
        if not 0.55 * h <= pitch <= 1.18 * h:
            continue
        runs = _runs(crop)
        if runs and all(
            b - a <= pitch * 0.23 for (_, a), (b, _) in zip(runs, runs[1:], strict=False)
        ):
            samples.append((index, text, h, pitch))
    return samples


def _estimate(samples, height, covered):
    nearby = {}
    for index, key, h, width in sorted(samples, key=lambda s: abs(s[2] - height)):
        if index not in covered and abs(h - height) <= 2:
            nearby.setdefault(key, width)
    if len(nearby) < 3:
        return None
    center = median(nearby.values())
    votes = [w for w in nearby.values() if abs(w - center) <= center * 0.08]
    if len(votes) < max(3, 0.65 * len(nearby)):
        return None
    return round(median(votes), 3), len(votes)


def _spacing(crop, text, pitch):
    """Match each island to whole glyphs and each gap to half-width slots."""
    if not _WORD.fullmatch(text):
        return None
    groups = _groups(crop, 0.30 * pitch)
    if not 2 <= len(groups) <= len(text):
        return None
    parts = []
    pos = 0
    for i, (a, b) in enumerate(groups):
        size = (b - a) / pitch
        count = round(size)
        if not 1 <= count <= len(text) - pos or abs(size - count) > 0.29:
            return None
        if i:
            left, right = groups[i - 1]
            # Center distance is less sensitive to side bearings than an
            # edge-to-edge measurement, especially in a narrow SHX face.
            gap = (a + b - left - right) / pitch - count - len(parts[-1])
            slots = round(gap)
            if not 1 <= slots <= 4 or abs(gap - slots) > 0.37:
                return None
            parts.append(" " * slots)
        parts.append(text[pos : pos + count])
        pos += count
    if pos != len(text):
        return None
    return "".join(parts)


def _project(box, angle, height, *, inverse=False):
    if not angle:
        return tuple(box)
    x, y, r, b = box
    return (y, height - r, b, height - x) if inverse else (height - b, x, height - y, r)


def _band(plane, seed, pitch):
    """Extend the seed through similarly sized glyphs on the same baseline."""
    x, y, r, b = seed
    h = b - y
    origin = max(0, x - 220)
    band = plane[y:b, origin : r + 220]
    # Split a little earlier here than within the isolated label. A narrow
    # vertical table rule just outside the word must end the search.
    groups = _groups(band, 0.25 * pitch)
    line = []
    for left, right in groups:
        ink = band[:, left:right] < 224
        height = cv2.boundingRect(ink.astype(np.uint8))[3]
        size = (right - left) / pitch
        valid = (
            height >= 0.68 * h
            and 1 <= round(size) <= 8
            and abs(size - round(size)) <= 0.29
            and (band[:, left:right] < 96).mean() < 0.88
        )
        if line and (not valid or left - line[-1][1] > pitch * 2.3):
            if origin + line[-1][1] >= x:
                break
            line = []
        if valid:
            line.append((left, right))
    if len(line) < 2:
        return None
    lo, hi = origin + line[0][0], origin + line[-1][1]
    if lo > x or hi < r or hi - lo > 212:
        return None
    return lo, y, hi, b


def _proposals(gray, rows, samples):
    for angle in (0, 90):
        plane = np.rot90(gray, -1) if angle else gray
        boxes = [_project(row["box"], angle, len(gray)) for row in rows]
        seen = set()
        for i, seed in enumerate(boxes):
            x, y, r, b = seed
            if not 7 <= b - y <= 22 or not 0.44 * (b - y) <= r - x <= 212:
                continue
            if not any(_HAN.search(rows[i][key][0]) for key in ("grayscale", "binary")):
                continue
            fit = _estimate(samples, b - y, [i])
            if not fit:
                continue
            band = _band(plane, seed, fit[0])
            if not band:
                continue
            lo, _, hi, _ = band
            ids = tuple(
                j
                for j, (u, v, w, z) in enumerate(boxes)
                if lo <= u < w <= hi and max(abs(y - v), abs(b - z)) <= 3
            )
            if ids in seen:
                continue
            seen.add(ids)
            if len(ids) > 1:
                fit = _estimate(samples, b - y, ids)
                if not fit:
                    continue
            top = min(boxes[j][1] for j in ids)
            bottom = max(boxes[j][3] for j in ids)
            if bottom - top > 23:
                continue
            box = _project((lo, top, hi, bottom), angle, len(gray), inverse=True)
            yield box, angle, list(ids), fit


def _same_window(rows, box, angle, ids):
    row = rows[ids[0]]
    return len(ids) == 1 and tuple(row["box"]) == box and row["rotation"] == angle


def detect(gray, rows, *, limit):
    """Reserve at most one supplemental slot per window including rejected reads."""
    if type(limit) is not int or not 0 <= limit <= 2400 or len(rows) > 2400:
        raise ValueError("invalid spaced label budget")
    if not limit or len(rows) < 4:
        return [], 0
    if gray.ndim != 2 or gray.dtype != np.uint8 or not 0 < gray.size <= 64_000_000:
        raise ValueError("invalid label page")
    for row in rows:
        x, y, r, b = row["box"]
        if any(type(v) is not int for v in (x, y, r, b, row["rotation"])) or not (
            0 <= x < r <= gray.shape[1]
            and 0 <= y < b <= gray.shape[0]
            and max(r - x, b - y) <= 242
            and min(r - x, b - y) <= 22
            and row["rotation"] in (0, 90, 270)
        ):
            raise ValueError("invalid label window")
    samples = _witnesses(gray, rows)
    if len(samples) < 3:
        return [], 0
    choices = sorted(_proposals(gray, rows, samples), key=lambda q: (len(q[2]), q[0], q[1]))
    choices = choices[: min(MAX_WINDOWS, limit)]
    views = []
    for box, angle, ids, _ in choices:
        if not _same_window(rows, box, angle, ids):
            roi = upright(gray, box, angle)
            for image in (roi, np.where(roi < 224, 0, 255).astype(np.uint8)):
                view = np.pad(image, 2, constant_values=255)
                views.append(cv2.resize(view, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC))
    answers = _read(views) if views else []
    if len(answers) != len(views):
        raise ValueError("incomplete spaced label readings")
    answers = iter(answers)
    results = []
    claimed = set()
    for box, angle, ids, (pitch, votes) in choices:
        if _same_window(rows, box, angle, ids):
            raw = rows[ids[0]]
            grayscale, binary = raw["grayscale"], raw["binary"]
        else:
            grayscale, binary = next(answers), next(answers)
        text, confidence = grayscale
        if (
            not claimed.isdisjoint(ids)
            or not 0.96 <= confidence <= 1
            or not 0 <= binary[1] <= 1
            or (binary[1] >= 0.97 and binary[0] != text)
        ):
            continue
        proposal = _spacing(upright(gray, box, angle), text, pitch)
        if proposal:
            claimed.update(ids)
            results.append(
                dict(
                    kind="spaced_han",
                    review_only=True,
                    box=list(box),
                    rotation=angle,
                    grayscale=grayscale,
                    binary=binary,
                    proposal=proposal,
                    fragments=ids,
                    pitch=pitch,
                    witnesses=votes,
                )
            )
    return results, len(choices)
