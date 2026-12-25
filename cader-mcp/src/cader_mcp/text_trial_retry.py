"""Identify isolated text additions worth a fresh, independent print.

A rejected sheet stays rejected. No file is written, no OCR suggestion can
introduce a new edit, and a retry must start from the original frozen parent.
"""

import hashlib
import json

import cv2
import numpy as np

from .frozen_render import _bound, verdict
from .local_proof import measure
from .sheet_benchmark import load_gray
from .sheet_layout_audit import receipt
from .small_replay import read
from .small_review import PINNED
from .text_trial_content import inspect


def _attributed(before, after, entries, rows):
    """Can all external differences be localized to the halo of a rejected cell?"""
    residual = before != after
    for entry, row in zip(entries, rows, strict=True):
        x, y, r, b = entry["box"]
        pad = 6 if row["spill"] else 2
        residual[max(0, y - pad) : b + pad, max(0, x - pad) : r + pad] = False
    return not residual.any()


def decide(local, checks, entries, content, *, localized=False):
    """Require independent spelling support and positive marginal ink scores."""
    seen = set()
    allowed = []
    blocked = []
    for entry, row, vote in zip(entries, local["rows"], content, strict=True):
        key = entry["window"]
        if (
            type(key) is not int
            or key < 0
            or key in seen
            or row["window"] != key
            or vote["window"] != key
            or row["index"] != entry["index"]
        ):
            raise ValueError("unbound reprint vote")
        seen.add(key)
        if (
            vote["state"] == "supported"
            and vote["source_ok"] is True
            and vote["proof_ok"] is True
            and row["keep"]
            and row.get("propose")
            and not row.get("lost")
            and not row["spill"]
        ):
            allowed.append(key)
        else:
            blocked.append(key)
    if not seen or len(seen) != checks["added"]:
        raise ValueError("unbound reprint count")
    verified = checks["safe"] is True and not checks["issues"] and not local["existing_changes"]
    complete = verified and not blocked and verdict(local, checks)["print_pass"]
    # A spill on a rejected cell may justify *testing* a different subset,
    # never reusing this proof. A non-local change with no identified source
    # or a changed parent blocks even the suggestion.
    attributed = (
        not local["outside"]
        or localized
        and any(row["spill"] and row["window"] in blocked for row in local["rows"])
    )
    retry = sorted(allowed) if verified and attributed and blocked else []
    return dict(content=content, local=local, joint_pass=complete, retry=retry, delivery=False)


def _bytes(file, expected):
    data = file.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("changed reprint evidence")
    return data


def review(baseline, experiment, reopened, observations, item):
    """Recheck the parent, splice, receipts, pixels and window IDs without ground truth."""
    gray = load_gray(baseline / "inputs", item)
    key = item["id"]
    native = reopened / "final/acceptance" / key / "native"
    if _bound(baseline, experiment, item) != read(native / "frozen.json"):
        raise ValueError("unbound layout")
    before = receipt(baseline, key)
    after = receipt(reopened, key)
    if after[3].get("frozen") != before[3]:
        raise ValueError("changed parent")
    stats = measure(before, after, experiment, item)
    checks = read(experiment / (key + ".verified.json"))
    packet = json.loads(_bytes(observations / (key + ".json"), stats["observations"]))
    entries = read(experiment / (key + ".text.json"))["recovery"]["coexist"]["accepted"]
    rows = packet["rows"]
    if (
        packet["source"] != item
        or packet["model"] != PINNED
        or not isinstance(rows, list)
        or len(rows) > 2400
        or any(type(e["window"]) is not int or not 0 <= e["window"] < len(rows) for e in entries)
    ):
        raise ValueError("invalid trial observations")
    proof = cv2.imdecode(
        np.frombuffer(_bytes(native / "proof.png", after[3]["proof"]), np.uint8), 0
    )
    if proof is None or not np.array_equal(proof < 224, after[1]):
        raise ValueError("changed print")
    content = inspect(gray, entries, rows, proof=proof)
    localized = _attributed(before[1], after[1], entries, stats["rows"])
    return decide(stats, checks, entries, content, localized=localized)
