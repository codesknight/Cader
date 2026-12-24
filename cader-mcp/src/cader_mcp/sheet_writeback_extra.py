"""Recheck unoccupied horizontal text after the main writeback is complete."""

from collections import Counter
from string import ascii_uppercase, digits

import cv2
import numpy as np

from . import cad_ocr
from .sheet_fonts import fit, raster, similarity
from .sheet_glyph_verify import read_images
from .sheet_instances import adjacent
from .sheet_native import window_key
from .sheet_recovery import Candidate, through_line
from .sheet_spot_read import batched, permitted, view
from .sheet_writeback import reserve, split

STYLES = ("CADER", "CADER_SONG")
MAX_WINDOWS = 192


def _scaled(image, height):
    h, w = image.shape
    pixels = cv2.resize(
        image * 255, (max(5, round(w * height / h)), height), interpolation=cv2.INTER_AREA
    )
    return (pixels > 80).astype(np.uint8)


def _digit(line, value, score):
    """A narrow crop is not evidence of a digit. Check a separate recognizer and its rivals."""
    model = cad_ocr.current()
    if model is None:
        return False
    # Reduce a thick stroke by one pixel at the two boundaries, without
    # changing the mask that is ultimately removed from the drawing.
    eroded = cv2.erode(np.pad(line, 1), cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3)))
    votes = model.classify([line, eroded, _scaled(line, 20), _scaled(line, 28)])
    if not all(v and v["text"] == value for v in votes):
        return False
    if not any(model.accepts(v) for v in votes):
        return False
    rivals = set(digits + ascii_uppercase) | {v["alternate"] for v in votes if v.get("alternate")}
    for other in rivals - {value}:
        options = fit(line, other, styles=STYLES)
        if options and options[0]["score"] + 0.04 > score:
            return False
    return True


def _style(glyph, value):
    """Require agreement at cap-normalized scales as well as original resolution."""
    minimum = 0.82 if len(value) == 1 else 0.54 if value.isascii() else 0.80
    options = fit(glyph, value, styles=STYLES)
    for style in options:
        if not 0.55 <= style["ink_ratio"] <= 1.45 or style["score"] < minimum:
            continue
        sample = raster(style["style"], value, glyph.shape[1], glyph.shape[0])
        grades = [similarity(_scaled(glyph, cap), _scaled(sample, cap)) for cap in (24, 32)]
        if min(grades) >= 0.63 and max(grades) >= 0.68:
            return style


def _crop(ink, region, digit):
    part = split(ink, region)
    if part or not digit:
        return part
    # A narrow numeral may occupy less than 39% of a padded OCR crop.
    # Only trim lateral whitespace, never a partial character or a wire.
    x, y, r, b = region
    dx = (r - x) // 6
    smaller = [x + dx, y, r - dx, b]
    part = split(ink, smaller)
    if part:
        (a, c, d, e), glyph, _ = part
        if x <= a < d <= r and y <= c < e <= b:
            # An unaccounted stroke could be part of a longer identifier.
            patch = ink[y:b, x:r].copy()
            patch[c - y : e - y, a - x : d - x] &= 1 - glyph
            patch[ink[y:b, x:r].all(1), :] = 0
            patch[:, ink[y:b, x:r].all(0)] = 0
            if not patch.any():
                return part


def isolated_digit(ink, target):
    """A spaced pair of digits can be two confident, but partial, OCR windows."""
    x, y, r, b = target
    height = b - y
    if x < height or r + height > ink.shape[1] or adjacent(ink, target, 0):
        return False
    return not (ink[y:b, x - height : x].any() or ink[y:b, r : r + height].any())


def _prepare(ink, protected, blocked, labels, counts):
    seen = set()
    for proposal in sorted(labels, key=lambda v: -v["score"]):
        value = proposal["text"]
        if not permitted(value) or value != value.strip() or not 0.985 <= proposal["score"] <= 1:
            continue
        digit = len(value) == 1
        x, y, r, b, turn = window_key(proposal)
        r += 1
        b += 1
        if digit:
            if value not in digits or proposal["score"] < 0.99 or turn not in (0, 90, 270):
                continue
        elif turn:
            continue
        if not (
            0 < x < r < ink.shape[1]
            and 0 < y < b < ink.shape[0]
            and 24 <= b - y <= 280
            and 24 <= r - x <= 1800
        ):
            continue
        if protected[y:b, x:r].any() or blocked[y:b, x:r].mean() > 0.1:
            continue
        if counts["examined"] >= MAX_WINDOWS:
            counts["truncated"] += 1
            break
        counts["examined"] += 1
        region = [x, y, r, b]
        part = _crop(ink, region, digit)
        if not part:
            continue
        target, glyph, separated = part
        a, c, d, e = target
        signature = tuple(target), value
        if signature in seen or blocked[c:e, a:d].any() or e - c < 24:
            continue
        seen.add(signature)
        if not value.isascii() and adjacent(ink, target, 0, wide=True):
            counts["fragment"] += 1
            continue
        style = _style(glyph, value)
        if not style:
            continue
        if digit and (not isolated_digit(ink, target) or not _digit(glyph, value, style["score"])):
            counts["unconfirmed"] += 1
            continue
        yield Candidate(value, proposal["score"], target, glyph, 0, separated, style), region


def restore(ink, used, records, targets, proposals, risk, *, reader=read_images):
    """Append only verified rows. Existing text, disagreements and device masks are immutable."""
    protected = reserve(np.zeros_like(used), records, (), proposals.get("second", ()), risk)
    blocked = reserve(used, (), targets, (), None)
    blocked |= protected
    counts = Counter()
    labels = proposals["labels"] + proposals.get("local", [])
    jobs = list(_prepare(ink, protected, blocked, labels, counts))
    checks = [batched([view(t.glyph, alt) for t, _ in jobs], reader) for alt in (False, True)]
    rows, log = [], []
    for i, (t, region) in enumerate(jobs):
        x, y, r, b = t.box
        if blocked[y:b, x:r].any() or any(
            other.value != t.value and a < r and d > x and c < b and e > y
            for other, _ in jobs
            for a, c, d, e in [other.box]
        ):
            counts["conflict"] += 1
            continue
        if any(readings[i][0] != t.value or readings[i][1] < 0.985 for readings in checks):
            counts["reread_veto"] += 1
            continue
        rows.append(t.row())
        log.append(
            dict(
                index=len(targets),
                source=region,
                score=t.confidence,
                verify=min(v[i][1] for v in checks),
                fit=t.style["score"],
                separated=t.separated,
                cross=bool(through_line(ink, region)),
                kept=int(ink[y:b, x:r].sum() - t.glyph.sum()),
            )
        )
        targets.append(t.box)
        used[y:b, x:r] |= t.glyph
        blocked[y:b, x:r] = 1
    counts["written"] = len(rows)
    return rows, dict(counts=counts, labels=log)
