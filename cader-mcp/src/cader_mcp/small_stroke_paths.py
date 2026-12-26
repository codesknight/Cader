"""Recover short horizontal runs on a verified path-only, calibrated PDF view.

Input paths have no character codes. Repeated shapes in disjoint locations
can prioritize a crop but never confirm a character or authorize an edit.
"""

import ctypes
import math
import re
from collections import defaultdict
from dataclasses import dataclass

import cv2
import numpy as np
import pypdfium2 as pdf
import pypdfium2.raw as lib

from .small_scale_advice import _gray


@dataclass(frozen=True)
class Stroke:
    box: tuple
    points: np.ndarray
    starts: tuple

    @property
    def width(self):
        return self.box[2] - self.box[0]

    @property
    def height(self):
        return self.box[3] - self.box[1]

    @property
    def center(self):
        return (self.box[1] + self.box[3]) / 2


def _stroke(obj, pen, sx, factor, origin):
    fill, draw = ctypes.c_int(), ctypes.c_int()
    width = ctypes.c_float()
    matrix = lib.FS_MATRIX()
    if not (
        lib.FPDFPath_GetDrawMode(obj, ctypes.byref(fill), ctypes.byref(draw))
        and lib.FPDFPageObj_GetStrokeWidth(obj, ctypes.byref(width))
        and lib.FPDFPageObj_GetMatrix(obj, ctypes.byref(matrix))
    ):
        raise ValueError("invalid path geometry")
    if fill.value or not draw.value or round(sx * width.value, 4) != pen:
        return None
    count = lib.FPDFPath_CountSegments(obj)
    if not 2 <= count <= 100 or (matrix.a, matrix.b, matrix.c, matrix.d) != (1, 0, 0, 1):
        return None
    x, y = ctypes.c_float(), ctypes.c_float()
    points, starts = [], []
    for j in range(count):
        seg = lib.FPDFPath_GetPathSegment(obj, j)
        if not seg or not lib.FPDFPathSegment_GetPoint(seg, ctypes.byref(x), ctypes.byref(y)):
            raise ValueError("missing PDF path point")
        kind = lib.FPDFPathSegment_GetType(seg)
        if kind == lib.FPDF_SEGMENT_MOVETO:
            starts.append(len(points))
        elif kind != lib.FPDF_SEGMENT_LINETO or not starts:
            return None
        points.append((x.value + matrix.e, y.value + matrix.f))
        if lib.FPDFPathSegment_GetClose(seg) and points[starts[-1]] != points[-1]:
            points.append(points[starts[-1]])
    if not starts:
        return None
    xy = (np.asarray(points) - origin) * factor
    if not np.isfinite(xy).all():
        raise ValueError("invalid PDF path points")
    return Stroke(tuple(map(float, (*xy.min(axis=0), *xy.max(axis=0)))), xy, tuple(starts))


def collect(raw, view):
    """Use only after validating the exact bytes through small_vector_view.render."""
    if len(view["profiles"]) != 1:
        return {}
    pen = view["profiles"][0]["pen_254"]
    with pdf.PdfDocument(raw) as doc:
        page = doc[0]
        try:
            width, height = page.get_size()
            left, _, _, top = page.get_bbox()
            sx = math.ceil(width * 254 / 72) / width
            factor = np.asarray(view["size"]) / (width, -height)
            count = lib.FPDFPage_CountObjects(page.raw)
            if not 64 <= count <= 100_000:
                return {}
            strokes = {}
            for i in range(count):
                obj = lib.FPDFPage_GetObject(page.raw, i)
                if not obj or lib.FPDFPageObj_GetType(obj) != lib.FPDF_PAGEOBJ_PATH:
                    return {}
                item = _stroke(obj, pen, sx, factor, (left, top))
                if item is not None:
                    strokes[i] = item
                if len(strokes) > 24_000:
                    return {}
            return strokes
        finally:
            page.close()


def _examples(checks, strokes, ids, rects):
    """Prefer complete, unambiguous alphanumeric windows, one path per letter."""
    examples = defaultdict(list)
    sx, sy, rx, by = rects.T
    for index, check in enumerate(checks):
        row = check["observation"]
        text, score = _gray(row)
        word, conf = _gray({"grayscale": row["binary"]})
        if (
            row["rotation"]
            or min(score, conf) < 0.94
            or word != text
            or not re.fullmatch("[a-zA-Z0-9]{2,32}", text)
        ):
            continue
        x, y, r, b = row["box"]
        members = np.flatnonzero(
            (sx >= x - 0.15) & (sy >= y - 0.15) & (rx <= r + 0.15) & (by <= b + 0.15)
        )
        if len(members) != len(text):
            continue
        items = sorted((strokes[ids[k]] for k in members), key=lambda t: t.box[0])
        if any(t.width < 1 for t in items) or any(
            a.box[2] - b.box[0] > 1.5 for a, b in zip(items[:-1], items[1:], strict=True)
        ):
            continue
        for ch, stroke in zip(text, items, strict=True):
            key = len(stroke.points), stroke.starts
            examples[key].append((ch, index, stroke.points - stroke.points.mean(axis=0)))
    return examples


def vacant(boxes, box):
    x, y, r, b = box
    return not ((boxes[:, 0] < r) & (boxes[:, 2] > x) & (boxes[:, 1] < b) & (boxes[:, 3] > y)).any()


def _support(strokes, ids, occupied, checks, scale):
    rects = np.array([strokes[i].box for i in ids])
    examples = _examples(checks, strokes, ids, rects)
    library = {}
    for key, values in examples.items():
        # A common straight-line shape must not dominate memory or voting.
        if 2 <= len(values) <= 512:
            labels, lines, paths = zip(*values, strict=True)
            library[key] = labels, lines, np.stack(paths)
    matches = {}
    for i in ids:
        item = strokes[i]
        key = len(item.points), item.starts
        if key not in library or not vacant(occupied, item.box):
            continue
        labels, lines, paths = library[key]
        delta = (item.points - item.points.mean(axis=0)) - paths
        rmse = np.sqrt(np.mean(np.square(delta), axis=(1, 2)))
        found = np.flatnonzero(rmse < 0.065 * scale)
        support = {lines[j] for j in found}
        if len(support) < 2 or len({labels[j] for j in found}) != 1:
            continue
        # Duplicate or overlapping crops must not serve as two independent sites.
        boxes = np.array([checks[j]["observation"]["box"] for j in support])
        if (boxes[:, :2].max(axis=0) < boxes[:, 2:].min(axis=0)).all():
            continue
        matches[i] = labels[found[0]]
    return matches


def _core(item, scale):
    enclosure = (
        item.width >= 0.92 * scale and item.height >= 0.86 * scale and len(item.points) in (4, 5)
    )
    return item.width < item.height and not enclosure


def _run(strokes, anchor, core, scale):
    """Follow drawing order in both directions, stopping at borders and other lines."""
    first = strokes[anchor]
    cy = first.center
    low = high = anchor
    left, _, right, _ = first.box
    for direction in (-1, 1):
        for step in range(1, 32):
            index = anchor + direction * step
            item = strokes.get(index)
            if item is None:
                break
            x, y, r, b = item.box
            if (
                item.width >= 1.13 * scale
                or item.height >= 1.55 * scale
                or y < cy - 0.65 * scale
                or b > cy + 0.65 * scale
                or (
                    item.width >= 0.92 * scale
                    and item.height >= 0.86 * scale
                    and len(item.points) in (4, 5)
                )
                or (
                    index not in core
                    and max(item.width, item.height) > 1.06 * scale
                    and item.width >= 0.1 * scale
                )
                or max(x - right, left - r) > 0.73 * scale
                or (direction > 0 and r < right - 0.66 * scale)
                or (direction < 0 and x > left + 0.66 * scale)
                or (index in core and abs(item.center - cy) > 0.18 * scale)
            ):
                break
            left, right = min(left, x), max(right, r)
            low, high = min(low, index), max(high, index)
    return low, high


def _candidate(gray, strokes, span, core, labels, occupied, scale, pad):
    low, high = span
    anchors = [i for i in range(low, high + 1) if i in core]
    mid = float(np.median([strokes[i].center for i in anchors]))
    parts = [
        i
        for i in range(low, high + 1)
        if strokes[i].height > 0.14 * scale or abs(strokes[i].center - mid) < 0.42 * scale
    ]
    if not 1 <= len(parts) <= 24:
        return None
    rects = np.asarray([strokes[i].box for i in parts])
    lo, hi = rects[:, :2].min(axis=0), rects[:, 2:].max(axis=0)
    if hi[0] - lo[0] > 16 * scale or hi[1] - lo[1] > 1.51 * scale:
        return None
    # The target is the original pen extent, even though the read view is thinner.
    x, y, r, b = box = np.r_[np.floor(lo - pad), np.ceil(hi + pad)].astype(int).tolist()
    if (
        min(x, y) < 2
        or r >= gray.shape[1] - 2
        or b >= gray.shape[0] - 2
        or not vacant(occupied, box)
    ):
        return None
    ink = gray[y:b, x:r] < 224
    if ink.mean() < 0.045:
        return None
    edge = max(ink[:2].mean(), ink[-2:].mean())
    boundary = max((gray[y - 2 : y, x:r] < 224).mean(), (gray[b : b + 2, x:r] < 224).mean())
    neighbors = 0
    for j in (low - 1, high + 1):
        if j in strokes:
            sx, sy, rx, by = strokes[j].box
            if (
                max(sx - hi[0], lo[0] - rx) < 0.25 * scale
                and max(sy - hi[1], lo[1] - by) < 0.32 * scale
            ):
                neighbors += 1
    known = [labels[i] for i in anchors if i in labels]
    digits = bool(known) and all(ch.isdigit() for ch in known)
    if not known and not neighbors and edge < 0.05:
        return None
    priority = (
        1.7 * min(1, boundary * 4)
        + 1.2 * min(1, edge * 4)
        + 0.25 * neighbors
        + 0.7 * bool(known)
        + 0.35 * len(known) / len(anchors)
        + 0.48 * digits
        + 0.32 * (len(anchors) > 1)
    )
    return dict(
        box=box,
        parts=parts,
        priority=round(float(priority), 4),
        witnesses=len(known),
        anchors=len(anchors),
        digit_support=digits,
    )


def select(gray, strokes, profile, occupied, checks, limit):
    """Select disjoint windows from adjacent paths. No call to an OCR engine."""
    scale, pad = 2 * profile["height_254"], profile["pen_254"]
    if not 8 <= scale <= 20 or not 0 < pad <= scale * 0.5 or limit < 1:
        return []
    ids = [
        i
        for i, s in strokes.items()
        if 0.65 * scale <= s.height <= 1.55 * scale and s.width <= 1.55 * scale
    ]
    if not 1 <= len(ids) <= 12_000:
        return []
    core = {i for i in ids if _core(strokes[i], scale)}
    labels = _support(strokes, ids, occupied, checks, scale)
    if not labels:
        return []
    spans = {_run(strokes, i, core, scale) for i in core}
    candidates = []
    for span in sorted(spans):
        item = _candidate(gray, strokes, span, core, labels, occupied, scale, pad)
        if item:
            candidates.append(item)
    kept = []
    for row in sorted(candidates, key=lambda t: (-t["priority"], -len(t["parts"]), t["box"])):
        if kept and not vacant(np.asarray([t["box"] for t in kept]), row["box"]):
            continue
        kept.append(row)
        if len(kept) >= limit:
            break
    return kept


def isolate(gray, strokes, row, scale):
    """Restrict the original pixels to supported strokes, never add missing ink."""
    x, y, r, b = row["box"]
    mask = np.zeros((4 * (b - y), 4 * (r - x)), np.uint8)
    for i in row["parts"]:
        stroke = strokes[i]
        points = np.rint((stroke.points - (x + 0.5, y + 0.5)) * 4 + 1.5).astype("int32")
        for path in np.split(points, stroke.starts[1:]):
            if len(path) >= 2:
                cv2.polylines(mask, [path], False, 255, max(1, round(0.56 * scale)), cv2.LINE_AA)
    layer = cv2.resize(mask, (r - x, b - y), interpolation=cv2.INTER_AREA)
    crop = gray[y:b, x:r]
    interior = crop[layer > 128]
    if not len(interior) or (interior < 224).mean() < 0.94:
        return None
    return np.maximum(crop, 255 - layer)
