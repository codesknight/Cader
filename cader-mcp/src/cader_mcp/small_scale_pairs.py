"""Bounded second views of ambiguous tiny labels on a verified PDF page.

Only boxes, existing low-resolution evidence and the remaining window budget
can select a view. Re-observing a location at higher resolution does not make
the readings independent, verify a spelling or authorize an edit.
"""

from collections import Counter

import numpy as np

from . import small_read, small_review
from .small_notes_adapt import digest
from .small_scale_review import _check, _png


def _bounds(rows, dims):
    width, height = dims
    for row in rows:
        x, y, r, b = box = row["box"]
        if (
            any(type(n) is not int for n in box)
            or not 0 <= x < r <= width
            or not 0 <= y < b <= height
            or type(row["rotation"]) is not int
            or row["rotation"] not in (0, 90, 180, 270)
        ):
            raise ValueError("invalid proposal geometry")
    return np.asarray([q["box"] for q in rows], dtype=np.int64).reshape(-1, 4)


def _uncertain(row):
    x, y, r, b = row["box"]
    w, h = (b - y, r - x) if row["rotation"] % 180 else (r - x, b - y)
    a, b = row["binary"], row["grayscale"]
    for text, confidence in (a, b):
        if (
            not isinstance(text, str)
            or type(confidence) not in (float, int)
            or not 0 <= confidence <= 1
        ):
            raise ValueError("invalid reading")
    return 7 <= h <= 10 and 5 * w >= 9 * h and (a[0] != b[0] or min(a[1], b[1]) < 0.94)


def _pairs(parent, additions, ranked, free):
    """Require one primary neighbour and one qualifying view, before truncation."""
    w, h = parent["size"]
    a, c = additions["size"]
    # Express half-open rectangles on the exact common grid without rounding.
    primary = _bounds(parent["rows"], [w, h]) * [a, c, a, c]
    extra = _bounds(additions["rows"], [a, c])
    views = _bounds(ranked, [a, c])
    used = {tuple(row) for row in extra}
    areas = (primary[:, 2] - primary[:, 0]) * (primary[:, 3] - primary[:, 1])
    pairs = []
    for i, rect in enumerate(views):
        if tuple(rect) in used:
            continue
        x, y, r, b = rect * [w, h, w, h]
        area = (r - x) * (b - y)
        overlap = np.maximum(
            0, np.minimum(primary[:, 2], r) - np.maximum(primary[:, 0], x)
        ) * np.maximum(0, np.minimum(primary[:, 3], b) - np.maximum(primary[:, 1], y))
        indices = np.flatnonzero(overlap)
        if len(indices) != 1:
            continue
        j = int(indices[0])
        union = area + areas[j] - overlap[j]
        if 2 * overlap[j] >= union and _uncertain(parent["rows"][j]):
            pairs.append((i, j, float(overlap[j] / union)))
    visits = Counter(j for _, j, _ in pairs)
    return [pair for pair in pairs if visits[pair[1]] == 1][:free]


def _bind(parent, additions, expected, limit):
    if (
        type(limit) is not int
        or not 1 <= limit <= 1440
        or digest(additions) != expected
        or additions["packet_sha256"] != digest(parent)
        or parent["schema"] != "cader.small-text.v1"
        or additions["schema"] != "cader.small-detail.v1"
        or parent["review_only"] is not True
        or additions["review_only"] is not True
        or additions["delivery"] is not False
        or parent["source_sha256"] != parent["pixels_sha256"]
        or parent["model_sha256"] != small_review.PINNED
        or parent["size"] != additions["base_size"]
        or parent["boxes"] != "pixel, xyxy, half open"
        or parent["page_origin"] != "top-left"
        or any(parent[k] != additions[k] for k in ("boxes", "page_origin"))
        or "review_attempts" not in parent
    ):
        raise ValueError("unbound second view")
    prior = small_review.supplements(parent, limit)["review_attempts"]
    n = len(additions["rows"])
    if (
        any(
            type(additions[key]) is not int
            for key in ("prior_attempts", "additional_attempts", "total_attempts")
        )
        or additions["prior_attempts"] != prior
        or additions["additional_attempts"] != n
        or additions["total_attempts"] != prior + n
        or prior + n > limit
        or any(
            q["kind"] != "detail_only" or q["review_only"] is not True for q in additions["rows"]
        )
    ):
        raise ValueError("unbound attempt counts")
    return prior + n


def review(raw, enlarged, parent, additions, *, additions_sha256, limit=1440):
    """The caller verifies provenance and supplies an independently pinned digest."""
    used = _bind(parent, additions, additions_sha256, limit)
    base = _png(raw, parent["pixels_sha256"])
    detail = _png(enlarged, additions["detail_sha256"])
    if list(base.shape[::-1]) != parent["size"] or list(detail.shape[::-1]) != additions["size"]:
        raise ValueError("unbound image dimensions")
    _check(base, detail)
    rows = []
    if used < limit:
        clean = small_read.without_rules((detail < 224).astype(np.uint8))
        regions = list(small_read.score_rows(clean))
        ranked = small_read.select(regions, small_review.load_model(), limit)
        links = _pairs(parent, additions, ranked, limit - used)
        if links:
            selected = [ranked[i].copy() for i, _, _ in links]
            # No orientation or transcript from a previous high-resolution OCR pass.
            measured = small_read.recognize(detail, clean, selected)
            for (i, j, overlap), observation in zip(links, measured, strict=True):
                if observation["box"] != ranked[i]["box"]:
                    raise ValueError("reordered second view")
                rows.append(
                    dict(
                        primary=j,
                        rank=i,
                        iou=overlap,
                        observation=observation,
                        same_direction=parent["rows"][j]["rotation"] == observation["rotation"],
                        review_only=True,
                    )
                )
    return dict(
        schema="cader.small-pairs.v1",
        review_only=True,
        delivery=False,
        additions_sha256=additions_sha256,
        prior_attempts=used,
        additional_attempts=len(rows),
        total_attempts=used + len(rows),
        rows=rows,
    )
