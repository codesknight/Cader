"""Image-only review of recurrent horizontal equipment codes.

Search spare OCR slots only. A correlation peak cannot confirm its own
spelling, and even a dual read can be a suffix of an adjacent annotation.
Do not use these boxes as masks for vector deletion or TEXT insertion.
"""

import re
from collections import defaultdict

import cv2
import numpy as np

from .small_number_review import _recognize
from .small_read import _claim
from .small_regions import without_rules

_CODE = re.compile(r"(?=.*[A-Za-z])(?=.*[0-9])[0-9A-Za-z]{2,4}")


def _templates(rows):
    groups = defaultdict(list)
    seen = set()
    for row in rows:
        x, y, u, v = row["box"]
        key = tuple(row["box"])
        if row["rotation"] != 0 or key in seen or not 9 <= v - y <= 23 or not 6 <= u - x <= 120:
            continue
        word, score = row["grayscale"]
        if not 0.9 <= score <= 1 or not _CODE.fullmatch(word):
            continue
        groups[word].append(row)
        seen.add(key)
    for word, group in sorted(groups.items(), key=lambda pair: -len(pair[1]))[:8]:
        if len(group) < 2:
            continue
        # A second observation of the same physical cell is not a second example.
        occupied = {}
        distinct = [o for o in group if _claim(occupied, o["box"])]
        if len(distinct) < 2:
            continue

        def quality(row, expected=word):
            return row["grayscale"][1] + 0.01 * (row["binary"][0] == expected)

        for row in sorted(distinct, key=quality, reverse=True)[:3]:
            yield word, row["box"], len(distinct)


def _locate(ink, coarse, box):
    x, y, r, b = box
    sample = ink[y:b, x:r].copy()
    h, w = sample.shape
    height, width = ink.shape
    low = cv2.resize(sample, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    if low.std() < 22:
        return
    score = cv2.matchTemplate(coarse, low, cv2.TM_CCOEFF_NORMED)
    py, px = np.where((score > 0.58) & (score == cv2.dilate(score, np.ones((5, 5), np.uint8))))
    for i in np.argsort(-score[py, px])[:1500]:
        u, v = 2 * int(px[i]), 2 * int(py[i])
        if not 5 <= u <= width - w - 5 or not 5 <= v <= height - h - 5:
            continue
        roi = ink[v - 4 : v + h + 4, u - 4 : u + w + 4]
        fit = cv2.matchTemplate(roi, sample, cv2.TM_CCOEFF_NORMED)
        _, best, _, (dx, dy) = cv2.minMaxLoc(fit)
        if best >= 0.60:
            left, top = u - 4 + dx, v - 4 + dy
            yield best, [left, top, left + w, top + h]


def _propose(gray, rows, templates, clean, budget):
    ink = 255 - gray
    coarse = cv2.resize(ink, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    occupied = {}
    for row in rows:
        if row["rotation"] == 0:
            _claim(occupied, row["box"], check=False)
    peaks = []
    for word, box, count in templates:
        for similarity, region in _locate(ink, coarse, box):
            peaks.append(
                dict(
                    box=region,
                    rotation=0,
                    similarity=similarity,
                    match=word,
                    support=count,
                    review_only=True,
                    kind="repeated_code",
                )
            )
    candidates = []
    for entry in sorted(peaks, key=lambda q: -q["similarity"]):
        x, y, r, b = entry["box"]
        # The prevalent error is matching the first characters of a longer code.
        stop = r + round(0.55 * (b - y))
        if stop > gray.shape[1] or np.any(clean[y:b, r:stop].sum(axis=0) > 1):
            continue
        if _claim(occupied, entry["box"]):
            candidates.append(entry)
            if len(candidates) == budget:
                break
    return candidates


def review(gray, packet, *, limit=1440):
    """Extend a small_number_review result. The original packet remains untouched."""
    rows = packet["rows"]
    used = packet["total_attempts"]
    if (
        type(limit) is not int
        or type(used) is not int
        or not isinstance(rows, list)
        or not len(rows) <= used <= limit <= 1440
        or limit < 1
        or packet["review_only"] is not True
        or packet["delivery"] is not False
        or gray.ndim != 2
        or gray.dtype != np.uint8
        or not 0 < gray.size <= 64_000_000
    ):
        raise ValueError("invalid repeat review request")
    h, w = gray.shape
    for row in rows:
        box = row["box"]
        x, y, r, b = box
        if not all(type(a) is int for a in box) or not (0 <= x < r <= w and 0 <= y < b <= h):
            raise ValueError("invalid repeat window")
    budget = min(limit - used, 192)
    templates = list(_templates(rows)) if budget else []
    proposals = []
    accepted = []
    if templates:
        clean = without_rules((gray < 145).astype(np.uint8))
        proposals = _propose(gray, rows, templates, clean, budget)
        for row in _recognize(gray, clean, proposals):
            if row["grayscale"][0] == row["binary"][0] == row["match"]:
                accepted.append(row)
    return dict(
        rows=rows + accepted,
        repeat_rows=accepted,
        attempts=len(proposals),
        total_attempts=used + len(proposals),
        review_only=True,
        delivery=False,
    )
