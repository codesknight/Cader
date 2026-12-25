"""Characterize an inclined underline and measure bottom-attached text above it.

This profile uses registered, verified AutoCAD test prints. A prediction is only
a proposal for another isolated experiment. It cannot authorize replacement.
"""

from copy import deepcopy
from itertools import product

import cv2
import numpy as np

from .inclined_plate import _Sample
from .inclined_proof import validate_edit
from .local_proof import _counts, _score
from .sheet_spotter import isolate_rules
from .small_oblique import _spans
from .small_print_gate import compare_window
from .text_phase_fit import _calibrate, _device, _mask, _patch, _sites


def band(gray, box, angle):
    """Require two dark rows with a shared long run in deskewed coordinates.

    This only establishes visible ink. It cannot identify an electrical wire.
    Use six pixels of padding on all sides as for the specimen measurements.
    """
    x, y, r, b = box
    w, h = r - x, b - y
    if (
        gray.dtype != np.uint8
        or gray.ndim != 2
        or any(type(c) is not int for c in box)
        or type(angle) not in (float, int)
        or not 0.65 <= abs(angle) <= 4
        or not 50 <= w <= 150
        or not 14 <= h <= 30
        or x < 6
        or y < 6
        or b > gray.shape[0] - 6
        or r > gray.shape[1] - 6
    ):
        raise ValueError("invalid band window")
    crop = _patch(gray, (x, y), w, h)
    size = (w + 12, h + 12)
    mat = cv2.getRotationMatrix2D(((w + 12) / 2, (h + 12) / 2), angle, 1)
    tilted = cv2.warpAffine(crop, mat, size, borderValue=255)
    strong = tilted < 96
    support = np.zeros_like(crop)
    for j in range(6 + int(0.60 * h), 6 + h + 2):
        for left, right in _spans(strong[j] & strong[j + 1]):
            if min(6 + w, right) - max(6, left) >= max(37, w * 0.40):
                support[j : j + 2, left:right] = 1
    if cv2.connectedComponents(support)[0] != 2:
        raise ValueError("missing or ambiguous lower band")
    left, top, width, height = cv2.boundingRect(support)
    if height > max(4, 0.3 * h):
        raise ValueError("ambiguous band thickness")
    projected = cv2.warpAffine(support, mat, size, flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
    projected &= (crop < 224).astype(np.uint8)
    return dict(
        start=top - 6, depth=height, length=width, edge=left == 0 or left + width == size[0]
    ), projected


def _variants(edit):
    """Shorten the face independently of pitch and move the baseline by subpixels."""
    seed = edit["label"]
    x, y, r, b = edit["box"]
    a, c = seed["at"]
    para = seed["paragraph"]
    for height, pitch, weight, ox, rise in product(
        (0.74, 0.78, 0.82, 0.86, 0.90, 0.94, 0.98),
        (0.98, 1.0, 1.02),
        (0.96, 1.0, 1.04),
        (-0.5, 0, 0.5),
        (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0),
    ):
        if abs(a + ox - x) > 5 or abs(b + c + rise) > 6:
            continue
        runs = [
            [round(w * weight * pitch / height, 5), round(t / weight, 5) if j < 4 else 1]
            for j, (w, t) in enumerate(para["runs"])
        ]
        if any(not 0.4 <= w <= 1.6 or not 0.76 <= t <= 1.4 for w, t in runs):
            continue
        ht = round(seed["height"] * height, 5)
        if ht < 0.38 * (b - y):
            continue
        candidate = dict(
            seed,
            height=ht,
            at=[round(a + ox, 5), round(c + rise, 5)],
            paragraph=dict(para, runs=runs),
        )
        validate_edit(dict(edit, label=candidate, witness="inclined", contact=False))
        yield candidate


def _layout(edit, size, window, dpi, points):
    _device(size, dpi, points)
    if (
        edit.get("witness") != "ruled"
        or edit.get("contact") is not True
        or edit["label"]["type"] != "MTEXT"
        or len(edit["label"]["value"]) != 5
        or not all("\u3400" <= c <= "\u9fff" for c in edit["label"]["value"])
        or len(window) != 3
        or any(type(v) not in (int, float) or v != 0 for v in window)
    ):
        raise ValueError("unbound ruled plate")
    validate_edit(dict(edit, witness="inclined", contact=False))
    width, height = size
    x, y, r, b = edit["box"]
    if not (
        16 < x < r < width - 16
        and 16 < y < b < height - 16
        and 50 <= r - x <= 150
        and 14 <= b - y <= 30
    ):
        raise ValueError("unmeasured ruled plate")
    xs = _sites(width, points[0], x, r - x, 27)
    ys = _sites(height, points[1], y, b - y, 28)
    units = dpi / 25.4 * min(420 / width, 297 / height)
    options = list(_variants(edit))
    cells = []
    i = 0
    for sx, sy in sorted(product(xs, ys), key=lambda p: p[0][0] + p[1][0]):
        if i == len(options):
            break
        control = len(cells) % 47 == 0
        target = edit["label"] if control else options[i]
        if not control:
            i += 1
        a, c = target["at"]
        sample = dict(target, at=[round(a + sx[1] / units, 7), round(c - sy[1] / units, 7)])
        cells.append(_Sample(target, sample, (x + sx[2], y + sy[2]), control))
    if (
        i != len(options)
        or sum(c.control for c in cells) < 12
        or cells[0].site != (x, y)
        or cells[0].sample != edit["label"]
    ):
        raise ValueError("insufficient device controls")
    return cells


def specimens(edit, size, *, window, dpi, points):
    return [deepcopy(c.sample) for c in _layout(edit, size, window, dpi, points)]


def predict(first, gray, retained, printed, edit, verified, plate, *, window, dpi, points):
    """The first specimen plus the untouched paths must exactly reproduce the trial."""
    ink, before, _, hashes = first
    size = ink.shape[::-1]
    cells = _layout(edit, size, window, dpi, points)
    for image in (ink, before, retained, printed, plate):
        _mask(image, size)
    if not hashes or verified != [c.sample for c in cells] or not np.array_equal(gray < 224, ink):
        raise ValueError("unverified ruled specimens")
    x, y, r, b = edit["box"]
    w, h = r - x, b - y
    meta, bar = band(gray, edit["box"], edit["deskew"])
    ref, old, axes, kept, trial, control = (
        _patch(image, (x, y), w, h)
        for image in (ink, before, ink - isolate_rules(ink), retained, printed, plate)
    )
    protected = axes | bar
    diff = kept != old
    outer = diff.copy()
    outer[4:-4, 4:-4] = False
    if (
        meta["edge"]
        or not control.any()
        or not (control & protected).any()
        or not np.array_equal(kept | control, trial)
        or outer.any()
        or (diff & protected).any()
        or not diff.any()
        or (kept > old).any()
    ):
        raise ValueError("unverified same-site composite")
    coef, median = _calibrate(cells, plate, control, (x, y), w, h)
    counts = _counts(ink, before)
    initial = np.array(_score(counts))
    others = counts - _counts(ref, old)
    candidates = []
    bounded = improved = unchanged = 0
    for i, c in enumerate(cells):
        if c.control:
            continue
        glyph = _patch(plate, c.site, w, h)
        if not glyph.any() or glyph.sum() != glyph[4:-4, 4:-4].sum():
            continue
        bounded += 1
        merged = kept | glyph
        check = compare_window(ref, old, merged, protected, [6, 6, w + 6, h + 6])
        if not check["keep"]:
            continue
        gain = np.array(_score(others + _counts(ref, merged))) - initial
        if min(gain) < 0:
            continue
        improved += 1
        if (protected & (merged != old)).any():
            continue
        unchanged += 1
        if (protected & glyph).any():
            continue
        # Some non-axial ink may remain underneath a glyph. Report it separately.
        contact = int((glyph & kept).sum())
        soft, hard = check["after"]
        penalty = float(coef @ np.abs(np.subtract(c.site, (x, y))))
        candidates.append(
            dict(
                index=i,
                label=c.label,
                expected=check["after"],
                gain=gain.tolist(),
                score=hard + 0.45 * soft - penalty,
                contact=contact,
            )
        )
    return dict(
        band=meta,
        control_median=median,
        controls=sum(c.control for c in cells),
        bounded=bounded,
        improved=improved,
        unchanged=unchanged,
        eligible=len(candidates),
        proposal=max(candidates, key=lambda q: q["score"], default=None),
        delivery=False,
        reprint_required=True,
    )


def measure(gray, before, retained, solo, printed, edit, prediction):
    """After the caller verifies the drawings, reconcile three independent plots.

    Compare the isolated glyph with both protected regions, even where it would
    be invisible in an overlay. An exact union is a measurement, not release.
    """
    box = edit["box"]
    x, y, r, b = box
    w, h = r - x, b - y
    for image in (before, retained, solo, printed):
        _mask(image, gray.shape[::-1])
    meta, bar = band(gray, box, edit["deskew"])
    choice = prediction["proposal"]
    if (
        not choice
        or prediction["delivery"] is not False
        or prediction["reprint_required"] is not True
        or prediction["band"] != meta
        or choice["label"] != edit["label"]
        or edit["witness"] != "ruled"
        or edit["contact"] is not True
    ):
        raise ValueError("unbound reprint")
    validate_edit(dict(edit, witness="inclined", contact=False))
    ink = (gray < 224).astype(np.uint8)
    ref, old, kept, glyph, after, axes = (
        _patch(image, (x, y), w, h)
        for image in (ink, before, retained, solo, printed, ink - isolate_rules(ink))
    )
    protected = axes | bar
    outside = printed != before
    outside[y - 2 : b + 2, x - 2 : r + 2] = False
    scores = compare_window(ref, old, after, protected, [6, 6, w + 6, h + 6])
    if (
        meta["edge"]
        or not glyph.any()
        or not kept.any()
        or not (kept & protected).any()
        or not (kept != old).any()
        or (kept > old).any()
        or glyph.sum() != glyph[4:-4, 4:-4].sum()
        or (glyph & protected).any()
        or ((kept != old) & protected).any()
        or not np.array_equal(kept | glyph, after)
        or outside.any()
        or not scores["keep"]
    ):
        raise ValueError("unverified reprint geometry")
    return dict(
        delivery=False,
        protected_overlap=0,
        contact=int((kept & glyph).sum()),
        actual=scores["after"],
        expected=choice["expected"],
    )
