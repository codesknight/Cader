"""Infer CAD text justification from symmetric grid cells and repeated column centers."""

import numpy as np


def symmetric(line, start, end, scale):
    # A pair of long rules on opposite sides gives a measured center, not an OCR hint.
    before = np.flatnonzero(line[:start])
    after = np.flatnonzero(line[end:])
    if not len(before) or not len(after):
        return False
    left = start - 1 - int(before[-1])
    right = int(after[0])
    return min(left, right) >= 2 and abs(left - right) <= max(3, scale * 0.32)


def align(ink, rows, boxes, *, existing=0):
    if len(rows) != len(boxes):
        raise ValueError("unbound targets")
    log = []
    for i, (row, box) in enumerate(zip(rows, boxes, strict=True)):
        x, y, r, b = box
        w, h = r - x, b - y
        angle = row.get("rotation", 0)
        if row["type"] != "TEXT" or angle not in (0, 90, 270):
            continue
        length, cap = (h, w) if angle else (w, h)
        if length < cap * 0.8 or cap < 8:
            continue
        pad = min(360, max(40, round(cap * 4)))
        left = max(0, x - pad)
        top = max(0, y - pad)
        local = ink[top : b + pad, left : r + pad]
        u, v = x - left, y - top
        horizontal = local[max(v - 3, 0) : v + h + 3, :].mean(0) > 0.88
        vertical = local[:, max(u - 3, 0) : u + w + 3].mean(1) > 0.88
        along = symmetric(horizontal, u, u + w, cap)
        across = symmetric(vertical, v, v + h, cap)
        if angle:
            along, across = across, along
        # A stack of varying lengths with the same midpoint distinguishes centering
        # from a column of left-justified labels of equal width.
        stack = 0
        center = (y + b - 1) / 2 if angle else (x + r - 1) / 2
        if not along or i < existing:
            left_aligned = False
            for j, (a, c, d, e) in enumerate(boxes):
                if i == j or rows[j].get("rotation", 0) != angle:
                    continue
                mid = (c + e - 1) / 2 if angle else (a + d - 1) / 2
                size = e - c if angle else d - a
                distance = abs(a - x) if angle else abs(c - y)
                if abs(size - length) <= cap * 0.6 or not cap < distance < cap * 22:
                    continue
                start_difference = (e - b if angle == 90 else c - y) if angle else a - x
                if abs(start_difference) < 2.5:
                    left_aligned = True
                    break
                if abs(center - mid) < 2.5:
                    stack += 1
            # A symmetric cell alone cannot identify the original CAD anchor.
            # Require a consistent stack before replacing an existing baseline.
            if left_aligned or stack < 2:
                continue
            if i < existing and not angle:
                across = False  # A horizontal stack only constrains the x coordinate.
        kind = "MIDDLE_CENTER" if across else "CENTER"
        if kind == "MIDDLE_CENTER":
            at = [(x + r - 1) / 2, -(y + b - 1) / 2]
        elif angle:
            at = [r - 1 if angle == 90 else x, -center]
        else:
            at = [center, 1 - b]
        log.append(
            dict(index=i, prior=row["at"], at=at, align=kind, reason="cell" if along else "column")
        )
        row.update(align=kind, at=at)
    return log


def origin(row, w, h):
    """Top-left preview coordinates for an upright rendered glyph subsequently rotated."""
    left, up = row["at"]
    turn = row.get("rotation", 0)
    if row.get("align") == "MIDDLE_CENTER":
        return round(left - ((h if turn else w) - 1) / 2), round(-up - ((w if turn else h) - 1) / 2)
    if row.get("align") == "CENTER":
        if turn:
            return round(left - (h - 1 if turn == 90 else 0)), round(-up - (w - 1) / 2)
        return round(left - (w - 1) / 2), round(-up - h + 1)
    raise ValueError("unsupported alignment")


def placement(entity):
    mode, anchor, _ = entity.get_placement()
    if mode.name not in ("LEFT", "CENTER", "MIDDLE_CENTER"):
        raise ValueError("unsupported text placement")
    return list(anchor)[:2], ({} if mode.name == "LEFT" else {"align": mode.name})
