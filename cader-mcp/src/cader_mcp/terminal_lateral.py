"""Repeated side strokes on withheld circular symbols. No connectivity inference."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from math import dist

from .terminal_contacts import StemContacts
from .terminal_line_context import line_context, vertical_scan_fits

_MAX_NEIGHBORS = 2_000_000


def _opposed(marker, stems, layer, segments, tolerance):
    x, y, radius, _ = marker
    directions = set()
    for h in stems:
        line = segments[h]
        if line[5] != layer:
            return False
        near, far = sorted((line[:2], line[2:4]), key=lambda p: dist(p, (x, y)))
        sign = 1 if far[1] > y else -1
        if dist(near, (x, y + sign * radius)) <= tolerance and abs(far[0] - x) <= tolerance:
            directions.add(sign)
    return directions == {-1, 1}


def _pair(marker, stems, layer, nearby, segments, endpoints, inspector, trace):
    x, y, radius, handle = marker
    tolerance = radius * 1e-7
    if not _opposed(marker, stems, layer, segments, tolerance):
        return
    hits = []
    diameter = None
    for a, b, h, side in nearby:
        if h == handle or h in stems:
            continue
        distance = dist((a, b), (x, y))
        if distance <= tolerance:
            return  # another circle or endpoint at the center
        if side is None or abs(distance - radius) > tolerance:
            continue
        line = segments[h]
        c, d = line[2:4] if side == "start" else line[:2]
        # A distinct stroke confined to the top and bottom poles of the circle
        # is part of its repeated geometry. It is never a third outward lead.
        if line[5] == layer and all(
            dist(point, (x, y + direction * radius)) <= tolerance
            for point, direction in zip(
                sorted(((a, b), (c, d)), key=lambda pt: pt[1]), (-1, 1), strict=True
            )
        ):
            if diameter is not None and diameter != h:
                return
            diameter = h
            continue
        if (
            len(hits) == 2
            or line[5] != layer
            or b != d
            or abs(a - x) <= tolerance
            or (a - x) * (c - a) <= 0
            or dist((c, d), (x, y)) <= 1.25 * radius
        ):
            return
        hits.append((b, a, h, side, abs(distance - radius) / radius))
    if len(hits) != 2:
        return
    low, high = sorted(hits)
    if (
        not low[0] < y - tolerance < y + tolerance < high[0]
        or abs(low[0] + high[0] - 2 * y) > tolerance
        or abs(low[1] - high[1]) > tolerance
    ):
        return
    sign = 1 if low[1] > x else -1
    paths, shape = [], []
    for b, a, h, side, error in (low, high):
        path = trace(marker, h, segments, endpoints)
        if path["stop"] != "end" or len(path["lines"]) < 2 or inspector.inspect(handle, path):
            return
        # Compare the ordered vertices in units of the radius, independent
        # of the drawing origin, horizontal reflection and DXF line direction.
        vertex = (a, b)
        points = []
        for item in path["lines"]:
            line = segments[item]
            vertex = line[2:4] if line[:2] == vertex else line[:2]
            points.append(vertex)
        shape.append(
            tuple(
                (round(sign * (u - x) / radius, 6), round((v - y) / radius, 6))
                for u, v in [(a, b), *points]
            )
        )
        paths.append(dict(line=h, side=side, lines=path["lines"], radial_error_ratio=error))
    context = line_context(marker, stems, layer, paths, diameter, endpoints, inspector, trace)
    if context is None:
        return
    return (diameter is not None, *shape), dict(
        side="right" if sign > 0 else "left",
        paths=paths,
        line_context=context,
        scope="repeated_lateral_geometry",
        electrical_verified=False,
        device_identity_verified=False,
        write_authorized=False,
        **({"diameter_line": diameter} if diameter is not None else {}),
    )


def lateral_pairs(doc, banks, marks, segments, endpoints, trace):
    """Compare the side strokes on one row and layer, without certifying the whole symbol."""
    rows = []
    for row in banks["rows"]:
        if row["kind"] != "single":
            continue
        items = [
            (c["circles"][0], c["stems"][0]) for c in row["contacts"] if len(c["stems"][0]) == 2
        ]
        if len(items) >= 3:
            rows.append(items)
    if not rows:
        return {}
    points = [(x, y, h, None) for x, y, _, h in marks.values()]
    for a, b, c, d, h, _ in segments.values():
        points.extend(((a, b, h, "start"), (c, d, h, "end")))
    points.sort(key=lambda p: p[0])
    xs = [p[0] for p in points]
    # A separate budget keeps these optional observations from affecting vertical paths.
    inspector = StemContacts(segments, marks)
    if not vertical_scan_fits(banks, marks, segments, endpoints, trace, inspector.remaining):
        return {}
    remaining = _MAX_NEIGHBORS
    groups = defaultdict(list)
    usage = Counter()
    for index, entries in enumerate(rows):
        for handle, stems in entries:
            marker = marks[handle]
            x, _, radius, _ = marker
            margin = radius * (1 + 1e-7)
            left, right = bisect_left(xs, x - margin), bisect_right(xs, x + margin)
            remaining -= right - left
            if remaining < 0:
                return {}
            layer = doc.entitydb[handle].dxf.layer
            pair = _pair(
                marker,
                stems,
                layer,
                points[left:right],
                segments,
                endpoints,
                inspector,
                trace,
            )
            if inspector.remaining < 0:
                return {}
            if pair:
                key, info = pair
                groups[index, layer, key].append((handle, info))
                usage.update(h for path in info["paths"] for h in path["lines"])
    results = {}
    for group in groups.values():
        if len(group) < 3 or any(
            usage[h] != 1 for _, info in group for path in info["paths"] for h in path["lines"]
        ):
            continue
        for handle, info in group:
            results[handle] = dict(peer_count=len(group) - 1, **info)
    return results
