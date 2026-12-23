"""Infer horizontal CAD justification from neighbouring ink and typographic columns."""

import numpy as np


def margins(line, start, stop, height):
    left = np.flatnonzero(line[:start])
    right = np.flatnonzero(line[stop:])
    if not len(left) or not len(right):
        return None
    return (start - left[-1] - 1) / height, right[0] / height


def symmetric(pair, tolerance):
    return pair is not None and abs(pair[0] - pair[1]) <= tolerance


def horizontal_centers(ink, rows, boxes):
    """Require spatial support outside the current string. Equal extents alone tell us little."""
    if not boxes:
        return
    x, y, r, b = np.asarray(boxes, dtype=int).T
    width, height = r - x, b - y
    mid = (x + r) / 2
    across = (y + b) / 2
    horizontal = np.asarray([not row.get("rotation") and row["type"] == "TEXT" for row in rows])
    numeric = np.asarray([row.get("value", "").isdigit() for row in rows])
    for i, row in enumerate(rows):
        h = height[i]
        text = row.get("value", "")
        if (
            not horizontal[i]
            or row.get("align")
            or not text
            or not 9 <= h <= 160
            or not 0 < width[i] <= 3 * h
            or (len(text) > 1 and not text.isascii())
        ):
            continue
        # Compare left and center dispersion over the same cohort, including
        # neighbours which disagree with the midpoint. No self-votes.
        size = horizontal & (abs(height - h) <= max(2.5, h * 0.16))
        dy = abs(across - across[i])
        dx = abs(mid - mid[i])
        near = size & (dy >= h) & (dy < 32 * h)
        band = size & (dx > width[i] / 2) & (dx < 24 * h) & (dy < h * 0.16)
        centered = near & (dx <= max(2, h * 0.07))
        count = np.count_nonzero(centered)
        if count < 2 and not band.any():
            continue
        edge = near & (abs(x - x[i]) <= max(2, h * 0.1))
        unequal = abs(width - width[i]) >= max(4, h * 0.15)
        competing = (edge & unequal).any()
        start = max(0, x[i] - 6 * h)
        top = max(0, y[i] - 5 * h)
        crop = ink[top : b[i] + 5 * h, start : r[i] + 6 * h]
        left, t = x[i] - start, y[i] - top
        u, v = left + width[i], t + h
        vertical = crop[t:v, :].mean(axis=0)
        horizontal_ink = crop[:, left:u].mean(axis=1)
        sides = margins(vertical > 0, left, u, h)
        above = margins(horizontal_ink > 0, t, v, h)
        walls = margins(vertical >= 0.86, left, u, h)
        rules = margins(horizontal_ink >= 0.86, t, v, h)
        framed = symmetric(walls, 0.22)
        balanced = (
            sides is not None
            and min(sides) > 0.1
            and symmetric(sides, max(0.13, min(sides) * 0.14))
        )
        compact = sides is not None and above is not None and min(sides) < 1.1 and min(above) < 1.1
        if balanced and compact and not framed and not competing and (walls is None or count >= 2):
            # A single transverse bar directly above or below a short label
            # distinguishes text hanging below a rule from an enclosed cell.
            gap = round(0.45 * h)
            over = (horizontal_ink[max(0, t - gap) : t] >= 0.86).any()
            under = (horizontal_ink[v : v + gap] >= 0.86).any()
            if walls is None and rules is None and over != under and band.any():
                yield i, "TOP_CENTER" if over else "BOTTOM_CENTER", "single_rule"
            else:
                yield i, "MIDDLE_CENTER", "flanking_ink"
            continue
        if count < 2:
            continue
        if (
            numeric[i]
            and len(text) <= 3
            and compact
            and not competing
            and band.any()
            and np.count_nonzero(centered & numeric) >= 2
            and symmetric(rules, 0.23)
            and (framed or balanced)
        ):
            justify = "MIDDLE_CENTER" if max(rules) < 0.25 else "CENTER"
            yield i, justify, "numeric_grid"
            continue
        cohort = centered | edge
        cohort[i] = True
        spread = np.std(mid[cohort])
        if spread > max(1.65, h * 0.056) or np.std(x[cohort]) - spread <= 0.65:
            continue
        different = np.count_nonzero(centered & unequal)
        if framed and (different or balanced):
            # A narrow tag spanning several characters in a bounded space
            # is usually centered on both axes.
            justify = (
                "MIDDLE_CENTER" if width[i] < len(text) * h * 0.55 or not different else "CENTER"
            )
            yield i, justify, "framed_column"
        elif different and not competing and band.any() and count >= 4 and spread < 1:
            yield i, "CENTER", "column_consensus"
