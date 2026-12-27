"""Read-only local continuity evidence, independent of the editable jumper model."""

from collections import Counter, defaultdict, deque
from math import hypot, sqrt

from terminal_jumper import EPS, pair


def _marker(marks, x, y, side):
    possible = []
    for name, mark in marks:
        dx, dy = x - mark["x"], y - mark["y"]
        radius = mark["r"]
        if abs(dy) > radius * 0.05 or dx * side <= 0:
            continue
        gap = hypot(dx, dy) - radius
        if abs(gap) <= radius * 0.5:
            possible.append((name, mark, gap))
    return possible[0] if len(possible) == 1 else None


def _exit_point(start, end, mark):
    """Exit of a finite segment starting inside a marker, measured from start."""
    x, y = start
    a, b = end
    dx, dy = a - x, b - y
    length = hypot(dx, dy)
    dx, dy = dx / length, dy / length
    px, py = x - mark["x"], y - mark["y"]
    radius = mark["r"]
    if abs(hypot(px, py) - radius) <= EPS:
        return start
    # Avoid cancellation for very shallow penetrations.
    c = radius**2 - px**2 - py**2
    proj = px * dx + py * dy
    if c <= 0 or proj <= 0:
        return None
    dist = c / (sqrt(proj * proj + c) + proj)
    if not 0 < dist < length:
        return None
    return x + dist * dx, y + dist * dy


def links(ports, lines):
    """Test both ends against their own rims. Never project a slanted LINE onto Y."""
    marks = [((p["strip"], p["terminal"]), p["marker"]) for p in ports if "marker" in p]
    invalid = {
        (p["strip"], p["terminal"])
        for p in ports
        if "duplicate_terminal" in p["issues"]
    }
    found = []
    for x, y, u, v, h, _ in lines:
        if x > u:
            x, y, u, v = u, v, x, y
        if u == x or abs(y - v) > 0.005 * (u - x):
            continue
        first = _marker(marks, x, y, 1)
        last = _marker(marks, u, v, -1)
        if not first or not last:
            continue
        a, m, g = first
        b, n, f = last
        if (
            a == b
            or a[0] != b[0]
            or {a, b} & invalid
            or u - x < 4 * max(m["r"], n["r"])
        ):
            continue
        reason = None
        points = None
        if any(
            x < t["x"] < u
            and abs(t["y"] - (y + (v - y) * (t["x"] - x) / (u - x))) <= t["r"] + EPS
            for _, t in marks
        ):
            reason = "intermediate_marker"
        elif max(abs(g), abs(f)) > EPS:
            reason = "rim_mismatch"
            if max(g, f) <= EPS:
                left = _exit_point((x, y), (u, v), m)
                right = _exit_point((u, v), (x, y), n)
                if left and right and left[0] < right[0]:
                    points = [left, right]
        found.append(
            dict(
                pair=pair(a, b),
                line=h,
                markers=[m["handle"], n["handle"]],
                gaps=[g, f],
                tilted=abs(y - v) > 1e-8,
                review=reason,
                intersections=points,
            )
        )
    counts = Counter(h["pair"] for h in found)
    for h in found:
        if counts[h["pair"]] != 1:
            h["review"] = "duplicate_link"
            h["intersections"] = None
    return found


def _paths(name, graph, tagged, pins):
    todo = deque([name])
    paths = {name: []}
    peers = []
    while todo:
        current = todo.popleft()
        for other, h in sorted(graph[current]):
            if other in paths:
                continue
            path = [*paths[current], h]
            paths[other] = path
            todo.append(other)
            peers.append(
                dict(
                    local=other,
                    lines=path,
                    pin=pins.get(other),
                    bundle=tagged.get(other),
                )
            )
    return peers


def trace_unlabelled(report, lines, bundles):
    """Keep peer paths, physical terminal evidence and cable membership separate."""
    hits = links(report["ports"], lines)
    graph = defaultdict(list)
    candidate_graph = defaultdict(list)
    review = defaultdict(list)
    for h in hits:
        a, b = h["pair"]
        for src, dst in ((a, b), (b, a)):
            if h["review"]:
                review[src].append(h["line"])
            else:
                graph[src].append((dst, h["line"]))
            if not h["review"] or h["intersections"]:
                candidate_graph[src].append((dst, h["line"]))
    tagged = {tuple(b["local"]): b for b in bundles}
    pins = {tuple(e["local"]): e for e in report["edges"]}
    results = []
    for p in report["ports"]:
        name = p["strip"], p["terminal"]
        if name in tagged or p["issues"] != ["unlabelled"]:
            continue
        peers = _paths(name, graph, tagged, pins)
        proven = {t["local"] for t in peers}
        possible = [
            t
            for t in _paths(name, candidate_graph, tagged, pins)
            if t["local"] not in proven
        ]
        results.append(
            dict(
                local=name,
                number=p["number"],
                marker=p.get("marker", {}).get("handle"),
                peers=peers,
                review_paths=possible,
                review=review[name],
                core=None,
            )
        )
    return dict(
        links=hits, terminals=results, signoff_verified=False, write_authorized=False
    )
