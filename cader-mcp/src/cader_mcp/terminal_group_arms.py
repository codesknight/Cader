"""Shared model LINE exclusion tests at grouped intersections."""

from .terminal_device_contacts import _near
from .terminal_device_wires import _TOL
from .terminal_group_fills import _distance
from .terminal_group_steps import _axis, _touches


def _peers(a, b, axis, previous, current, lines, points):
    if any(_near(p, a, b) for p in points):
        return []
    peers = []
    for h, (u, v) in lines.items():
        if h in (previous, current):
            continue
        if _near(b, u, v):
            if len(peers) == 3:
                return []
            peers.append(h)
        elif _touches(a, b, u, v, axis):
            return []
    return peers


def _clear_arm(current, peers, arm, point, lines, points, circles, hatch):
    """Allow a solitary touch at the outside end only. Do not follow it."""
    u, v = lines[arm]
    if tuple(v) == tuple(point):
        u, v = v, u
    axis = _axis(u, v)
    if tuple(u) != tuple(point) or axis is None or any(_near(p, u, v) for p in points):
        return False
    if any(k != hatch and _distance(c, u, v) <= r + _TOL for k, (c, r) in circles.items()):
        return False
    outside = False
    for h, (a, b) in lines.items():
        if h == current or h in peers or not _touches(u, v, a, b, axis):
            continue
        if tuple(b) == tuple(v):
            a, b = b, a
        if outside or tuple(a) != tuple(v) or b.z or _axis(a, b) is None:
            return False
        if (v[axis] - u[axis]) * (b[axis] - v[axis]) < 0:
            return False
        outside = True
    return True


def symbol_axes(ref, points, axis, layer):
    """Identify a local origin end and its opposite on the positive block axis."""
    found = [[], []]
    transform = ref.matrix44()
    for part in ref.block():
        d = part.dxf
        if part.dxftype() != "LINE":
            continue
        for side, a, b in (("start", d.start, d.end), ("end", d.end, d.start)):
            if a.y or b.y or _axis(a, b) != 0 or d.layer != layer:
                continue
            # Exact double-precision placement and reader transform must agree.
            # No adjacent-coordinate concession for these marks.
            expected = list(ref.dxf.insert)
            expected[axis] += a.x * ref.dxf.xscale * (1 - 2 * axis)
            p, q = transform.transform(a), transform.transform(b)
            if tuple(p) != tuple(expected) or _axis(p, q) != axis:
                continue
            for i, point in enumerate(points):
                if (
                    tuple(point.dxf.location) == tuple(p)
                    and ((a.x == 0) if i == 0 else (a.x > 0))
                    and (b.x - a.x) * (1 - 2 * i) > 0
                ):
                    found[i].append((d.handle, side))
    if all(len(row) == 1 for row in found) and found[0] != found[1]:
        return found[0][0], found[1][0]


def outside_segment(point, axis, direction, lines, points, profiles, circles, boxes, excluded):
    p = point.dxf.location
    matches = [k for k, line in lines.items() if _near(p, *line)]
    if len(matches) != 1:
        return
    h = matches[0]
    if h not in profiles:
        return
    a, b = lines[h]
    side = "start"
    if tuple(p) == tuple(b):
        a, b = b, a
        side = "end"
    if tuple(p) != tuple(a) or _axis(a, b) != axis or (b[axis] - a[axis]) * direction <= 0:
        return
    if any(k != point.dxf.handle and _near(q, a, b) for k, q in points.items()):
        return
    if boxes.blocked(a, b, 0, excluded=excluded) or any(
        _distance(q, a, b) <= r + _TOL for q, r in circles.values()
    ):
        return
    # Stop at the far end. Other exact endpoint contacts there are not
    # connectivity evidence. Reject overlaps, interior and offset contacts.
    for other, (u, v) in lines.items():
        if other == h or not _touches(a, b, u, v, axis):
            continue
        if tuple(v) == tuple(b):
            u, v = v, u
        if (
            tuple(u) != tuple(b)
            or v.z
            or _axis(u, v) is None
            or (v[axis] - u[axis]) * direction < 0
        ):
            return
    return h, side
