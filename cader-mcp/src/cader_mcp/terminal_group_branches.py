"""Observe a separate collinear run ending at a four-arm circular SOLID."""

from collections import Counter
from math import dist

from .terminal_device_contacts import _near
from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_fills import _arms, _circles, _distance
from .terminal_group_obstacles import secondary_obstacles
from .terminal_group_spans import _forward
from .terminal_group_steps import _axis, _touches
from .terminal_group_traces import _handles

_MAX_LINES = 50
_MAX_COMPARISONS = 2_000_000
_MAX_SECONDARY_LINES = 23
_MAX_SECONDARY_COMPARISONS = 2_000_000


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


def _terminal(doc, current, peers, point, layer, lines, points, circles, profiles, members):
    center = (point.x, point.y)
    matches = [h for h, (p, r) in circles.items() if center == p]
    if len(matches) != 1:
        return
    hatch = matches[0]
    radius = circles[hatch][1]
    if doc.entitydb[hatch].dxf.layer.casefold() == layer.casefold():
        return
    if any(
        h != hatch
        and (dist(center, p) <= radius + r + _TOL or _distance(p, *lines[current]) <= r + _TOL)
        for h, (p, r) in circles.items()
    ):
        return
    if any(dist(center, (p.x, p.y)) <= radius + _TOL for p in points):
        return
    # A disk crossing is not an arm. Require four distinct axis directions
    # and exactly the same visible profile on the three additional arms.
    if not all(_clear_arm(current, peers, h, point, lines, points, circles, hatch) for h in peers):
        return
    if _arms(doc, layer, center, radius, (doc.entitydb[h] for h in lines), profiles, members) == 4:
        return hatch


def _branch(doc, trace, lines, points, circles, profiles, members, reserved):
    current = trace["near_line"]
    previous = trace["spans"][-1]["opposite"]
    base, changed = profiles[previous], profiles[current]
    a, b = lines[current]
    # Select the start by the already verified separation. Only move away
    # from it. Neither the preceding trace nor its gap is a segment here.
    if _near(b, *lines[previous]):
        a, b = b, a
    if not _near(a, *lines[previous]) or _near(b, *lines[previous]):
        return
    axis = _axis(a, b)
    direction = b[axis] - a[axis]
    run = []
    for _ in range(_MAX_LINES):
        peers = _peers(a, b, axis, previous, current, lines, points)
        if not peers or any(h in reserved or h in run for h in peers):
            return
        if len(peers) == 3:
            if len(run) < 4 or len(run) % 3 != 1 or any(profiles.get(h) != base for h in peers):
                return
            hatch = _terminal(
                doc, current, peers, b, base[0], lines, points, circles, profiles, members
            )
            if not hatch or hatch in reserved:
                return
            return dict(
                scope="group_separate_branch",
                lines=run,
                other_arms=peers,
                hatch=hatch,
                gap_crossed=False,
                wire_number_verified=False,
                electrical_verified=False,
                write_authorized=False,
            )
        if len(peers) != 1 or len(run) >= _MAX_LINES - 1:
            return
        if any(_distance(center, a, b) <= r + _TOL for center, r in circles.values()):
            return
        peer = peers[0]
        if profiles.get(peer) != (changed if len(run) % 3 == 2 else base):
            return
        stop = _forward(lines[peer], b, axis, direction)
        if stop is None:
            return
        run.append(peer)
        previous, current = current, peer
        a, b = b, stop


def _keys(branch):
    yield from branch["lines"]
    yield from branch["other_arms"]
    yield branch["hatch"]


def _second_stop(
    doc, current, peers, stop, base, radius, lines, points, circles, profiles, members
):
    center = (stop.x, stop.y)
    if len(peers) != 3 or any(profiles.get(h) != base for h in peers):
        return False
    if any(dist(center, p) <= radius + r + _TOL for p, r in circles.values()):
        return False
    if any(dist(center, (p.x, p.y)) <= radius + _TOL for p in points):
        return False
    if not all(_clear_arm(current, peers, h, stop, lines, points, circles, None) for h in peers):
        return False
    return (
        _arms(doc, base[0], center, radius, (doc.entitydb[h] for h in lines), profiles, members)
        == 4
    )


def _secondary_run(
    doc, arm, trace, origin, radius, lines, points, circles, profiles, members, reserved
):
    base, changed = profiles[arm], profiles[trace["near_line"]]
    start, stop = lines[arm]
    if tuple(stop) == (*origin, 0):
        start, stop = stop, start
    axis = _axis(start, stop)
    direction = stop[axis] - start[axis]
    peers = [k for k, (a, b) in lines.items() if k != arm and _near(stop, a, b)]
    current = arm
    run = []
    # Starting with the previous arm's profile A, require complete A-B-A
    # triples. Do not branch recursively at a new four-way encounter.
    for index in range(_MAX_SECONDARY_LINES):
        if len(peers) != 1:
            return
        peer = peers[0]
        if (
            peer in reserved
            or peer in run
            or profiles.get(peer) != (changed if index % 3 == 0 else base)
        ):
            return
        end = _forward(lines[peer], stop, axis, direction)
        if end is None or any(_distance(p, stop, end) <= r + _TOL for p, r in circles.values()):
            return
        peers = _peers(stop, end, axis, current, peer, lines, points)
        run.append(peer)
        current, stop = peer, end
        if len(peers) == 3:
            if len(run) % 3 != 2 or any(h in reserved or h in run for h in peers):
                return
            if _second_stop(
                doc, current, peers, stop, base, radius, lines, points, circles, profiles, members
            ):
                return dict(arm=arm, lines=run, other_arms=peers), stop
            return


def _secondary(doc, hits, lines, points, circles, profiles, members, reserved, path):
    if not hits:
        return
    cost = 3 * len(hits) * (_MAX_SECONDARY_LINES + 6) * (len(lines) + len(points) + len(circles))
    if cost > _MAX_SECONDARY_COMPARISONS:
        return
    reserved = reserved | {h for _, branch in hits for h in _keys(branch)}
    found = []
    uses = Counter()
    for trace, branch in hits:
        origin, r = circles[branch["hatch"]]
        radius = 2 * r
        obtained = []
        for arm in branch["other_arms"]:
            hit = _secondary_run(
                doc, arm, trace, origin, radius, lines, points, circles, profiles, members, reserved
            )
            if not hit:
                break
            obtained.append(hit)
        if len(obtained) != 3:
            continue
        new = [h for row, _ in obtained for h in (*row["lines"], *row["other_arms"])]
        uses.update(new)
        centers = [p for _, p in obtained]
        if any(
            a.distance(b) <= 2 * radius + _TOL for i, a in enumerate(centers) for b in centers[:i]
        ):
            continue
        found.append((branch, obtained, new, radius))
    if not found:
        return
    obstacles = secondary_obstacles(doc, path, members)
    if (
        obstacles.cost * sum(len(new) + 6 for _, _, new, _ in found)
        > _MAX_SECONDARY_COMPARISONS - cost
    ):
        return
    for branch, obtained, new, radius in found:
        if not all(uses[h] == 1 for h in new):
            continue
        if any(obstacles.blocked(p, p, radius) for _, p in obtained):
            continue
        if any(obstacles.blocked(*lines[h], 0) for h in (*branch["other_arms"], *new)):
            continue
        branch["secondary"] = dict(
            scope="group_secondary_crossings",
            crossings=[row for row, _ in obtained],
            same_fill_observed=False,
            gap_crossed=False,
            wire_number_verified=False,
            electrical_verified=False,
            write_authorized=False,
        )


def _observations(doc, entries, rows, profiles, lines, members, path, used):
    traces = [row["other_trace"] for row in rows if "other_trace" in row]
    if not traces:
        return
    model = doc.modelspace()
    hatches = {h.dxf.handle: h for h in model.query("HATCH")}
    if not hatches:
        return
    points = [p.dxf.location for p in model.query("POINT")]
    cost = len(lines) + len(points) + len(hatches)
    if len(traces) * (_MAX_LINES + 5) * cost > _MAX_COMPARISONS:
        return
    layers = {e.dxf.layer.casefold() for e in hatches.values()}
    layers.update(doc.entitydb[t["near_line"]].dxf.layer.casefold() for t in traces)
    circles = _circles(doc, path, hatches, layers, members)
    reserved = used | set(members) | {h for trace in traces for h in _handles(trace)}
    for entry in entries:
        end = entry.get("continuation", {}).get("far_end", {})
        if fill := end.get("round_fill"):
            reserved.add(fill["hatch"])
    for row in rows:
        reserved.add(row["step_line"])
        reserved.update(p["line"] for p in row["positions"])
    profiles = {
        h: v for h, v in profiles.items() if visible(doc, doc.entitydb[h]) and 1 <= v[1][1] <= 256
    }
    hits = []
    for trace in traces:
        if hit := _branch(doc, trace, lines, points, circles, profiles, members, reserved):
            hits.append((trace, hit))
    try:
        _secondary(doc, hits, lines, points, circles, profiles, members, reserved, path)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError):
        # The secondary observation must never invalidate the first disk.
        for _, hit in hits:
            hit.pop("secondary", None)
    yield from hits


def observe_separate_branches(doc, entries, rows, profiles, lines, members, path, used):
    """Keep the original gap and conflict observations if any check fails."""
    try:
        hits = list(_observations(doc, entries, rows, profiles, lines, members, path, used))
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError):
        return
    counts = Counter(h for _, hit in hits for h in _keys(hit))
    for trace, hit in hits:
        if all(counts[h] == 1 for h in _keys(hit)):
            trace["separate_branch"] = hit
