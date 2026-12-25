"""Context checks for independent fragments returned by small_tile_lines.detect.

Only horizontal, disjoint, review-only hypotheses from a single tile belong in
a call. Report evidence by row index, without joining, dropping, or promoting
any reading. Absence of a hint does not establish that a string is correct.
"""

import re
import unicodedata
from dataclasses import dataclass

_HAN = re.compile(r"[\u3400-\u9fff\U00020000-\U0002fa1f]")
_NUMBER_END = re.compile(r"\d[.,]?\Z")
_NUMBER_START = re.compile(r"[.,]?\d")
_MARK = r"\(?\d{1,4}[.,、。:)]"
_MARKER = re.compile(_MARK)
_INITIAL = re.compile(r"\(?[a-zA-Z][.,、。:)]")
_JOINED = re.compile(_MARK + _HAN.pattern)


@dataclass(frozen=True, slots=True)
class ReviewHint:
    """Inspect source rows[index] together with rows[peer] for the given reason."""

    index: int
    peer: int
    reason: str


@dataclass(frozen=True, slots=True)
class _Line:
    left: int
    top: int
    right: int
    bottom: int
    text: str
    orphan: bool

    @property
    def height(self):
        return self.bottom - self.top


def _line(row: dict) -> _Line:
    if not isinstance(row, dict):
        raise ValueError("invalid tile row")
    box = row.get("box")
    reading = row.get("grayscale")
    if (
        row.get("review_only") is not True
        or row.get("kind") not in ("tile_line", "tile_line_orphan")
        or type(row.get("rotation")) is not int
        or row["rotation"] != 0
        or not isinstance(box, list)
        or len(box) != 4
        or not all(type(v) is int for v in box)
        or not 0 <= box[0] < box[2] <= 2048
        or not 0 <= box[1] < box[3] <= 2048
        or not isinstance(reading, list)
        or len(reading) != 2
        or not isinstance(reading[0], str)
        or len(reading[0]) > 2048
        or type(reading[1]) not in (int, float)
        or not 0 <= reading[1] <= 1
    ):
        raise ValueError("expected horizontal review-only tile observation")
    # Normalization is only for boundary classification. Retain the exact input.
    text = "".join(unicodedata.normalize("NFKC", reading[0]).split())
    return _Line(*box, text, row["kind"] == "tile_line_orphan")


def _boundary(a: _Line, b: _Line) -> str | None:
    """Read a single left-to-right boundary in units of local ink height."""
    left, right = a.text, b.text
    if not left or not right:
        return None
    gap = (b.left - a.right) / max(a.height, b.height)
    # Test decimals before protecting a standalone number or list marker.
    if _NUMBER_END.search(left) and _NUMBER_START.match(right):
        decimal = left[-1] in ".," or right[0] in ".,"
        if gap <= (0.40 if decimal else 0.20):
            return "number_boundary"
    if not (_HAN.search(left) and _HAN.search(right)):
        return None
    if left[-1] in ",、。;:!?":
        return "punctuation_boundary"
    if gap <= 0.40:
        return "tight_phrase"
    return "near_phrase"


def _same_band(a: _Line, b: _Line) -> bool:
    h = max(a.height, b.height)
    return (
        min(a.height, b.height) >= 0.55 * h
        and abs(a.bottom - b.bottom) <= 0.35 * h
        and min(a.bottom, b.bottom) - max(a.top, b.top) >= 0.5 * h
    )


def _marker_hint(i: int, a: _Line, markers: list[tuple[int, _Line]]) -> ReviewHint | None:
    if _INITIAL.fullmatch(a.text):
        reason = "marker_class"
    elif _JOINED.match(a.text):
        reason = "joined_marker"
    else:
        return None
    # A separate numbered marker in another band, at the same column start,
    # is evidence for checking a possible letter substitution or fused prefix.
    peers = (
        (abs(b.top - a.top), j)
        for j, b in markers
        if (b.top >= a.bottom or a.top >= b.bottom)
        and min(a.height, b.height) >= 0.55 * max(a.height, b.height)
        and abs(a.left - b.left) <= 0.2 * max(a.height, b.height)
    )
    closest = min(peers, default=None)
    if closest is not None:
        return ReviewHint(i, closest[1], reason)
    return None


def review(rows: list[dict]) -> list[ReviewHint]:
    """Return hints for supplementary rows. Multiple hints can share an index.

    A peer may be a primary row, but only a tile_line_orphan is ever marked.
    The caller retains the full original list. No OCR, image, or truth is read.
    """
    if not isinstance(rows, list) or len(rows) > 500:
        raise ValueError("expected at most 500 observations for a single tile")
    lines = [_line(row) for row in rows]
    markers = [(i, a) for i, a in enumerate(lines) if _MARKER.fullmatch(a.text)]
    hints = []
    for i, a in enumerate(lines):
        # Use only the closest compatible neighbour on either side. A marker
        # or number between two Chinese runs must interrupt a continuation.
        nearest = {}
        for j, b in enumerate(lines):
            if j == i or a.bottom <= b.top or b.bottom <= a.top:
                continue
            if a.left < b.right and b.left < a.right:
                raise ValueError("overlapping tile observations")
            if not a.orphan or not _same_band(a, b):
                continue
            before = b.right <= a.left
            gap = a.left - b.right if before else b.left - a.right
            if gap <= 0.75 * max(a.height, b.height):
                key = (gap, abs(a.bottom - b.bottom), j)
                if before not in nearest or key < nearest[before]:
                    nearest[before] = key
        if not a.orphan:
            continue
        for before in (True, False):
            if before in nearest:
                j = nearest[before][2]
                b = lines[j]
                reason = _boundary(b, a) if before else _boundary(a, b)
                if reason:
                    hints.append(ReviewHint(i, j, reason))
        marker = _marker_hint(i, a, markers)
        if marker:
            hints.append(marker)
    return hints
