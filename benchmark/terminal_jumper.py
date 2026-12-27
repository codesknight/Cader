"""Diagnose a declared set of horizontal terminal jumpers, without fault locations.

This is a copy experiment. Declarations are named terminal pairs only, never
coordinates, line handles, rollback plans or an approval to modify a drawing.
"""

from collections import Counter, defaultdict
from math import sqrt

EPS = 1e-6


def pair(a, b):
    return tuple(sorted((tuple(a), tuple(b))))


def contacts(ports, lines):
    marks = [
        ((p["strip"], p["terminal"]), p["marker"])
        for p in ports
        if "marker" in p and "duplicate_terminal" not in p["issues"]
    ]
    hits = []
    for x, y, u, v, h, _layer in lines:
        if abs(y - v) > 1e-8 or x == u:
            continue
        ends = []
        left, right = sorted(((x, y), (u, v)))
        for (t, ordinate), direction in ((left, 1), (right, -1)):
            options = []
            for name, m in marks:
                r = m["r"]
                dy = ordinate - m["y"]
                if (
                    abs(dy) > 0.05 * r
                    or abs(t - m["x"]) > 1.5 * r
                    or abs(x - u) < 4 * r
                ):
                    continue
                rim = m["x"] + direction * sqrt(r * r - dy * dy)
                gap = (t - rim) * direction
                if abs(gap) <= 0.5 * r:
                    options.append((name, gap, rim, m["handle"]))
            if len(options) != 1:
                break
            ends.append(options[0])
        if len(ends) != 2 or ends[0][0] == ends[1][0]:
            continue
        hits.append(
            dict(
                pair=pair(ends[0][0], ends[1][0]),
                handle=h,
                markers=[end[3] for end in ends],
                gaps=[end[1] for end in ends],
                rims=[end[2] for end in ends],
                exact=all(abs(end[1]) <= EPS for end in ends),
            )
        )
    return hits


def components(edges):
    graph = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)
        graph[b].add(a)
    result = []
    while graph:
        todo = [next(iter(graph))]
        group = set()
        while todo:
            node = todo.pop()
            if node not in group:
                group.add(node)
                todo.extend(graph.pop(node))
        result.append(sorted(group))
    return sorted(result)


def networks(report, hits):
    """Join only explicit references and observed closed jumpers."""
    terminals = [
        (("strip", *e["local"]), ("pin", *e["remote"])) for e in report["edges"]
    ]
    links = [
        (("strip", *a), ("strip", *b))
        for a, b in (h["pair"] for h in hits if h["exact"])
    ]
    return components(terminals + links)


def clear_extension(line, target, start, lines, circles, marker):
    x, y, u, _, handle, _ = line
    left, right = sorted((x if start else u, target))
    # Reject even bounding-box overlaps in the edited interval.
    for a, b, c, d, h, _ in lines:
        if (
            h != handle
            and min(b, d) - EPS <= y <= max(b, d) + EPS
            and min(a, c) <= right + EPS
            and max(a, c) >= left - EPS
        ):
            return False
    return not any(
        h != marker
        and abs(b - y) <= r + EPS
        and a - r <= right + EPS
        and a + r >= left - EPS
        for a, b, r, h in circles
    )


def diagnose(report, lines, circles, declarations):
    isolated = []
    if isinstance(declarations, dict):
        if set(declarations) != {"pairs", "isolated"}:
            raise ValueError("expected pairs and isolated")
        isolated = declarations["isolated"]
        declarations = declarations["pairs"]

    def terminal(value):
        return (
            isinstance(value, (tuple, list))
            and len(value) == 2
            and all(isinstance(s, str) and s.strip() for s in value)
        )

    if (
        not isinstance(declarations, list)
        or not isinstance(isolated, list)
        or not all(terminal(v) for v in isolated)
        or any(
            not isinstance(edge, (list, tuple))
            or len(edge) != 2
            or not all(terminal(v) for v in edge)
            for edge in declarations
        )
    ):
        raise ValueError("invalid terminal declarations")
    reference = [pair(a, b) for a, b in declarations]
    required = set(reference)
    if (
        not required
        or len(reference) != len(required)
        or any(a == b for a, b in required)
    ):
        raise ValueError("expected distinct, non-reflexive terminal pairs")
    hits = contacts(report["ports"], lines)
    observed = Counter(h["pair"] for h in hits if h["exact"])
    missing = required - observed.keys()
    extra = observed.keys() - required
    groups = {p: i for i, g in enumerate(components(required)) for p in g}
    for i, point in enumerate(isolated, 1):
        if tuple(point) in groups:
            raise ValueError("conflicting terminal declaration")
        groups[tuple(point)] = -i
    bridges = [
        (a, b)
        for a, b in sorted(extra)
        if a in groups and b in groups and groups[a] != groups[b]
    ]
    opens = [
        h
        for h in hits
        if h["pair"] in missing
        and min(map(abs, h["gaps"])) <= EPS
        and max(h["gaps"]) > EPS
    ]
    detached = missing - {h["pair"] for h in opens}
    centers = {
        (p["strip"], p["terminal"]): p["marker"]["x"]
        for p in report["ports"]
        if "marker" in p
    }
    wrong = []
    # A single moved end on a horizontal jumper retains its other end
    # and direction. Keep all compatible explanations, never select by order.
    for lost in sorted(detached):
        for added in sorted(extra):
            common = set(lost) & set(added)
            if not common or not set(lost) <= centers.keys():
                continue
            anchor = next(iter(common))
            a, b = sorted(set(lost) ^ set(added))
            if (centers[a] - centers[anchor]) * (centers[b] - centers[anchor]) > 0:
                wrong.append((lost, added))
    result = dict(
        missing=sorted(missing),
        unexpected=sorted(extra),
        bridges=bridges,
        open_candidates=opens,
        miswire_candidates=wrong,
        review=[h for h in hits if not h["exact"]],
        edits=[],
        write_authorized=False,
        status="review",
    )
    by_id = {line[4]: line for line in lines}
    counts = Counter(h["pair"] for h in hits)
    valid = {
        (p["strip"], p["terminal"])
        for p in report["ports"]
        if "marker" in p and not set(p["issues"]) - {"unlabelled"}
    }
    if (
        extra
        or len(missing) > 8
        or not valid.issuperset(groups)
        or any(counts[key] != 1 for key in required)
        or len(by_id) != len(lines)
    ):
        return result
    if not missing:
        result["status"] = "declared_pairs_match"
        return result
    edits = []
    layers = {by_id[h["handle"]][5] for h in hits if h["exact"]}
    if len(layers) != 1:
        return result
    for hit in hits:
        if hit["pair"] not in missing:
            continue
        line = by_id[hit["handle"]]
        x, y, u, v, h, layer = line
        gaps = hit["gaps"]
        i = int(gaps[1] > EPS)
        if (
            layer not in layers
            or hit["pair"][0][0] != hit["pair"][1][0]
            or abs(gaps[1 - i]) > EPS
            or not EPS < gaps[i] < abs(x - u) * 0.25
        ):
            return result
        start = (x < u) == (i == 0)
        target = hit["rims"][i]
        if not clear_extension(
            line, target, start, by_id.values(), circles, hit["markers"][i]
        ):
            return result
        edits.append(
            dict(
                handle=h,
                expected=[[x, y, 0], [u, v, 0]],
                endpoint={"start" if start else "end": [target, y if start else v, 0]},
            )
        )
        by_id[h] = (target, y, u, v, h, layer) if start else (x, y, target, v, h, layer)
    after = contacts(report["ports"], by_id.values())
    if len(edits) == len(missing) and Counter(
        h["pair"] for h in after if h["exact"]
    ) == Counter(reference):
        result.update(edits=edits, status="proposed_copy_repair")
    return result
