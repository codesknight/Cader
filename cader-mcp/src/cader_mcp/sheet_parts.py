"""Multi-part sheet observations. Keep repeated frames separate from device candidates."""

from collections import defaultdict

import cv2
import numpy as np

from .sheet_structure import bands
from .source_index import tiles


def open_contact(ink, rect, blade):
    """Pair an inclined blade with opposed collinear leads across a visible gap."""
    x, y, w, h = rect
    vertical = h > w
    if vertical:
        ink = ink.T
        x, y, w, h = y, x, h, w
    if not 15 <= w <= 145 or not 0.21 <= h / w <= 0.85:
        return
    d = max(6, round(0.42 * w))
    if x < d + 5 or x + w + d + 5 > ink.shape[1] or y < 6 or y + h + 6 >= ink.shape[0]:
        return
    for axis in [y, y + h - 1]:
        for v in range(axis - 4, axis + 5):
            row = ink[v]
            if not (row[x - d : x].all() and row[x + w : x + w + d].all()):
                continue
            if row[x + w // 4 : x + 3 * w // 4].any():
                continue
            # Blade tips must reach the axis on one side only.
            a = blade.T if vertical else blade
            ys, xs = np.nonzero(a)
            if len(xs) < w or np.ptp(xs) < w - 2 or np.ptp(ys) < h - 2:
                continue
            # One end must contact a lead while the opposite end stays separated.
            near = ys + y
            if min(abs(near - v)) > 2 or max(abs(near - v)) < 6:
                continue
            if abs(float(np.corrcoef(xs, ys)[0, 1])) < 0.87:
                continue
            box = [x - d, min(y, v) - 2, x + w + d, max(y + h, v + 1) + 2]
            if vertical:
                box = [box[1], box[0], box[3], box[2]]
            return box


def split_bodies(patch, stats):
    """Find two halves straddling a continuous wire, including hollow triangular marks."""
    for vertical in (True, False):
        index = defaultdict(list)
        view = patch if vertical else patch.T
        for x, y, w, h, m in stats.tolist():
            if not vertical:
                x, y, w, h = y, x, h, w
            if 6 <= w <= 90 and 16 <= h <= 180 and 0.17 <= w / h <= 0.85 and m >= h:
                index[x // 8, y // 8].append((x, y, w, h))
        for parts in index.values():
            for x, y, w, h in parts:
                mid = x + w
                for u in range(mid // 8, (mid + 7) // 8 + 1):
                    for v in range((y - 6) // 8, (y + 6) // 8 + 1):
                        for a, b, c, d in index.get((u, v), ()):
                            if (
                                not 1 <= a - mid <= 7
                                or abs(y - b) > 6
                                or abs(h - d) > 8
                                or abs(w - c) > 7
                            ):
                                continue
                            top, bottom = min(y, b), max(y + h, b + d)
                            if top < 14 or bottom + 14 > view.shape[0]:
                                continue
                            axis = view[top - 14 : bottom + 14, mid:a]
                            if not axis.all(0).any():
                                continue
                            # Require convergence or mirror symmetry, not two nearby characters.
                            left = view[top:bottom, x:mid]
                            right = view[top:bottom, a : a + c]
                            if left.mean() > 0.72 or right.mean() > 0.72:
                                continue
                            l2 = cv2.resize(
                                left[:, ::-1], (12, 20), interpolation=cv2.INTER_NEAREST
                            )
                            r2 = cv2.resize(right, (12, 20), interpolation=cv2.INTER_NEAREST)
                            if np.sum(l2 & r2) < 0.35 * max(l2.sum(), r2.sum()):
                                continue
                            box = [x, top, a + c, bottom]
                            yield box if vertical else [top, x, bottom, a + c]


def assemblies(ink, existing):
    """Return location-only hypotheses. Never erase their source graphics."""
    height, width = ink.shape
    proposed = []
    frames = defaultdict(set)
    for tile in tiles(width, height, 1800, 540):
        left, top, right, bottom = tile["view"]
        x0, y0, x1, y1 = tile["owner"]
        patch = ink[top:bottom, left:right]
        if not patch.any():
            continue
        core = patch & (1 - bands(patch, 47))
        _, ids, stats, _ = cv2.connectedComponentsWithStats(core)
        for i, (x, y, w, h, m) in enumerate(stats[1:].tolist(), 1):
            if min(w, h) < 6 or m < max(w, h) or m > max(w, h) * 7:
                continue
            if x0 <= left + x + w / 2 < x1 and y0 <= top + y + h / 2 < y1:
                box = open_contact(ink, (left + x, top + y, w, h), ids[y : y + h, x : x + w] == i)
                if box:
                    proposed.append(("open_contact", box))
        for x, y, r, b in split_bodies(patch, stats[1:]):
            if x0 <= left + (x + r) / 2 < x1 and y0 <= top + (y + b) / 2 < y1:
                proposed.append(("split_body", [left + x, top + y, left + r, top + b]))
        # Rectangular negative spaces bounded by actual ink on all four sides.
        contours, _ = cv2.findContours(patch, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            if not (20 <= min(w, h) and max(w, h) <= 950 and 1.5 <= max(w, h) / min(w, h) <= 8):
                continue
            if not x0 <= left + x + w / 2 < x1 or not y0 <= top + y + h / 2 < y1:
                continue
            if cv2.contourArea(contour) < 0.95 * (w - 1) * (h - 1):
                continue
            frame = patch[y : y + h, x : x + w]
            if (
                min(frame[0].mean(), frame[-1].mean(), frame[:, 0].mean(), frame[:, -1].mean())
                < 0.93
            ):
                continue
            frames[round(w / 6), round(h / 6)].add((left + x, top + y, left + x + w, top + y + h))
    for group in frames.values():
        if len(group) >= 3:
            proposed.extend(("frame", list(box)) for box in sorted(group))
    bins = defaultdict(list)
    result = []
    for kind, box in [(None, v["bounds"]) for v in existing] + proposed:
        x, y, r, b = box
        cells = [
            (u, v) for u in range(x // 128, r // 128 + 1) for v in range(y // 128, b // 128 + 1)
        ]
        if kind:
            duplicate = False
            for cell in cells:
                for a, c, d, e in bins[cell]:
                    area = max(0, min(r, d) - max(x, a)) * max(0, min(b, e) - max(y, c))
                    if area > 0.4 * ((r - x) * (b - y) + (d - a) * (e - c)):
                        duplicate = True
                        break
                if duplicate:
                    break
            if duplicate:
                continue
            result.append(dict(assembly=kind, bounds=box, ports=[]))
        for cell in cells:
            bins[cell].append(box)
    return result
