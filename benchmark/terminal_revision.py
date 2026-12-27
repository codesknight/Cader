"""Copy-only revision proposals. No stable entity handles are required across versions."""

import json
from collections import Counter
from hashlib import sha256
from itertools import chain, combinations
from math import dist, prod
from operator import itemgetter

from terminal_jumper import EPS, contacts, diagnose, pair
from terminal_mixed import _assign, _assignments


def _tips(line):
    return sorted(((line[0], line[1]), (line[2], line[3])))


def _shape(line):
    return (*_tips(line), line[5])


def snapshot_digest(lines):
    """Pin geometry and layer multiplicities independently of LINE ordering."""
    data = json.dumps(sorted(map(_shape, lines)), ensure_ascii=False, allow_nan=False)
    return sha256(data.encode()).hexdigest()


def _apply_tip(line, cmd):
    x, y, u, v, h, layer = line
    if "start" in cmd["endpoint"]:
        x, y, _ = cmd["endpoint"]["start"]
    else:
        u, v, _ = cmd["endpoint"]["end"]
    return x, y, u, v, h, layer


def _overlaps(choices, seen, targets):
    """Flag disputed horizontal LINEs covering a fixed tip's changed interval.

    This local veto is not a clearance check for other entities or branches.
    """
    disputed = {h for handles in choices.values() if len(handles) > 1 for h in handles}
    found = []
    for edge, handles in sorted(choices.items()):
        if len(handles) != 1:
            continue
        current = next(iter(handles))
        for a, b in zip(_tips(seen[current]), _tips(targets[edge]), strict=True):
            lo, hi = sorted((a[0], b[0]))
            if hi - lo <= EPS or abs(a[1] - b[1]) > EPS:
                continue
            for h in sorted(disputed):
                (x, y), (u, v) = _tips(seen[h])
                if (
                    max(abs(a[1] - y), abs(a[1] - v)) <= EPS
                    and min(u, hi) - max(x, lo) > EPS
                ):
                    found.append(dict(fixed=current, disputed=h))
    return found


def _minimum_checks(handles, rows):
    """All smallest fixed sets of observations that separate *every* row."""
    if len(set(rows)) != len(rows):
        return []
    sizes = [len(set(col)) for col in zip(*rows, strict=True)]
    varying = [i for i, n in enumerate(sizes) if n > 1]
    for width in range(1, len(varying) + 1):
        found = []
        for cols in combinations(varying, width):
            if prod(sizes[i] for i in cols) < len(rows):
                continue
            project = itemgetter(*cols)
            if len(set(map(project, rows))) == len(rows):
                found.append([handles[i] for i in cols])
        if found:
            return found
    return []


def _evidence_plan(handles, origins, observed):
    """Count hypothetical record outcomes, never select a source or an edit.

    A row assigns each current LINE its original terminal pair, or None for
    an addition. An append log only observes the latter distinction. Even a
    complete log of additions cannot distinguish permutations of old LINEs.
    """
    additions = [tuple(edge is None for edge in row) for row in origins]
    partitions = Counter(additions)
    pairs = {hit["handle"]: hit["pair"] for hit in observed}
    questions = []
    for h, col in zip(handles, zip(*origins, strict=True), strict=True):
        counts = Counter(col)
        if len(counts) < 2:
            continue
        added = counts.pop(None, 0)
        questions.append(
            dict(
                current=h,
                observed_pair=pairs[h],
                if_added=added,
                if_preexisting=len(origins) - added,
                by_original=[
                    dict(pair=edge, explanations=n)
                    for edge, n in sorted(counts.items())
                ],
            )
        )
    return dict(
        questions=questions,
        distinct_added_sets=len(partitions),
        worst_remaining_with_all_additions=max(partitions.values()),
        minimum_addition_checks=_minimum_checks(handles, additions),
        minimum_lineage_checks=_minimum_checks(handles, origins),
        write_authorized=False,
    )


def _consensus(ways, targets, observed, edits, baseline, seen):
    """Read-only invariants of ALL assignments, bounded by 8! in reconcile.

    Shape checks can veto the entire report. They cannot break a tie. Check
    unchanged geometry once and every possible replacement against its own
    original. Report sub-EPS anchor drift instead of interpreting a rounding
    difference as evidence about the identity of an added LINE. Require
    invariant matches to restore both tips exactly.
    """
    active = {hit["handle"] for hit in observed}
    excluded = {line[4] for line in targets.values()}
    unaffected = Counter(_shape(v) for k, v in baseline.items() if k not in excluded)
    if unaffected != Counter(_shape(v) for k, v in seen.items() if k not in active):
        return None
    choices = {edge: set() for edge in targets}
    always_extra = active.copy()
    sometimes_extra = set()
    drift = {edge: 0.0 for edge in targets}
    handles = sorted(active)
    origins = []
    for way in ways:
        assignment = {h: edge for edge, h in way}
        origins.append(tuple(assignment.get(h) for h in handles))
        extra = active - assignment.keys()
        always_extra &= extra
        sometimes_extra.update(extra)
        for edge, h in way:
            if h not in choices[edge]:
                line = _apply_tip(seen[h], edits[edge, h])
                original = targets[edge]
                if line[5] != original[5]:
                    return None
                for a, b in zip(_tips(line), _tips(original), strict=True):
                    delta = dist(a, b)
                    if not delta <= EPS:
                        return None
                    drift[edge] = max(drift[edge], delta)
                choices[edge].add(h)
    if len(origins) < 2 or any(drift[k] for k, v in choices.items() if len(v) == 1):
        return None
    summary = dict(
        explanations=len(origins),
        max_disputed_tip_delta=max(drift.values(), default=0.0),
        disputed_overlaps=_overlaps(choices, seen, targets),
        fixed_matches=[
            dict(original=k, current=next(iter(v)))
            for k, v in sorted(choices.items())
            if len(v) == 1
        ],
        disputed_matches=[
            dict(original=k, candidates=sorted(v))
            for k, v in sorted(choices.items())
            if len(v) > 1
        ],
        fixed_extras=sorted(always_extra),
        disputed_extras=sorted(sometimes_extra - always_extra),
    )
    return summary, _evidence_plan(handles, origins, observed)


def reconcile(ports, baseline, current, declared, *, before_append=None):
    """Use the unchanged end of each original jumper to resolve competing edges.

    Input views must use the same coordinate frame and immutable terminal markers.
    Compare all supplied lines as a multiset. An unmatched new bridge requires
    explicit evidence that the two terminal groups must be disjoint.

    Optional before_append is a trusted (pre-append snapshot, pinned digest)
    immediately preceding a known single LINE addition in the same lineage.
    The digest detects stale inputs, not the authenticity of the edit history.

    Ambiguous cases may include consensus evidence about invariant matches
    and a plan for distinguishing explanations using independent records.
    This is a diagnosis only. Even invariant edits could interact with a
    disputed branch, so no partial repair or removal is proposed.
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
    ways = _assignments(missing, options, required=required)
    first_way = next(ways, None)
    if first_way is None:
        return result
    second_way = next(ways, None)
    if second_way is not None:
        result["status"] = "ambiguous"
        evidence = _consensus(
            chain((first_way, second_way), ways),
            {k: lines[old[k]["handle"]] for k in missing},
            observed,
            edits,
            lines,
            seen,
        )
        if evidence:
            result["consensus"], result["evidence_plan"] = evidence
        return result
    changes = []
    matches = []
    for edge, h in first_way:
        cmd = edits[edge, h]
        seen[h] = _apply_tip(seen[h], cmd)
        changes.append(cmd)
        matches.append(dict(original=edge, current=h))
    removals = []
    assigned = {h for _, h in first_way}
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
