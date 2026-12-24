"""Verify isolated table labels left over after both general writeback passes."""

from collections import Counter
from string import ascii_uppercase, digits

import cv2
import numpy as np

from . import cad_ocr
from .sheet_cell import cell
from .sheet_fonts import fit, raster, shape, similarity
from .sheet_glyph_verify import read_images
from .sheet_native import window_key
from .sheet_recovery import Candidate, through_line
from .sheet_spot_read import batched, permitted, view
from .sheet_writeback import reserve
from .sheet_writeback_extra import STYLES, _crop, _scaled, isolated_digit

MAX_WINDOWS = 96


def counters(glyph):
    """Enclosed negative spaces as relative (area, center x, center y)."""
    h, w = glyph.shape
    _, _, stats, centers = cv2.connectedComponentsWithStats(1 - np.pad(glyph, 1))
    # Label one contains the outer padding. Ignore sub-percent pinholes.
    return [
        (area / glyph.size, (x - 0.5) / w, (y - 0.5) / h)
        for (_, _, _, _, area), (x, y) in zip(stats[2:], centers[2:], strict=True)
        if area >= glyph.size * 0.01
    ]


def _contour(glyph, holes, render):
    """Bounded stroke variation for comparison only, never edit the source."""
    scores = []
    for radius in range(1 + min(4, round(glyph.shape[0] * 0.035))):
        k = radius * 2 + 1
        mask = cv2.dilate(render, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        other = counters(mask)
        if (
            len(holes) == len(other)
            and (np.abs(np.subtract(holes, other)) <= [0.08, 0.13, 0.1]).all()
        ):
            scores.append(similarity(glyph, mask))
    return max(scores, default=0.0)


def loop_digit(glyph, value):
    """Require independently stable classification and an unambiguous loop location."""
    holes = counters(glyph)
    if len(holes) not in (1, 2) or all(abs(y - 0.5) < 0.08 for _, _, y in holes):
        return
    model = cad_ocr.current()
    if model is None:
        return
    votes = model.classify([glyph, _scaled(glyph, 24), _scaled(glyph, 32), _scaled(glyph, 48)])
    if len(votes) != 4 or not all(
        vote and vote["text"] == value and vote["score"] >= 0.94 and vote["margin"] >= 0.05
        for vote in votes
    ):
        return
    if votes[0]["score"] < 0.965 or votes[0]["margin"] < 0.07:
        return
    h, w = glyph.shape
    best, alternate = 0.0, 0.0
    winner = None
    for token in digits + ascii_uppercase:
        for style in fit(glyph, token, styles=STYLES):
            score = _contour(glyph, holes, raster(style["style"], token, w, h))
            if token != value:
                alternate = max(alternate, score)
            elif score > best:
                best, winner = score, style
    if (
        winner
        and best >= max(0.85, alternate + 0.04)
        and winner["score"] >= 0.75
        and 0.58 <= winner["ink_ratio"] <= 1.5
    ):
        return winner, dict(contour=best, rival=alternate)


def parts(line):
    """Estimate isolated runs plus single narrow joins, without a transcript."""
    runs = np.flatnonzero(np.diff(np.r_[False, line.any(0), False])).reshape(-1, 2)
    height = line.shape[0]
    margin = round(height * 0.22)
    for left, right in runs:
        if right - left >= height * 0.8:
            density = line[:, left + margin : right - margin].mean(0)
            cuts = np.flatnonzero(density <= 0.08)
            if cuts.size and cuts[-1] - cuts[0] <= height * 0.08:
                split = left + margin + int(np.argmin(density))
                yield left, split
                left = split
        yield left, right


def spaced_code(line, value):
    """Require a one-to-one decomposition, including punctuation."""
    runs = list(parts(line))
    if len(runs) != len(value):
        return
    for style in fit(line, value, styles=STYLES):
        if not 0.6 <= style["ink_ratio"] <= 1.45 or style["score"] < 0.44:
            continue
        scores = []
        for (left, right), char in zip(runs, value, strict=True):
            tile = line[:, left:right]
            x, y, w, h = cv2.boundingRect(tile)
            if min(w, h) < 2 or not shape(style["style"], char):
                break
            target = raster(style["style"], char, w, h)
            scores.append(similarity(tile[y : y + h, x : x + w], target))
        if len(scores) == len(value) and min(scores) >= 0.72 and np.mean(scores) >= 0.85:
            return style, dict(weakest=min(scores), mean=round(float(np.mean(scores)), 5))


def _candidates(ink, blocked, labels, counts):
    seen = set()
    for label in sorted(labels, key=lambda t: -t["score"]):
        value = label["text"]
        if not permitted(value) or not value.isascii() or not 0.985 <= label["score"] <= 1:
            continue
        single = len(value) == 1
        x, y, r, b, angle = window_key(label)
        if single:
            if value not in digits or angle not in (0, 90, 270):
                continue
        elif (
            angle or len(value) < 3 or label["score"] < 0.995 or not any(c.isdigit() for c in value)
        ):
            continue
        r += 1
        b += 1
        if not (
            0 < x < r < ink.shape[1]
            and 0 < y < b < ink.shape[0]
            and 40 <= b - y <= 240
            and 24 <= r - x <= 1600
        ):
            continue
        if blocked[y:b, x:r].any():
            continue
        if counts["examined"] >= MAX_WINDOWS:
            counts["truncated"] += 1
            break
        counts["examined"] += 1
        region = [x, y, r, b]
        part = _crop(ink, region, single)
        if not part:
            continue
        box, glyph, separated = part
        a, c, d, e = box
        signature = tuple(box), value
        if signature in seen or e - c < 40 or blocked[c:e, a:d].any():
            continue
        seen.add(signature)
        rect = cell(ink, box)
        if not rect:
            continue
        # A complete cell contains a single inscription. A second fragment
        # could be a missing prefix, suffix or part of another annotation.
        left, top, right, bottom = rect
        body = ink[top + 1 : bottom, left + 1 : right].copy()
        body[c - top - 1 : e - top - 1, a - left - 1 : d - left - 1] = 0
        if body[2:-2, 2:-2].any():
            counts["fragment"] += 1
            continue
        if single:
            if not isolated_digit(ink, box):
                continue
            result = loop_digit(glyph, value)
        else:
            result = spaced_code(glyph, value)
        if result:
            style, why = result
            yield (
                Candidate(value, label["score"], box, glyph, 0, separated, style),
                region,
                why,
                rect,
            )


def restore(ink, used, records, targets, proposals, risk, *, reader=read_images):
    """Append corroborated rows only. Competing readings in one cell block each other."""
    blocked = reserve(used, records, targets, proposals.get("second", ()), risk)
    counts = Counter()
    labels = proposals["labels"] + proposals.get("local", [])
    jobs = list(_candidates(ink, blocked, labels, counts))
    checks = [
        batched([view(t.glyph, alternate) for t, *_ in jobs], reader) for alternate in (False, True)
    ]
    cells = Counter(rect for *_, rect in jobs)
    rows, log = [], []
    for i, (t, region, why, rect) in enumerate(jobs):
        x, y, r, b = t.box
        if cells[rect] != 1 or blocked[y:b, x:r].any():
            counts["occupied"] += 1
            continue
        if any(reads[i][0] != t.value or reads[i][1] < 0.99 for reads in checks):
            counts["reread_veto"] += 1
            continue
        row = t.row()
        left, top, right, bottom = rect
        height = b - y
        # A full code centered within a ruled cell may leave side bearings,
        # so retain its horizontal ink midpoint. Numeric cells are shorter
        # and use the standard descent estimator in the caller.
        if (
            len(t.value) >= 3
            and abs(x + r - 1 - left - right) < 0.25 * height
            and abs(y + b - 1 - top - bottom) < 0.12 * height
        ):
            row.update(align="MIDDLE", at=[(x + r - 1) / 2, -(top + bottom) / 2])
        rows.append(row)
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
                **why,
            )
        )
        counts["digit" if len(t.value) == 1 else "code"] += 1
        targets.append(t.box)
        used[y:b, x:r] |= t.glyph
        blocked[y:b, x:r] = 1
    counts["written"] = len(rows)
    return rows, dict(counts=counts, labels=log)
