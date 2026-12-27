"""Read-only local continuity evidence, independent of the editable jumper model."""

from collections import Counter, defaultdict, deque
from math import hypot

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
        if max(abs(g), abs(f)) > EPS:
            reason = "rim_mismatch"
        elif any(
            x < t["x"] < u
            and abs(t["y"] - (y + (v - y) * (t["x"] - x) / (u - x))) <= t["r"] + EPS
            for _, t in marks
        ):
            reason = "intermediate_marker"
        found.append(
            dict(
                pair=pair(a, b),
                line=h,
                markers=[m["handle"], n["handle"]],
                gaps=[g, f],
                tilted=abs(y - v) > 1e-8,
                review=reason,
            )
        )
    counts = Counter(h["pair"] for h in found)
    for h in found:
        if counts[h["pair"]] != 1:
            h["review"] = "duplicate_link"
    return found


def trace_unlabelled(report, lines, bundles):
    """Keep peer paths, physical terminal evidence and cable membership separate."""
    hits = links(report["ports"], lines)
    graph = defaultdict(list)
    review = defaultdict(list)
    for h in hits:
        a, b = h["pair"]
        for src, dst in ((a, b), (b, a)):
            if h["review"]:
                review[src].append(h["line"])
            else:
                graph[src].append((dst, h["line"]))
    tagged = {tuple(b["local"]): b for b in bundles}
    pins = {tuple(e["local"]): e for e in report["edges"]}
    results = []
    for p in report["ports"]:
        name = p["strip"], p["terminal"]
        if name in tagged or p["issues"] != ["unlabelled"]:
            continue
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
        results.append(
            dict(
                local=name,
                number=p["number"],
                marker=p.get("marker", {}).get("handle"),
                peers=peers,
                review=review[name],
                core=None,
            )
        )
    return dict(
        links=hits, terminals=results, signoff_verified=False, write_authorized=False
    )
