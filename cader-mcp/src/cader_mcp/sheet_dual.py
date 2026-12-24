"""Arbitrate CAD OCR on unchanged ink and a locally separated instance."""

import math

import cv2
import numpy as np

from . import cad_ocr, cad_sequence
from .sheet_instances import extract, split


def _valid(row):
    return (
        isinstance(row, dict)
        and isinstance(row.get("text"), str)
        and 0 < len(row["text"]) <= 96
        and row["text"].strip() == row["text"]
        and row["text"].isprintable()
        and type(row.get("angle")) is int
        and row["angle"] in (0, 90, 180, 270)
        and all(
            type(row.get(k)) in (float, int) and 0 <= row[k] <= 1
            for k in ("score", "mean", "margin")
        )
    )


def _same(a, b):
    return bool(a and b and a["text"] == b["text"] and a["angle"] == b["angle"])


def _single(row):
    return bool(row and len(row["text"]) == 1 and row["text"].isdigit())


def _raw_first(raw, clean, glyph):
    if not clean:
        return True
    if not raw:
        return False
    if _same(raw, clean) and raw["mean"] >= clean["mean"]:
        return True
    if _single(raw):
        # A narrow upright digit left after removing a rule is often considered
        # vertical. Do not let such a change of axis silently replace the raw read.
        h, w = glyph.shape
        if raw["angle"] % 180:
            h, w = w, h
        if w < 0.8 * h and len(clean["text"]) <= 2 and clean["angle"] % 180 != raw["angle"] % 180:
            return True
        if clean["mean"] < 0.8 and raw["mean"] >= clean["mean"]:
            return True
    return raw.get("accepted") is True and clean.get("accepted") is not True


def _characters(mask, angle):
    model = cad_ocr.current()
    if model is None:
        return None
    line = np.rot90(mask, -(angle // 90))
    boxes = split(line)
    if not 1 <= len(boxes) <= 24:
        return None
    result = cad_ocr.join(model.classify([line[y:b, x:r] for x, y, r, b in boxes]))
    if result is None:
        return None
    return dict(
        text=result["text"],
        score=result["score"],
        margin=result["margin"],
        angle=angle,
        accepted=model.accepts(result),
    )


def rapid_reader(ink):
    """Explicit local-only reader. Batch the plausible orientations of one crop."""
    from .sheet_glyph_verify import read_images

    x, y, w, h = cv2.boundingRect(ink)
    if min(w, h) < 4 or max(w, h) > 1200 or max(w, h) > 24 * min(w, h):
        return None
    turns = (0, 2) if w > h * 1.25 else (1, 3) if h > w * 1.25 else (0, 1, 2, 3)
    views = []
    for t in turns:
        mask = np.rot90(ink[y : y + h, x : x + w], -t)
        pad = max(2, round(mask.shape[0] * 0.16))
        framed = np.pad(mask, ((pad, pad), (2 * pad, 2 * pad)))
        views.append(cv2.cvtColor((1 - framed) * 255, cv2.COLOR_GRAY2BGR))
    rows = read_images(views)
    if len(rows) != len(views):
        return None
    options = [
        dict(text=text.strip(), angle=90 * t, score=float(score))
        for t, (text, score) in zip(turns, rows, strict=True)
        if isinstance(text, str) and text.strip() and math.isfinite(score) and 0 <= score <= 1
    ]
    top = max(options, key=lambda row: row["score"], default=None)
    if top:
        alt = max((v["score"] for v in options if v["text"] != top["text"]), default=0)
        return dict(top, mean=top["score"], margin=top["score"] - alt)


def _decision(raw, clean, base, route, char, rapid, crossed):
    def strong(row):
        return bool(row and row.get("accepted") is True)

    conflict = bool(raw and clean and not _same(raw, clean))
    corroborated = _same(base, char) and char["score"] >= 0.85 and char["margin"] >= 0.02
    eligible = (
        len(base["text"]) >= 2
        and strong(base)
        and corroborated
        and not crossed
        and not (conflict and strong(raw) and strong(clean))
    )
    choice = base
    reason = "corroborated" if eligible else "review"
    if conflict and not eligible:
        reason = "disagreement"
    # A different model can suggest a review candidate. A suggestion cannot
    # authorize a write and two crops from one model never count as two votes.
    if not corroborated and char and char["score"] >= 0.92 and char["margin"] >= 0.04:
        if not _single(base) and (base["score"] < 0.85 or strong(char)):
            choice, reason = char, "character"
    if rapid and not _same(base, rapid) and rapid["score"] >= 0.9:
        eligible = False
        reason = "rapid_conflict"
        if (
            rapid["score"] >= 0.96
            and rapid["margin"] >= 0.03
            and not (corroborated and strong(base))
            and not _single(base)
        ):
            choice = rapid
            reason = "rapid"
    return dict(
        text=choice["text"],
        angle=choice["angle"],
        score=choice["score"],
        margin=choice["margin"],
        route=route,
        reason=reason,
        accepted=bool(eligible and choice is base),
        crossed=crossed,
        conflict=conflict,
        raw=raw,
        separated=clean,
        character=char,
        rapid=rapid,
    )


def vote(ink, *, rapid=None, sequence=None):
    """Read a binary line in its supplied orientation, without any expected text.

    Optional callbacks take a binary image and return text, angle, score, mean
    and margin. Only a sequence callback may grant its own calibrated accepted
    flag. Pass rapid=rapid_reader explicitly to enable extra local recognition.
    """
    if (
        not isinstance(ink, np.ndarray)
        or ink.ndim != 2
        or not 0 < ink.size <= 1_000_000
        or ink.dtype.kind not in "buif"
        or not np.isfinite(ink).all()
    ):
        return None
    mask = np.ascontiguousarray(ink > 0, np.uint8)
    x, y, w, h = cv2.boundingRect(mask)
    if min(w, h) < 4 or max(w, h) > 4096 or max(w, h) > 30 * min(w, h):
        return None
    if sequence is None:
        model = cad_sequence.current()
        if model is None:
            return None

        def sequence(image):
            result = cad_sequence.infer(image, model)
            if result:
                return dict(result, accepted=cad_sequence.passes(result, model[1]))

    raw = sequence(mask)
    raw = raw if _valid(raw) else None
    clipped = mask[y : y + h, x : x + w]
    # A long internal stroke in a Chinese glyph is not a table rule. Require
    # ink at the crop boundary and an extension well outside the text bounds.
    edge = min(x, y, mask.shape[1] - x - w, mask.shape[0] - y - h)
    item = extract(mask) if edge <= 1 else None
    distinct = False
    if item and item.separated:
        a, c, r, b = item.box
        distinct = max(a - x, c - y, x + w - r, y + h - b) >= 0.2 * min(w, h)
    clean = sequence(item.glyph) if distinct else None
    clean = clean if _valid(clean) else None
    if not raw and not clean:
        return None
    if _raw_first(raw, clean, item.glyph if item else None):
        base, route, glyph = raw, "raw", clipped
    else:
        base, route, glyph = clean, "separated", item.glyph
    char = _characters(glyph, base["angle"])
    extra = None
    if rapid is not None and (
        not _same(base, char) or not base.get("accepted") or raw and clean and not _same(raw, clean)
    ):
        extra = rapid(glyph)
        extra = extra if _valid(extra) else None
    crossed = bool(distinct and item.crossed)
    return _decision(raw, clean, base, route, char, extra, crossed)
