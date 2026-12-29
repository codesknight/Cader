"""Bound, four-stage paper comparison for the six-terminal model.

The caller authenticates four independent runs, native ancestry, the XML
moves and font. Require vector controls even when both rasters agree. Render
only the fixed A3 sheet and a small local crop, in memory, without saving
pixels. Evidence is limited to those resolutions and the registered view.
"""

from math import dist, sqrt

import eagle_sheet_labels as labels
import eagle_sheet_marks as marks
import eagle_sheet_wires as wires
import numpy as np
import pypdfium2 as pdfium
from cader_mcp.native_dimstyle import _require
from eagle_sheet_wires import Proof

_PAGE = (0, 0, 1191, 842)
_RADIUS = 0.36  # Round cap on the 0.72 pt wire strokes.


def _viewport(tips, scale):
    _require(scale in (1, 2, 16, 32))
    if scale <= 2:
        return _PAGE
    x, y = map(round, tips[0][1])
    _require(16 <= x <= _PAGE[2] - 16 and 16 <= y <= _PAGE[3] - 16)
    return x - 16, y - 16, x + 16, y + 16


def _raster(payload, scale, box):
    left, bottom, right, top = box
    with pdfium.PdfDocument(payload) as document:
        _require(len(document) == 1)
        page = document[0]
        _require(page.get_rotation() == 0 and page.get_size() == _PAGE[2:])
        _require(tuple(page.get_mediabox()) == tuple(page.get_cropbox()) == _PAGE)
        crop = (left, bottom, _PAGE[2] - right, _PAGE[3] - top)
        bitmap = page.render(scale=scale, crop=crop, grayscale=True)
        try:
            return bitmap.to_numpy().copy()
        finally:
            bitmap.close()


def _span(x, y, pair):
    (a, b), (u, v) = pair
    _require((a == u) != (b == v))
    return np.hypot(
        x - np.clip(x, min(a, u), max(a, u)), y - np.clip(y, min(b, v), max(b, v))
    )


def _centers(j, i, box, scale):
    return box[0] + (i + 0.5) / scale, box[3] - (j + 0.5) / scale


def _interior(tips, scale, box, old, new):
    # Inspect all pixel centres in a 4 pt square, including unchanged pixels.
    # Exclude both ends, the other strokes and the surrounding ring. Erode
    # by half a pixel diagonal so the whole pixel must go white to black.
    margin = sqrt(0.5) / scale
    j, i = np.indices((4 * scale, 4 * scale)) + 14 * scale
    x, y = _centers(j, i, box, scale)
    counts = []
    for start, end in tips:
        length = dist(start, end)
        dx, dy = ((a - b) / length for a, b in zip(start, end, strict=True))
        along = (x - end[0]) * dx + (y - end[1]) * dy
        mask = (
            (along > _RADIUS + margin)
            & (along < length - _RADIUS - margin)
            & (_span(x, y, (start, end)) < _RADIUS - margin)
            & (np.hypot(x - end[0], y - end[1]) < 1.2 - 0.24 - margin)
        )
        pixels = j[mask], i[mask]
        _require(np.all(old[pixels] == 255) and np.all(new[pixels] == 0))
        counts.append(int(mask.sum()))
    _require(sum(n > 0 for n in counts) >= (4 if scale == 32 else 3))
    return counts


def _diff(images, tips, scale):
    box = _viewport(tips, scale)
    shape = ((box[3] - box[1]) * scale, (box[2] - box[0]) * scale)
    for page in images:
        _require(page.dtype == np.uint8 and page.shape == shape)
    damaged, clean, fixed, undo = images
    _require(np.array_equal(damaged, undo) and np.array_equal(fixed, clean))
    _require(np.all(damaged >= fixed))
    diff = damaged != fixed
    n = int(np.count_nonzero(diff))
    # Bound allocations before looking up coordinates on a full sheet.
    _require(0 < n <= 32 * scale * scale)
    x, y = _centers(*np.nonzero(diff), box, scale)
    least = np.minimum.reduce([_span(x, y, pair) for pair in tips])
    _require(np.all(least <= _RADIUS + sqrt(0.5) / scale + 1e-9))
    counts = _interior(tips, scale, box, damaged, fixed) if scale > 2 else []
    return {
        "dpi": 72 * scale,
        "full_page": scale <= 2,
        "changed_pixels": n,
        "exclusive_pixels_per_arm": counts,
    }


def _compare(proofs, *, moves, font, font_sha256):
    _require(all(type(p) is Proof for p in proofs))
    _require(
        len({p.native_sha256 for p in proofs})
        == len({p.pdf_sha256 for p in proofs})
        == 4
    )
    wire_report = wires.compare(*proofs, moves=moves)
    tips = wires.tips(proofs[0], proofs[2], moves=moves)
    mark_report = marks.compare(*proofs, tip=tips[0][1])
    text_reports = [
        labels.inspect(
            p.native,
            p.pdf,
            native_sha256=p.native_sha256,
            pdf_sha256=p.pdf_sha256,
            font=font,
            font_sha256=font_sha256,
        )
        for p in proofs
    ]
    _require(all(r == text_reports[0] for r in text_reports))
    samples = []
    for scale in (1, 2, 16, 32):
        box = _viewport(tips, scale)
        samples.append(_diff([_raster(p.pdf, scale, box) for p in proofs], tips, scale))
    return {
        "wires": wire_report,
        "marks": mark_report,
        "labels": text_reports[0],
        "raster": samples,
        "review_only": True,
        "write_authorized": False,
        "physical_continuity_verified": False,
        "engineering_verified": False,
        "complete_database": False,
    }


def inspect(
    damaged: Proof,
    clean: Proof,
    fixed: Proof,
    undo: Proof,
    *,
    moves: tuple,
    font: bytes,
    font_sha256: str,
) -> dict:
    """Return counts only. No raster substitutes for a missing native control."""
    try:
        return _compare(
            (damaged, clean, fixed, undo),
            moves=moves,
            font=font,
            font_sha256=font_sha256,
        )
    except Exception:  # noqa: BLE001 - suppress private renderer and source details
        raise ValueError("unverified sheet ink") from None
