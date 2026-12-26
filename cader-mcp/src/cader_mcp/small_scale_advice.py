"""Summarize re-observed tiny words without copying text into a write queue."""

import unicodedata
from collections import Counter

from .small_scale_pairs import _bind, _pairs, digest


def _gray(row):
    word, score = row["grayscale"]
    if (
        not isinstance(word, str)
        or len(word) > 256
        or not all(ch.isprintable() for ch in word)
        or type(score) not in (float, int)
        or not 0 <= score <= 1
    ):
        raise ValueError("invalid gray reading")
    return unicodedata.normalize("NFC", word.strip()), score


def _reason(first, second):
    before, old_score = _gray(first)
    after, new_score = _gray(second)
    if first["rotation"] != second["rotation"]:
        return "direction_conflict"
    if not after:
        return "empty"
    if after == before:
        # Shared OCR weights can produce the same error at both scales.
        return "same_reading"
    if old_score < 0.94 and new_score >= 0.94 and new_score >= old_score + 0.05:
        return "inspect_detail"
    return "disagreement"


def advise(parent, additions, packet, *, expected_sha256, limit=1440):
    """Point human review at the two original views. No spelling is certified."""
    if (
        digest(packet) != expected_sha256
        or packet["schema"] != "cader.small-pairs.v1"
        or packet["review_only"] is not True
        or packet["delivery"] is not False
    ):
        raise ValueError("unbound comparison")
    used = _bind(parent, additions, packet["additions_sha256"], limit)
    rows = packet["rows"]
    if (
        not isinstance(rows, list)
        or any(
            type(packet[f]) is not int
            for f in ("prior_attempts", "additional_attempts", "total_attempts")
        )
        or packet["prior_attempts"] != used
        or packet["additional_attempts"] != len(rows)
        or packet["total_attempts"] != used + len(rows)
        or packet["total_attempts"] > limit
    ):
        raise ValueError("comparison outside budget")
    choices = _pairs(parent, additions, [t["observation"] for t in rows], limit - used)
    checks = []
    previous = -1
    for i, (item, (idx, j, iou)) in enumerate(zip(rows, choices, strict=True)):
        first = parent["rows"][j]
        second = item["observation"]
        if (
            idx != i
            or type(item["primary"]) is not int
            or item["primary"] != j
            or type(item["rank"]) is not int
            or not previous < item["rank"] < limit
            or type(item["iou"]) is not float
            or item["iou"] != iou
            or item["same_direction"] is not (first["rotation"] == second["rotation"])
            or item["review_only"] is not True
        ):
            raise ValueError("unbound comparison row")
        previous = item["rank"]
        checks.append(dict(primary=j, second_view=i, reason=_reason(first, second)))
    return dict(
        schema="cader.small-pair-review.v1",
        delivery=False,
        review_only=True,
        source_sha256=expected_sha256,
        total_attempts=packet["total_attempts"],
        checks=checks,
        counts=dict(Counter(q["reason"] for q in checks)),
    )
