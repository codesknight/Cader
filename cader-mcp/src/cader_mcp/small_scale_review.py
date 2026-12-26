"""Additional read-only proposals on a second raster of the same PDF page.

The caller pins both PNGs to one verified source. Pixel similarity is an extra
registration check. No source identity, text or reference answer affects rank.
"""

import hashlib
from io import BytesIO

import cv2
import numpy as np
from PIL import Image

from . import small_read, small_review
from .small_font_adapt import adapt
from .small_notes_adapt import digest


def _png(blob, expected):
    if not isinstance(blob, bytes) or hashlib.sha256(blob).hexdigest() != expected:
        raise ValueError("unbound raster")
    with Image.open(BytesIO(blob)) as image:
        if (
            image.format != "PNG"
            or image.mode != "L"
            or image.n_frames != 1
            or max(image.size) > 12000
            or image.width * image.height > 64000000
        ):
            raise ValueError("invalid grayscale snapshot")
        data = np.asarray(image)
    if np.median(data[np.ix_([0, -1], [0, -1])]) < 128:
        data = 255 - data
    return data


def _check(base, detail):
    if any(2 * x - y not in (0, 1) for x, y in zip(base.shape, detail.shape, strict=True)):
        raise ValueError("expected double scale")
    small = cv2.resize(detail, base.shape[::-1], interpolation=cv2.INTER_AREA)
    # Measure both directions so that missing or extra ink is visible on sparse sheets.
    a, b = (base < 224).astype(np.uint8), (small < 224).astype(np.uint8)
    kernel = np.ones((3, 3), np.uint8)
    for left, right in ((a, b), (b, a)):
        count = cv2.countNonZero(left)
        if not count or cv2.countNonZero(left & cv2.dilate(right, kernel)) < count * 0.94:
            raise ValueError("unaligned detail")


def _extra(rows, candidates, size, target, remaining):
    """Preserve priority order, skipping even partial overlap with a primary box."""
    w, h = size
    occupied = np.zeros((h, w), dtype=np.uint8)

    def region(row, dims):
        x, y, r, b = box = row["box"]
        a, c = dims
        if any(type(k) is not int for k in box) or not 0 <= x < r <= a or not 0 <= y < b <= c:
            raise ValueError("invalid review box")
        return occupied[y * h // c : (b * h + c - 1) // c, x * w // a : (r * w + a - 1) // a]

    for row in rows:
        region(row, size)[:] = 1
    selected = []
    for row in candidates:
        if len(selected) >= remaining:
            break
        patch = region(row, target)
        if not patch.any():
            selected.append(row.copy())
            patch[:] = 1
    return selected


def review(raw, enlarged, parent, *, packet_sha256, detail_sha256, limit=1440):
    """Retain the original queue verbatim and report new boxes in detail pixels."""
    if (
        type(limit) is not int
        or not 1 <= limit <= 1440
        or packet_sha256 != digest(parent)
        or parent["schema"] != "cader.small-text.v1"
        or parent["review_only"] is not True
        or parent["source_sha256"] != parent["pixels_sha256"]
        or parent["model_sha256"] != small_review.PINNED
        or parent["boxes"] != "pixel, xyxy, half open"
        or parent["page_origin"] != "top-left"
        or "review_attempts" not in parent
    ):
        raise ValueError("unbound parent")
    used = small_review.supplements(parent, limit)["review_attempts"]
    base = _png(raw, parent["pixels_sha256"])
    if list(base.shape[::-1]) != parent["size"]:
        raise ValueError("unbound parent size")
    detail = _png(enlarged, detail_sha256)
    _check(base, detail)
    size = list(detail.shape[::-1])
    rows = []
    if used < limit:
        clean = small_read.without_rules((detail < 224).astype(np.uint8))
        regions = list(small_read.score_rows(clean))
        ranked = small_read.select(regions, small_review.load_model(), limit)
        selected = _extra(parent["rows"], ranked, parent["size"], size, limit - used)
        if selected:
            rows = small_read.recognize(detail, clean, selected)
    adaptation = (
        adapt(detail, rows) if rows else dict(readings=[], seed_words=0, seed_glyphs=0, profiles=[])
    )
    return dict(
        schema="cader.small-detail.v1",
        review_only=True,
        delivery=False,
        packet_sha256=packet_sha256,
        detail_sha256=detail_sha256,
        base_size=parent["size"].copy(),
        size=size,
        boxes=parent["boxes"],
        page_origin=parent["page_origin"],
        prior_attempts=used,
        additional_attempts=len(rows),
        total_attempts=used + len(rows),
        rows=[dict(row, review_only=True, kind="detail_only") for row in rows],
        adaptation=adaptation,
    )
