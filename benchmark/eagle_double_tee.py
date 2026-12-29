"""Post-reveal controls for two marked junctions on one registered signal.

Compare the sheet solver with a graph using only exact LINE endpoints. This
restricted check does not infer continuity on the board or at line crossings.
"""

from collections import Counter, defaultdict
from itertools import combinations

import eagle_backpack as backpack
import eagle_lands as lands
import walrus_sheet as sheet
from walrus_sheet import require, sha


def _gaps(edges, pins):
    """Missing unordered pairs using only endpoint incidence on a bounded tree."""
    require(
        len(edges) == 13 and len(pins) == len(set(pins.values())) == 6, "different tree"
    )
    graph = defaultdict(set)
    for a, b in edges:
        require(a != b and b not in graph[a], "invalid or duplicate edge")
        graph[a].add(b)
        graph[b].add(a)
    require(set(pins.values()) <= graph.keys(), "unbound pin")
    components = {}
    for node in graph:
        if node in components:
            continue
        pending = [node]
        while pending:
            p = pending.pop()
            if p not in components:
                components[p] = node
                pending.extend(graph[p] - components.keys())
    require(len(graph) - len(set(components.values())) == len(edges), "unexpected loop")
    return {
        (a, b)
        for a, b in combinations(sorted(pins), 2)
        if components[pins[a]] != components[pins[b]]
    }


def evidence(folder, trial):
    damaged, source, devices, pads, edits, before, after = trial
    board = sheet.read(folder / (backpack.NAME + ".brd"))
    require(
        sha(damaged) == backpack.DAMAGE
        and (sha(source), sha(board)) == backpack.INPUTS
        and len(edits) == 6,
        "different double-tee reference",
    )
    mapping = lands.audit(source, board)
    require(
        mapping
        == {
            "status": "matched",
            "connected_devices": 13,
            "connected_pins": 52,
            "multi_pad_pins": 0,
            "connected_pads": 52,
            "signals": 17,
        },
        "unexpected explicit pad assignment",
    )
    (fault,) = before["faults"]
    pos = fault["segment"]
    _, clean, segments, _ = sheet.inspect_sheet(source, devices, pads)
    net, ids, pins, entries, marks = segments[pos]
    require(
        net == fault["net"]
        and fault["detached_marks"] == 2
        and len(marks) == 4
        and not entries
        and not entries.supplies
        and len({owner for owner, _ in pins}) == 6
        and {p for p, v in pads.items() if v == net} == pins.keys()
        and sum(s[0] == net for s in segments) == 1
        and edits.keys() <= set(ids),
        "different signal membership",
    )
    targets = Counter(clean[i][int(change[0][1]) - 1] for i, change in edits.items())
    degree = Counter(point for i in ids for point in clean[i])
    require(
        sorted(targets.values()) == [3, 3]
        and targets.keys() <= marks - set(pins.values())
        and all(degree[p] == 3 for p in targets)
        and sorted(degree[p] for p in marks) == [2, 3, 3, 3],
        "different marked junctions",
    )
    initial = set(before["missing"])
    require(len(initial) == 14, "wrong baseline")
    gaps = []
    for mask in range(64):
        selected = {k: v for i, (k, v) in enumerate(edits.items()) if mask & (1 << i)}
        raw = sheet.patch(damaged, selected) if selected else damaged
        state, lines, nodes, _ = sheet.inspect_sheet(raw, devices, pads)
        name, indices, endpoints, _, dots = nodes[pos]
        missing = _gaps([lines[i] for i in ids], pins)
        require(
            (name, indices, endpoints, dots) == (net, ids, pins, marks)
            and missing == set(state["missing"])
            and missing <= initial
            and not state["unexpected"]
            and state["matched_pairs"] + len(missing) == state["expected_pairs"] == 69
            and (not missing)
            == (not state["faults"])
            == (raw == source)
            == (mask == 63),
            "different partial repair evidence",
        )
        if mask in (0, 63):
            require(state == (after if mask else before), "changed replay")
        gaps.append(len(missing))
    return {
        "rejected_before_selection": 1,
        "detached_marks": fault["detached_marks"],
        "endpoints": len(edits),
        "verified_pads": mapping["connected_pads"],
        "signal_pads": len(pins),
        "signal_wires": len(ids),
        "evaluated_subsets": len(gaps),
        "complete_subsets": gaps.count(0),
        "best_partial_missing": min(gaps[:-1]),
        "one_endpoint_omitted": sorted(gaps[63 ^ (1 << i)] for i in range(6)),
        "review_only": True,
    }
