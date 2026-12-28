"""Limit the post-reveal Robo-Badge CAD experiment to the single-marker joint."""

import eagle_robo as robo
import eagle_robo_labels as labels
import walrus_sheet as sheet
from walrus_sheet import require, sha

KEY = "p385-30"
TITLE = "P3.85"


def diagnose(damaged, board):
    """Derive the repair from the damaged XML and the board, without the clean drawing."""
    require(
        (sha(damaged), sha(board)) == (labels.DC, robo.PAIR[1]),
        "different folded trial",
    )
    evidence = robo.review(damaged, board)
    require(
        evidence["case"] == "two_right_angle_leaves"
        and evidence["preserved_markers"] == 1
        and evidence["baseline"] == "refused"
        and evidence["inverse"] is True
        and evidence["subsets"]["complete"]
        == evidence["subsets"]["fault_free"]
        == [15],
        "unsupported folded diagnosis",
    )
    devices, pads, _ = robo.blind.boards._inventory(damaged, board)
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    before = snapshot[0]
    (fault,) = before["faults"]
    _, edits = robo._bent(snapshot, fault["segment"])
    fixed = sheet.patch(damaged, edits)
    after = sheet.inspect_sheet(fixed, devices, pads)[0]
    require(
        len(edits) == 4
        and sha(fixed) == evidence["conditional_sha256"]
        and before["matched_pairs"] == 979
        and len(before["missing"]) == 6
        and after["matched_pairs"] == after["expected_pairs"] == 985
        and not any(after[k] for k in ("unexpected", "missing", "faults")),
        "inconsistent folded recovery",
    )
    return (damaged, fixed, devices, pads, edits, before, after), evidence


def replay(folder):
    damaged, control, _, _ = labels._trial(folder)
    trial, _ = diagnose(damaged, sheet.read(folder / (robo.NAME + ".brd")))
    require(trial[1] == control, "folded clean control mismatch")
    labels.witness(folder)
    return trial


def check(doc, schematic, devices, pads, handles, *, native):
    require(sha(schematic) in (labels.DC, robo.PAIR[0]), "wrong folded edition")
    if native:
        from eagle_robo_native import check_copy
    else:
        from eagle_robo_labels import check_copy

    return check_copy(doc, schematic, devices, pads, handles)


def evidence(folder, trial):
    """Recompute the route, subset comparison and publication from the bound inputs."""
    import eagle_shield as shield

    (damaged, clean, _, _, edits, before, after) = trial
    derived, review = diagnose(damaged, sheet.read(folder / (robo.NAME + ".brd")))
    require(
        derived[1] == clean and derived[4:] == (edits, before, after),
        "inconsistent folded trial",
    )
    (route,) = review["board"]["routes"].values()
    tail = route["bottom_tail"]
    scores = review["subsets"]["matched_pairs"]
    require(
        route["top_edges"] == 10
        and route["top_pairs"] == 6
        and route["lost_pairs_by_single_top_cut"] == [3] * 9 + [4]
        and route["square_through_pads"] == 3
        and tail["centreline_inside_square"] is True
        and tail["width_inside_square"] is False
        and tail["used_for_connectivity"] is False
        and tail["edges"] == 2
        and tail["max_overhang_mm"] == "0.0392"
        and len(scores) == 16
        and scores[-1] == after["matched_pairs"],
        "unverified contact or bottom stub",
    )
    witness = labels.witness(folder)
    return {
        "single_markers": review["preserved_markers"],
        "elbow_arms": 2,
        "evaluated_subsets": len(scores),
        "best_partial_missing": scores[-1] - max(scores[:-1]),
        "top_cuts_checked": len(route["lost_pairs_by_single_top_cut"]),
        "tail_overhang_mm": tail["max_overhang_mm"],
        "tail_used": tail["used_for_connectivity"],
        "published_glyphs": witness["distinct_glyphs"],
        "published_shield_glyphs": shield.publication(folder),
        "plotted_shield_characters": len(shield.EXPANDED),
        "flag_labels": witness["flags"],
        "inline_labels": witness["inline"],
        "review_only": True,
    }
