"""Check one four-arm result against independently placed board endpoints.

Use after the observer has committed its output. No pad adjacency from
names, pours, interior crossings or other implicit copper. This checks
explicit route paths only, not fabrication, full clearance or continuity.
"""

from itertools import combinations

import eagle_branch_candidate as candidate
import eagle_branch_trial as trial
import eagle_routes as routes
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


def _cuts(edges, nodes, terms, missing):
    # In an explicit tree every removed edge splits the graph in two.
    # Recompute both components and count affected missing pairs.
    losses = []
    for i, (a, b, *_) in enumerate(edges):
        graph = routes._graph(edges[:i] + edges[i + 1 :])
        left = routes.component(graph, a)
        right = routes.component(graph, b)
        require(not left & right and left | right == nodes, "edge is not a bridge")
        count = sum((terms[k] in left) != (terms[z] in left) for k, z in missing)
        require(count, "unsupported spur")
        losses.append(count)
    return min(losses), max(losses)


def _paths(root, name, keys, missing):
    edges, skipped = routes._routes(root)
    pads = routes._pads(root)
    require(
        4 <= len(keys) <= 32
        and not skipped
        and len(edges) <= 4096
        and len(pads) <= 1024
        and all(len(pads[key][0]) == 1 for key in keys),
        "unsupported inventory",
    )
    terms = {k: next(iter(pads[k][0])) for k in keys}
    ends = set(terms.values())
    require(len(ends) == len(keys), "shared endpoint")
    # Locate the connected component using only layer and coordinate.
    graph = routes._graph(edges)
    nodes = routes.component(graph, min(ends))
    local = [e for e in edges if e[0] in nodes]
    require(
        ends <= nodes
        and len(local) <= 256
        and len(nodes) == len(local) + 1
        and {k for k, (ps, _) in pads.items() if ps & nodes} == keys
        and {p for p in nodes if len(graph[p]) == 1} <= ends,
        "unverified endpoint tree",
    )
    signal = sheet.index(root.findall("signals/signal"))[name]
    require(
        {e[3] for e in local} == {signal}
        and {e[2] for e in local} == {e for e in signal if e.tag != "contactref"}
        and {
            (x.attrib["element"], x.attrib["pad"]) for x in signal.findall("contactref")
        }
        == keys
        and len(signal.findall("contactref")) == len(keys),
        "unverified route attribution",
    )
    require(
        missing
        and set().union(*missing) == keys
        and missing <= set(combinations(sorted(keys), 2)),
        "incomplete terminal witnesses",
    )
    routes._screen(local, edges, pads, keys, crossings=0)
    lo, hi = _cuts(local, nodes, terms, missing)
    return {
        "nodes": len(nodes),
        "explicit_edges": len(local),
        "vias": sum(e[2].tag == "via" for e in local),
        "surface_terminals": len(keys),
        "all_terminal_pairs": len(keys) * (len(keys) - 1) // 2,
        "missing_pairs_covered": len(missing),
        "min_missing_pairs_per_edge": lo,
        "max_missing_pairs_per_edge": hi,
    }


def _check(damaged, board, pins):
    require(
        type(pins) is tuple and len(pins) == len(set(pins)) == 3, "independent pins"
    )
    for blob, h in zip((damaged, board), pins[:2], strict=True):
        trial._input(blob)
        require(trial._digest(h) and sheet.sha(blob) == h, "unbound input")
    trial._xml(damaged, "schematic")
    root = trial._xml(board, "board").find("drawing/board")
    restored, _, report = candidate._observe(damaged)
    require(
        trial._digest(pins[2]) and sheet.sha(restored) == pins[2], "unverified recovery"
    )
    require(trial._board(restored, board) == "matched", "board mismatch")
    devices, pads = trial.boards.predict(damaged)
    proof, _, segments, _ = sheet.inspect_sheet(damaged, devices, pads)
    (fault,) = proof["faults"]
    name = segments[fault["segment"]][0]
    keys = {k for k, v in pads.items() if v == name}
    missing = set(proof["missing"])
    require(
        report["missing_before"] == len(missing) and not proof["unexpected"],
        "different graph",
    )
    return {
        **_paths(root, name, keys, missing),
        "local_supply_leaf": report["local_supply_leaf"],
        "review_only": True,
        "explicit_tree_matched": True,
        "physical_continuity_verified": False,
        "full_board_verified": False,
        "write_authorized": False,
        "repair_authorized": False,
    }


def inspect(damaged: bytes, board: bytes, *, expected: tuple[str, str, str]) -> dict:
    """Require host-pinned hashes of damage, board and independent original."""
    try:
        with trial.tree._validation():
            return _check(damaged, board, expected)
    except Exception:  # noqa: BLE001 - keep private identifiers out of errors
        raise ValueError("unverified branch routes") from None
