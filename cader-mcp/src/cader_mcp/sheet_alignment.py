"""Infer CAD text justification from symmetric grid cells and repeated column centers."""

import numpy as np


def enclosing_cell(ink, box, turn):
    """Read all four sides of a closed cell in local baseline/normal coordinates."""
    x, y, r, b = box
    if turn:
        x, y, r, b = y, x, b, r
        ink = ink.T
    cap = b - y
    if cap < 8 or r - x < 0.8 * cap:
        return
    # A long stroke in a neighbouring label does not suffice. Require each
    # side to continue to both corners, beyond the ink of the current text.
    span = min(480, cap * 7)
    lft, top = max(0, x - span), max(0, y - span)
    band = ink[top : b + span, lft : r + span]
    x, r, y, b = x - lft, r - lft, y - top, b - top
    along = band[y:b, :].mean(0) >= 0.95
    across = band[:, x:r].mean(1) >= 0.95
    edges = []
    for line, a, c in ((along, x, r), (across, y, b)):
        before = np.flatnonzero(line[:a])
        after = np.flatnonzero(line[c:])
        if not len(before) or not len(after):
            return
        u, v = int(before[-1]), c + int(after[0])
        if min(a - u - 1, v - c) < 2 or abs((a + c - 1) - (u + v)) > max(3, cap * 0.17):
            return
        edges.extend([u, v])
    start, end, upper, lower = edges
    cell = band[upper : lower + 1, start : end + 1]
    if any(side.mean() < 0.95 for side in (cell[0], cell[-1], cell[:, 0], cell[:, -1])):
        return
    return start + lft, end + lft, upper + top, lower + top, r - x, cap


def grid_centers(ink, rows, boxes, existing):
    """Sibling cells of unequal label lengths can disambiguate isolated centered text."""
    if not existing:
        return set()
    supported = set()
    seen = {}
    for i, (row, box) in enumerate(zip(rows, boxes, strict=True)):
        turn = row.get("rotation", 0)
        if row["type"] != "TEXT" or turn not in (0, 90, 270):
            continue
        cell = enclosing_cell(ink, box, turn)
        if not cell:
            continue
        start, end, upper, lower, length, cap = cell
        # A shared rule and the same two perpendicular boundaries. Grid lines
        # can be several pixels thick. Do not vote across open whitespace.
        for j, (_, c, t, v, size, h) in seen.get((turn, start), []):
            if abs(end - c) > 1 or min(abs(upper - v), abs(lower - t)) > 3:
                continue
            if abs(size - length) < 0.6 * min(cap, h) or abs(cap - h) > 0.3 * max(cap, h):
                continue
            supported.update((i, j))
        seen.setdefault((turn, start), []).append((i, cell))
    return supported


def symmetric(line, start, end, scale):
    # A pair of long rules on opposite sides gives a measured center, not an OCR hint.
    before = np.flatnonzero(line[:start])
    after = np.flatnonzero(line[end:])
    if not len(before) or not len(after):
        return False
    left = start - 1 - int(before[-1])
    right = int(after[0])
    return min(left, right) >= 2 and abs(left - right) <= max(3, scale * 0.32)


def rotated_centers(rows, boxes):
    """Infer mid-height alignment for banks of upright, rotated annotations.

    A bank needs three labels of similar cap height occupying separate columns.
    Require different lengths before inferring the midpoint from scratch. A
    previously justified CENTER can also use matching spans, but a common start
    or end among different lengths is evidence against changing that anchor.
    """
    for turn in (90, 270):
        ids = [
            i for i, row in enumerate(rows) if row.get("rotation") == turn and row["type"] == "TEXT"
        ]
        if len(ids) < 3:
            continue
        x, y, r, b = np.asarray([boxes[i] for i in ids], dtype=float).T
        cap, length = r - x, b - y
        across, mid = (x + r) / 2, (y + b) / 2
        for j, i in enumerate(ids):
            height = cap[j]
            if height < 7 or rows[i].get("align") == "MIDDLE_CENTER":
                continue
            distance = np.abs(across - across[j])
            nearby = (
                (np.abs(cap - height) <= max(3, height / 4))
                & (distance >= height)
                & (distance <= 28 * height)
            )
            slack = max(2, height * 0.13)
            aligned = np.abs(mid - mid[j]) <= slack
            if np.count_nonzero(nearby & aligned) < 2:
                continue
            different = nearby & (np.abs(length - length[j]) > height / 3)
            votes = np.count_nonzero(different & aligned)
            edges = max(
                np.count_nonzero(different & (np.abs(edge - edge[j]) <= slack)) for edge in (y, b)
            )
            # A shared edge is a competing explanation, even in a larger centered bank.
            if not edges and (votes or rows[i].get("align") == "CENTER"):
                yield i


def align(ink, rows, boxes, *, existing=0, supplementary=0, detected=0):
    """Infer anchors without letting the recovered suffix move earlier labels."""
    if len(rows) != len(boxes):
        raise ValueError("unbound targets")
    if not 0 <= detected <= supplementary <= len(rows) - existing:
        raise ValueError("invalid supplementary count")
    if not supplementary:
        return _align(ink, rows, boxes, existing)
    split = len(rows) - (detected or supplementary)
    # Supplementary labels can use all the evidence. Protect both original
    # and previously discovered rows against new votes and competing edges.
    joined = [dict(row) for row in rows[:split]] + rows[split:]
    added = _align(ink, joined, boxes, existing)
    if detected:
        from .sheet_anchor import refine

        added = refine(ink, joined, boxes, split, added)
    # Previously verified supplemental labels must retain their own witnesses.
    # Only the new detection suffix may use the entire sheet.
    kept = align(
        ink,
        rows[:split],
        boxes[:split],
        existing=existing,
        supplementary=supplementary - detected if detected else 0,
    )
    return kept + [edit for edit in added if edit["index"] >= split]


def _align(ink, rows, boxes, existing):
    repeated = grid_centers(ink, rows, boxes, existing)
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
            if left_aligned:
                continue
            if stack < 2:
                if i not in repeated:
                    continue
                across = True
            elif i < existing and not angle:
                across = False  # A horizontal stack only constrains the x coordinate.
        kind = "MIDDLE_CENTER" if across else "CENTER"
        if kind == "MIDDLE_CENTER":
            at = [(x + r - 1) / 2, -(y + b - 1) / 2]
        elif angle:
            at = [r - 1 if angle == 90 else x, -center]
        else:
            at = [center, 1 - b]
        log.append(
            dict(
                index=i,
                prior=row["at"],
                at=at,
                align=kind,
                reason="adjacent_cells"
                if i < existing and stack < 2
                else "cell"
                if along
                else "column",
            )
        )
        row.update(align=kind, at=at)
    # Keep a single edit per entity, including upgrades from a baseline CENTER.
    changes = {edit["index"]: edit for edit in log}
    from .sheet_horizontal import horizontal_centers

    for i, kind, reason in horizontal_centers(ink, rows, boxes):
        x, y, r, b = boxes[i]
        if kind == "BOTTOM_CENTER":
            anchor_y = b - 1 + round(rows[i]["height"] * 0.2, 4)
        elif kind == "TOP_CENTER":
            anchor_y = y
        else:
            anchor_y = (y + b - 1) / 2 if kind == "MIDDLE_CENTER" else b - 1
        at = [(x + r - 1) / 2, -anchor_y]
        log.append(dict(index=i, prior=rows[i]["at"], at=at, align=kind, reason=reason))
        rows[i].update(at=at, align=kind)
    for i in rotated_centers(rows, boxes):
        x, y, r, b = boxes[i]
        at = [(x + r - 1) / 2, -(y + b - 1) / 2]
        if i not in changes:
            changes[i] = dict(index=i, prior=rows[i]["at"])
            log.append(changes[i])
        changes[i].update(at=at, align="MIDDLE_CENTER", reason="rotated_group")
        rows[i].update(at=at, align="MIDDLE_CENTER")
    from .sheet_rotated import infer

    # A bank of equal-sized numbers centered inside individual table cells
    # says little about the justification of labels on an adjacent strip.
    witnesses = {90: [], 270: []}
    for i, edit in changes.items():
        angle = rows[i].get("rotation")
        if (
            angle in witnesses
            and edit["reason"] in ("rotated_group", "column")
            and edit["align"] == "MIDDLE_CENTER"
        ):
            witnesses[angle].append(boxes[i][2] - boxes[i][0])
    for i, kind, reason in infer(ink, rows, boxes):
        x, y, r, b = boxes[i]
        if kind == "MIDDLE_CENTER":
            cap = r - x
            peers = witnesses[rows[i]["rotation"]]
            if sum(abs(h - cap) <= max(3, cap / 5) for h in peers) < 2:
                continue
        baseline = r - 1 if rows[i]["rotation"] == 90 else x
        at = [baseline if kind == "CENTER" else (x + r - 1) / 2, -(y + b - 1) / 2]
        log.append(dict(index=i, prior=rows[i]["at"], at=at, align=kind, reason=reason))
        rows[i].update(at=at, align=kind)
    log.sort(key=lambda edit: edit["index"])
    return log


def origin(row, w, h):
    """Top-left preview coordinates for an upright rendered glyph subsequently rotated."""
    left, up = row["at"]
    turn = row.get("rotation", 0)
    if row.get("align") == "RIGHT" and not turn:
        return round(left - w + 1), round(-up - h + 1)
    if row.get("align") == "MIDDLE" and not turn:
        # The measured AutoCAD TrueType print centres the visible glyph.
        return round(left - (w - 1) / 2), round(-up - (h - 1) / 2)
    if row.get("align") in ("TOP_CENTER", "BOTTOM_CENTER") and not turn:
        y = -up if row["align"] == "TOP_CENTER" else -up - h + 1 - row["height"] * 0.2
        return round(left - (w - 1) / 2), round(y)
    if row.get("align") == "MIDDLE_CENTER":
        return round(left - ((h if turn else w) - 1) / 2), round(-up - ((w if turn else h) - 1) / 2)
    if row.get("align") == "CENTER":
        if turn:
            return round(left - (h - 1 if turn == 90 else 0)), round(-up - (w - 1) / 2)
        return round(left - (w - 1) / 2), round(-up - h + 1)
    raise ValueError("unsupported alignment")


def placement(entity):
    mode, anchor, _ = entity.get_placement()
    if mode.name not in (
        "LEFT",
        "RIGHT",
        "CENTER",
        "MIDDLE",
        "MIDDLE_CENTER",
        "TOP_CENTER",
        "BOTTOM_CENTER",
    ):
        raise ValueError("unsupported text placement")
    return list(anchor)[:2], ({} if mode.name == "LEFT" else {"align": mode.name})
