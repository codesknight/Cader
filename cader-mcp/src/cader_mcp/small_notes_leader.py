"""Offline review of a possible slanted line at the left of a short label.

A genuine identifier may look like a line. Only report positions to verify,
including two unchanged, mutually matching reference crops. Never produce a
replacement reading or a writable row.
"""

import unicodedata
from itertools import combinations

from . import small_notes_adapt as adapt
from . import small_notes_han as han
from . import small_notes_review as notes
from . import small_notes_route as route
from . import small_notes_triplet as triplet


def _callout(row):
    x, y, r, b = row["interval"]
    left, top, right, bottom = row["box"]
    return (
        row["kind"] == "callout"
        and row["review_only"] is True
        and 12 <= b - y <= 28
        and 32 <= r - x <= 384
        and left < right
        and top < bottom
    )


def _target(row):
    text, score = row["grayscale"]
    other, confidence = row["binary"]
    if not _callout(row) or score < 0.80 or confidence < 0.60:
        return False
    body = text[1:]
    if (
        not triplet._LABEL.fullmatch(body)
        or not triplet._LABEL.fullmatch(other)
        or not triplet._NUMERIC.isdisjoint(body + other)
        or len(body) != len(other)
    ):
        return False
    # Numeric ambiguity is particularly sensitive. Require this very crop's
    # other reading to have already seen the entire suffix, unchanged.
    if text[0].isascii() and text[0].isdigit():
        return body == other
    return unicodedata.category(text[0]) == "Po" and notes._protected(text) == notes._protected(
        body
    )


def _independent(a, b):
    return abs(a["deskew"] - b["deskew"]) <= 2 and adapt._disjoint(a, b)


def _pool(rows):
    if len(rows) > 160:
        return {}
    anchors = [
        j
        for j, r in enumerate(rows)
        if _callout(r) and triplet._plain(r) and r["grayscale"][1] >= 0.95
    ]
    pool = {}
    for i, r in enumerate(rows):
        if not _target(r):
            continue
        body = r["grayscale"][0][1:]
        # Keep competing labels for the image check. A survivor with different
        # text is a veto even when two others appear to agree.
        options = [
            j
            for j in anchors
            if len(rows[j]["grayscale"][0]) == len(body) and _independent(r, rows[j])
        ]
        if sum(rows[j]["grayscale"][0] == body for j in options) >= 2:
            pool[i] = options
    if (
        len(pool) > 8
        or sum(map(len, pool.values())) > 64
        or any(len(v) > 12 for v in pool.values())
    ):
        return {}
    return pool


def _junction(patch):
    """Check every scanline, including three rows above the nominal text."""
    import numpy as np

    h, w = (v - 10 for v in patch.shape)
    active = patch > 114
    for bottom in range(h + 1, h + 8):
        spans = triplet._runs(active[bottom])
        corner = next((x for x, r in spans if 2 < x < 5 + 0.8 * h and r >= 5 + 0.7 * w), None)
        if corner is not None:
            break
    else:
        return None
    centers = []
    widths = []
    for row in active[2:bottom]:
        span = next(triplet._runs(row[1 : 5 + round(1.25 * h)]), None)
        if span is None:
            return None
        x, r = span
        centers.append((x + r + 1) / 2)
        widths.append(r - x)
    if min(widths) < 2 or max(widths) > h * 0.35 or max(widths) - min(widths) > 2:
        return None
    y = np.arange(2, bottom)
    slope, intercept = np.polyfit(y, centers, 1)
    if (
        not 0.15 <= slope <= 0.5
        or np.max(np.abs(centers - slope * y - intercept)) > 0.8
        or abs(slope * bottom + intercept - corner) > 0.5 * np.median(widths) + 1
    ):
        return None
    bands = list(triplet._runs(active[5:bottom, 5:-5].any(axis=0)))
    if len(bands) < 2:
        return None
    (start, end), (x, _) = bands[:2]
    if (
        start > 0.25 * h
        or x - end < 2
        or not 0.5 * h <= x <= 1.3 * h
        or end < centers[-1] - 5
        or end > centers[-1] - 5 + max(widths)
    ):
        return None
    return x


def _tile(patch, count, cut=0):
    """Use square full-width character cells for all three locations."""
    import cv2
    import numpy as np

    core = patch[5:-5, 5:-5]
    gap = max(2, min(5, round(core.shape[0] * 0.3)))
    spans = []
    for a, b in triplet._runs((core[:, cut:] > 107).mean(axis=0) > 0.32):
        if spans and a - spans[-1][1] <= gap:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    if not spans:
        return None
    x, r = max(spans, key=lambda z: z[1] - z[0])
    x += cut
    r += cut
    density = (core[:, x:r] > 128).mean(axis=1)
    active = np.flatnonzero(density > max(0.22, 0.42 * density.max()))
    if len(active) < 5:
        return None
    top, bottom = int(active[0]), int(active[-1]) + 1
    height = bottom - top
    width = r - x
    pitch = round(width / count)
    if (
        not 9 <= height <= 30
        or width < 0.55 * core.shape[1]
        or not 0.75 * height <= pitch <= 1.25 * height
        or (cut and (x - cut > 0.25 * height or core.shape[1] - r > 0.35 * height))
    ):
        return None
    y = (top + bottom - pitch) // 2
    if 3 + y < 0 or 7 + y + pitch > len(patch):
        return None
    region = patch[3 + y : 7 + y + pitch, 5 + x : 5 + r]
    levels = []
    for scale in (1.0, 0.75, 1.25):
        image = (
            region
            if scale == 1
            else cv2.resize(region, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        )
        line = cv2.resize(image, (20 * count, 25), interpolation=cv2.INTER_LINEAR)
        levels.append([line, *np.split(line, count, axis=1)])
    return width, height, levels


def _matches(a, b):
    if not a or not b:
        return False
    if any(min(x, y) < 0.75 * max(x, y) for x, y in zip(a[:2], b[:2], strict=True)):
        return False
    for first, second in zip(a[2], b[2], strict=True):
        if triplet._similarity(first[0], second[0]) < 0.80:
            return False
        pieces = [triplet._similarity(x, y) for x, y in zip(first[1:], second[1:], strict=True)]
        if min(pieces) < 0.70 or sum(pieces) / len(pieces) < 0.80:
            return False
    return True


def _compare(rows, patches):
    pool = _pool(rows)
    if not pool:
        return []
    anchors = {}
    flags = []
    for i, options in pool.items():
        row = rows[i]
        line = row["grayscale"][0]
        body = line[1:]
        cut = _junction(patches[i])
        if cut is None:
            continue
        target = _tile(patches[i], len(body), cut)
        if not target:
            continue
        linked = []
        for j in options:
            if j not in anchors:
                anchors[j] = _tile(patches[j], len(body))
            if _matches(target, anchors[j]):
                linked.append(j)
        if any(rows[j]["grayscale"][0] != body for j in linked):
            continue
        pairs = [
            (a, b)
            for a, b in combinations(linked, 2)
            if _independent(rows[a], rows[b]) and _matches(anchors[a], anchors[b])
        ]
        if len(pairs) != 1:
            continue
        first, second = pairs[0]
        flags.append(dict(index=i, at=0, first=first, second=second, protected=line[0].isdigit()))
    return flags


def _stable(rows, patches):
    """A disagreement between valid observer pairs vetoes the entire hint."""
    active = _compare(rows, patches)
    if not active:
        return []
    pool = _pool(rows)
    used = set(pool).union(*pool.values())
    variants = {i: han._views(patches[i]) for i in used}
    support = {entry["index"]: 0 for entry in active}
    conflicts = set()
    for n in range(8):
        changed = list(patches)
        for i, views in variants.items():
            changed[i] = next(views)
        seen = active if n == 0 else _compare(rows, changed)
        for entry in seen:
            i = entry["index"]
            if entry in active:
                support[i] += 1
            elif i in support:
                conflicts.add(i)
    return [
        entry
        for entry in active
        if support[entry["index"]] >= 6 and entry["index"] not in conflicts
    ]


def review(raw, packet, *, expected_sha256, packet_sha256):
    """Recheck the original image and observation binding. No additional OCR."""
    try:
        used, rows, patches = route._inputs(raw, packet, expected_sha256, packet_sha256)
        if (
            type(used) is not int
            or not 0 <= used <= 1440
            or len(rows) > 160
            or len(rows) != len(patches)
        ):
            raise ValueError("invalid leader review budget")
        for row, patch in zip(rows, patches, strict=True):
            x, y, r, b = row["interval"]
            if patch.shape != (b - y + 10, r - x + 10):
                raise ValueError("unbound leader crop")
        flags = _stable(rows, patches)
        if adapt.digest(packet) != packet_sha256:
            raise ValueError("changed leader observations")
        return dict(
            schema="cader.notes-leader.v1",
            source_sha256=expected_sha256,
            packet_sha256=packet_sha256,
            review_only=True,
            delivery=False,
            attempts=0,
            total_attempts=used,
            checked=len(rows),
            flags=flags,
            flags_sha256=adapt.digest(flags),
        )
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid leader observations") from exc
