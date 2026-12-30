"""Read two archived supply studies under separate external commitments.

Recompute both diagnoses from the captured XML. The caller can select no
other paths and the response contains no source identities or patch data.
The two studies are post-reveal and do not authorize a native edit.
"""

import sys
from pathlib import Path

import eagle_sheet_archive as archive
from cader_mcp.native_dimstyle import _require

CAMPAIGN = "p3113-20261230"
_ROLES = ("multi", "remote")
_FILES = ("-damaged.sch", "-source.sch", ".brd")


def _capture(campaign, multi, remote):
    _require(type(campaign) is str and campaign == CAMPAIGN)
    _require(
        all(type(h) is str and archive._DIGEST.fullmatch(h) for h in (multi, remote))
        and multi != remote
    )
    runs = Path.cwd() / ".cader" / "runs"
    cases = []
    identities = set()
    for role, expected in zip(_ROLES, (multi, remote), strict=True):
        blobs = tuple(
            archive._read(runs, f"{CAMPAIGN}/cases/{role}{suffix}", (1 << 21) - 1)
            for suffix in _FILES
        )
        keys = tuple(map(archive._sha, blobs))
        lines = ("cader.branch-study.v1", role, *keys, "")
        _require(archive._sha("\n".join(lines).encode("ascii")) == expected)
        identities.update(keys)
        cases.append(blobs)
    _require(len(identities) == 6)
    return {
        "scope": "branch_contacts",
        "multi_sha256": multi,
        "remote_sha256": remote,
    }, cases


def _deny(row):
    _require(
        row["review_only"] is True
        and row["write_authorized"] is False
        and row["engineering_verified"] is False
        and row["physical_continuity_verified"] is False
    )


def _counts(row, **expected):
    _require(all(type(row[k]) is int and row[k] == n for k, n in expected.items()))


def _source(damaged, reference, expected):
    import eagle_ground_scope as scope
    import walrus_sheet as sheet

    # Only a grader can see the clean version. Verify four field differences,
    # not just the declared pair totals, without changing either file.
    with scope.probe.supply.tree._validation():
        site, wires, _, rows, *_ = scope.probe._discover(damaged)
        changes = scope._plan(site, rows)
        _require(len(wires) == 101 and len(changes) == 4)
        inverse = {i: (name, new, old) for i, (name, old, new) in changes.items()}
        _require(sheet.patch(reference, inverse) == damaged)
        prediction = scope.probe.boards.predict(reference)
        _require(scope.probe.boards.predict(damaged) == prediction)
        proof, intact, *_ = sheet.inspect_sheet(reference, *prediction)
        _counts(proof, matched_pairs=expected)
        _require(not any(proof[k] for k in ("unexpected", "faults", "missing")))
        _require(
            len(intact) == len(wires)
            and all(
                p == (site.center if (i, j) in site.heads else wires[i][j])
                for i, line in enumerate(intact)
                for j, p in enumerate(line)
            )
        )


def _combine(binding, contact, lands, trial):
    schematic, paired, subsets = (
        trial["schematic"],
        trial["paired_board"],
        trial["subsets"],
    )
    for row in (contact, lands, trial, schematic, paired):
        _deny(row)
    _require(
        contact["board_verified"] is contact["repair_authorized"] is False
        and trial["status"] == "post_reveal_only"
        and trial["repair_authorized"] is trial["native_cycle_verified"] is False
        and trial["electrical_isolation_verified"] is paired["pour_verified"] is False
        and trial["reference_byte_match"] is trial["inverse_byte_match"] is True
        and schematic["marker_identity_unique"]
        is schematic["repair_authorized"]
        is False
        and schematic["board_verified"] is schematic["reference_verified"] is False
        and schematic["electrical_isolation_verified"] is False
    )
    _counts(
        contact,
        logical_pairs=314,
        terminal_pairs=985,
        missing_logical=42,
        missing_terminals=66,
        target_logical_pins=16,
        target_terminals=24,
        same_pin_terminal_pairs=81,
        target_three_key_pins=4,
        single_wire_leaves=3,
        local_complete_subsets=2,
        leaf_complete_subsets=1,
        complete_subsets=1,
        subsets=16,
        remote_crossings=4,
    )
    _counts(
        lands,
        target_terminals=contact["target_terminals"],
        target_pairs=276,
        matched_terminals=20,
        multi_pin_groups=contact["target_three_key_pins"],
        explicit_pairs=71,
        hole_tracks=9,
        other_hole_tracks=1,
        within_pin_pairs=12,
        explicit_within_pin_pairs=4,
    )
    _counts(
        schematic,
        schematic_pairs_before=40,
        schematic_pairs_after=52,
        missing_network=12,
        changed_endpoints=4,
        untouched_endpoints=74,
        changed_markers=0,
    )
    _counts(
        schematic["crossing_review"],
        crossings=6,
        center_records=2,
        peer_center_records=2,
    )
    _counts(subsets, subsets_reparsed=16, complete_subsets=1, missing_without_supply=9)
    _counts(
        paired,
        declared_pairs=schematic["schematic_pairs_after"],
        explicit_pairs=37,
        target_pairs=15,
        target_explicit_pairs=0,
        unwitnessed_pairs=15,
    )
    # Never forward arbitrary nested host or board data to the runtime.
    return {
        "binding": binding,
        "multi": {
            "logical_pairs": contact["logical_pairs"],
            "logical_missing": contact["missing_logical"],
            "terminal_pairs": contact["terminal_pairs"],
            "terminal_missing": contact["missing_terminals"],
            "target_pins": contact["target_logical_pins"],
            "target_terminals": lands["target_terminals"],
            "three_key_pins": lands["multi_pin_groups"],
            "radial_hole_tracks": lands["hole_tracks"],
            "other_hole_tracks": lands["other_hole_tracks"],
            "target_pairs": lands["target_pairs"],
            "explicit_pairs": lands["explicit_pairs"],
            "within_pin_pairs": lands["within_pin_pairs"],
            "explicit_within_pin_pairs": lands["explicit_within_pin_pairs"],
            "source_difference_checked": True,
            "board_continuity_verified": False,
        },
        "remote": {
            "matched_before": schematic["schematic_pairs_before"],
            "matched_after": schematic["schematic_pairs_after"],
            "crossings": schematic["crossing_review"]["crossings"],
            "explicit_pairs": paired["explicit_pairs"],
            "target_pairs": paired["target_pairs"],
            "target_explicit_pairs": paired["target_explicit_pairs"],
            "reference_byte_match": True,
            "inverse_byte_match": True,
            "pour_verified": False,
            "marker_identity_unique": False,
        },
        "post_reveal_only": True,
        "review_only": True,
        "signoff_verified": False,
        "write_authorized": False,
        "engineering_verified": False,
        "repair_authorized": False,
        "physical_continuity_verified": False,
        "native_cycle_verified": False,
    }


def _inspect(binding, multi, remote):
    import eagle_multi_contact as contacts
    import eagle_multi_lands as board
    import eagle_remote_trial as trial

    damaged, source, pcb = multi
    first = contacts.inspect(damaged)
    _source(damaged, source, first["terminal_pairs"])
    paired = board.inspect(source, pcb)
    # These are the exact bytes covered by the externally pinned role hashes.
    other = trial.inspect(*remote, expected=tuple(map(archive._sha, remote)))
    return _combine(binding, first, paired, other)


def review(action, campaign, multi_sha256, remote_sha256):
    try:
        _require(type(action) is str and action in ("snapshot", "inspect"))
        binding, cases = _capture(campaign, multi_sha256, remote_sha256)
        return binding if action == "snapshot" else _inspect(binding, *cases)
    except Exception:  # noqa: BLE001 - never return evidence or host errors
        raise ValueError("unverified branch review") from None


if __name__ == "__main__":
    if sys.argv[1:] == ["--help"]:
        print(
            "Usage: python benchmark/eagle_contact_study.py snapshot|inspect p3113-20261230 <multi-sha256> <remote-sha256>"
        )
        print(
            "Read six registered XML files. Supply independent role digests. No CAD or repair authorization."
        )
        raise SystemExit(0)
    try:
        print(archive._canonical(review(*sys.argv[1:])).decode("ascii"))
    except Exception:  # noqa: BLE001 - suppress all private errors
        raise SystemExit("unverified") from None
