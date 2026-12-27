"""Read-only contact hypotheses around terminals without a traced lead.

A reachable grouping bar is evidence about a neighbour. Neither a jumper
hypothesis nor an observed bar identifies the terminal's own conductor.
"""

from collections import Counter, defaultdict
from itertools import combinations
from math import isfinite

from terminal_jumper import EPS


def _subsets(lines):
    for n in range(len(lines) + 1):
        for group in combinations(lines, n):
            yield frozenset(group)


def _reached(origin, graph, enabled):
    seen = {origin}
    todo = [origin]
    while todo:
        key = todo.pop()
        for other, link in graph[key]:
            if other in seen or (link["review"] and link["line"] not in enabled):
                continue
            seen.add(other)
            todo.append(other)
    return seen


def _scenarios(origin, graph, lines, targets):
    """Enumerate a local component, including alternate paths in cycles."""
    minimal = defaultdict(list)
    for enabled in _subsets(lines):
        reached = _reached(origin, graph, enabled)
        for key in reached:
            for target in targets.get(key, ()):
                options = minimal[target]
                if not any(prev <= enabled for prev in options):
                    options.append(enabled)
    return {key: [sorted(v) for v in minimal[key]] for key in sorted(minimal)}


def _sensitivity(routes):
    """Return pivotal contacts and all smallest negative checks for new targets.

    The minimal enabling sets are monotone. Each member is necessary for
    some assignment. To rule out every addition, break every enabling set.
    """
    options = [set(path) for paths in routes.values() for path in paths if path]
    if not options:
        return dict(pivotal=[], minimum_exclusions=[])
    lines = sorted(set.union(*options))
    cuts = []
    for subset in _subsets(lines):
        if cuts and len(subset) > len(cuts[0]):
            break
        if all(v & subset for v in options):
            cuts.append(sorted(subset))
    return dict(pivotal=lines, minimum_exclusions=cuts)


def _candidate(link):
    points = link["intersections"]
    return (
        link["review"] == "rim_mismatch"
        and points is not None
        and len(points) == 2
        and all(len(p) == 2 and all(map(isfinite, p)) for p in points)
        and points[0][0] < points[1][0]
        and len(link["gaps"]) == 2
        and all(isfinite(g) and g <= EPS for g in link["gaps"])
    )


def _index(links):
    graph = defaultdict(list)
    excluded = defaultdict(set)
    for link in links:
        a, b = map(tuple, link["pair"])
        if link["review"] and not _candidate(link):
            for key in (a, b):
                excluded[key].add(link["line"])
            continue
        graph[a].append((b, link))
        graph[b].append((a, link))
    return graph, excluded


def _consistent(origin, group, graph, ports, owners, sheet):
    if sheet is None:
        return False
    for key in group:
        p = ports.get(key)
        if (
            not p
            or key[0] != origin[0]
            or any(owners.get(p[k]) != sheet for k in ("heading", "number"))
        ):
            return False
        neighbours = set()
        used = set()
        for other, h in graph[key]:
            line = h["line"]
            if key == other or line in used or other in neighbours:
                return False
            used.add(line)
            neighbours.add(other)
            markers = {
                ports.get(v, {}).get("marker", {}).get("handle") for v in (key, other)
            }
            if (
                len(markers) != 2
                or markers != set(h["markers"])
                or None in markers
                or any(owners.get(k) != sheet for k in [line, *markers])
            ):
                return False
    return True


def _path(origin, item, graph, strict):
    node = origin
    seen = {node}
    for h in item["lines"]:
        steps = [
            other
            for other, link in graph[node]
            if link["line"] == h and not (strict and link["review"])
        ]
        if len(steps) != 1 or steps[0] in seen:
            return False
        node = steps[0]
        seen.add(node)
    return node == tuple(item["local"])


def _targets(term, peers, ports, owners, sheet, bundles):
    targets = defaultdict(list)
    for item in peers:
        key = tuple(item["local"])
        port = ports[key]
        attached = bundles.get(key, [])
        b = item["bundle"]
        if attached != ([b] if b else []):
            return None
        if b:
            path = b["evidence"]
            if (
                tuple(b["local"]) != key
                or len(path) != 5
                or len(set(path)) != 5
                or path[0] != port["number"]
                or any(owners.get(h) != sheet for h in path)
            ):
                return None
            targets[key].append(("code", b["code"]))
        pin = item["pin"]
        if pin:
            path = pin["evidence"]
            pages = {owners.get(h) for h in path[-3:]}
            if (
                tuple(pin["local"]) != key
                or len(path) < 6
                or path[:-3]
                != [port["heading"], port["number"], *port["reference_handles"]]
                or "-".join(pin["remote"]) != port.get("reference")
                or any(owners.get(h) != sheet for h in path[:-3])
                or None in pages
                or len(pages) != 1
            ):
                return None
            targets[key].append(("pin", *pin["remote"]))
    if bundles.get(tuple(term["local"])):
        return None
    return targets


def _review(term, graph, excluded, ports, owners, bundles):
    origin = tuple(term["local"])
    page = owners.get(term["number"])
    base = dict(
        local=term["local"],
        number=term["number"],
        sheet=page,
        connection_state="unknown",
        core=None,
    )
    fixed = _reached(origin, graph, set())
    peers = term["peers"] + term["review_paths"]
    group = {origin, *(tuple(t["local"]) for t in peers)}
    if (
        len(group) != len(peers) + 1
        or fixed != {origin, *(tuple(t["local"]) for t in term["peers"])}
        or any(v not in group for key in group for v, _ in graph[key])
        or not _consistent(origin, group, graph, ports, owners, page)
        or ports[origin]["number"] != term["number"]
        or ports[origin]["issues"] != ["unlabelled"]
        or any(not _path(origin, p, graph, True) for p in term["peers"])
        or any(not _path(origin, p, graph, False) for p in term["review_paths"])
    ):
        return dict(base, status="inconsistent_component")
    lines = sorted({h["line"] for key in group for _, h in graph[key] if h["review"]})
    if _reached(origin, graph, set(lines)) != group:
        return dict(base, status="inconsistent_component")
    if len(lines) > 8:
        return dict(base, status="limit", contacts=lines)
    targets = _targets(term, peers, ports, owners, page, bundles)
    if targets is None:
        return dict(base, status="inconsistent_evidence")
    routes = _scenarios(origin, graph, lines, targets)
    codes = {k[1]: paths for k, paths in routes.items() if k[0] == "code"}
    pins = {k[1:]: paths for k, paths in routes.items() if k[0] == "pin"}
    return dict(
        base,
        status="review",
        contacts=lines,
        assignments=1 << len(lines),
        excluded=sorted({h for key in group for h in excluded[key]}),
        cables=[dict(code=k, requires=v) for k, v in codes.items()],
        pins=[dict(remote=k, requires=v) for k, v in pins.items()],
        cable_checks=_sensitivity(codes),
        pin_checks=_sensitivity(pins),
    )


def _joint_checks(terminals):
    """Share a contact check across terminals in the same component only."""
    groups = defaultdict(list)
    for i, item in enumerate(terminals):
        if item["status"] != "review":
            return None
        if item["contacts"]:
            groups[tuple(item["contacts"])].append(i)
    result = []
    for lines, indices in sorted(groups.items()):
        routes = {
            (i, kind, j): target["requires"]
            for i in indices
            for kind in ("cables", "pins")
            for j, target in enumerate(terminals[i][kind])
        }
        impact = [
            dict(
                line=h,
                cables=[
                    i for i in indices if h in terminals[i]["cable_checks"]["pivotal"]
                ],
                pins=[i for i in indices if h in terminals[i]["pin_checks"]["pivotal"]],
            )
            for h in lines
        ]
        result.append(dict(terminals=indices, impact=impact, **_sensitivity(routes)))
    return result


def review_reachability(continuity, ports, owners, bundles):
    """Use only independently page-bound graph elements and finite contacts."""
    counts = Counter((p["strip"], p["terminal"]) for p in ports)
    unique = {
        (p["strip"], p["terminal"]): p
        for p in ports
        if counts[p["strip"], p["terminal"]] == 1
        and "duplicate_terminal" not in p["issues"]
    }
    attached = defaultdict(list)
    for b in bundles:
        attached[tuple(b["local"])].append(b)
    graph, excluded = _index(continuity["links"])
    terminals = [
        _review(t, graph, excluded, unique, owners, attached)
        for t in continuity["terminals"]
    ]
    return dict(
        terminals=terminals,
        joint_checks=_joint_checks(terminals),
        signoff_verified=False,
        write_authorized=False,
    )
