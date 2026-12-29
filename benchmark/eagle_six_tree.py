"""Six terminals, one missing four-way contact and two marked secondary tees.

Localize from damaged schematic bytes alone. Recheck the inferred paths on
a separate board before returning an in-memory candidate. All outcomes are
review-only. Other signals and physical continuity remain unverified.
"""

from collections import Counter
from itertools import combinations

import eagle_branches as branches
import eagle_five_tree as tree
import eagle_holdout as boards
import eagle_lands as lands
import eagle_peer_routes as peer
import eagle_route_gap as gap
import eagle_routes as routes
import eagle_supply_cross as cross
import walrus_sheet as sheet
from walrus_sheet import require


def _partition(snapshot, selected, at, center, tips, edits):
    proof, wires, segments, _ = snapshot
    name, _, pins, entries, marks = segments[selected]
    require(
        not entries
        and not entries.label_count
        and not entries.supplies
        and len(marks) == 3
        and center in marks
        and len(pins) == len({owner for owner, _ in pins}) == 6
        and sum(row[0] == name for row in segments) == 1,
        "isolated six-terminal tree required",
    )
    groups = cross._forest(snapshot, selected, at, center, tips)
    assignment = {}
    for group in groups:
        ends = {p for i in group for p in wires[i]}
        arms = set(edits) & group
        require(len(arms) == 1 and len(ends & tips) == 1, "arm assignment")
        (arm,) = arms
        for key, p in pins.items():
            if p in ends:
                require(key not in assignment, "shared terminal")
                assignment[key] = arm
    sizes = Counter(assignment.values())
    profile = sorted(sizes.values())
    require(
        assignment.keys() == pins.keys()
        and sizes.keys() == edits.keys()
        and profile in ([1, 1, 1, 3], [1, 1, 2, 2]),
        "unsupported branch distribution",
    )
    missing = {
        (a, b)
        for a, b in combinations(sorted(pins), 2)
        if assignment[a] != assignment[b]
    }
    require(
        sorted(missing) == sorted(tuple(v) for v in proof["missing"]),
        "different disconnected pairs",
    )
    return sizes


def _local(damaged):
    doc, page, rows = cross._schematic(damaged)
    devices, pads = boards.predict(damaged)
    require(len(pads) <= 512, "terminal limit")
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    proof, _, segments, _ = snapshot
    require(
        len(proof["faults"]) == 1
        and not proof["unexpected"]
        and len(proof["missing"]) in (12, 13),
        "unexpected damage",
    )
    selected = proof["faults"][0]["segment"]
    raw = rows[selected]
    name, _, pins, _, _ = segments[selected]
    require(
        pins.keys() == {k for k, n in pads.items() if n == name}
        and all(x.tag in tree._FIELDS for x in raw),
        "different terminal inventory",
    )
    cross._check_lands(doc, devices, set(pins))
    locations, _, _ = sheet.ports(doc, page, devices)
    at = Counter(locations.values())
    center, tips, edits = cross._center(snapshot, selected, raw)
    sizes = _partition(snapshot, selected, at, center, tips, edits)
    return selected, devices, pads, at, center, edits, sizes, proof


def inspect(damaged: bytes) -> dict:
    """Report a local hypothesis without using a board or the intact source."""
    with tree._validation():
        *_, sizes, proof = _local(damaged)
        return {
            **tree._SCOPE,
            "status": "schematic_only",
            "arm_sizes": sorted(sizes.values()),
            "missing_pairs": len(proof["missing"]),
            "secondary_junctions": 2,
        }


def _evidence(sch, pcb, devices, pads, net, keys):
    require(
        tree._lands(sch, "parts/part", devices, keys)
        == tree._lands(pcb, "elements/element", devices, keys),
        "different footprint",
    )
    edges, skipped = routes._routes(pcb)
    placed = routes._pads(pcb)
    require(len(placed) <= 2048, "pad count")
    signal = sheet.index(pcb.findall("signals/signal"))[net]
    require(
        all(
            set(v.attrib) == {"element", "pad"} and not len(v)
            for v in signal.findall("contactref")
        )
        and all(
            w.get("layer") == "1" and not w.get("curve") for w in signal.findall("wire")
        )
        and not signal.findall("via"),
        "expected a single layer trace tree",
    )
    witness = peer._supply(edges, placed, signal, keys)
    require(
        all(
            not sheet.contains((a[1], b[1]), p) or p in (a[1], b[1])
            for k in keys
            for layer, p in placed[k][0]
            for a, b, *_ in edges
            if layer in (a[0], b[0])
        ),
        "interior terminal",
    )
    other = (
        gap.observe(sch, pcb, devices, pads, edges, placed, signal)
        if skipped
        else {
            "unrouted": 0,
            "physical_continuity_verified": False,
        }
    )
    return {
        "terminals": witness["supply_endpoints"],
        "trace_edges": witness["supply_tracks"],
        "edge_cuts": witness["supply_cut_refusals"],
        "other_signals": other,
        "unmodeled_polygons": len(pcb.findall("signals/signal/polygon")),
    }


def _candidate(damaged, board):
    selected, devices, pads, at, center, edits, sizes, proof = _local(damaged)
    sch, pcb, audit, actual, contacts = tree._inputs(damaged, board)
    require(
        not any(boards.compare_prediction((devices, pads), actual, contacts).values()),
        "pair drift",
    )
    name = proof["faults"][0]["net"]
    keys = {k for k, v in pads.items() if v == name}
    route = _evidence(sch, pcb, devices, pads, name, keys)
    subsets = tree.four._subsets(damaged, devices, pads, edits)
    # Independently predict all sixteen pair counts from the four arm populations.
    expected = []
    for mask in range(16):
        joined = [sizes[i] for bit, i in enumerate(edits) if mask & (1 << bit)]
        expected.append(
            proof["matched_pairs"] + sum(x * y for x, y in combinations(joined, 2))
        )
    require(
        subsets["matched_pairs"] == expected
        and subsets["complete"] == subsets["fault_free"] == [15],
        "unverified subset profile",
    )
    fixed = sheet.patch(damaged, edits)
    final = sheet.inspect_sheet(fixed, devices, pads)
    require(
        not any(final[0][k] for k in ("missing", "unexpected", "faults"))
        and lands.audit(fixed, board) == audit
        and boards.predict(fixed) == (devices, pads)
        and sheet.patch(fixed, branches._inverse(edits)) == damaged,
        "candidate failed recheck",
    )
    cross._forest(final, selected, at, center)
    return (
        fixed,
        edits,
        {
            **tree._SCOPE,
            "status": "candidate",
            "arm_sizes": sorted(sizes.values()),
            "secondary_junctions": 2,
            "missing_pairs": len(proof["missing"]),
            "matched_before": proof["matched_pairs"],
            "matched_after": final[0]["matched_pairs"],
            "subsets_tested": len(expected),
            "complete_masks": subsets["complete"],
            "route": route,
            "physical_continuity_verified": False,
            "repair_authorized": False,
        },
    )


def simulate(damaged: bytes, board: bytes) -> tuple[bytes, dict, dict]:
    """Compute and verify four candidate edits in memory only."""
    try:
        with tree._validation():
            return _candidate(damaged, board)
    except ValueError:
        raise ValueError("unverified six-terminal trial") from None
