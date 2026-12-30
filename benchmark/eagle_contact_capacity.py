"""Observability of a registered four-arm endpoint exercise.

Each of the 16 states is a set of absent terminal pairs. The four-bit
index records attached arms, with 15 the complete state. Only questions
with a supplied nonempty path participate. Losing one edge suppresses
*all* questions using that edge. We do not infer or validate paths here.
This is a bounded offline comparison, never an electrical test procedure.
"""

from itertools import combinations

__all__ = ["inspect"]
_LIMIT = 18
_CLASSES, _FULL, _DROP, _EDGE = 1, 2, 4, 8


def _need(ok):
    if not ok:
        raise ValueError("unsupported contact comparison")


def _pair(pair):
    _need(type(pair) is tuple and len(pair) == 2)
    for key in pair:
        _need(type(key) is tuple and len(key) == 2)
        for name in key:
            _need(
                type(name) is str
                and 0 < len(name) <= 256
                and name.isprintable()
                and name.strip() == name
            )
    _need(pair[0] < pair[1])


def _matrix(states, paths):
    _need(type(states) is tuple and len(states) == 16)
    _need(all(type(s) is frozenset and len(s) <= 4096 for s in states))
    _need(not states[15] and bool(states[0]))
    # Validate all sixteen rows, including constant and unavailable keys.
    # True can otherwise alias integer identifiers during set comparisons.
    for mask, absent in enumerate(states):
        for pair in absent:
            _pair(pair)
        for bit in (1, 2, 4, 8):
            if mask & bit:
                _need(absent <= states[mask ^ bit])
    _need(type(paths) is dict and len(paths) <= 4096)
    steps = 0
    for pair, path in paths.items():
        _pair(pair)
        _need(type(path) is tuple and 0 < len(path) <= 256)
        steps += len(path)
        _need(steps <= 32768 and all(type(e) is int and 0 <= e < 2**31 for e in path))
        _need(len(set(path)) == len(path))
    active = sorted(states[0].intersection(paths))
    _need(len(active) <= _LIMIT)
    # Bits are query identities, not counts. Two equal columns may have
    # different paths and may survive different erasures.
    rows = [
        sum(1 << j for j, key in enumerate(active) if key in absent)
        for absent in states
    ]
    edges = {}
    for j, key in enumerate(active):
        for edge in paths[key]:
            edges[edge] = edges.get(edge, 0) | (1 << j)
    return rows, edges


def _failures(rows, losses):
    # Seed maximal failing selections. A mask that cannot hit a required
    # difference also fails for every subset, so propagate once downwards.
    universe = rows[0]
    blocked = bytearray(universe + 1)
    for x, y in combinations(set(rows), 2):
        blocked[universe ^ (x ^ y)] |= _CLASSES
    for row in set(rows[:-1]):
        empty = universe ^ row
        blocked[empty] |= _FULL | _DROP | _EDGE
        retained = row
        while retained:
            bit = retained & -retained
            blocked[empty | bit] |= _DROP
            retained ^= bit
        for erased in losses:
            blocked[empty | erased] |= _EDGE
    for j in range(universe.bit_length()):
        bit = 1 << j
        for start in range(0, universe + 1, 2 * bit):
            for i in range(start, start + bit):
                blocked[i] |= blocked[i + bit]
    return blocked


def _minimum(blocked, flag):
    minimum = None
    count = 0
    for mask, status in enumerate(blocked):
        if status & flag:
            continue
        size = mask.bit_count()
        if minimum is None or size < minimum:
            minimum, count = size, 1
        elif minimum == size:
            count += 1
    return minimum, count


def inspect(states: tuple, paths: dict) -> dict:
    """Return anonymous counts and minima. None means impossible.

    Keys are (part, pad) strings. Each pair is a sorted tuple of two keys.
    The caller independently binds both sources and uses the same integer
    for a shared physical drawing edge even when traversed in reverse.
    Results describe fixed, nonadaptive queries with known missing readings.
    """
    rows, edges = _matrix(states, paths)
    blocked = _failures(rows, set(edges.values()))
    report = {
        "states": len(rows),
        "classes": len(set(rows)),
        "indistinguishable_from_full": rows.count(0),
        "available_pairs": len(paths),
        "informative_pairs": rows[0].bit_count(),
        "relevant_edges": len(edges),
        "review_only": True,
        "physical_continuity_verified": False,
        "write_authorized": False,
        "engineering_verified": False,
    }
    for name, flag in (
        ("classes", _CLASSES),
        ("full", _FULL),
        ("drop", _DROP),
        ("edge", _EDGE),
    ):
        report["min_" + name], report["choices_" + name] = _minimum(blocked, flag)
    return report
