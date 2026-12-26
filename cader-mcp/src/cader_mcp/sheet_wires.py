"""Axis reconstruction with explicit crossing uncertainty. No inferred net through gaps."""

from collections import defaultdict

import cv2
import numpy as np

from .sheet_contacts import solid_dot


def continuous(ink, a, b):
    x, y = a
    u, v = b
    return bool(ink[min(y, v) : max(y, v) + 1, min(x, u) : max(x, u) + 1].all())


def junction(ink, x, y, pen=1):
    """Classify visible arms. A bare four-way intersection has unknown connectivity."""
    reach = max(6, pen + 4)
    if x < reach or y < reach or x + reach >= ink.shape[1] or y + reach >= ink.shape[0]:
        return "edge"
    p = ink[y - reach : y + reach + 1, x - reach : x + reach + 1]
    h = p[reach]
    v = p[:, reach]
    arms = sum(map(int, (h[:reach].all(), h[reach:].all(), v[:reach].all(), v[reach:].all())))
    if not p[reach, reach]:
        return "gap"
    if arms == 3:
        return "tee"
    if arms != 4:
        return "other"
    # Judge a junction dot against the adjacent wire thickness on both axes.
    radius = max(int(t.sum()) for t in (p[0], p[-1], p[:, 0], p[:, -1])) // 2 + 2
    if radius < reach and all(
        p[reach + i, reach + j] for i in (-radius, radius) for j in (-radius, radius)
    ):
        return "dot"
    return "dot" if solid_dot(ink, x, y) else "crossing_unknown"


def straight(ink, pts):
    """Collapse a quantized straight chain only with continuous source support."""
    x, y = pts[0]
    u, v = pts[-1]
    length = max(abs(u - x), abs(v - y))
    if length < 14 or length > 2048:
        return False
    if len(cv2.approxPolyDP(pts.astype(np.float32), 1.05, False)) != 2:
        return False
    if x == u or y == v:
        return continuous(ink, (int(x), int(y)), (int(u), int(v)))
    xx, yy = np.rint(np.linspace(pts[0], pts[-1], int(length) + 1)).astype(int).T
    present = ink[yy, xx]
    if present.mean() < 0.55:
        return False
    if abs(u - x) > abs(v - y):
        present = present | ink[(yy - 1).clip(0), xx] | ink[(yy + 1).clip(max=ink.shape[0] - 1), xx]
    else:
        present = present | ink[yy, (xx - 1).clip(0)] | ink[yy, (xx + 1).clip(max=ink.shape[1] - 1)]
    return bool(present.all())


def restore_dots(ink, drawn, nodes):
    """Fit a closed, wide ring within a measured solid core. Leave hollow marks alone."""
    angles = np.arange(16) * 2 * np.pi / 16
    unit = np.column_stack((np.cos(angles), np.sin(angles)))
    for node in nodes:
        if node["kind"] != "dot":
            continue
        x, y = node["at"]
        if junction(drawn, x, y) == "dot":
            continue
        margin = min(12, x, y, ink.shape[1] - 1 - x, ink.shape[0] - 1 - y)
        if margin < 10:
            continue
        # Keep a complete arm sample outside large dots when testing the proposed ring.
        region = np.s_[y - margin : y + margin + 1, x - margin : x + margin + 1]
        a = ink[region]
        b = drawn[region]
        radius = float(cv2.distanceTransform(a, cv2.DIST_L2, 5)[margin, margin])
        if not 3 <= radius <= 9:
            continue
        support = cv2.dilate(a, cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3)))
        for pen in range(round(radius), 1, -1):
            for offset in (0, -0.25):
                ring = unit * (pen / 2 + offset)
                trial = b.copy()
                # Match global rounding at half-pixel positions, even for odd centres.
                pts = np.rint(ring + [x, y]).astype(np.int32) - [x - margin, y - margin]
                cv2.polylines(trial, [pts.astype(np.int32)], True, 1, pen)
                if np.any((trial > b) & (support == 0)) or junction(trial, margin, margin) != "dot":
                    continue
                yield ring + [x, y], pen
                break
            else:
                continue
            break


def restore(ink, paths, records, frames=()):
    """Coalesce equal-pen axial fragments while preserving disconnected ends."""
    groups = defaultdict(list)
    pending = []
    corners = {
        (u + i, v + j)
        for x, y, r, b in frames
        for u in (x, r - 1)
        for v in (y, b - 1)
        for i in range(-2, 3)
        for j in range(-2, 3)
    }
    reduced = 0
    for layer, pts, closed, pen in paths:
        if not closed and len(pts) > 2 and layer == "OUTLINES" and straight(ink, pts):
            pts = pts[[0, -1]]
            reduced += 1
        if not closed and len(pts) == 2 and layer in ("LINES", "OUTLINES"):
            (x, y), (u, v) = pts.tolist()
            if (x == u or y == v) and max(abs(x - u), abs(y - v)) >= 5:
                vertical = x == u
                line, lo, hi = (x, y, v) if vertical else (y, x, u)
                lo, hi = sorted((int(lo), int(hi)))
                groups[vertical, int(line), pen].append((lo, hi))
                continue
        pending.append((layer, pts, closed, pen))
    graph = dict(nodes=[], breaks=[], ports=[], merged=0, extended=0, straightened=reduced)
    seen = set()
    for (vertical, line, pen), spans in groups.items():
        view = ink.T if vertical else ink
        spans.sort()
        runs = []
        for a, b in spans:
            if runs:
                start, end = runs[-1]
                gap = a - end
                if 0 <= gap <= 12:
                    # A raw blank is never bridged. Neither are tiny pen-up distances
                    # filled with unrelated marks or symbols.
                    if not view[line, end : a + 1].all():
                        if min(end - start, b - a) >= 14:
                            graph["breaks"].append(
                                [[line, end], [line, a]] if vertical else [[end, line], [a, line]]
                            )
                    elif gap == 0 and (end - start >= 14 or b - a >= 14):
                        x, y = (line, end) if vertical else (end, line)
                        kind = junction(ink, x, y, pen)
                        if (x, y) in corners:
                            kind = "frame"
                        if kind in ("tee", "dot", "crossing_unknown") and (x, y) not in seen:
                            graph["nodes"].append(dict(at=[x, y], kind=kind))
                            seen.add((x, y))
                        if kind not in ("tee", "dot", "frame") and view[line, start : b + 1].all():
                            runs[-1] = (start, b)
                            graph["merged"] += 1
                            continue
            runs.append((a, b))
        for a, b in runs:
            if b - a >= 24:
                for direction in [-1, 1]:
                    origin = a if direction < 0 else b
                    # Only extend a retracted stroke to its measured end, never into a branch.
                    limit = min(7, max(2, pen + 1))
                    pos = origin
                    while (
                        0 <= pos + direction < view.shape[1]
                        and view[line, pos + direction]
                        and abs(pos - origin) <= limit
                    ):
                        pos += direction
                    if 0 < abs(pos - origin) <= limit:
                        radius = pen // 2 + 2
                        patch = view[
                            max(0, line - radius) : line + radius + 1,
                            min(pos, origin) : max(pos, origin) + 1,
                        ]
                        if patch.shape[0] == radius * 2 + 1 and not patch[[0, -1]].any():
                            if direction < 0:
                                a = pos
                            else:
                                b = pos
                            graph["extended"] += 1
            xy = [[line, a], [line, b]] if vertical else [[a, line], [b, line]]
            pending.append(("LINES" if b - a >= 32 else "OUTLINES", np.array(xy), False, pen))
    for i, r in enumerate(records):
        for p in r["ports"]:
            a, b = p["start"], p["end"]
            if not continuous(ink, a, b):
                raise ValueError("lead lacks source evidence")
            row = dict(body=i, start=a, end=b, kind=p["stop"])
            if "peer" in p:
                j = p["peer"]
                if not any(
                    q.get("peer") == i and q["end"] == a and q["start"] == b
                    for q in records[j]["ports"]
                ):
                    raise ValueError("asymmetric lead pair")
                row["peer"] = j
            elif p["stop"] == "branch":
                row["kind"] = junction(ink, *b)
            graph["ports"].append(row)
    return pending, graph
