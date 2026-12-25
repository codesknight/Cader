"""Store private, indexed spacing hints from an existing Agent review.

No new OCR requests, cache reads, text strings or writable candidates. The
TypeScript boundary recomputes the association with each observed window.
"""

import hashlib
import json
import re

from . import small_notes_adapt as adapt
from . import small_notes_review as notes
from . import small_notes_route as route

_MARKER = re.compile(r"^([0-9]+[.．、])( *)(\S.*)$")


def _spaces(row, before, after):
    """Only suggest changing ASCII space count after an explicit list marker."""
    if row["kind"] != "paragraph" or before == after or len(before) < 16:
        return None
    a = _MARKER.fullmatch(before)
    b = _MARKER.fullmatch(after)
    if (
        a
        and b
        and a[1] == b[1]
        and a[3] == b[3]
        and not a[3][0].isdigit()
        and len(b[2]) <= 12
        and notes._protected(before) == notes._protected(after)
    ):
        return len(b[2])
    return None


def _supported(rows):
    # Some valid review packets exceed the geometric limits of the notes
    # experiment. Leave those observations as they are.
    volume = 0
    for row in rows:
        x, y, a, b = row["interval"]
        if not 8 <= b - y <= 128 or not 2 <= a - x <= 1024:
            return False
        if any(not adapt._text(row[key][0]) for key in ("grayscale", "binary")):
            return False
        volume += (a - x + 10) * (b - y + 10)
    return volume <= 2_000_000


def evidence(image, packet, source):
    rows = [r for r in packet.get("oblique_rows", []) if r.get("kind") in ("paragraph", "callout")]
    if (
        not rows
        or "review_attempts" not in packet
        or image.stat().st_size > 64_000_000
        or not _supported(rows)
    ):
        return None
    signature = adapt.digest(packet)
    report = route.review(
        image.read_bytes(), packet, expected_sha256=source, packet_sha256=signature
    )
    attempts = packet["review_attempts"]
    if (
        report["source_sha256"] != source
        or report["packet_sha256"] != signature
        or report["delivery"] is not False
        or report["review_only"] is not True
        or report["attempts"]
        or report["additional_attempts"]
        or report["prior_attempts"]
        or report["parent_attempts"] != attempts
        or report["total_attempts"] != attempts
        or report["suggestions_sha256"] != adapt.digest(report["suggestions"])
        or signature != adapt.digest(packet)
    ):
        raise ValueError("unverified notes review")
    checks = []
    bound = []
    for i, (row, entry) in enumerate(zip(rows, report["suggestions"], strict=True)):
        gray = row["grayscale"][0]
        if (
            entry["index"] != i
            or entry["window"] != notes.window_key(packet, row)
            or entry["original"] != gray
            or entry["prior_reused"]
            or entry["views"]
            or entry["review_only"] is not True
        ):
            raise ValueError("unbound note suggestion")
        slots = _spaces(row, gray, entry["conservative"])
        conflict = entry["content_disagreement"]
        identifier = entry["identifier_disagreement"]
        checks.append(
            dict(
                index=i,
                spaces_after_marker=slots,
                content_disagreement=conflict,
                identifier_disagreement=identifier,
                review_only=True,
            )
        )
        # An integer/string tuple gives JS and Python the same byte encoding
        # without serializing floating-point deskew angles or model scores.
        bound.append(
            [
                i,
                row["kind"],
                row["frame"],
                row["interval"],
                row["box"],
                gray,
                row["binary"][0],
                slots,
                conflict,
                identifier,
            ]
        )
    raw = json.dumps([source, attempts, bound], ensure_ascii=False, separators=(",", ":")).encode(
        "utf8"
    )
    return dict(
        schema="cader.inclined-notes.v1",
        review_only=True,
        delivery=False,
        additional_attempts=0,
        checks=checks,
        bindings_sha256=hashlib.sha256(raw).hexdigest(),
    )
