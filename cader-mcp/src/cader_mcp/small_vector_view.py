"""Diagnostic grayscale view for overprinted CAD strokes inside a path-only PDF.

Work on a private in-memory page. Never save this variant, use it to trace
geometry, or identify a path as a text object from its pen width alone.
"""

import ctypes
import hashlib
import math
from collections import Counter

import numpy as np
import pypdfium2 as pdf
import pypdfium2.raw as lib


def _profile(objects):
    """Infer a repeating small dimension per pen, in 254 dpi page coordinates."""
    votes = Counter()
    for _, pen, long, short in objects:
        if 4 <= long < 10 and short > 0.16 * long and pen > 0:
            votes[pen, round(4 * long) / 4] += 1
    modes = {}
    for (pen, height), n in votes.most_common():
        if n >= 64 and pen >= 0.24 * height and pen not in modes:
            modes[pen] = height
    return modes


def _objects(page, sx, sy):
    count = lib.FPDFPage_CountObjects(page.raw)
    if not 64 <= count <= 100000:
        return []
    candidates = []
    steps = 0
    for j in range(count):
        obj = lib.FPDFPage_GetObject(page.raw, j)
        if not obj or lib.FPDFPageObj_GetType(obj) != lib.FPDF_PAGEOBJ_PATH:
            return []
        fill, stroke = ctypes.c_int(), ctypes.c_int()
        width = ctypes.c_float()
        matrix = lib.FS_MATRIX()
        if not (
            lib.FPDFPath_GetDrawMode(obj, ctypes.byref(fill), ctypes.byref(stroke))
            and lib.FPDFPageObj_GetStrokeWidth(obj, ctypes.byref(width))
            and lib.FPDFPageObj_GetMatrix(obj, ctypes.byref(matrix))
        ):
            raise ValueError("invalid path attributes")
        if fill.value or not stroke.value or width.value <= 0:
            continue
        # Translations drop out when taking extents. Reject scaled or skewed paths.
        if (matrix.a, matrix.b, matrix.c, matrix.d) != (1, 0, 0, 1):
            return []
        n = lib.FPDFPath_CountSegments(obj)
        steps += n
        if not 0 < n <= 50000 or steps > 1500000:
            return []
        xs = []
        ys = []
        x, y = ctypes.c_float(), ctypes.c_float()
        for i in range(n):
            seg = lib.FPDFPath_GetPathSegment(obj, i)
            if not seg or lib.FPDFPathSegment_GetType(seg) not in (
                lib.FPDF_SEGMENT_MOVETO,
                lib.FPDF_SEGMENT_LINETO,
            ):
                return []
            if not lib.FPDFPathSegment_GetPoint(seg, ctypes.byref(x), ctypes.byref(y)):
                raise ValueError("invalid point")
            if not all(math.isfinite(t) for t in (x.value, y.value, width.value)):
                raise ValueError("nonfinite path")
            xs.append(x.value)
            ys.append(y.value)
        dims = (max(xs) - min(xs)) * sx, (max(ys) - min(ys)) * sy
        candidates.append((obj, round(sx * width.value, 4), max(dims), min(dims)))
    return candidates


def render(raw, *, expected_sha256):
    """Return an OCR-only 508 dpi view, or abstain on other document profiles.

    Use in the local single-threaded PDF worker. Neither annotation appearances
    nor native text are read. Unsupported object types decline the whole page.
    """
    if (
        not isinstance(raw, bytes)
        or not 0 < len(raw) <= 32 * 1024**2
        or hashlib.sha256(raw).hexdigest() != expected_sha256
    ):
        raise ValueError("unbound PDF")
    with pdf.PdfDocument(raw) as doc:
        if len(doc) != 1:
            return None
        page = doc[0]
        try:
            w, h = page.get_size()
            left, b, r, t = page.get_bbox()
            if (
                page.get_rotation() != 0
                or not 0 < w <= 1700
                or not 0 < h <= 1700
                or abs(r - left - w) >= 1
                or abs(t - b - h) >= 1
                or math.ceil(w * 508 / 72) * math.ceil(h * 508 / 72) > 64000000
            ):
                return None
            sx, sy = math.ceil(w * 254 / 72) / w, math.ceil(h * 254 / 72) / h
            objects = _objects(page, sx, sy)
            modes = _profile(objects)
            if not modes:
                return None
            adjusted = 0
            for obj, pen, long, _ in objects:
                if pen in modes and long <= 3 * modes[pen]:
                    target = 0.15 * modes[pen] / sx
                    if not lib.FPDFPageObj_SetStrokeWidth(obj, target):
                        raise ValueError("cannot prepare stroke view")
                    adjusted += 1
            bitmap = page.render(scale=508 / 72, rotation=0, grayscale=True, draw_annots=False)
            try:
                pixels = np.asarray(bitmap.to_pil()).copy()
            finally:
                bitmap.close()
            if pixels.dtype != np.uint8 or pixels.shape != (
                math.ceil(h * 508 / 72),
                math.ceil(w * 508 / 72),
            ):
                raise ValueError("inconsistent raster dimensions")
            receipt = dict(
                source_sha256=expected_sha256,
                pixels_sha256=hashlib.sha256(pixels).hexdigest(),
                dpi=508,
                size=list(pixels.shape[::-1]),
                adjusted=adjusted,
                profiles=[dict(pen_254=pen, height_254=height) for pen, height in modes.items()],
                review_only=True,
                delivery=False,
            )
            return pixels, receipt
        finally:
            page.close()
