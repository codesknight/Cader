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
