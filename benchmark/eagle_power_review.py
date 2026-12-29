"""Bind a read-only comparison to the originals in a registered cohort."""

import json
import os
import re
import sys
from pathlib import Path

from eagle_power_contacts import inspect
from eagle_recheck import _direct
from walrus_sheet import require, sha

REPLAY = "p3103-20261230"
BRANCHES = "p3100-20261229"
BOARD_PATHS = "p398-20261229"
SUPPLY_PEER = "p397-20261229"
SUPPLY_PRINT = "p394-20261229"
POWER_DIFFERENCES = "p393-20261229"
BOARD_MAP = "p392-20261229"
MAP_NAME = "AsmallerClouds/uClouds_002"
MULTI_SHEET = "p391-20261229"
PUBLISHED = "p390-20261229"
PUBLISHED_NAME = "TOS100-Shield/TOS100-Shield_v16"


def _registered(campaign):
    if campaign in (BRANCHES, REPLAY):
        import eagle_p399 as trial

        return {trial.NAME: (trial.SOURCE_SHA256, trial.BOARD_SHA256)}
    if campaign == "p369-20261228":
        from eagle_p369 import P369

        return P369
    if campaign == "p372-20261228":
        from eagle_p372 import EXCLUDED, P372

        # Preserve the original cross-family layout quarantine.
        return {k: v for k, v in P372.items() if k.split("/")[0] not in EXCLUDED}
    if campaign == "p378-20261229":
        from eagle_blind import P378

        return P378
    if campaign in (SUPPLY_PEER, BOARD_PATHS):
        import eagle_peer_review as peer

        registered = {peer.NAME: (peer.SOURCE_SHA256, peer.BOARD_SHA256)}
        if campaign == BOARD_PATHS:
            import eagle_island_review as islands

            registered[islands.NAME] = (islands.SOURCE_SHA256, islands.BOARD_SHA256)
        return registered
    if campaign == SUPPLY_PRINT:
        import eagle_supply_alias as alias

        return {alias.NAME: (alias.SOURCE_SHA256, alias.BOARD_SHA256)}
    if campaign == POWER_DIFFERENCES:
        import eagle_supply_alias as alias
        from eagle_p383 import P383

        return {
            alias.NAME: (alias.SOURCE_SHA256, alias.BOARD_SHA256),
            PUBLISHED_NAME: P383[PUBLISHED_NAME],
        }
    if campaign in ("p383-20261229", PUBLISHED):
        from eagle_p383 import P383

        if campaign == PUBLISHED:
            return {PUBLISHED_NAME: P383[PUBLISHED_NAME]}
        return P383
    if campaign in (MULTI_SHEET, BOARD_MAP):
        from eagle_power_pages import P391

        return {MAP_NAME: P391[MAP_NAME]} if campaign == BOARD_MAP else P391
    raise ValueError("unknown campaign")


def _same_file(first, later):
    require(
        os.path.samestat(first, later)
        and first.st_mtime_ns == later.st_mtime_ns
        and first.st_size == later.st_size
        and first.st_nlink == later.st_nlink == 1,
        "changed evidence",
    )


def _read_files(root, campaign, source_hash, board_hash, publication_hash):
    """The registered pair supplies every path component, never a model."""
    for digest in (source_hash, board_hash):
        require(re.fullmatch("[a-f0-9]{64}", digest), "invalid digest")
    matches = [
        name
        for name, pair in _registered(campaign).items()
        if tuple(pair) == (source_hash, board_hash)
    ]
    require(len(matches) == 1, "unregistered pair")
    ground_sites = campaign == POWER_DIFFERENCES and matches[0] == PUBLISHED_NAME
    requires_pdf = campaign in (PUBLISHED, BOARD_MAP, SUPPLY_PRINT) or ground_sites
    require(
        requires_pdf == (publication_hash is not None),
        "publication required exactly for registered print reviews",
    )
    family, stem = matches[0].split("/")
    # Only the two registered SOM editions have space-separated filenames.
    token = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
    require(re.fullmatch(token, family), "invalid name")
    if campaign == MULTI_SHEET and family == "som-eval-board":
        require(stem in ("SOM EVAL BOARD V101", "SOM EVAL BOARD V1.1"), "invalid name")
    else:
        require(re.fullmatch(token, stem), "invalid name")
    d = root
    for component in (".cader", "runs", campaign, "holdout", "public", family):
        d /= component
        _direct(d, True)
    require(d.resolve() == d, "indirect directory")
    expected = [(stem + ".sch", source_hash), (stem + ".brd", board_hash)]
    if requires_pdf:
        if campaign == BOARD_MAP:
            import eagle_pad_site as edition

            publication = "uClouds_PCB_MAP.pdf"
        elif campaign == SUPPLY_PRINT:
            import eagle_supply_print as edition

            publication = stem + "-schematic.pdf"
        else:
            import eagle_power_publication as edition

            publication = stem + ".pdf"
        require(
            (source_hash, board_hash, publication_hash)
            == (edition.SOURCE_SHA256, edition.BOARD_SHA256, edition.PDF_SHA256),
            "wrong publication",
        )
        expected.append((publication, publication_hash))
    inputs = []
    # Bind the set before opening the first file. Detect replacement of an
    # earlier member while a later member is still being read, even if the
    # replacement has the same contents.
    originals = {d / name: _direct(d / name, False) for name, _ in expected}
    for filename, digest in expected:
        p = d / filename
        before = originals[p]
        require(0 < before.st_size <= 3 * 1024**2, "file size")
        _same_file(before, _direct(p, False))
        with p.open("rb") as stream:
            _same_file(before, os.fstat(stream.fileno()))
            raw = stream.read(before.st_size + 1)
            _same_file(before, os.fstat(stream.fileno()))
        require(len(raw) == before.st_size and sha(raw) == digest, "file changed")
        inputs.append(raw)
    for p, before in originals.items():
        _same_file(before, _direct(p, False))
    require(d.resolve() == d, "indirect directory")
    return inputs


def read_pair(root, campaign, source_hash, board_hash):
    return _read_files(root, campaign, source_hash, board_hash, None)


def review(
    root: Path,
    action: str,
    campaign: str,
    source_hash: str,
    board_hash: str,
    publication_hash: str | None = None,
):
    require(action in ("snapshot", "inspect"), "unknown command")
    files = _read_files(root, campaign, source_hash, board_hash, publication_hash)
    binding = {"schematic_sha256": source_hash, "board_sha256": board_hash}
    if publication_hash is not None:
        binding["publication_sha256"] = publication_hash
    if campaign == POWER_DIFFERENCES:
        # The same three originals also serve a narrower, earlier review.
        binding["scope"] = "ground_sites" if publication_hash else "supply_alias"
    elif campaign == SUPPLY_PRINT:
        binding["scope"] = "supply_print"
    elif campaign == SUPPLY_PEER:
        binding["scope"] = "supply_peer"
    elif campaign == BOARD_PATHS:
        import eagle_island_review as islands

        # Both files and the campaign have already been checked by _read_files.
        binding["scope"] = (
            "supply_islands" if source_hash == islands.SOURCE_SHA256 else "pad_touch"
        )
    elif campaign == BRANCHES:
        binding["scope"] = "branch_diagnosis"
    elif campaign == REPLAY:
        binding["scope"] = "six_terminal_replay"
    if action == "snapshot":
        return binding
    if campaign == REPLAY:
        # Snapshots and earlier campaigns do not require the DXF reader.
        from eagle_six_replay import inspect as inspect_replay

        return {"binding": binding, "observations": inspect_replay(*files)}
    if campaign == BRANCHES:
        from eagle_branch_review import inspect as inspect_branches

        return {"binding": binding, "observations": inspect_branches(*files)}
    if campaign == BOARD_PATHS:
        if binding["scope"] == "supply_islands":
            from eagle_island_review import inspect as review_board
        else:
            from eagle_pad_touch import inspect as review_board

        return {"binding": binding, "observations": review_board(*files)}
    if campaign == SUPPLY_PEER:
        from eagle_peer_review import inspect as inspect_peer

        return {"binding": binding, "observations": inspect_peer(*files)}
    if binding.get("scope") in ("supply_alias", "supply_print"):
        from eagle_supply_alias import inspect as inspect_alias

        result = {"binding": binding, "observations": inspect_alias(*files[:2])}
        if campaign == SUPPLY_PRINT:
            from eagle_supply_print import inspect as inspect_print

            result["supply_print"] = inspect_print(*files)
        return result
    if campaign in (MULTI_SHEET, BOARD_MAP):
        from eagle_power_pages import inspect as inspect_pages

        result = {"binding": binding, "observations": inspect_pages(*files[:2])}
        if campaign == BOARD_MAP:
            from eagle_pad_site import inspect as inspect_site

            result["pad_site"] = inspect_site(*files)
        return result
    result = {"binding": binding, "observations": inspect(*files[:2])}
    if publication_hash is not None:
        from eagle_power_publication import inspect as inspect_publication

        result["publication"] = inspect_publication(*files)
        if binding.get("scope") == "ground_sites":
            from eagle_ground_site import inspect as inspect_ground

            result["ground_sites"] = inspect_ground(*files)
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["--help"]:
        print(
            "Usage: python benchmark/eagle_power_review.py snapshot|inspect "
            "<campaign> <schematic-sha256> <board-sha256> [publication-sha256]"
        )
        print(
            "p397-20261229 requires the registered schematic and board only. "
            "Review remote supply crossings without CAD, edits or sign-off."
        )
        print(
            "p398-20261229 takes one registered schematic and board pair. "
            "Examine via-only components or unassigned pad edges. No publication, "
            "connectivity decision or write."
        )
        print(
            "p3100-20261229 rechecks three separate four-arm trials after reveal. "
            "Registered schematic and board only. No repair or electrical approval."
        )
        print(
            "p3103-20261230 replays trial 3 in memory with the corpus dependencies. "
            "Registered schematic and board only. No CAD or repair authorization."
        )
        raise SystemExit(0)
    try:
        print(json.dumps(review(Path.cwd(), *sys.argv[1:]), allow_nan=False))
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        raise SystemExit("unverified") from None
