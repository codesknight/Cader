"""Whole-sheet raster observations. No symbol classes or electrical net assertions."""

from collections import defaultdict

import cv2
import numpy as np

from .sheet_contacts import branch_center, circular_outline, opposite, rectangular_cores, solid_dot
from .source_index import overlap, tiles
from .source_structure import compatible, reconstruct, signature, vertices


def bands(ink, length):
    k = np.ones((1, length), np.uint8)
    return cv2.morphologyEx(ink, cv2.MORPH_OPEN, k, borderValue=0) | cv2.morphologyEx(
        ink, cv2.MORPH_OPEN, k.T, borderValue=0
    )


def trace_leads(ink, box):
    """Require uninterrupted axial ink into the box. Stop at first branch, even a crossing."""
    x, y, r, b = box
    ports = []
    h, w = ink.shape
    for side, (view, start, last, lo, hi, step) in enumerate(
        (
            (ink.T, y, h, x, r, -1),
            (ink.T, b - 1, h, x, r, 1),
            (ink, x, w, y, b, -1),
            (ink, r - 1, w, y, b, 1),
        )
    ):
        if not 0 <= start + step * 14 < last:
            continue
        span = view[
            lo:hi,
            min(start - step * 6, start + step * 14) : max(start - step * 6, start + step * 14) + 1,
        ]
        ok = span.all(1)
        for a, z in np.flatnonzero(np.diff(np.r_[False, ok, False])).reshape(-1, 2):
            if z - a > 8 or a < 2 or z > hi - lo - 2:
                continue
            c = int(lo + (a + z - 1) // 2)
            # Never jump gaps or silently connect an axis to a different trace.
            run = view[c, start::step][:2049]
            stops = np.flatnonzero(run == 0)
            n = int(stops[0]) if len(stops) else len(run)
            reason = "gap" if n < len(run) else "limit"
            for row in [int(lo + a - 1), int(lo + z)]:
                adjacent = view[row, start::step][:n]
                outer = row + (-2 if row < c else 2)
                if 0 <= outer < view.shape[0]:
                    branch = np.flatnonzero(
                        adjacent
                        & view[outer, start::step][:n]
                        & view[(row + outer) // 2, start::step][:n]
                    )
                    if len(branch):
                        n = int(branch[0]) + 1
                        reason = "branch"
            if n >= 15:
                p = [c, start] if side < 2 else [start, c]
                q = p.copy()
                q[int(side < 2)] += step * (n - 1)
                if reason == "branch":
                    axis = int(side < 2)
                    q[axis] = branch_center(view, q[axis], c)
                ports.append(dict(start=p, end=q, stop=reason))
    return ports


def text_rows(stats):
    """Small similarly aligned components are likely lettering. Keep their ink separately."""
    rows = defaultdict(list)
    marked = set()
    for i in np.argsort(stats[:, 0]):
        x, y, w, h, m = map(int, stats[i])
        if 2 <= w <= 85 and 6 <= h <= 86 and m >= 6:
            bucket = (2 * y + h) // 12
            for k in range(bucket - 1, bucket + 2):
                for j, u, v, t in reversed(rows[k]):
                    if x - u > 140:
                        break
                    if (
                        0 <= x - u <= 0.65 * max(h, t)
                        and 0.7 < h / t < 1.43
                        and abs(y - v) <= 0.28 * max(h, t)
                    ):
                        marked.update((int(i), j))
            rows[bucket].append((int(i), x + w, y, h))
    return marked


def proposals(ink, edge):
    """Overlapping reads, half-open ownership by core centre. Long strokes return for tracing."""
    height, width = ink.shape
    for tile in tiles(width, height, edge, 260):
        left, t, r, b = tile["view"]
        x0, y0, x1, y1 = tile["owner"]
        patch = ink[t:b, left:r]
        if not patch.any():
            continue
        for x, y, w, h in rectangular_cores(patch):
            x += left
            y += t
            if not (x0 <= x + w / 2 < x1 and y0 <= y + h / 2 < y1):
                continue
            box = [x - 7, y - 7, x + w + 7, y + h + 7]
            if min(box) < 0 or box[2] > width or box[3] > height:
                continue
            ports = trace_leads(ink, box)
            if opposite(ports, box, int(h > w)):
                yield box, ports, False
        for length in (47, 119):
            body = patch & (1 - bands(patch, length))
            # A wire through the centre of a triangle or circle splits both sides.
            # Bridge narrow cuts for localization only. Always read ports on original ink.
            if length == 47:
                body = cv2.morphologyEx(body, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
            _, _, stats, _ = cv2.connectedComponentsWithStats(body)
            stats = stats[1:]
            marked = text_rows(stats)
            for i, (x, y, w, h, m) in enumerate(stats.tolist()):
                if min(w, h) < 9 or max(w, h) > 248 or m < 26 or max(w, h) > 5 * min(w, h):
                    continue
                x += left
                y += t
                if not (x0 <= x + w / 2 < x1 and y0 <= y + h / 2 < y1):
                    continue
                pad = max(4, round(min(w, h) * 0.10))
                box = [x - pad, y - pad, x + w + pad, y + h + pad]
                if x < pad or y < pad or box[2] > width or box[3] > height:
                    continue
                ports = trace_leads(ink, box)
                # A thin outline can stop at the boundary. Keep six exterior
                # pixels inside the crop for the lead scanner in that case.
                if not ports and pad < 7 and min(w, h) >= 30 and abs(w - h) <= 2:
                    larger = [x - 7, y - 7, x + w + 7, y + h + 7]
                    if min(larger) >= 0 and larger[2] <= width and larger[3] <= height:
                        pair = trace_leads(ink, larger)
                        if (
                            opposite(pair, larger, 0) or opposite(pair, larger, 1)
                        ) and circular_outline(ink[y : y + h, x : x + w]):
                            box, ports = larger, pair
                if 1 <= len(ports) <= 8:
                    yield box, ports, i in marked


def transfer(shapes, source_size, target, k):
    """Rotate clockwise by k quarter turns and scale the measured vector paths."""
    h, w = source_size
    th, tw = target.shape
    factors = (np.array([tw, th]) - 1) / (np.array([w, h] if k % 2 == 0 else [h, w]) - 1)
    if min(factors) < 0.5 or max(factors) > 2 or abs(factors[0] / factors[1] - 1) > 0.055:
        return
    result = []
    for shape in shapes:
        pts, closed = vertices(shape)
        for j in range(k):
            pts = np.column_stack(((h if j % 2 == 0 else w) - 1 - pts[:, 1], pts[:, 0]))
        scaled = pts * factors
        result.append(
            dict(
                kind="polyline",
                points=scaled.tolist(),
                closed=closed,
                width=round(float(shape["width"] * factors.mean()), 3),
            )
        )
    if compatible(target, signature(target), result) is not None:
        return result


def fit_instances(ink, records):
    """Cache per sheet only. Try a rotated descriptor, then verify actual destination paths."""
    cache = defaultdict(list)
    count = 0
    for i, item in enumerate(records):
        x, y, r, b = item["bounds"]
        crop = ink[y:b, x:r]
        topology, contacts = signature(crop)
        if not 1 <= len(contacts) <= 8 or topology[0] > 6 or topology[1] > 8:
            continue
        key = (*topology[:2], len(contacts))
        desc = cv2.resize(crop.astype(np.float32), (32, 32), interpolation=cv2.INTER_AREA)
        choices = []
        for j, d, size, paths in cache[key]:
            for k in range(4):
                error = np.abs(np.rot90(d, -k) - desc).sum() / max(1, desc.sum() + d.sum())
                if error <= 0.35:
                    choices.append((float(error), j, k, size, paths))
        for _, j, k, size, paths in sorted(choices)[:4]:
            result = transfer(paths, size, crop, k)
            if result:
                item.update(prototype=j, rotation=k * 90, shapes=result)
                break
        else:
            hint = reconstruct(crop * 255)
            if hint:
                item["shapes"] = hint["shapes"]
                if count < 256:
                    cache[key].append((i, desc, crop.shape, item["shapes"]))
                    count += 1


def link_ports(records):
    """Pair only mutually visible contacts. A branch between them stops both traces."""
    axes = defaultdict(list)
    for i, rec in enumerate(records):
        for port in rec["ports"]:
            x, y = port["start"]
            horizontal = port["end"][0] != x
            axes[horizontal, y if horizontal else x].append((x if horizontal else y, i, port))
    for (horizontal, _), points in axes.items():
        points.sort(key=lambda p: p[:2])
        axis = 0 if horizontal else 1
        for (a, i, p), (b, j, q) in zip(points, points[1:], strict=False):
            if i != j and a < b and p["end"][axis] >= b and q["end"][axis] <= a:
                p["peer"] = j
                q["peer"] = i
                p["end"] = q["start"].copy()
                q["end"] = p["start"].copy()
                p["stop"] = q["stop"] = "peer"


def centered(p, box, ids, main):
    x, y, r, b = box
    u, v = p["start"]
    if ids[v - y, u - x] != main:
        return False
    q = p["end"]
    offset, span = (u - x, r - x) if q[0] == u else (v - y, b - y)
    return 0.23 * span <= offset <= 0.77 * span


def scan(ink, labels=(), edge=1536):
    """Accept normalized uint8 ink (0/1). No access to DXF, labels of reference data or files."""
    raw = {}
    for box, ports, row in proposals(ink, edge):
        raw.setdefault(tuple(box), (ports, row))
    records = []
    rejected = []
    bins = defaultdict(list)
    for box, (ports, row) in sorted(raw.items(), key=lambda p: (-len(p[1][0]), p[0])):
        x, y, r, b = box
        cells = [
            (u, v) for u in range(x // 128, r // 128 + 1) for v in range(y // 128, b // 128 + 1)
        ]
        if any(overlap(box, old) > 0 for cell in cells for old in bins[cell]):
            continue
        crop = ink[y:b, x:r]
        if (
            len(ports) == 4
            and max(r - x, b - y) <= 30
            and solid_dot(ink, (x + r) // 2, (y + b) // 2)
        ):
            continue
        (components, holes, _), contacts = signature(crop)
        _, ids, stats, _ = cv2.connectedComponentsWithStats(crop)
        main = int(np.argmax(stats[1:, 4])) + 1

        ports = [p for p in ports if centered(p, box, ids, main)]
        # In particular, letters near a rule do not inherit its contacts.
        if (
            not ports
            or any(overlap(box, label["bounds"]) > 0.15 for label in labels)
            or row
            and len(ports) < 2
            or components > 4
            or len(contacts) > 8
            or holes > 8
            or (len(ports) == 1 and (components > 2 or (not holes and max(r - x, b - y) < 44)))
            or not holes
            and components == 1
            and len(ports) >= 3
            and crop.mean() < 0.06
        ):
            rejected.append(list(box))
            continue
        records.append(dict(bounds=list(box), ports=ports))
        for cell in cells:
            bins[cell].append(box)
    link_ports(records)
    fit_instances(ink, records)
    return records, rejected


def sheet_hints(ink, labels):
    records, _ = scan(ink, labels)
    # Omit source paths, masks and labels. The observer still selects original IDs.
    return [
        dict(
            bounds=row["bounds"],
            ports=[
                dict(
                    start=p["start"], end=p["end"], branch=p["stop"] == "branch", paired="peer" in p
                )
                for p in row["ports"]
            ],
            rotated=row.get("rotation", 0),
            reused="prototype" in row,
        )
        for row in records[:1024]
    ]
