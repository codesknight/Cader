"""Infer alignment of repeated rotated labels using peer geometry and nearby rules."""

import re

import numpy as np

from .sheet_horizontal import margins, symmetric


def _pattern(text):
    # Keep punctuation and script boundaries but do not infer an identifier.
    return re.sub("[A-Za-z]+", "A", re.sub("[0-9]+", "#", text))


def _rules(ink, box):
    x, y, r, b = box
    cap = r - x
    left, top = max(0, x - 6 * cap), max(0, y - 8 * cap)
    patch = ink[top : b + 8 * cap, left : r + 6 * cap]
    x, y, r, b = x - left, y - top, r - left, b - top
    sides = margins(patch[y:b].mean(0) >= 0.85, x, r, cap)
    ends = margins(patch[:, x:r].mean(1) >= 0.85, y, b, cap)
    return sides, ends


def _bank_support(height, length, across, middle, start, end):
    """Count peers along the same midline and flag competing edge alignments."""
    support = np.zeros(len(height), dtype=int)
    competing = np.zeros(len(height), dtype=bool)
    for i, h in enumerate(height):
        distance = abs(across - across[i])
        bank = (abs(height - h) <= max(3, h / 4)) & (distance >= h) & (distance <= 28 * h)
        slack = max(2, h * 0.13)
        support[i] = np.count_nonzero(bank & (abs(middle - middle[i]) <= slack))
        unequal = bank & (abs(length - length[i]) > h / 3)
        competing[i] = np.any(
            unequal & ((abs(start - start[i]) <= slack) | (abs(end - end[i]) <= slack))
        )
    return support, competing


def infer(ink, rows, boxes):
    """Extend established layout conventions to equal-length labels.

    Read a fixed snapshot of prior justifications. Additional guesses must never
    vote for one another. Keep each orientation in its own coordinate system.
    """
    for turn in (90, 270):
        ids = [
            i
            for i, row in enumerate(rows)
            if row["type"] == "TEXT" and row.get("rotation") == turn and row.get("value")
        ]
        if len(ids) < 3:
            continue
        centered = np.asarray([rows[i].get("align") == "MIDDLE_CENTER" for i in ids])
        baseline = np.asarray([rows[i].get("align") == "CENTER" for i in ids])
        if not centered.any() and not baseline.any():
            continue
        patterns = np.asarray([_pattern(rows[i]["value"]) for i in ids])
        x, y, r, b = np.asarray([boxes[i] for i in ids]).T
        height, length = r - x, b - y
        across, middle = (x + r) / 2, (y + b) / 2
        support, competing = _bank_support(height, length, across, middle, y, b)
        consistent = (support >= 2) & ~competing
        for i, index in enumerate(ids):
            row = rows[index]
            h = height[i]
            if row.get("align") or h < 10 or not 2 <= len(row["value"]) <= 32 or support[i] < 2:
                continue
            same_size = abs(height - h) <= max(3, h / 5)
            dx, dy = abs(across - across[i]), abs(middle - middle[i])
            local = same_size & (np.hypot(dx, dy) <= 40 * h)
            local[i] = False
            count = np.count_nonzero(local)
            if count < 2:
                continue
            good = np.count_nonzero(consistent & local)
            disputed = np.count_nonzero(competing & local)
            sides, ends = _rules(ink, boxes[index])
            framed = symmetric(sides, 0.28) and max(sides) < 2
            if (
                framed
                and symmetric(ends, 0.25)
                and max(ends) < 6
                and support[i] >= 3
                and np.count_nonzero(local & baseline) >= 2
                and disputed >= good
            ):
                # The cell fixes the midpoint along the text, but conflicting
                # side edges argue for keeping its existing baseline.
                yield index, "CENTER", "rotated_baseline"
                continue
            if competing[i] or 2 * good < count or 4 * disputed > count:
                continue
            # An open terminal strip can be recognized from a repeated pattern
            # with matching cap height both locally and elsewhere on this sheet.
            family = same_size & (patterns == patterns[i])
            nearby = (dx >= h) & (dx <= 28 * h) & (dy <= max(2, 0.13 * h))
            if (
                (framed or sides is None or max(sides) >= 1)
                and np.count_nonzero(family & centered) >= 2
                and np.any(nearby & family)
            ):
                yield index, "MIDDLE_CENTER", "rotated_pattern"
            elif (
                framed
                and np.count_nonzero(local & (support >= 2)) >= 10
                and np.count_nonzero(same_size & centered) >= 3
            ):
                yield index, "MIDDLE_CENTER", "rotated_rails"
