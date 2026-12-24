"""Recognize repeated table cells whose text is vertically offset by font descent."""

from collections import defaultdict

import numpy as np


def cell(ink, box):
    """Require a closed rectangle, including the space beyond both ends of the word."""
    x, y, r, b = box
    h = b - y
    if h < 32 or r - x > 18 * h:
        return
    extent = min(1200, 12 * h)
    x0, y0 = max(0, x - extent), max(0, y - 2 * h)
    patch = ink[y0 : b + 2 * h, x0 : r + extent]
    start, t = x - x0, y - y0
    u, v = r - x0, b - y0
    sides = []
    for a, c, profile in ((start, u, patch[t:v, :].mean(0)), (t, v, patch[:, start:u].mean(1))):
        before = np.flatnonzero(profile[:a] >= 0.97)
        after = np.flatnonzero(profile[c:] >= 0.97)
        if not len(before) or not len(after):
            return
        sides.extend((int(before[-1]), c + int(after[0])))
    left, right, top, bottom = sides
    if min(start - left, right - u + 1, t - top, bottom - v + 1) < 2:
        return
    region = patch[top : bottom + 1, left : right + 1]
    if any(line.mean() < 0.96 for line in (region[0], region[-1], region[:, 0], region[:, -1])):
        return
    return left + x0, top + y0, right + x0, bottom + y0


def justify(ink, rows, boxes, *, existing=0):
    """Estimate the shared middle anchor from independent cells in a grid."""
    cells = defaultdict(list)
    for i, (row, box) in enumerate(zip(rows, boxes, strict=True)):
        if (
            row["type"] != "TEXT"
            or row.get("rotation")
            or row.get("style", "CADER") not in ("CADER", "CADER_SONG")
        ):
            continue
        rect = cell(ink, box)
        if rect:
            cells[rect].append(i)
    observed = []
    for rect, indices in cells.items():
        if len(indices) != 1:
            continue
        i = indices[0]
        x, y, r, b = boxes[i]
        a, c, d, e = rect
        h = b - y
        dx = (a + d - x - r + 1) / 2
        dy = (c + e - y - b + 1) / 2
        if 1.08 * h <= e - c <= 2.5 * h and abs(dx) <= 0.7 * h:
            observed.append((i, rect, h, dx, dy / h))
    log = []
    for i, (a, c, d, e), h, dx, frac in observed:
        # Preserve an existing anchor unless newly recovered cells provide
        # independent, well-resolved evidence on the same ruled grid.
        if i < existing:
            witnesses = {
                rect
                for j, rect, height, offset, shift in observed
                if j >= existing
                and min(h, height) >= 64
                and abs(rect[1] - c) <= 16 * h
                and abs(rect[0] - a) <= 84 * h
                and abs(rect[3] - rect[1] - (e - c)) <= h * 0.12
                and abs(offset) < height * 0.14
                and 0.075 <= shift <= 0.18
                and ink[c, min(a, rect[0]) : max(d, rect[2])].mean() >= 0.96
            }
            if len(witnesses) < 3:
                continue
        # A narrow margin repeated in a single row or column can also be
        # baseline-aligned text. Require a second, independently centred bank.
        if not any(
            abs(other[0] - a) >= h
            and abs(other[1] - c) >= h
            and abs(other[1] - c) <= 16 * h
            and abs(other[0] - a) <= 84 * h
            and abs(other[3] - other[1] - (e - c)) <= h * 0.12
            and abs(offset) < height * 0.14
            and 0.075 <= shift <= 0.18
            and ink[c, min(a, other[0]) : max(d, other[2])].mean() >= 0.96
            for _, other, height, offset, shift in observed
        ):
            continue
        peers = [
            f
            for j, (start, t, r, b), height, offset, f in observed
            if i != j
            and abs(h - height) < h * 0.2
            and abs((b - t) - (e - c)) < h * 0.15
            and abs(offset) < height * 0.14
            and (abs(start - a) < h * 0.1 or abs(t - c) < h * 0.1)
            and abs(t - c) < 32 * h
            and abs(start - a) < 32 * h
        ]
        # Some columns consistently indent all entries. Borrow the baseline
        # only from centred cells in nearby rows of this physically joined grid.
        if len(peers) < 3 or abs(dx) > h * 0.14:
            peers = [
                f
                for j, (start, t, r, b), height, offset, f in observed
                if i != j
                and abs(h - height) < h * 0.36
                and abs((b - t) - (e - c)) < h * 0.12
                and abs(offset) < height * 0.14
                and abs(t - c) < 16 * h
                and abs(start - a) < 84 * h
                and ink[c, min(a, start) : max(d, r)].mean() >= 0.96
            ]
            if len(peers) < 8:
                continue
        if len(peers) < 3:
            continue
        descent = float(np.median(peers))
        if not 0.075 <= descent <= 0.18 or sum(
            abs(v - descent) < 0.045 for v in peers
        ) < 0.65 * len(peers):
            continue
        if not (-0.12 <= frac <= 0.24):
            continue
        x, y, r, b = boxes[i]
        # Use the cell itself only when the label follows the same local convention.
        cy = (y + b - 1) / 2 + h * descent
        if abs(frac - descent) < 0.04:
            cy = (c + e) / 2
        cx = (a + d) / 2 if abs(dx) <= 0.075 * h else (x + r - 1) / 2
        row = rows[i]
        at = [cx, -round(cy, 4)]
        log.append(
            dict(
                index=i,
                reason="cell_descent",
                prior=row["at"],
                previous=row.get("align"),
                align="MIDDLE",
                at=at,
                witnesses=len(peers),
            )
        )
        row.update(at=at, align="MIDDLE")
    return log
