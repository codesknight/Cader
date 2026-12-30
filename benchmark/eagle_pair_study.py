"""Post-reveal comparison of two single-gap trials on one registered design.

External role hashes bind three files and a specific ordered observation per
role. A hash does not establish who registered the files, or when. No writes,
design details, executable plans, path arguments or native operations.
"""

import sys
from pathlib import Path

import eagle_sheet_archive as archive
from cader_mcp.native_dimstyle import _require

CAMPAIGN = "p3119-20261230"
_FILES = (
    ("source.sch", (1 << 21) - 1),
    ("source.brd", (1 << 21) - 1),
    ("observation.json", 4096),
)


def _verify(files, expected):
    keys = tuple(map(archive._sha, files))
    seen = set(keys)
    record = archive.decode(files[2])
    _require(
        len(seen) == 3
        and type(record) is dict
        and archive._canonical(record) == files[2]
        and set(record) == {"protocol", "baseline", "original", "sites"}
        and record["protocol"] == "cader.four-arm.v1"
        and record["baseline"] == "clean"
        and record["original"] == {"sample": keys[0], "status": "refused"}
        and type(record["sites"]) is list
        and len(record["sites"]) == 2
    )
    for role, item, pin in zip(
        ("first", "second"), record["sites"], expected, strict=True
    ):
        site_hash = archive._sha(archive._canonical(item))
        lines = ("cader.branch-pair.v1", role, *keys, site_hash, "")
        _require(archive._sha("\n".join(lines).encode("ascii")) == pin)
        _require(
            type(item) is dict
            and set(item) == {"injection", "damage", "blocked"}
            and item["injection"] == "ready"
        )
        damaged, blocked = item["damage"], item["blocked"]
        _require(
            type(damaged) is dict
            and set(damaged) == {"sample", "candidate", "edits", "status"}
            and damaged["status"] == "proposed"
            and damaged["candidate"] == keys[0]
            and type(blocked) is dict
            and set(blocked) == {"sample", "status"}
            and blocked["status"] == "refused"
        )
        for digest in (damaged["sample"], damaged["edits"], blocked["sample"]):
            _require(
                type(digest) is str
                and archive._DIGEST.fullmatch(digest)
                and digest not in seen
            )
            seen.add(digest)


def _capture(campaign, first, second):
    _require(type(campaign) is str and campaign == CAMPAIGN)
    _require(
        all(type(d) is str and archive._DIGEST.fullmatch(d) for d in (first, second))
        and first != second
    )
    root = Path.cwd() / ".cader" / "runs"
    files = tuple(
        archive._read(root, f"{CAMPAIGN}/cases/{name}", limit) for name, limit in _FILES
    )
    _verify(files, (first, second))
    return {
        "scope": "branch_pair",
        "first_sha256": first,
        "second_sha256": second,
    }, files


def _profile(view, count):
    # Exact canonical comparison also distinguishes booleans and numbers.
    _require(
        archive._canonical(view)
        == archive._canonical(
            {
                "states": 16,
                "classes": 12,
                "indistinguishable_from_full": 1,
                "available_pairs": 6,
                "informative_pairs": 6,
                "relevant_edges": count,
                "min_classes": 6,
                "choices_classes": 1,
                "min_full": 2,
                "choices_full": 3,
                "min_drop": 4,
                "choices_drop": 3,
                "min_edge": None,
                "choices_edge": 0,
                "review_only": True,
                "physical_continuity_verified": False,
                "write_authorized": False,
                "engineering_verified": False,
            }
        )
    )
    return {
        "changed_endpoints": 4,
        "unchanged_wires": 172,
        "changed_markers": 0,
        "center_records": 1,
        "matched_before": 827,
        "missing_pairs": 6,
        "matched_after": 833,
        "local_terminals": 4,
        "partitions": 15,
        "partition_solutions": 1,
        "subsets": view["states"],
        "complete_subsets": view["indistinguishable_from_full"],
        "classes": view["classes"],
        "track_edges": view["relevant_edges"],
        "endpoint_pairs": view["available_pairs"],
        "minimum_classes": view["min_classes"],
        "minimum_full": view["min_full"],
        "minimum_single_query_loss": view["min_drop"],
        "single_edge_loss_tolerated": False,
        "inverse_byte_match": True,
        "reference_byte_match": True,
    }


def _inspect(binding, source, board, observation):
    import eagle_five_tree as tree
    import eagle_pair_samples as samples
    import eagle_pair_tracks as tracks

    with tree._validation():
        mapping, cases = samples.reconstruct(source, observation)
        limits, (first, second) = tracks.observe(source, board, mapping, cases)
    _require(
        archive._canonical(limits)
        == archive._canonical(
            {
                "strict_routes_rejected": True,
                "unsupported_vias": 15,
                "airwires": 1,
                "polygons": 2,
            }
        )
    )
    return {
        "binding": binding,
        "first": _profile(first, 14),
        "second": _profile(second, 8),
        "study": {
            "separate_samples": 2,
            "original_refused": True,
            "blocked_refusals": 2,
            "shared_edit_wires": 0,
            "shared_terminals": 0,
            "shared_devices": 1,
            "combined_damage_refused": True,
            "simultaneous_repair_verified": False,
            "devices": 49,
            "connected_devices": 48,
            "mapped_pins": 114,
            "mapped_terminals": 116,
            "multi_terminal_pins": 2,
            "signals": 18,
            "declared_pairs": 833,
            "board_map_matched": True,
            **limits,
        },
        "post_reveal_only": True,
        "review_only": True,
        "write_authorized": False,
        "repair_authorized": False,
        "engineering_verified": False,
        "signoff_verified": False,
        "native_cycle_verified": False,
        "physical_continuity_verified": False,
        "electrical_isolation_verified": False,
        "wire_cores_verified": False,
        "pour_verified": False,
        "whole_board_routes_verified": False,
    }


def review(action, campaign, first_sha256, second_sha256):
    try:
        _require(type(action) is str and action in ("snapshot", "inspect"))
        binding, files = _capture(campaign, first_sha256, second_sha256)
        return binding if action == "snapshot" else _inspect(binding, *files)
    except Exception:  # noqa: BLE001 - never disclose partial results or private identities
        raise ValueError("unverified") from None


if __name__ == "__main__":
    if sys.argv[1:] == ["--help"]:
        print(
            "Usage: python benchmark/eagle_pair_study.py snapshot|inspect p3119-20261230 <first-sha256> <second-sha256>"
        )
        print("Read three registered files. No CAD, repair or sign-off.")
        raise SystemExit(0)
    try:
        print(archive._canonical(review(*sys.argv[1:])).decode("ascii"))
    except Exception:  # noqa: BLE001 - fail closed
        raise SystemExit("unverified") from None
