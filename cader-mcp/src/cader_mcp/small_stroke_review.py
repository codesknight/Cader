"""Offline inspection of touching marks in a previously verified CAD PDF.

Only unused slots in the sealed vector review may be spent. The parent images,
labels, positions and suggestions stay immutable. The two crops share a model
and must never be counted as independent evidence for an engineering edit.
"""

import cv2
import numpy as np

from . import small_read, small_review, small_stroke_paths, small_vector_groups, small_vector_view
from .small_scale_advice import _gray
from .small_scale_pairs import _bounds, digest

MAX_WINDOWS = 256


def _budget(parent, packet, expected, limit):
    if (
        type(limit) is not int
        or not 1 <= limit <= 1440
        or digest(packet) != expected
        or digest(parent) != packet["packet_sha256"]
        or parent["schema"] != "cader.small-text.v1"
        or parent["review_only"] is not True
        or parent.get("delivery", False) is not False
        or parent["model_sha256"] != small_review.PINNED
        or parent["source_sha256"] != parent["pixels_sha256"]
        or parent["boxes"] != "pixel, xyxy, half open"
        or parent["page_origin"] != "top-left"
        or packet["schema"] != "cader.vector-review.v1"
        or packet["delivery"] is not False
        or packet["review_only"] is not True
        or type(packet["prior_attempts"]) is not int
        or packet["prior_attempts"] != small_review.supplements(parent, limit)["review_attempts"]
        or type(packet["total_attempts"]) is not int
        or packet["total_attempts"] > limit
        or packet["total_attempts"] != packet["prior_attempts"] + len(packet["checks"])
    ):
        raise ValueError("unbound stroke review")
    return min(MAX_WINDOWS, limit - packet["total_attempts"])


def _occupied(parent, packet, groups):
    size, detail = parent["size"], packet["view"]["size"]
    if (
        len(size) != 2
        or any(type(n) is not int or n <= 0 for n in size)
        or any(2 * n - m not in (0, 1) for n, m in zip(size, detail, strict=True))
    ):
        raise ValueError("invalid stroke registration")
    old = _bounds(parent["rows"], size) * (np.asarray(detail * 2) / np.asarray(size * 2))
    rows = [c["observation"] for c in packet["checks"]]
    return np.vstack((old, _bounds(rows, detail), _bounds(groups["groups"], detail)))


def _pad(crop):
    return cv2.resize(
        np.pad(crop, 2, constant_values=255), None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC
    )


def _reason(original, isolated):
    # An isolated digit may be just the numeric part of a larger designation.
    # Keep disagreements visible, even with a high-confidence second reading.
    before, _ = _gray({"grayscale": original})
    after, _ = _gray({"grayscale": isolated})
    if not after or not before:
        return "empty"
    if after == before:
        return "same_reading"
    return "disagreement"


def review(raw, parent, packet, *, expected_sha256, limit=1440):
    """Require a pinned prior result. Abstain on other profiles and exhausted budgets."""
    free = _budget(parent, packet, expected_sha256, limit)
    view = packet["view"]
    if not free or len(view["profiles"]) != 1:
        return None
    output = small_vector_view.render(raw, expected_sha256=view["source_sha256"])
    if output is None or output[1] != view:
        raise ValueError("different stroke view")
    gray = output[0]
    groups = small_vector_groups.review(gray, packet, expected_sha256=expected_sha256)
    occupied = _occupied(parent, packet, groups)
    paths = small_stroke_paths.collect(raw, view)
    profile = view["profiles"][0]
    chosen = small_stroke_paths.select(gray, paths, profile, occupied, packet["checks"], free)
    rows, source, isolated = [], [], []
    for proposal in chosen:
        crop = small_stroke_paths.isolate(gray, paths, proposal, profile["height_254"] * 2)
        if crop is None:
            continue
        x, y, r, b = proposal["box"]
        rows.append(proposal)
        source.append(_pad(gray[y:b, x:r]))
        isolated.append(_pad(crop))
    if not rows:
        return None
    checks = []
    for row, original, masked in zip(
        rows, small_read._read(source), small_read._read(isolated), strict=True
    ):
        checks.append(
            dict(
                **row,
                rotation=0,
                original=original,
                isolated=masked,
                review_only=True,
                reason=_reason(original, masked),
            )
        )
    return dict(
        schema="cader.stroke-review.v1",
        packet_sha256=expected_sha256,
        page_origin=parent["page_origin"],
        boxes=parent["boxes"],
        view=view,
        checks=checks,
        prior_attempts=packet["total_attempts"],
        additional_attempts=len(checks),
        total_attempts=packet["total_attempts"] + len(checks),
        review_only=True,
        delivery=False,
    )
