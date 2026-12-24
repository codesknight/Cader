"""Infer RIGHT only from replicated flush ends in a decimal grid."""

import re

import numpy as np

DECIMAL = re.compile(r"[+-]?[0-9]{1,9}\.([0-9]{1,5})")


def justify(rows, boxes):
    # A column of identical-width strings cannot distinguish left and right.
    # Require multiple distinct baselines and an independent neighbouring column.
    candidates = []
    for i, (row, (x, y, r, b)) in enumerate(zip(rows, boxes, strict=True)):
        if (
            row["type"] != "TEXT"
            or row.get("align")
            or row.get("rotation")
            or row.get("style", "CADER") not in ("CADER", "CADER_SONG")
            or not 12 <= b - y <= 180
        ):
            continue
        match = DECIMAL.fullmatch(row["value"])
        if match:
            candidates.append((i, x, r, b, b - y, len(match[1])))
    if len(candidates) < 6:
        return []
    ids, left, end, base, height, decimals = np.asarray(candidates).T
    width = end - left
    anchors = []
    for j, h in enumerate(height):
        varied = abs(width - width[j]) >= h * 0.26
        same = (decimals == decimals[j]) & (abs(height - h) <= 0.22 * h)
        near = same & (abs(base - base[j]) <= 32 * h) & (abs(base - base[j]) >= 0.8 * h)
        col = near & (abs(end - end[j]) <= max(2, 0.13 * h))
        if col.sum() < 2 or not (col & varied).any() or np.ptp(base[col]) < h:
            continue
        if (near & varied & (abs(left - left[j]) <= 0.12 * h)).any():
            continue
        if np.std(end[col]) * 2 >= np.std(left[col]):
            continue
        anchors.append(j)
    if not anchors:
        return []
    log = []
    supported = np.zeros(len(ids), dtype=bool)
    supported[anchors] = True
    for j, h in enumerate(height):
        gap = abs(end - end[j])
        across = (
            supported
            & (decimals == decimals[j])
            & (abs(height - h) <= h * 0.22)
            & (gap > h * 1.5)
            & (gap <= 24 * h)
        )
        band = across & (abs(base - base[j]) <= 0.15 * h)
        # Allow propagation to a sparse row only when three independent
        # columns also line up and this label continues one of their ends.
        if supported[j]:
            if not (across & (abs(base - base[j]) <= 16 * h)).any():
                continue
        else:
            column = (
                supported
                & (gap <= 0.16 * h)
                & (abs(base - base[j]) <= 36 * h)
                & (decimals == decimals[j])
                & (abs(height - h) <= h * 0.22)
            )
            # A typical bottom total line has few neighbours below it.
            # Count corroborated ends across that line, never its length alone.
            if not column.any():
                continue
            if band.sum() < 3:
                peers = (
                    (abs(base - base[j]) <= 0.15 * h)
                    & (abs(height - h) <= 0.22 * h)
                    & (decimals == decimals[j])
                    & (gap > h * 1.5)
                    & (gap <= 36 * h)
                )
                ends = end[
                    supported
                    & (decimals == decimals[j])
                    & (abs(height - h) <= h * 0.22)
                    & (abs(base - base[j]) <= 36 * h)
                ]
                if (
                    peers.sum() < 4
                    or sum(np.min(abs(ends - z)) <= 0.15 * h for z in end[peers]) < 4
                ):
                    continue
        i = int(ids[j])
        row = rows[i]
        at = [int(end[j]), 1 - int(base[j])]
        # Change justification without shifting visible ink. The advance can
        # exceed its ink box by one or two pixels on a measured TTF run.
        from .sheet_metrics import bounds

        m = bounds(row.get("style", "CADER"), row["value"])
        if m:
            right = round(row["at"][0] + m.advance * row["factor"] * row["height"] / m.cap, 5)
            if 0 <= right - at[0] <= 3 and abs(row["at"][1] - at[1]) <= 1:
                at = [right, row["at"][1]]
        log.append(dict(index=i, prior=row["at"], reason="decimal_grid", align="RIGHT", at=at))
        row.update(at=at, align="RIGHT")
    return log
