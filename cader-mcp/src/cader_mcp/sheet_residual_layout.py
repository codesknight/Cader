"""Infer unresolved table anchors from independent, closed neighbouring cells."""

import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

from .sheet_cell import cell
from .sheet_decimal import DECIMAL
from .sheet_metrics import bounds


@dataclass(frozen=True)
class _Entry:
    index: int
    align: str | None
    value: str
    left: int
    top: int
    right: int
    bottom: int
    x: int
    y: int
    r: int
    b: int

    @property
    def height(self):
        return self.b - self.y

    @property
    def width(self):
        return self.r - self.x

    @property
    def center(self):
        return (self.x + self.r - 1) / 2

    @property
    def descent(self):
        return (self.top + self.bottom - self.y - self.b + 1) / (2 * self.height)

    @property
    def inset(self):
        return self.right - self.r


def _decimal(ink, t, entries):
    """An established row can resolve columns with only one observed width."""
    h = t.height
    nearby = [
        a
        for a in entries
        if abs(a.height - h) <= 0.22 * h
        and abs(a.top - t.top) <= 48 * h
        and abs(a.left - t.left) <= 84 * h
        and abs(a.right - a.left - (t.right - t.left)) < h * 0.16
    ]
    line = [
        a
        for a in nearby
        if a.top == t.top
        and a.bottom == t.bottom
        and abs(a.b - t.b) <= h * 0.1
        and ink[t.top, min(a.left, t.left) : max(a.right, t.right)].mean() >= 0.96
    ]
    anchors = [a for a in line if a.align == "RIGHT" and abs(a.inset - t.inset) <= h * 0.1]
    if len(anchors) >= 3:
        return len(anchors)

    # A taller summary row can have different padding. Verify its flush ends
    # against variable-width values and check that its columns continue above.
    if len(line) < 6 or t.bottom - t.top < 2 * h:
        return
    if any(a.align not in (None, "RIGHT") for a in line):
        return
    if np.ptp([a.width for a in line]) < 0.35 * h:
        return
    ends = [a.inset for a in line]
    if abs(t.inset - np.median(ends)) > 0.3 * h and not any(
        a.align == "RIGHT" and a.left == t.left and abs(a.r - t.r) <= h * 0.12 for a in nearby
    ):
        return
    if np.std(ends) * 1.5 >= np.std([a.x - a.left for a in line]):
        return
    confirmed = {
        a.left
        for a in nearby
        if a.align == "RIGHT"
        and a.bottom < t.top
        and any(a.left == s.left and a.right == s.right for s in line)
    }
    if len(confirmed) >= 3:
        return len(confirmed)


def _code(t, entries):
    """Extend a measured middle alignment only within the same column."""
    h = t.height
    if abs(t.descent) > 0.06 or abs(t.center - (t.left + t.right) / 2) > 0.12 * h:
        return
    peers = [
        a
        for a in entries
        if a.align == "MIDDLE"
        and a.left == t.left
        and a.right == t.right
        and abs(a.top - t.top) < 32 * h
        and abs(a.height - h) <= 0.12 * h
        and abs(a.descent - t.descent) < 0.03
        and abs(a.center - t.center) < 0.06 * h
    ]
    if (
        len(peers) >= 3
        and any(a.value == t.value for a in peers)
        and any(abs(a.width - t.width) > 0.5 * h for a in peers)
    ):
        return len(peers)


def _ideographs(ink, t, entries):
    """Indentation may vary while the normal offset remains shared across rows."""
    h = t.height
    if not 0.03 <= t.descent <= 0.2:
        return
    peers = [
        a
        for a in entries
        if a != t
        and abs(a.height - h) < 0.12 * h
        and abs(a.top - t.top) < 32 * h
        and abs(a.bottom - a.top - (t.bottom - t.top)) <= 0.1 * h
        and abs(a.left - t.left) < 48 * h
        and 0.075 <= a.descent <= 0.18
        and ink[t.top, min(a.left, t.left) : max(a.right, t.right)].mean() >= 0.96
    ]
    if len(peers) < 5 or len({a.top for a in peers}) < 3 or len({a.left for a in peers}) < 3:
        return
    grid = peers + [t]
    if len({a.left for a in grid if abs(a.center - (a.left + a.right) / 2) < 0.1 * h}) < 2:
        return
    pitch = float(np.median([a.width / len(a.value) for a in peers]))
    if abs(t.width / len(t.value) - pitch) > 0.08 * pitch:
        return
    # A partial transcription can look like a complete indented label.
    # Reject additional strokes on either side inside the same line.
    spare = ink[t.y : t.b, t.left + 1 : t.x].sum() + ink[t.y : t.b, t.r : t.right].sum()
    if spare > 0.03 * ink[t.y : t.b, t.x : t.r].sum():
        return
    descent = float(np.median([a.descent for a in peers]))
    if sum(abs(a.descent - descent) <= 0.035 for a in peers) >= 0.75 * len(peers):
        return len(peers), round((t.y + t.b - 1) / 2 + descent * h, 4)


def justify(ink, rows, targets):
    """Preserve every previously justified anchor and never change glyphs or geometry."""
    found = {}
    for i, (row, box) in enumerate(zip(rows, targets, strict=True)):
        if (
            row["type"] != "TEXT"
            or row.get("rotation")
            or row.get("style", "CADER") not in ("CADER", "CADER_SONG")
        ):
            continue
        rect = cell(ink, box)
        if rect:
            found[i] = rect
    counts = Counter(found.values())
    numbers, codes, labels = {}, [], []
    for i, rect in found.items():
        if counts[rect] != 1:
            continue
        text = rows[i]["value"]
        t = _Entry(i, rows[i].get("align"), text, *rect, *targets[i])
        match = DECIMAL.fullmatch(text)
        if match:
            numbers.setdefault(len(match[1]), []).append(t)
        elif text.isascii() and len(text) >= 6 and re.search("[a-zA-Z]", text):
            codes.append(t)
        elif re.fullmatch("[一-鿿]{3,}", text) and 0.6 <= t.width / (len(text) * t.height) <= 1.1:
            labels.append(t)

    edits = []

    def update(t, kind, at, witnesses, why):
        row = rows[t.index]
        edits.append(
            dict(index=t.index, align=kind, prior=row["at"], at=at, witnesses=witnesses, reason=why)
        )
        row.update(at=at, align=kind)

    for series in numbers.values():
        if sum(t.align == "RIGHT" for t in series) < 3:
            continue
        for t in series:
            if t.align or not (n := _decimal(ink, t, series)):
                continue
            row = rows[t.index]
            x, y = row["at"]
            at = [t.r, 1 - t.b]
            metrics = bounds(row.get("style", "CADER"), t.value)
            if metrics:
                right = round(x + metrics.advance * row["factor"] * row["height"] / metrics.cap, 5)
                if 0 <= right - t.r <= 3 and abs(y + t.b - 1) <= 1:
                    at = [right, y]
            update(t, "RIGHT", at, n, "decimal_row")
    for t in codes:
        if not t.align and (n := _code(t, codes)):
            update(t, "MIDDLE", [t.center, -(t.top + t.bottom) / 2], n, "repeated_code")
    for t in labels:
        if not t.align and (match := _ideographs(ink, t, labels)):
            count, base = match
            update(t, "MIDDLE", [t.center, -base], count, "shared_descent")
    return edits
