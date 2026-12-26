"""Spend remaining primary-page attempts on a calibrated, thinner PDF view.

This route adds review evidence only. It does not emit drawing geometry or
modify a primary box, angle, spelling or acceptance decision.
"""

from collections import Counter

import numpy as np
import pypdfium2 as pdf

from . import small_font_adapt, small_read, small_review, small_vector_runs, small_vector_view
from .small_scale_advice import _reason
from .small_scale_pairs import _bounds, digest
from .small_scale_review import _png


def _same_page(raw, base):
    with pdf.PdfDocument(raw) as doc:
        page = doc[0]
        try:
            raster = page.render(scale=254 / 72, rotation=0, grayscale=True, draw_annots=False)
            try:
                if not np.array_equal(np.asarray(raster.to_pil()), base):
                    raise ValueError("different PDF parent raster")
            finally:
                raster.close()
        finally:
            page.close()


def _rank(parent, view, ranked, remaining):
    primary = parent["rows"]
    relative = np.asarray(view["size"] * 2) / np.asarray(parent["size"] * 2)
    boxes = _bounds(primary, parent["size"]) * relative
    areas = np.prod(boxes[:, 2:] - boxes[:, :2], axis=1)
    heights = [p["height_254"] * 2 for p in view["profiles"]]
    choices = []
    for i, q in enumerate(ranked):
        x, y, r, b = q["box"]
        w, h = (r - x, b - y) if not q["rotation"] else (b - y, r - x)
        if w < 1.5 * h or min(abs(h / height - 1) for height in heights) > 0.45:
            continue
        intersection = np.maximum(
            0, np.minimum(r, boxes[:, 2]) - np.maximum(x, boxes[:, 0])
        ) * np.maximum(0, np.minimum(b, boxes[:, 3]) - np.maximum(y, boxes[:, 1]))
        # Apply the original detector's 34% exclusion relative to the smaller box.
        overlaps = np.flatnonzero(intersection > 0.34 * np.minimum(areas, w * h))
        if len(overlaps) > 1:
            continue
        link = None
        if len(overlaps):
            j = int(overlaps[0])
            if 2 * intersection[j] < areas[j] + w * h - intersection[j]:
                continue
            old = primary[j]
            if (
                old["binary"][0] == old["grayscale"][0]
                and min(old["binary"][1], old["grayscale"][1]) >= 0.94
            ):
                continue
            link = j
        choices.append((i, link))
    visits = Counter(j for _, j in choices)
    return [(i, j) for i, j in choices if j is None or visits[j] == 1][:remaining]


def review(raw, png, parent, *, pdf_sha256, packet_sha256, limit=1440, recover_runs=False):
    """Require a pinned PDF and its exact raster. Optionally inspect fragmented runs."""
    if (
        type(recover_runs) is not bool
        or type(limit) is not int
        or not 1 <= limit <= 1440
        or digest(parent) != packet_sha256
        or parent["schema"] != "cader.small-text.v1"
        or parent["review_only"] is not True
        or parent["source_sha256"] != parent["pixels_sha256"]
        or parent["model_sha256"] != small_review.PINNED
        or parent["boxes"] != "pixel, xyxy, half open"
        or parent["page_origin"] != "top-left"
        or "review_attempts" not in parent
    ):
        raise ValueError("unbound PDF review")
    used = small_review.supplements(parent, limit)["review_attempts"]
    if used == limit:
        return None
    base = _png(png, parent["pixels_sha256"])
    if list(base.shape[::-1]) != parent["size"]:
        raise ValueError("different parent size")
    output = small_vector_view.render(raw, expected_sha256=pdf_sha256)
    if output is None:
        return None
    detail, view = output
    _same_page(raw, base)
    clean = small_read.without_rules((detail < 224).astype(np.uint8))
    features = list(small_read.score_rows(clean))
    model = small_review.load_model()
    depth = small_vector_runs.MAX_RANKED + 1 if recover_runs else limit
    ranked = small_read.select(features, model, depth)
    choices = _rank(parent, view, ranked[:limit], limit - used)
    if not choices:
        return None
    replacements = {}
    if recover_runs:
        replacements = small_vector_runs.recover(
            parent, view, features, model, ranked, choices, small_read.scores
        )
    selected = [replacements[i][0] if i in replacements else ranked[i] for i, _ in choices]
    observations = small_read.recognize(detail, clean, [q.copy() for q in selected])
    adaptation = small_font_adapt.adapt(detail, observations)
    checks = []
    for (i, j), expected, observation in zip(choices, selected, observations, strict=True):
        if observation["box"] != expected["box"]:
            raise ValueError("reordered stroke observations")
        reason = "additional" if j is None else _reason(parent["rows"][j], observation)
        checks.append(
            dict(primary=j, rank=i, reason=reason, review_only=True, observation=observation)
        )
        if i in replacements:
            checks[-1]["run"] = replacements[i][1]
    return dict(
        schema="cader.vector-review.v1",
        delivery=False,
        review_only=True,
        packet_sha256=packet_sha256,
        view=view,
        checks=checks,
        adaptation=adaptation,
        prior_attempts=used,
        additional_attempts=len(checks),
        total_attempts=used + len(checks),
    )
