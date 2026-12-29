"""Reference grading of two revealed EAGLE supply gaps.

The observer sees a single damaged schematic. The grader has the original
and an independently pinned board. It actually re-reads all 16 subsets of
each proposal. Pair signatures concern the schematic only. No CAD dispatch,
terminal identifiers, edits, coordinates or historical spelling claims.
"""

from itertools import combinations

import eagle_branch_review as cohort
import eagle_ground_board as board_review
import eagle_ground_scope as scope
import eagle_p399 as registered
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


def _signatures(missing, states):
    # A two-arm join must recover one nonempty, disjoint class of pairs.
    # It is indistinguishable from no join unless one pair from that class
    # is observed. Check sufficiency on every mask, including all triples.
    base = frozenset(missing)
    require(len(states) == 16 and states[0] == base, "different baseline")
    groups = {}
    for i, j in combinations(range(4), 2):
        mask = (1 << i) | (1 << j)
        gained = base - states[mask]
        require(gained and base.issuperset(states[mask]), "invalid pair gain")
        groups[mask] = gained
    require(
        sum(map(len, groups.values())) == len(base)
        and frozenset.union(*groups.values()) == base,
        "overlapping or incomplete gains",
    )
    for mask, actual in enumerate(states):
        expected = base.difference(
            *(pairs for bits, pairs in groups.items() if mask & bits == bits)
        )
        require(actual == expected, "different restored pair identities")

    local = frozenset(p for p, role in missing.items() if role == "local")
    leaves = frozenset(p for p, role in missing.items() if role == "leaf")
    # Exactly three local arms and a fourth virtual supply arm. No other
    # remote role is needed for the six representative logical pairs.
    local_bits = 0
    for bits, pairs in groups.items():
        if pairs <= local:
            local_bits |= bits
        else:
            require(not pairs & local and pairs & leaves, "unwitnessed supply")
    require(
        local_bits.bit_count() == 3
        and states[local_bits] == base - local
        and len({s & (local | leaves) for s in states}) == len(set(states)) == 12,
        "different supply partition",
    )
    return {
        "subsets_reparsed": len(states),
        "distinct_gap_counts": len(set(map(len, states))),
        "distinct_local_pair_sets": len({s & local for s in states}),
        "distinct_network_pair_sets": len(set(states)),
        "indistinguishable_from_empty": states.count(base),
        "minimum_logical_witnesses": len(groups),
        "missing_without_supply": len(states[local_bits]),
        "missing_leaves_without_supply": len(leaves),
        "complete_subsets": states.count(frozenset()),
    }


def _replay(damaged, edits, claim, expected):
    devices, pads = registered.boards.predict(damaged)
    states = []
    require(len(edits) == 4, "different action count")
    for mask in range(16):
        active = {k: edits[k] for i, k in enumerate(sorted(edits)) if mask & (1 << i)}
        trial = sheet.patch(damaged, active)
        proof = sheet.inspect_sheet(trial, devices, pads)[0]
        lost = frozenset(map(tuple, proof["missing"]))
        require(
            len(lost) == len(proof["missing"])
            and proof["matched_pairs"] + len(lost) == expected
            and not proof["unexpected"]
            and len(proof["faults"]) == int(mask != 15),
            "inconsistent readback",
        )
        states.append(lost)
    return _signatures(claim.missing, states)


def _grade(source, board, damaged, prediction):
    proposed, edits, view = prediction
    require(
        proposed == source
        and sheet.patch(damaged, edits) == source
        and sheet.patch(source, cohort.branches._inverse(edits)) == damaged,
        "different independent inverse",
    )
    claim = board_review._claim(damaged)
    paired = board_review.inspect(damaged, board)
    result = _replay(damaged, edits, claim, view["schematic_pairs_after"])
    require(
        view["center_records"] == paired["center_records"] == claim.records
        and view["local_pads"] == paired["local_lands"]
        and view["local_pads"] + view["remote_pads"] == paired["matched_lands"]
        and view["single_wire_leaves"] == paired["leaf_lands"]
        and view["direct_supply_contacts"] == paired["direct_lands"]
        and view["missing_network"] == paired["missing_pairs"] == len(claim.missing)
        and view["missing_local"] == paired["missing_local"]
        and view["missing_leaves_if_supply_omitted"]
        == result["missing_leaves_without_supply"]
        == paired["missing_leaf"]
        and view["missing_network"] - view["missing_local"]
        == result["missing_without_supply"]
        and view["repair_authorized"] is paired["board_complete"] is False
        and all(
            row["review_only"] is True
            and row["engineering_verified"] is row["write_authorized"] is False
            and row["physical_continuity_verified"] is False
            for row in (view, paired)
        ),
        "different joint evidence",
    )
    return {
        "damaged_only": view,
        "paired_board": paired,
        "subset_review": result,
        "reference_byte_match": True,
    }


def inspect(source: bytes, board: bytes) -> dict:
    """Grade both pre-registered inputs together, or refuse the entire review."""
    try:
        with registered.tree._validation():
            for raw, digest in (
                (source, registered.SOURCE_SHA256),
                (board, registered.BOARD_SHA256),
            ):
                require(
                    type(raw) is bytes
                    and 0 < len(raw) < 2**21
                    and sheet.sha(raw) == digest,
                    "unregistered input",
                )
            first, second, _ = cohort._rebuild(source)
            items = (first, second)
            predictions = [scope._scope(item) for item in items]
            return {
                "status": "post_reveal_only",
                "cases": [
                    _grade(source, board, item, prediction)
                    for item, prediction in zip(items, predictions, strict=True)
                ],
                "native_cycle_verified": False,
                "review_only": True,
                "write_authorized": False,
                "engineering_verified": False,
                "physical_continuity_verified": False,
            }
    except ValueError:
        raise ValueError("unverified ground trial") from None
