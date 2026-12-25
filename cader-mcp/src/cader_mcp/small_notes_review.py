"""Offline, read-only analysis of precomputed views of a single page of notes.

This module does not launch OCR, edit a packet, or authorize native text. Geometry
uses an upright dark-on-light image inverted to positive ink before profiling.
"""

import hashlib
import json
import math
import re
import unicodedata
from statistics import median

VIEWS = (
    "gray",
    "sharp",
    "scale2",
    "scale4",
    "thin",
    "gamma",
    "margin",
    "wide",
    "narrow",
)
_PAIRS = {"(": ")", "（": "）", "<": ">"}
_MARKS = re.compile("[()（）<>]")
_NUMBER = re.compile(r"^(\d+[.．、])\s*")


def window_key(packet, row):
    """Bind one cached view group to its source pixels, deskew geometry and original OCR."""
    fields = ("source_sha256", "pixels_sha256", "size")
    body = {k: packet[k] for k in fields}
    body["observation"] = row
    raw = json.dumps(body, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf8")).hexdigest()


def ink_profile(crop):
    """Summarize an already deskewed, unpadded 8-bit ink crop without storing its pixels."""
    if crop.ndim != 2 or str(crop.dtype) != "uint8":
        raise ValueError("expected single-channel ink")
    h, w = crop.shape
    if not 1 <= h <= 128 or not 1 <= w <= 1024:
        raise ValueError("unsupported line size")
    peaks = crop.max(axis=0).tolist()
    active = ((crop > 88).sum(axis=0) > h * 0.43).tolist()
    spans = []
    start = None
    for i, hot in enumerate([*active, False]):
        if hot and start is None:
            start = i
        elif not hot and start is not None:
            if i - start >= 2:
                spans.append([start, i])
            start = None
    return dict(
        height=h,
        width=w,
        onset=next((i for i, q in enumerate(peaks) if q > 96), None),
        spans=spans,
    )


def _checked(row, evidence, packet):
    if (
        row.get("review_only") is not True
        or row["kind"] not in ("paragraph", "callout")
        or evidence["window"] != window_key(packet, row)
    ):
        raise ValueError("unbound line evidence")
    x, y, u, v = row["interval"]
    lft, top, right, bottom = row["frame"]
    w, h = packet["size"]
    profile = evidence["profile"]
    onset = profile["onset"]
    if (
        any(type(n) is not int for n in (*row["interval"], *row["frame"]))
        or not (0 <= lft < right <= w and 0 <= top < bottom <= h)
        or not (0 <= x < u <= right - lft and 0 <= y < v <= bottom - top)
        or not (1 <= u - x <= 1024 and 1 <= v - y <= 128)
        or profile["width"] != u - x
        or profile["height"] != v - y
        or (onset is not None and (type(onset) is not int or not 0 <= onset < u - x))
    ):
        raise ValueError("invalid line geometry")
    last = -1
    for a, b in profile["spans"]:
        if type(a) is not int or type(b) is not int or not last < a <= b - 2 <= u - x - 2:
            raise ValueError("invalid column spans")
        last = b
    views = evidence["views"]
    if set(views) != set(VIEWS) or views["gray"] != row["grayscale"]:
        raise ValueError("incomplete or changed view group")
    readings = {**views, "binary": row["binary"]}
    for word, confidence in readings.values():
        if (
            not isinstance(word, str)
            or len(word) > 1024
            or type(confidence) not in (int, float)
            or not math.isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            raise ValueError("invalid cached reading")
    return readings


def _width(text):
    return sum(1 if unicodedata.east_asian_width(c) in ("W", "F") else 0.5 for c in text)


def _protected(text):
    """Preserve non-Han letters, numeric tokens, decimal separators and leading signs."""
    clean = re.sub(r"[\u3400-\u9fff]", " ", text)
    tokens = re.findall(r"[+\-±−]?\w+(?:[.,:/\-]\w+)*", clean)
    comparisons = re.findall(r"[<>=≥≤≠]+\s*(?=[+\-±−]?\d)", clean)
    return tokens, [q.strip() for q in comparisons]


def _letters(text):
    return "".join(c for c in text if c.isalnum())


def _balanced(text):
    expected = []
    for c in text:
        if c in _PAIRS:
            expected.append(_PAIRS[c])
        elif c in _PAIRS.values() and (not expected or c != expected.pop()):
            return False
    return not expected


def _brackets(text, readings):
    if _balanced(text):
        return text
    plain = _MARKS.sub("", text)
    valid = [
        (q, s)
        for s, q in readings.values()
        if q >= 0.92
        and _balanced(s)
        and _MARKS.sub("", s) == plain
        and all(s.count(c) >= text.count(c) for c in _MARKS.findall(text))
        and _protected(text) == _protected(s)
    ]
    return max(valid, default=(0, text))[1]


def _spacing(text, profile, pitch):
    """Estimate half-width spaces only after a visible list marker and a measured gap."""
    prefix = _NUMBER.match(text)
    onset = profile["onset"]
    if not prefix or not pitch or len(text) < 16 or onset is None:
        return text
    spans = profile["spans"]
    h, w = profile["height"], profile["width"]
    if len(spans) < 3:
        return text
    gaps = [
        (left - end, left, end)
        for (_, end), (left, _) in zip(spans, spans[1:], strict=False)
        if 0.75 * h < left <= min(0.32 * w, 6 * h)
    ]
    if not gaps:
        return text
    gap, start, edge = max(gaps)
    marker = prefix[1]
    if edge >= 1.2 * pitch:
        return text
    slots = round(2 * ((start - onset) / pitch - _width(marker)))
    if gap >= 1.4 * pitch and 2 <= slots <= 12:
        return marker + " " * slots + text[prefix.end() :]
    if gap < pitch and slots <= 0:
        return marker + text[prefix.end() :]
    return text


def _line(row, evidence, readings, pitch):
    original = row["grayscale"][0]
    choice = max((*VIEWS, "binary"), key=lambda name: readings[name][1])
    best, score = readings[choice]
    blocked = _protected(original) != _protected(best)
    # Transforms of one crop are correlated. Confidence alone must not replace
    # characters or turn a disagreement into a new engineering identifier.
    content = _letters(original) != _letters(best)
    selected = (
        best
        if best and not blocked and not content and score >= max(0.92, readings["gray"][1] + 0.02)
        else original
    )
    balanced = _brackets(selected, readings)
    proposed = (
        _spacing(balanced, evidence["profile"], pitch) if row["kind"] == "paragraph" else balanced
    )
    if _protected(original) != _protected(proposed):
        blocked = True
        proposed = original
    return dict(
        window=evidence["window"],
        original=original,
        best_view=choice,
        best_score=score,
        blocked_identifier=blocked,
        content_disagreement=content,
        selected=selected,
        balanced=balanced,
        proposal=proposed,
        changed=proposed != original,
        review_only=True,
    )


def review(packet, evidence):
    """Review a complete ordered set of oblique observations, using cached views only.

    Each evidence item contains window_key under "window", the corresponding ink_profile
    under "profile", and nine named [text, confidence] values under "views". Only the
    aggregate pitch is shared across lines. The caller retains all original readings.
    """
    rows = packet["oblique_rows"]
    if (
        packet.get("review_only") is not True
        or any(
            not re.fullmatch("[a-f0-9]{64}", packet[k]) for k in ("source_sha256", "pixels_sha256")
        )
        or len(packet["size"]) != 2
        or any(type(n) is not int or n <= 0 for n in packet["size"])
        or math.prod(packet["size"]) > 64_000_000
        or not len(evidence) == len(rows) <= 240
        or len({e["window"] for e in evidence}) != len(evidence)
    ):
        raise ValueError("invalid notes packet")
    checked = [_checked(z, e, packet) for z, e in zip(rows, evidence, strict=True)]
    widths = [
        e["profile"]["width"] / _width(z["grayscale"][0])
        for z, e in zip(rows, evidence, strict=True)
        if z["kind"] == "paragraph" and len(z["grayscale"][0]) > 20 and z["grayscale"][1] > 0.95
    ]
    pitch = median(widths) if len(widths) >= 3 else None
    suggestions = [
        _line(z, e, readings, pitch) for z, e, readings in zip(rows, evidence, checked, strict=True)
    ]
    return dict(
        source_sha256=packet["source_sha256"],
        pixels_sha256=packet["pixels_sha256"],
        pitch=pitch,
        calibration_lines=len(widths),
        suggestions=suggestions,
        review_only=True,
        delivery=False,
        attempts=0,
    )
