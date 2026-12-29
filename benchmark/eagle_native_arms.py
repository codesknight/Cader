"""Localize an isolated four-arm gap in registered native projections.

Discovery uses only unordered numeric endpoints. The second pass vetoes
device contacts and requires a corroborating, exactly centred NET circle.
No network names, wire identities, gap template, reference edition, handle
selection, change set or write authority. Only centreline crossings are
checked. Device geometry is not an independent terminal assignment.
"""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import pairwise, product
from math import isfinite

from cader_mcp.native_dimstyle import _require
from walrus_sheet import intersects

# Only device block transforms and exclusion tests admit this tolerance
# (model millimetres). Wire equality and positive circle matches stay exact.
_EXCLUDE = 1e-8
_MAX_SITES = 128


@dataclass(frozen=True, repr=False)
class _Site:
    center: tuple
    heads: tuple


def _point(p):
    _require(
        type(p) is tuple
        and len(p) == 2
        and all(type(x) is float and isfinite(x) and abs(x) <= 1e7 for x in p)
    )


def _intervals(wires):
    degree = Counter(p for line in wires for p in line)
    spans = ([], [])
    lines = defaultdict(list)
    for i, (a, b) in enumerate(wires):
        if a[0] != b[0] and a[1] != b[1]:
            # A diagonal may block an extension but does not cast a ray.
            continue
        axis = int(a[0] == b[0])
        for side, tip in enumerate((a, b)):
            if degree[tip] == 1:
                other = wires[i][1 - side]
                lines[axis, tip[1 - axis]].append(
                    (tip[axis], tip[axis] > other[axis], i, side)
                )
    for (axis, offset), tips in lines.items():
        for lo, hi in pairwise(sorted(tips)):
            if lo[1] and not hi[1]:
                spans[axis].append((offset, lo, hi))
    return spans


def _sites(wires):
    # No pin, dot, layer or stage data may enter this pass.
    _require(type(wires) is tuple and 4 <= len(wires) <= 2048)
    for line in wires:
        _require(type(line) is tuple and len(line) == 2)
        for p in line:
            _point(p)
        _require(line[0] != line[1])
    _require(len({tuple(sorted(line)) for line in wires}) == len(wires))
    sites = []
    for (y, left, right), (x, lower, upper) in product(*_intervals(wires)):
        if left[0] < x < right[0] and lower[0] < y < upper[0]:
            heads = tuple(t[2:] for t in (left, right, lower, upper))
            _require(len(sites) < _MAX_SITES and len({i for i, _ in heads}) == 4)
            sites.append(_Site((x, y), heads))
    return tuple(sites)


def _clear(wires, sites):
    # Use an exact common dyadic grid for all orientation tests. A small
    # nonzero determinant at a diagonal crossing must never round to zero.
    def exact(p):
        return tuple(integer[x] for x in p)

    ratios = {x: x.as_integer_ratio() for line in wires for p in line for x in p}
    scale = max(q for _, q in ratios.values())
    integer = {x: n * (scale // q) for x, (n, q) in ratios.items()}
    segments = tuple((exact(a), exact(b)) for a, b in wires)
    for site in sites:
        center = exact(site.center)
        if not any(
            intersects((segments[i][side], center), line)
            for i, side in site.heads
            for j, line in enumerate(segments)
            if i != j
        ):
            yield site


def _overlaps(point, start, end):
    return all(
        min(a, b) - _EXCLUDE <= x <= max(a, b) + _EXCLUDE
        for x, a, b in zip(point, start, end, strict=True)
    )


def _components(wires, symbols):
    # An extra floating LINE between two ends could otherwise replace one
    # of the four tips. Require four different components with evidence of
    # contact at a leaf away from the proposed extensions.
    neighbors = defaultdict(set)
    for a, b in wires:
        neighbors[a].add(b)
        neighbors[b].add(a)
    groups = {}
    for root in neighbors:
        if root in groups:
            continue
        groups[root] = root
        stack = [root]
        while stack:
            for other in neighbors[stack.pop()]:
                if other not in groups:
                    groups[other] = root
                    stack.append(other)
    leaves = sorted(p for p, adjacent in neighbors.items() if len(adjacent) == 1)
    supported = set()
    for p in symbols:
        first = bisect_left(leaves, (p[0] - _EXCLUDE,))
        last = bisect_right(leaves, (p[0] + _EXCLUDE, float("inf")))
        hits = {groups[q] for q in leaves[first:last] if abs(p[1] - q[1]) <= _EXCLUDE}
        if len(hits) == 1:
            supported.update(hits)
    return groups, supported


def _evaluate(wires, device_ends, centers):
    raw = _sites(wires)
    free = tuple(_clear(wires, raw))
    _require(type(device_ends) is tuple and len(device_ends) <= 16384)
    _require(type(centers) is tuple and len(centers) <= 2048)
    for p in (*device_ends, *centers):
        _point(p)
    symbols = set(device_ends)
    marks = Counter(centers)
    groups, supported = _components(wires, symbols) if free else ({}, set())
    rejected = Counter()
    candidates = []
    for site in free:
        ends = tuple(wires[i][j] for i, j in site.heads)

        def blocks(p, ends=ends, center=site.center):
            return any(_overlaps(p, tip, center) for tip in ends)

        components = {groups[p] for p in ends}
        if any(blocks(p) for p in symbols):
            rejected["occupied"] += 1
        elif len(components) != 4 or not components <= supported:
            rejected["unsupported"] += 1
        elif not marks[site.center]:
            rejected["absent"] += 1
        elif any(blocks(p) for p in marks if p != site.center):
            rejected["conflict"] += 1
        else:
            candidates.append(site)
    count = len(candidates)
    # Never use a marker alone to choose between two otherwise viable sites.
    unique = count == 1 and not (rejected["absent"] or rejected["conflict"])
    multiplicity = marks[candidates[0].center] if unique else None
    report = {
        "status": "candidate" if unique else ("ambiguous" if count else "no_candidate"),
        "wires": len(wires),
        "intersections": len(raw),
        "unobstructed": len(free),
        "device_contacts": rejected["occupied"],
        "unsupported_components": rejected["unsupported"],
        "missing_centers": rejected["absent"],
        "conflicting_centers": rejected["conflict"],
        "candidates": count,
        "center_records": multiplicity,
        "marker_identity_unique": multiplicity == 1,
        "review_only": True,
        "engineering_verified": False,
        "write_authorized": False,
        "physical_continuity_verified": False,
    }
    return report, tuple(candidates)


def inspect(native: bytes, *, native_sha256: str) -> dict:
    """Anonymous observations only. No candidate does not certify a clean drawing."""
    try:
        from eagle_native_contacts import extract

        geometry = extract(native, native_sha256=native_sha256)
        return _evaluate(*geometry)[0]
    except Exception:  # noqa: BLE001 - do not leak host or drawing information
        raise ValueError("unverified native four-arm review") from None
