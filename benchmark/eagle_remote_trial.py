"""Bound grader for the revealed remote-supply crossing exercise.

The caller registers three independent byte digests before running the trial.
A schematic-only proposal must stand on its own before either the reference
or the board is used to score it. Never publish source keys or edits.
"""

from itertools import combinations

import eagle_ground_trial as subsets
import eagle_remote_board as board_review
import eagle_remote_supply as observer
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


def _identities(snapshot, heads):
    proof, _, segments, _ = snapshot
    (selected,) = [j for j, seg in enumerate(segments) if heads <= set(seg[1])]
    net, _, local, _, _ = segments[selected]
    roles = dict.fromkeys(local, "local")
    for j, (name, ids, pins, _, _) in enumerate(segments):
        if j == selected or name != net:
            continue
        require(not roles.keys() & pins.keys(), "ambiguous pad role")
        roles.update(dict.fromkeys(pins, "leaf" if len(ids) == 1 else "other"))
    missing = {}
    for a, b in combinations(sorted(roles), 2):
        if a in local or b in local:
            missing[a, b] = roles[b if a in local else a]
    require(
        len(local) == 3
        and len(roles) == 6
        and sorted(missing) == sorted(map(tuple, proof["missing"])),
        "different missing terminals",
    )
    return missing


def _partials(damaged, edits, expected):
    # Independently reparse each XML subset. Do not rely on an inferred
    # count from the full proposal, or use board paths as schematic pairs.
    mapping = observer.probe.boards.predict(damaged)
    snapshot = sheet.inspect_sheet(damaged, *mapping)
    missing = _identities(snapshot, edits.keys())
    states = []
    for mask in range(16):
        partial = {k: edits[k] for j, k in enumerate(sorted(edits)) if mask & (1 << j)}
        raw = sheet.patch(damaged, partial)
        proof = sheet.inspect_sheet(raw, *mapping)[0]
        absent = frozenset(map(tuple, proof["missing"]))
        require(
            not proof["unexpected"]
            and len(proof["faults"]) == int(mask != 15)
            and len(absent) == len(proof["missing"])
            and proof["matched_pairs"] + len(absent) == expected,
            "partial observation mismatch",
        )
        states.append(absent)
    return subsets._signatures(missing, states)


def _join(view, paired, signatures):
    before = view["schematic_pairs_before"]
    after = view["schematic_pairs_after"]
    peer = view["crossing_review"]
    require(
        all(
            type(paired[k]) is int and paired[k] >= 0
            for k in (
                "signals",
                "matched_lands",
                "declared_pairs",
                "explicit_pairs",
                "unwitnessed_pairs",
                "target_lands",
                "target_pairs",
                "target_explicit_pairs",
                "peer_lands",
                "peer_pairs",
                "peer_explicit_pairs",
                "other_pairs",
                "other_explicit_pairs",
            )
        )
        and all(
            2 * paired[prefix + "_pairs"] == n * (n - 1)
            for prefix in ("target", "peer")
            for n in (paired[prefix + "_lands"],)
        )
        and type(signatures["complete_subsets"]) is int
        and before + view["missing_network"] == after == paired["declared_pairs"]
        and view["local_pads"] + view["remote_pads"] == paired["target_lands"]
        and peer["terminal_keys"] == paired["matched_lands"]
        and peer["networks"] == paired["signals"]
        and peer["center_records"] == peer["peer_center_records"] == 2
        and view["missing_leaves_if_supply_omitted"]
        == signatures["missing_leaves_without_supply"]
        and signatures["missing_without_supply"]
        == view["missing_network"] - view["missing_local"]
        and signatures["complete_subsets"] == 1
        and paired["target_explicit_pairs"] == 0
        and paired["peer_explicit_pairs"] == paired["peer_pairs"]
        and paired["other_explicit_pairs"] == paired["other_pairs"]
        and paired["peer_pairs"] + paired["other_pairs"] == paired["explicit_pairs"]
        and paired["target_pairs"] == paired["unwitnessed_pairs"]
        and paired["unwitnessed_pairs"] + paired["explicit_pairs"] == after,
        "inconsistent schematic or board",
    )
    require(
        view["inverse_byte_match"] is True
        and view["reference_verified"] is view["board_verified"] is False
        and view["repair_authorized"] is paired["pour_verified"] is False
        and view["electrical_isolation_verified"]
        is view["marker_identity_unique"]
        is False
        and all(
            row["review_only"] is True
            and row["write_authorized"] is row["engineering_verified"] is False
            and row["physical_continuity_verified"] is False
            for row in (view, paired)
        ),
        "unexpected authority",
    )
    return {
        "status": "post_reveal_only",
        "schematic": view,
        "paired_board": paired,
        "subsets": signatures,
        "reference_byte_match": True,
        "inverse_byte_match": True,
        "native_cycle_verified": False,
        "electrical_isolation_verified": False,
        "physical_continuity_verified": False,
        "review_only": True,
        "repair_authorized": False,
        "write_authorized": False,
        "engineering_verified": False,
    }


def inspect(
    damaged: bytes,
    reference: bytes,
    board: bytes,
    *,
    expected: tuple[str, str, str],
) -> dict:
    """Expected hashes are in damaged, original, board order. No path input."""
    try:
        with observer.probe.supply.tree._validation():
            require(
                type(expected) is tuple
                and len(expected) == len(set(expected)) == 3
                and all(
                    type(digest) is str
                    and type(data) is bytes
                    and 0 < len(data) < 2**21
                    and sheet.sha(data) == digest
                    for data, digest in zip(
                        (damaged, reference, board), expected, strict=True
                    )
                ),
                "unbound trial",
            )
            proposed, edits, view = observer._scope(damaged)
            inverse = {i: (key, new, old) for i, (key, old, new) in edits.items()}
            require(
                len(edits) == 4
                and proposed == reference
                and sheet.patch(damaged, edits) == reference
                and sheet.patch(reference, inverse) == damaged,
                "different inverse",
            )
            signatures = _partials(damaged, edits, view["schematic_pairs_after"])
            return _join(view, board_review.inspect(damaged, board), signatures)
    except Exception:  # noqa: BLE001 - no partial result or host identity on failure
        raise ValueError("unverified remote trial") from None
