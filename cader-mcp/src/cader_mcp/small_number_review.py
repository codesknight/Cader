"""Optional image-only review of repeated codes and conflicting digit directions.

The original packet is never edited. Output rows are a separate diagnostic view.
"""

import re
from collections import defaultdict

import cv2
import numpy as np

from .small_read import _read
from .small_regions import score_rows, without_rules
from .small_transfer import scores

MAX_EXTRA = 192


def _tiles(box):
    x, y, r, b = box
    for i in range(x // 32, (r - 1) // 32 + 1):
        for j in range(y // 32, (b - 1) // 32 + 1):
            yield i, j


def _overlap(box, other):
    x, y, r, b = box
    u, v, a, c = other
    area = max(0, min(r, a) - max(x, u)) * max(0, min(b, c) - max(y, v))
    return area / min((r - x) * (b - y), (a - u) * (c - v))


def _inside(box, other):
    x, y, r, b = box
    u, v, a, c = other
    return x - 1 <= u < a <= r + 1 and y - 2 <= v < c <= b + 2


def _window(box, kind):
    return dict(box=box, rotation=0, kind=kind, review_only=True)


def _alternatives(clean, rows, model):
    """Revisit only horizontal proposals suppressed by a shorter or rotated box."""
    index = defaultdict(list)
    for i, row in enumerate(rows):
        for tile in _tiles(row["box"]):
            index[tile].append(i)
    pool = []
    for row in score_rows(clean):
        x, y, r, b = box = row["box"]
        h, w = b - y, r - x
        if row["rotation"] or not 7 <= h <= 19 or 1.4 * h < w < 4 * h:
            continue
        nearby = {i for tile in _tiles(box) for i in index.get(tile, ())}
        colliding = sorted(i for i in nearby if _overlap(box, rows[i]["box"]) > 0.34)
        if not colliding:
            continue
        same = [i for i in colliding if rows[i]["rotation"] == 0]
        if w >= 4 * h:
            if not 1 <= len(same) <= 3 or any(
                not _inside(box, rows[i]["box"]) or box == rows[i]["box"] for i in same
            ):
                continue
            kind = "number_line"
        elif same:
            continue
        else:
            kind = "axis_digit"
        pool.append((row["features"], _window(box, kind), same))
    if not pool:
        return [], []
    values = scores([p[0] for p in pool], model)
    lines, axes = [], []
    for q, (_, window, covered) in zip(values, pool, strict=True):
        if covered and q >= 0.18:
            lines.append((window, covered))
        elif not covered and q >= 0.35:
            axes.append(window)
    return lines, axes


def _recognize(gray, clean, windows):
    """Keep both readings at the proposed orientation without choosing by spelling."""
    if not windows:
        return []
    binary, smooth = [], []
    for window in windows:
        x, y, r, b = window["box"]
        binary.append(np.pad(255 - 255 * clean[y:b, x:r], 2, constant_values=255))
        crop = np.pad(gray[y:b, x:r], 2, constant_values=255)
        smooth.append(cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC))
    return [
        dict(row, binary=a, grayscale=b)
        for row, a, b in zip(windows, _read(binary), _read(smooth), strict=True)
    ]


def _groups(lines):
    """A stable delimiter followed by different numeric suffixes in separate locations."""
    groups = defaultdict(list)
    for row, covered in lines:
        text, score = row["grayscale"]
        match = re.fullmatch(r"(.{4,}[^\w\s])([0-9]{1,6})", text)
        if not match or not 0.97 <= score <= 1:
            continue
        prefix, digits = match.groups()
        members = groups[prefix, len(digits)]
        if any(_overlap(row["box"], p["box"]) > 0.34 for p, _, _ in members):
            continue
        members.append((row, covered, digits))
    for (prefix, _), members in groups.items():
        if len({d for _, _, d in members}) < 3:
            continue
        widths, heights = [], []
        for row, _, _ in members:
            x, y, r, b = row["box"]
            widths.append(r - x)
            heights.append(b - y)
        if max(widths) <= 1.15 * min(widths) and max(heights) <= 1.2 * min(heights):
            for row, covered, suffix in members:
                yield row, covered, prefix, suffix


def _parts(gray, clean, box, count):
    """Seek an empty column after a short horizontal delimiter in the darker ink."""
    x, y, r, b = box
    mask = clean[y:b, x:r]
    h, w = mask.shape
    levels = mask.sum(axis=0)
    choices = []
    for i in range(1, w - 1):
        if levels[i] or not levels[i + 1]:
            continue
        pitch = (w - i - 1) / h / count
        if not 0.32 <= pitch <= 0.8:
            continue
        end = i
        while end and not levels[end - 1]:
            end -= 1
        start = end
        while start and levels[start - 1]:
            start -= 1
        if start == end or np.any(gray[y:b, x + end : x + i + 1] < 150):
            continue
        _, _, width, height = cv2.boundingRect(mask[:, start:end])
        if 0 < height <= 0.45 * h and width >= 0.15 * h:
            choices.append((abs(pitch - 0.53), end, i + 1))
    if not choices:
        return []
    _, left, right = min(choices)
    parts = []
    for u, v, kind in ((0, left, "number_prefix"), (right, w, "number_suffix")):
        a, c, width, height = cv2.boundingRect(mask[:, u:v])
        if height < 6 or width < 2:
            return []
        x0, y0 = x + a + u, y + c
        parts.append(_window([x0, y0, x0 + width, y0 + height], kind))
    return parts


def _consistent(row, expected):
    value, score = row["grayscale"]
    return value == expected and 0.94 <= score <= 1


def _split_lines(gray, lines, remaining):
    groups = list(_groups(lines))
    if not groups or remaining < 2:
        return [], 0
    clean = without_rules((gray < 150).astype("uint8"))
    pending, crops = [], []
    for whole, covered, prefix, suffix in groups:
        if len(crops) + 2 > remaining:
            break
        parts = _parts(gray, clean, whole["box"], len(suffix))
        if parts:
            pending.append((whole, covered, prefix, suffix))
            crops.extend(parts)
    read = iter(_recognize(gray, clean, crops))
    accepted, used = [], set()
    for whole, covered, prefix, suffix in pending:
        left, right = next(read), next(read)
        if (
            used.isdisjoint(covered)
            and _consistent(left, prefix)
            and _consistent(right, suffix)
            and not any(_overlap(whole["box"], q["whole"]["box"]) > 0.34 for q in accepted)
        ):
            used.update(covered)
            accepted.append(dict(whole=whole, parts=[left, right], covered=covered))
    return accepted, len(crops)


def _digits(gray, clean, axes):
    accepted = []
    for row in _recognize(gray, clean, axes):
        text, score = row["binary"]
        if (
            re.fullmatch("[0-9]{1,3}", text)
            and 0.90 <= score <= 1
            and _consistent(row, text)
            and not any(_overlap(row["box"], q["box"]) > 0.34 for q in accepted)
        ):
            accepted.append(row)
    return accepted


def review(gray, packet, model, *, limit=1440):
    """Return a review-only view, never an edit or a replacement for the input packet.

    Pass the same normalized page as small_review.review. Each additional window,
    including a rejected line or half, consumes one slot for paired OCR. Indices in
    splits[*].covered refer to the original packet["rows"]. The caller retains it.
    """
    rows = packet["rows"]
    extra = packet["oblique_rows"] + packet["tall_rows"]
    base = len(rows) + len(extra)
    if (
        type(limit) is not int
        or not 0 < limit <= 1440
        or base > limit
        or gray.ndim != 2
        or gray.dtype != np.uint8
        or not 0 < gray.size <= 64_000_000
        or packet["size"] != [gray.shape[1], gray.shape[0]]
        or packet["review_only"] is not True
        or any(row.get("review_only") is not True for row in extra)
    ):
        raise ValueError("invalid number review request")
    for row in rows:
        x, y, r, b = row["box"]
        if (
            not all(type(v) is int for v in row["box"])
            or not (0 <= x < r <= gray.shape[1] and 0 <= y < b <= gray.shape[0])
            or row["rotation"] not in (0, 90, 270)
            or row.get("review_only")
            or "deskew" in row
            or "polygon" in row
        ):
            raise ValueError("invalid orthogonal observation")
    budget = min(MAX_EXTRA, limit - base)
    attempts = 0
    digits, splits = [], []
    if rows and budget:
        clean = without_rules((gray < 224).astype("uint8"))
        lines, axes = _alternatives(clean, rows, model)
        # A group needs three lines and two spare OCR calls for its first split.
        lines = lines[: min(96, budget - 2)] if budget >= 5 and len(lines) >= 3 else []
        reserve = 2 if lines else 0
        axes = axes[: min(64, budget - len(lines) - reserve)]
        attempts = len(lines) + len(axes)
        whole = _recognize(gray, clean, [row for row, _ in lines])
        digits = _digits(gray, clean, axes)
        del clean
        proposed = [(row, indices) for row, (_, indices) in zip(whole, lines, strict=True)]
        splits, tried = _split_lines(gray, proposed, budget - attempts)
        attempts += tried
    covered = {i for entry in splits for i in entry["covered"]}
    view = [row for i, row in enumerate(rows) if i not in covered]
    parts = [row for entry in splits for row in entry["parts"]]
    return dict(
        rows=view + extra + parts + digits,
        attempts=attempts,
        total_attempts=base + attempts,
        digit_rows=digits,
        splits=splits,
        review_only=True,
        delivery=False,
    )
