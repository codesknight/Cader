"""Copy-only revision proposals. No stable entity handles are required across versions."""

import json
from collections import Counter
from hashlib import sha256
from math import dist

from terminal_jumper import EPS, contacts, diagnose, pair
from terminal_mixed import _assign


def _tips(line):
    return sorted(((line[0], line[1]), (line[2], line[3])))


def _shape(line):
    return (*_tips(line), line[5])


def snapshot_digest(lines):
    """Pin geometry and layer multiplicities independently of LINE ordering."""
    data = json.dumps(sorted(map(_shape, lines)), ensure_ascii=False, allow_nan=False)
    return sha256(data.encode()).hexdigest()


def reconcile(ports, baseline, current, declared, *, before_append=None):
    """Use the unchanged end of each original jumper to resolve competing edges.

    Input views must use the same coordinate frame and immutable terminal markers.
    Compare all supplied lines as a multiset. An unmatched new bridge requires
    explicit evidence that the two terminal groups must be disjoint.

    Optional before_append is a trusted (pre-append snapshot, pinned digest)
    immediately preceding a known single LINE addition in the same lineage.
    The digest detects stale inputs, not the authenticity of the edit history.
    """
    result = dict(
        status="review", write_authorized=False, edits=[], remove=[], matches=[]
    )
    report = dict(ports=ports)
    original = diagnose(report, baseline, [], declared)
    if original["status"] != "declared_pairs_match":
        return result
    before = contacts(ports, baseline)
    after = contacts(ports, current)
    old = {e["pair"]: e for e in before if e["exact"]}
    lines = {e[4]: e for e in baseline}
    seen = {e[4]: e for e in current}
    if len(lines) != len(baseline) or len(seen) != len(current):
        return result
    stable = {}
    for hit in after:
        edge = hit["pair"]
        if hit["exact"] and edge in old:
            if edge in stable or _shape(seen[hit["handle"]]) != _shape(
                lines[old[edge]["handle"]]
            ):
                return result
            stable[edge] = hit
    missing = set(old) - stable.keys()
    observed = [
        h
        for h in after
        if h["pair"] in missing or (h["exact"] and h["pair"] not in old)
    ]
    if not 0 < len(observed) <= 8 or len(missing) > len(observed):
        return result
    if any(n > 1 for n in Counter(h["pair"] for h in observed).values()):
        return result
    options = {k: set() for k in missing}
    edits = {}
    for key in sorted(missing):
        first = lines[old[key]["handle"]]
        for h in observed:
            other = seen[h["handle"]]
            # Layer and handles are not tie-breakers. Determine orientation
            # from coordinates so reversed LINE storage remains admissible.
            matches = [
                j
                for j, (a, b) in enumerate(zip(_tips(first), _tips(other), strict=True))
                if dist(a, b) <= EPS
            ]
            if len(matches) != 1 or not set(key) & set(h["pair"]):
                continue
            tip = 1 - matches[0]
            target = _tips(first)[tip]
            start = (other[0] < other[2]) == (tip == 0)
            options[key].add(h["handle"])
            edits[key, h["handle"]] = dict(
                handle=h["handle"],
                expected=[[other[0], other[1], 0], [other[2], other[3], 0]],
                endpoint={"start" if start else "end": [*target, 0]},
            )
    # Count only complete explanations. Under the added-short model every
    # non-bridge must belong to an original edge, even at a shared anchor.
    cross = set(diagnose(report, current, [], declared)["bridges"])
    required = {
        hit["handle"]
        for hit in observed
        if not hit["exact"] or hit["pair"] not in cross
    }
    if before_append is not None:
        prior, digest = before_append
        if (
            len(prior) != len(baseline)
            or len(current) != len(prior) + 1
            or snapshot_digest(prior) != digest
        ):
            return result
        previous = Counter(map(_shape, prior))
        now = Counter(map(_shape, current))
        if previous - now:
            return result
        extra = next(iter(now - previous))
        if now[extra] != 1:
            return result
        added = next(h for h, line in seen.items() if _shape(line) == extra)
        if added in required or not any(h["handle"] == added for h in observed):
            return result
        for candidates in options.values():
            candidates.discard(added)
        result["before_append_sha256"] = digest
    ways = _assign(missing, options, required=required)
    if len(ways) != 1:
        result["status"] = "ambiguous" if ways else "review"
        return result
    changes = []
    matches = []
    for edge, h in ways[0]:
        line = seen[h]
        cmd = edits[edge, h]
        x, y, u, v, _, layer = line
        if "start" in cmd["endpoint"]:
            x, y, _ = cmd["endpoint"]["start"]
        else:
            u, v, _ = cmd["endpoint"]["end"]
        seen[h] = (x, y, u, v, h, layer)
        changes.append(cmd)
        matches.append(dict(original=edge, current=h))
    removals = []
    assigned = {h for _, h in ways[0]}
    for hit in observed:
        h = hit["handle"]
        if h in assigned:
            continue
        if not hit["exact"] or hit["pair"] not in cross:
            return result
        x, y, u, v, _, layer = seen.pop(h)
        removals.append(
            dict(
                handle=h, expected=[[x, y, 0], [u, v, 0]], layer=layer, pair=hit["pair"]
            )
        )
    if Counter(map(_shape, seen.values())) != Counter(map(_shape, baseline)):
        return result
    result.update(status="simulated", matches=matches, edits=changes, remove=removals)
    return result


def page_links(expected, observed):
    """Compare reciprocal page/strip/terminal links, never infer by name alone.

    Each connection is a pair of fully qualified endpoints. Repair candidates
    require exactly one unchanged end, a unique assignment and fixed page pair.
    """

    def parse(edges):
        found = set()
        used = set()
        for a, b in edges:
            if any(
                not isinstance(p, (tuple, list))
                or len(p) != 3
                or any(not isinstance(s, str) or not s.strip() for s in p)
                for p in (a, b)
            ):
                raise ValueError("expected page, strip and terminal")
            a, b = tuple(a), tuple(b)
            if a[0] == b[0] or {a, b} & used:
                raise ValueError("ambiguous page link")
            used.update((a, b))
            found.add(pair(a, b))
        return found

    old, new = parse(expected), parse(observed)
    missing = old - new
    extra = new - old
    result = dict(status="review", write_authorized=False, replace=[])
    if not missing and not extra:
        return dict(result, status="match")
    if len(missing) != len(extra) or len(missing) > 8:
        return result
    options = {
        edge: {
            v
            for v in extra
            if set(v) & set(edge) and {p[0] for p in edge} == {p[0] for p in v}
        }
        for edge in missing
    }
    ways = _assign(missing, options)
    if len(ways) == 1:
        revised = (new - extra) | {desired for desired, _ in ways[0]}
        if revised == old:
            result.update(
                status="proposed",
                replace=[
                    dict(expected=cur, target=desired) for desired, cur in ways[0]
                ],
            )
    return result
