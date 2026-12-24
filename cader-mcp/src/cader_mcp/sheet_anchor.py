"""Check newly detected rotated labels against repeated local cell margins."""

import numpy as np

from .sheet_rotated import _rules


def _margins(ink, box, angle):
    """Return evidence for a top-biased compact label or a balanced label."""
    x, y, r, b = box
    height = r - x
    if height < 8:
        return False, False
    sides, ends = _rules(ink, box)
    if sides is None or ends is None:
        return False, False
    top, bottom = sides if angle == 90 else reversed(sides)
    # In short terminal cells, the ink may touch the cap-side rule while
    # leaving a descender gap on the other side. A row of nearly equal ink
    # lengths then suggests a false midline. Preserve the original baseline.
    biased = (
        top <= 0.1
        and bottom - top >= 0.25
        and bottom <= 0.75
        and max(ends) <= 2.5
        and b - y <= 1.8 * height
    )
    balanced = abs(top - bottom) < 0.25 and max(sides) <= 0.6 and b - y >= 0.65 * height
    return biased, balanced


def refine(ink, rows, boxes, split, edits):
    """Constrain the detection suffix. Votes use a frozen pre-refinement snapshot."""
    indexed = {edit["index"]: edit for edit in edits}
    for angle in (90, 270):
        ids = [
            i
            for i, row in enumerate(rows)
            if row.get("rotation") == angle and row.get("type") == "TEXT"
        ]
        if len(ids) < 3 or ids[-1] < split:
            continue
        x, y, r, b = np.asarray([boxes[i] for i in ids]).T
        h, across, along = r - x, (x + r) / 2, (y + b) / 2
        biased, balanced = np.asarray([_margins(ink, boxes[i], angle) for i in ids]).T
        centers = np.asarray([rows[i].get("align") == "MIDDLE_CENTER" for i in ids])
        for j, i in enumerate(ids):
            if i < split or not (biased[j] or balanced[j]):
                continue
            row = rows[i]
            prior = indexed.get(i, {}).get("prior", row["at"])
            left, top, right, end = boxes[i]
            baseline = [right - 1, 1 - end] if angle == 90 else [left, -top]
            if prior != baseline:
                continue
            distance = abs(across - across[j])
            offset = abs(along - along[j])
            peers = (
                (distance >= h[j]) & (distance <= 28 * h[j]) & (abs(h - h[j]) <= max(3, h[j] * 0.2))
            )
            if biased[j] and i in indexed:
                witnesses = peers & biased & (offset <= h[j] / 2)
            elif balanced[j] and not centers[j]:
                witnesses = peers & balanced & centers & (offset <= 0.18 * h[j])
            else:
                continue
            # Multiple readings of one neighbour must not count as distinct cells.
            if not witnesses.any() or np.ptp(across[witnesses]) < h[j]:
                continue
            if biased[j]:
                row.pop("align", None)
                row["at"] = prior
                del indexed[i]
            else:
                at = [(left + right - 1) / 2, -(top + end - 1) / 2]
                row.update(at=at, align="MIDDLE_CENTER")
                indexed[i] = dict(
                    index=i, prior=prior, at=at, align="MIDDLE_CENTER", reason="balanced_cells"
                )
    return [indexed[i] for i in sorted(indexed)]
