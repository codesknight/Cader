"""Bind a read-only comparison to the originals in a registered cohort."""

import json
import re
import sys
from pathlib import Path

from eagle_power_contacts import inspect
from eagle_recheck import _direct
from walrus_sheet import require, sha

MULTI_SHEET = "p391-20261229"
PUBLISHED = "p390-20261229"
PUBLISHED_NAME = "TOS100-Shield/TOS100-Shield_v16"


def _registered(campaign):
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
    if campaign in ("p383-20261229", PUBLISHED):
        from eagle_p383 import P383

        if campaign == PUBLISHED:
            return {PUBLISHED_NAME: P383[PUBLISHED_NAME]}
        return P383
    if campaign == MULTI_SHEET:
        from eagle_power_pages import P391

        return P391
    raise ValueError("unknown campaign")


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
    expected = [(".sch", source_hash), (".brd", board_hash)]
    if campaign == PUBLISHED:
        from eagle_power_publication import BOARD_SHA256, PDF_SHA256, SOURCE_SHA256

        require(
            (source_hash, board_hash, publication_hash)
            == (SOURCE_SHA256, BOARD_SHA256, PDF_SHA256),
            "wrong publication",
        )
        expected.append((".pdf", publication_hash))
    else:
        require(publication_hash is None, "unexpected publication")
    inputs = []
    for suffix, digest in expected:
        p = d / (stem + suffix)
        size = _direct(p, False).st_size
        require(0 < size <= 3 * 1024**2, "file size")
        with p.open("rb") as stream:
            raw = stream.read(size + 1)
        require(len(raw) == size and sha(raw) == digest, "file changed")
        _direct(p, False)
        inputs.append(raw)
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
    require(
        (campaign == PUBLISHED) == (publication_hash is not None),
        "publication required only for P390",
    )
    files = _read_files(root, campaign, source_hash, board_hash, publication_hash)
    binding = {"schematic_sha256": source_hash, "board_sha256": board_hash}
    if publication_hash is not None:
        binding["publication_sha256"] = publication_hash
    if action == "snapshot":
        return binding
    if campaign == MULTI_SHEET:
        from eagle_power_pages import inspect as inspect_pages

        return {"binding": binding, "observations": inspect_pages(*files)}
    result = {"binding": binding, "observations": inspect(*files[:2])}
    if publication_hash is not None:
        from eagle_power_publication import inspect as inspect_publication

        result["publication"] = inspect_publication(*files)
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(review(Path.cwd(), *sys.argv[1:]), allow_nan=False))
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        raise SystemExit("unverified") from None
