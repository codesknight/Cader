"""One straight profile cycle beyond each secondary crossing. Never infer a net."""

from collections import Counter
from math import dist

from .terminal_device_contacts import _near
from .terminal_device_wires import _TOL
from .terminal_group_arms import _clear_arm, _peers
from .terminal_group_fills import _arms, _distance
from .terminal_group_spans import _forward
from .terminal_group_steps import _axis

_MAX_COMPARISONS = 2_000_000


def _outgoing(crossing, start, lines):
    # Geometry alone selects the arm, before examining the target symbol.
    a, b = lines[crossing["lines"][-1]]
    if tuple(a) == tuple(start):
        a, b = b, a
    axis = _axis(a, b)
    if tuple(b) != tuple(start) or axis is None:
        return
    direction = b[axis] - a[axis]
    matches = [
        (h, p)
        for h in crossing["other_arms"]
        if (p := _forward(lines[h], start, axis, direction)) is not None
    ]
    if len(matches) == 1:
        return (*matches[0], axis, direction)


def _same_mark(doc, circles, source, h, center):
    p, r = circles[h]
    if p != center or r != circles[source][1]:
        return False
    a, b = doc.entitydb[source], doc.entitydb[h]
    return (
        a.dxf.layer == b.dxf.layer
        and a.dxf.color == b.dxf.color
        and a.paths[0].path_type_flags == b.paths[0].path_type_flags
    )


def _stop(
    doc,
    crossing,
    start,
    source,
    changed,
    lines,
    points,
    circles,
    profiles,
    members,
    reserved,
    obstacles,
):
    choice = _outgoing(crossing, start, lines)
    if not choice:
        return
    arm, a, axis, direction = choice
    original = profiles[arm]
    hits = [k for k, line in lines.items() if k != arm and _near(a, *line)]
    if len(hits) != 1 or hits[0] in reserved or profiles.get(hits[0]) != changed:
        return
    middle = hits[0]
    b = _forward(lines[middle], a, axis, direction)
    if b is None or any(_distance(p, a, b) <= r + _TOL for p, r in circles.values()):
        return
    hits = _peers(a, b, axis, arm, middle, lines, points)
    if len(hits) != 1 or hits[0] in reserved or profiles.get(hits[0]) != original:
        return
    last = hits[0]
    stop = _forward(lines[last], b, axis, direction)
    if stop is None:
        return
    peers = _peers(b, stop, axis, middle, last, lines, points)
    if len(peers) not in (2, 3) or any(h in reserved or profiles.get(h) != original for h in peers):
        return

    # A foreign or offset fill is ambiguous. Never report it as absent.
    center = stop.x, stop.y
    radius = 2 * circles[source][1]
    nearby = [h for h, (p, r) in circles.items() if dist(p, center) <= radius + r + _TOL]
    if len(nearby) > 1:
        return
    hatch = nearby[0] if nearby else None
    if hatch and (hatch in reserved or not _same_mark(doc, circles, source, hatch, center)):
        return
    if any(h != hatch and _distance(p, b, stop) <= r + _TOL for h, (p, r) in circles.items()):
        return
    if any(dist(center, (p.x, p.y)) <= radius + _TOL for p in points):
        return
    if not all(_clear_arm(last, peers, h, stop, lines, points, circles, hatch) for h in peers):
        return
    incident = _arms(
        doc, original[0], center, radius, (doc.entitydb[h] for h in lines), profiles, members
    )
    if incident != len(peers) + 1 or obstacles.blocked(stop, stop, radius):
        return
    if any(obstacles.blocked(*lines[h], 0) for h in (middle, last, *peers)):
        return
    return (
        dict(
            arm=arm,
            lines=[middle, last],
            other_arms=peers,
            same_fill_observed=hatch is not None,
            **({"hatch": hatch} if hatch else {}),
        ),
        center,
        radius,
    )


def _batch(doc, found, lines, points, circles, profiles, members, reserved, obstacles):
    quota = (
        3
        * len(found)
        * (8 * (len(lines) + len(points) + len(circles)) + 6 * obstacles.cost + 3 * len(found))
    )
    if quota > _MAX_COMPARISONS:
        return
    reserved = reserved | {h for _, _, new, _ in found for h in new}
    seen = Counter()
    centers = []
    batches = []
    for branch, obtained, _, _ in found:
        if "secondary" not in branch:
            continue
        source = branch["hatch"]
        # The already verified near LINE supplies a profile, never a link
        # across the earlier gap. Recover that same profile on the separated run.
        changed = profiles[branch["lines"][2]]
        stops = []
        claimed = []
        for crossing, start in obtained:
            hit = _stop(
                doc,
                crossing,
                start,
                source,
                changed,
                lines,
                points,
                circles,
                profiles,
                members,
                reserved,
                obstacles,
            )
            if not hit:
                continue
            stop, p, r = hit
            stops.append(stop)
            claimed.extend((*stop["lines"], *stop["other_arms"]))
            if "hatch" in stop:
                claimed.append(stop["hatch"])
            centers.append((stop["arm"], p, r))
        # A partial batch must still veto a repeated identity or shared stop.
        seen.update(claimed)
        if len(stops) == 3:
            batches.append((branch["secondary"], stops, claimed))
    shared = set()
    for i, (arm, p, r) in enumerate(centers):
        for other, q, s in centers[:i]:
            if dist(p, q) <= r + s + _TOL:
                shared.update((arm, other))
    for secondary, stops, claimed in batches:
        if any(seen[h] != 1 for h in claimed) or any(s["arm"] in shared for s in stops):
            continue
        yield (
            secondary,
            dict(
                scope="group_forward_stops",
                stops=stops,
                gap_crossed=False,
                wire_number_verified=False,
                electrical_verified=False,
                write_authorized=False,
            ),
        )


def observe_forward_stops(
    doc, found, lines, points, circles, profiles, members, reserved, obstacles
):
    """Publish a complete, disjoint set without changing any earlier evidence."""
    try:
        results = list(
            _batch(doc, found, lines, points, circles, profiles, members, reserved, obstacles)
        )
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError):
        return
    for secondary, forward in results:
        secondary["forward"] = forward
