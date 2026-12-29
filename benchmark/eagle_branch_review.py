"""Review one revealed cohort. Keep the original scores and interventions separate.

The registered grader compares against known clean bytes. The two observers
receive only the independently reconstructed damaged sheets and the board.
No candidate, placement, source identifiers or commands leave this module.
"""

import eagle_branches as branches
import eagle_double_supply as duplicate
import eagle_four_arm as four
import eagle_ground_leaves as ground
import eagle_holdout as boards
import eagle_multi as multi
import eagle_p399 as trial
import walrus_sheet as sheet
from walrus_sheet import require


def _rebuild(source):
    # Predict the affected terminal inventory without consulting the board.
    devices, pads = boards.predict(source)
    snapshot = sheet.inspect_sheet(source, devices, pads)
    options = multi._shortfalls(source, devices, pads)
    samples = []
    for (_, arms), digest in zip(
        four.bare_crosses(snapshot), trial.DAMAGE, strict=True
    ):
        changes = multi._injection([{"arms": arms}], options)
        require(changes is not None and len(changes) == 4, "different injection")
        damaged = sheet.patch(source, changes)
        require(
            sheet.sha(damaged) == digest
            and sheet.patch(damaged, branches._inverse(changes)) == source,
            "unbound branch",
        )
        samples.append(damaged)
    return samples


def _join(score, leaves, markers):
    tree = score["six_terminal"]
    other = tree["route"]["other_signals"]
    require(
        score["status"] == "post_reveal_only"
        and score["baseline_refused"] == score["natural"] == 3
        and score["still_refused"] == 2
        and score["exact_inverses"] == 1
        and tree["matched_after"] - tree["matched_before"] == tree["missing_pairs"]
        and tree["complete_masks"] == [15],
        "inconsistent baseline",
    )
    # Do not add the three missing-pair counts. The faults were injected
    # separately. One unresolved record is observed from two different nets.
    require(
        leaves["missing_network"] == score["supply_missing_pairs"]
        and leaves["missing_local"] + leaves["local_pads"] * leaves["remote_pads"]
        == leaves["missing_network"]
        and leaves["missing_with_leaves"] - leaves["missing_local"]
        == leaves["missing_leaves_if_supply_omitted"]
        == leaves["local_pads"] * leaves["single_wire_leaves"]
        and leaves["board_contacts"] == leaves["local_pads"] + leaves["remote_pads"]
        and leaves["matched_lands"]
        == leaves["local_pads"] + leaves["single_wire_leaves"]
        and leaves["board_tracks"] == 0,
        "inconsistent ground evidence",
    )
    require(
        markers["missing_pairs"] == score["duplicate_missing_pairs"]
        and markers["three_arm_missing"]
        == markers["local_pads"] * (markers["signal_pads"] - markers["local_pads"])
        and markers["center_records"] == score["duplicate_center_records"] == 2
        and markers["records_preserved"] is True
        and markers["object_identity_verified"] is False
        and markers["signal_object_solutions"] == markers["leaf_object_solutions"] == 2
        and markers["signal_pads"] == other["foreign_contacts"]
        and markers["other_segment"] is True
        and markers["unrouted"]
        == other["unrouted"]
        == score["unrouted_on_duplicate_net"]
        == 1
        and markers["separate_stub_edges"] == other["separate_stub_edges"] == 1
        and markers["centres_inside_one_pad"] is other["centres_inside_one_pad"] is True
        and markers["board_complete"] is other["board_complete"] is False,
        "inconsistent marker or routing evidence",
    )
    require(
        all(
            row["review_only"] is True
            and row["write_authorized"] is False
            and row["physical_continuity_verified"] is False
            and row["engineering_verified"] is False
            for row in (score, leaves, markers, tree)
        )
        and leaves["pour_verified"] is False
        and tree["repair_authorized"] is False
        and tree["projection_authorized"] is score["projection_authorized"] is False,
        "inconsistent scope",
    )
    return {"transfer": score, "ground": leaves, "duplicate": markers}


def inspect(source: bytes, board: bytes) -> dict:
    """Return observations for all three trials or refuse the whole review."""
    try:
        with trial.tree._validation():
            score = trial.inspect(source, board)
            first, second, _ = _rebuild(source)
            return _join(
                score, ground.inspect(first, board), duplicate.inspect(second, board)
            )
    except ValueError:
        raise ValueError("unverified branch review") from None
