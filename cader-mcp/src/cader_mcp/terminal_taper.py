"""Repeated tapered strokes at withheld LINE contacts. Geometry only."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from math import dist, isfinite

from .terminal_geometry import visible

_MAX_ENTITIES = 100_000
_MAX_VERTICES = 200_000
_MAX_COMPARISONS = 2_000_000


def _targets(banks, observations, contacts):
    """Keep just one unambiguous interior hit on a stopped path per marker."""
    counts = Counter(hit["marker"] for hit in contacts)
    rows = {
        contact["circles"][0]: i
        for i, row in enumerate(banks["rows"])
        if row["kind"] == "single"
        for contact in row["contacts"]
    }
    stopped = {
        (item["marker"], path["lines"][-1])
        for item in observations
        for path in item["paths"]
        if path["stop"] == "contact_review"
    }
    for hit in contacts:
        marker = hit["marker"]
        if (
            marker in rows
            and counts[marker] == 1
            and hit["relation"] == "other_endpoint_inside"
            and hit["same_layer"]
            and (marker, hit["line"]) in stopped
        ):
            yield rows[marker], hit


def _vertices(model):
    """Index every visible planar vertex, including competing non-taper shapes."""
    points = []
    for entity in model:
        if (
            entity.dxftype() != "LWPOLYLINE"
            or entity.dxf.elevation
            or not visible(model.doc, entity)
        ):
            continue
        if len(points) + len(entity) > _MAX_VERTICES:
            return
        for x, y, *_ in entity:
            if not isfinite(x) or not isfinite(y):
                return
            points.append((float(x), float(y), entity))
    return sorted(points, key=lambda p: p[0])


def _taper(polyline, layer, tip, far, tol):
    d = polyline.dxf
    if (
        len(polyline) != 2
        or d.layer != layer
        or d.flags
        or d.thickness
        or d.const_width
        or polyline.has_arc
    ):
        return
    # For one open segment its first vertex supplies BOTH effective widths.
    a, b = polyline
    start, end = float(a[2]), float(a[3])
    if not (start == 0 < end or end == 0 < start):
        return
    narrow, broad = (a[:2], b[:2]) if start == 0 else (b[:2], a[:2])
    length = dist(narrow, broad)
    width = max(start, end)
    span = dist(tip, far)
    if not (tol < width < length < span - tol) or dist(narrow, tip) > tol:
        return
    # The wide end must also lie on the *finite* branch, towards its far end.
    t = length / span
    along = tuple(x + (y - x) * t for x, y in zip(tip, far, strict=True))
    if dist(along, broad) > tol:
        return
    return dict(
        polyline=d.handle,
        tip_side="start" if start == 0 else "end",
        length_ratio=t,
        width_ratio=width / length,
    )


def observe_tapers(doc, banks, observations, contacts, segments, marks):
    """Annotate the existing withheld contact only after the full scan succeeds."""
    if not contacts or any(hit["relation"] == "inspection_limit" for hit in contacts):
        return
    targets = list(_targets(banks, observations, contacts))
    if len(targets) < 3 or len(doc.modelspace()) > _MAX_ENTITIES:
        return
    points = _vertices(doc.modelspace())
    if not points:
        return
    xs = [x for x, _, _ in points]
    remaining = _MAX_COMPARISONS
    groups = defaultdict(list)
    used = Counter()
    for row, hit in targets:
        marker, line, other = (hit[k] for k in ("marker", "line", "other"))
        x, y, radius, _ = marks[marker]
        s, q = segments[line], segments[other]
        tol = hit["tolerance"]
        layer = s[5]
        if layer != doc.entitydb[marker].dxf.layer or any(
            doc.entitydb[h].dxf.thickness for h in (marker, line, other)
        ):
            continue
        a, b = s[:2], s[2:4]
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        tip, far = sorted((q[:2], q[2:4]), key=lambda p: dist(p, mid))
        length, span = dist(a, b), dist(tip, far)
        if dist(tip, mid) > tol or min(length, span) <= 2 * tol:
            continue
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        dx, dy = far[0] - tip[0], far[1] - tip[1]
        projection = abs(ux * dx + uy * dy)
        if min(projection, abs(ux * dy - uy * dx)) <= tol:
            continue  # no parallel lines or perpendicular T contacts
        left, right = bisect_left(xs, tip[0] - tol), bisect_right(xs, tip[0] + tol)
        remaining -= right - left
        if remaining < 0:
            return
        near = [p for p in points[left:right] if dist(p[:2], tip) <= tol]
        if len(near) != 1 or not (info := _taper(near[0][2], layer, tip, far, tol)):
            continue
        # Compare mirrored placements in units of the corresponding circle.
        shape = (
            length / radius,
            span / radius,
            dist((x, y), tip) / radius,
            projection / span,
            info["length_ratio"],
            info["width_ratio"],
        )
        if not all(map(isfinite, shape)):
            continue
        info["other_side"] = "start" if tip == q[:2] else "end"
        key = row, layer, tuple(round(v, 6) for v in shape)
        groups[key].append((hit, info))
        used[info["polyline"]] += 1
    for group in groups.values():
        if len(group) < 3 or any(used[info["polyline"]] != 1 for _, info in group):
            continue
        for hit, info in group:
            hit["tapered_overlay"] = dict(
                scope="coincident_taper_geometry",
                peer_count=len(group) - 1,
                **info,
                device_identity_verified=False,
                electrical_verified=False,
                write_authorized=False,
            )
