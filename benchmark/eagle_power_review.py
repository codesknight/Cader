"""Bind a read-only comparison to both original files in a registered cohort."""

import json
import re
import sys
from pathlib import Path

from eagle_power_contacts import inspect
from eagle_recheck import _direct
from walrus_sheet import require, sha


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
    if campaign == "p383-20261229":
        from eagle_p383 import P383

        return P383
    raise ValueError("unknown campaign")


def read_pair(root, campaign, source_hash, board_hash):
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
    for key in (family, stem):
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", key), "invalid name")
    d = root
    for component in (".cader", "runs", campaign, "holdout", "public", family):
        d /= component
        _direct(d, True)
    require(d.resolve() == d, "indirect directory")
    pair = []
    for suffix, digest in ((".sch", source_hash), (".brd", board_hash)):
        p = d / (stem + suffix)
        size = _direct(p, False).st_size
        require(0 < size <= 3 * 1024**2, "file size")
        with p.open("rb") as stream:
            raw = stream.read(size + 1)
        require(len(raw) == size and sha(raw) == digest, "file changed")
        _direct(p, False)
        pair.append(raw)
    return pair


def review(root: Path, action: str, campaign: str, source_hash: str, board_hash: str):
    require(action in ("snapshot", "inspect"), "unknown command")
    pair = read_pair(root, campaign, source_hash, board_hash)
    binding = {"schematic_sha256": source_hash, "board_sha256": board_hash}
    if action == "snapshot":
        return binding
    return {"binding": binding, "observations": inspect(*pair)}


if __name__ == "__main__":
    try:
        print(json.dumps(review(Path.cwd(), *sys.argv[1:]), allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("unverified") from None
