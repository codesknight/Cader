"""Propose one isolated MTEXT reprint using a matched A3 device grid.

All inputs are previously verified, local receipts and masks. This module does
not invoke CAD, write a drawing or accept a printed result.
"""

from copy import deepcopy
from dataclasses import dataclass
from itertools import product
from math import ceil, sqrt

import numpy as np

from .local_proof import _counts, _score
from .sheet_fidelity import similarity
from .sheet_spotter import isolate_rules
from .small_print_gate import compare_window
from .text_atlas import bold
from .text_font_adapt import Registration
from .text_glyph_prediction import character_metrics

_POINTS = (1191, 842)
_DPI = 600
_CONTROL_INTERVAL = 106


def _device(size, dpi, points):
    """Only full-bleed landscape A3 with the observed 0.12 pt device grid."""
    w, h = size
    if (
        type(dpi) is not int
        or dpi != _DPI
        or not isinstance(points, (tuple, list))
        or tuple(points) != _POINTS
        or w < round(h * 420 / 297)
        or h < round(w * 297 / 420)
    ):
        raise ValueError("unmeasured print device or cropped page")


def _mask(image, size):
    if (
        not isinstance(image, np.ndarray)
        or image.dtype != np.uint8
        or image.shape != size[::-1]
        or image.min() != 0
        or image.max() != 1
    ):
        raise ValueError("invalid mask or resolution")


def _sites(length, points, origin, span, gap):
    # An integer plotter displacement should land within .008 of an
    # integer raster displacement. Always include the original site first.
    stride = (72 / _DPI) * length / points
    bound = ceil(length / stride)
    options = []
    for i in range(-bound, bound + 1):
        shift = round(i * stride)
        phase = abs(i * stride - shift)
        if phase < 0.008 and 16 < origin + shift < length - span - 16:
            options.append((phase, i, shift))
    sites = []
    for choice in sorted(options, key=lambda q: (q[1] != 0, q)):
        if all(abs(choice[2] - prior[2]) >= span + gap for prior in sites):
            sites.append(choice)
    return sites


def _variants(current, source, actual):
    """Share a baseline but let high-mass glyphs trade width for tracking."""
    family, size, runs, dx, dy = current["bold"]
    metrics = character_metrics(source, actual, current["label"])
    if any(not 0.5 <= v["ink"] <= 1.7 or abs(v["baseline"]) > 3 for v in metrics):
        raise ValueError("unreliable character evidence")
    weights = [float(np.clip(1 / sqrt(v["ink"]), 0.91, 1.06)) for v in metrics]
    mean = sum(weights) / len(weights)
    local = [float(np.clip(q / mean, 0.94, 1.06)) for q in weights]
    drift = np.median([v["baseline"] for v in metrics])
    cy = round(4 * np.clip(-drift * 0.45, -0.5, 0.5)) / 4
    offsets = sorted(
        product((-0.5, -0.25, 0, 0.25, 0.5), (-0.5, -0.25, 0, 0.25, 0.5, 0.75)),
        key=lambda pair: abs(pair[0]) + abs(pair[1]),
    )
    seen = set()
    # Keep the same specimen order on every replay. Uniform and character-
    # specific widths can coincide when all ink ratios are similar.
    for scales, widths, glyphs in (
        ((1, 0.98, 0.96, 1.02), (1, 0.965, 1.035), [1.0] * len(runs)),
        ((1, 0.98, 1.02), (1,), local),
    ):
        for scale, width, pitch in product(scales, widths, (1, 0.99, 1.01)):
            per = []
            for i, (advance, track) in enumerate(runs):
                stretch = width * glyphs[i]
                gap = round(track * pitch / stretch, 5) if i < len(runs) - 1 else 1.0
                per.append([round(advance * stretch / scale, 5), gap])
            for ox, oy in offsets:
                u, v = dx + ox, dy + oy + cy
                args = [family, round(size * scale, 5), per, u, v]
                tag = (args[1], tuple(map(tuple, per)), u, v)
                if tag not in seen and args != current["bold"] and max(abs(u), abs(v)) <= 3:
                    seen.add(tag)
                    yield args


@dataclass(frozen=True)
class _Cell:
    sample: dict
    args: list
    site: tuple[int, int]
    control: bool


def _layout(registration, original, current, source, actual):
    width, height = registration.size
    wx, wy, ws = registration.applied
    x, y, r, b = current["box"]
    xs = _sites(width, _POINTS[0], x, r - x, 23)
    ys = _sites(height, _POINTS[1], y, b - y, 24)
    grid = sorted(product(xs, ys), key=lambda pair: pair[0][0] + pair[1][0])
    variants = list(_variants(current, source, actual))
    interval = min(_CONTROL_INTERVAL, max(2, 1 + len(variants) // 12))
    units = _DPI / 25.4 * min(420 / width, 297 / height)
    cells = []
    for i, (sx, sy) in enumerate(grid):
        control = i % interval == 0
        if not control and not variants:
            break
        args = deepcopy(current["bold"]) if control else variants.pop()
        fitted = bold(original, *args)
        ax, ay = fitted["at"]
        u = (ax - wx + width / 2 * ws) / (1 + ws) + sx[1] / units
        v = (-ay - wy + height / 2 * ws) / (1 + ws) + sy[1] / units
        if not 0 < u < width or not 0 < v < height:
            raise ValueError("clipped specimen anchor")
        label = dict(
            fitted, at=[round(u, 7), round(-v, 7)], height=round(fitted["height"] / (1 + ws), 7)
        )
        cells.append(_Cell(label, args, (x + sx[2], y + sy[2]), control))
    if variants or sum(q.control for q in cells) < 12 or cells[0].site != (x, y):
        raise ValueError("insufficient calibration grid")
    return cells


def _patch(mask, site, w, h):
    x, y = site
    return mask[y - 6 : y + h + 6, x - 6 : x + w + 6].copy()


@dataclass(frozen=True)
class _Study:
    size: tuple[int, int]
    original: dict
    source: np.ndarray
    baseline: np.ndarray
    actual: np.ndarray
    axes: np.ndarray
    counts: np.ndarray
    cells: list[_Cell]

    def specimens(self):
        """Produce a detached planning batch, never a drawing or authorization."""
        return deepcopy([cell.sample for cell in self.cells])


def plan(first, second, original, current, *, geometry, content, registration, window, dpi, points):
    """Bind one prior print attempt to its frozen parent before planning probes.

    first and second are sheet_layout_audit.receipt tuples. Supply the parent's
    validated registration and the actual frozen window separately. Geometry
    and spelling must already be confirmed for the isolated earlier proposal.
    """
    if (
        not isinstance(registration, Registration)
        or not isinstance(window, (list, tuple))
        or any(type(v) not in (float, int) for v in window)
        or tuple(window) != registration.applied
    ):
        raise ValueError("unbound frozen window")
    size = registration.size
    _device(size, dpi, points)
    ink, old, base, identity = first
    other, actual, edit, proof = second
    for image in (ink, old, other, actual):
        _mask(image, size)
    if (
        not identity
        or proof.get("frozen") != identity
        or not np.array_equal(ink, other)
        or not isinstance(geometry, dict)
        or geometry.get("safe") is not True
        or geometry.get("issues") != []
        or type(geometry.get("added")) is not int
        or geometry.get("added") != 1
        or geometry.get("missed", 0) != 0
        or geometry.get("false", 0) != 0
        or geometry.get("line_loss") != 0
        or geometry.get("outside") != 0
        or not isinstance(content, dict)
        or content.get("state") != "supported"
        or content.get("source_ok") is not True
        or content.get("proof_ok") is not True
        or type(content.get("window")) is not int
        or content.get("window") != current["window"]
    ):
        raise ValueError("unverified prior trial")
    n = len(base["label_targets"])
    box = current["box"]
    fitted = bold(original["label"], *current["bold"])
    if (
        original["label"].get("rotation", 0) != 0
        or type(current.get("index")) is not int
        or current != dict(original, bold=current["bold"], label=fitted)
        or current["index"] != n
        or base["source"] != edit["source"]
        or edit["label_targets"] != base["label_targets"] + [box]
        or edit["entities"][:n] != base["entities"][:n]
        or edit["entities"][n] != {"rotation": 0, **fitted}
    ):
        raise ValueError("unbound or rotated label")
    if len(box) != 4 or not all(type(v) is int for v in box):
        raise ValueError("invalid cell")
    x, y, r, b = box
    w, h = r - x, b - y
    if not (
        17 <= x < r < size[0] - 16
        and 17 <= y < b < size[1] - 16
        and 7 <= h <= 150
        and len(fitted["value"]) <= w <= 150
    ):
        raise ValueError("invalid cell")
    if not all(img[y:b, x:r].any() for img in (ink, old, actual)):
        raise ValueError("missing local evidence")
    outside = old != actual
    outside[y - 2 : b + 2, x - 2 : r + 2] = False
    axes = ink - isolate_rules(ink)
    if outside.any() or (axes & old & (1 - actual)).any():
        raise ValueError("unrelated change or lost wire")
    cells = _layout(registration, original["label"], current, ink[y:b, x:r], actual[y:b, x:r])
    return _Study(
        size,
        deepcopy(original),
        *[_patch(img, (x, y), w, h) for img in (ink, old, actual, axes)],
        _counts(ink, old),
        cells,
    )


def _calibrate(cells, plate, actual, site, w, h):
    offsets = []
    scores = []
    for q in cells:
        if q.control:
            glyph = _patch(plate, q.site, w, h)
            if glyph.sum() != glyph[4:-4, 4:-4].sum():
                raise ValueError("clipped control")
            offsets.append(np.abs(np.subtract(q.site, site)))
            scores.append(similarity(actual, glyph)[1])
    if (
        len(scores) < 12
        or scores[0] < 0.99
        or min(scores) < 0.95
        or np.median(scores) < 0.97
        or np.linalg.matrix_rank(offsets) != 2
    ):
        raise ValueError("unreliable device controls")
    # Nonnegative axis penalties. Moving farther cannot earn a higher rank.
    coef = np.maximum(0, np.linalg.lstsq(offsets, 1 - np.array(scores), rcond=None)[0])
    return coef, float(np.median(scores))


def predict(study, verified, plate, *, dpi, points):
    """Rank printed specimens. The winner still needs an independent full-page reprint.

    Call only after checking the specimen DXF/DWG, batch digest and entity
    readback. The verified specimen order is part of the device calibration.
    """
    _device(study.size, dpi, points)
    _mask(plate, study.size)
    if verified != [cell.sample for cell in study.cells]:
        raise ValueError("unbound specimen order")
    src, before, actual = study.source, study.baseline, study.actual
    original = study.original
    x, y, r, b = original["box"]
    w, h = r - x, b - y
    fixed = before & actual
    fixed[6:-6, 6:-6] = 0
    coef, median = _calibrate(study.cells, plate, actual & (1 - fixed), (x, y), w, h)
    start = np.array(_score(study.counts))
    base = study.counts - _counts(src, before)
    candidates = []
    for i, q in enumerate(study.cells):
        if q.control:
            continue
        glyph = _patch(plate, q.site, w, h)
        if not glyph.any() or glyph.sum() != glyph[4:-4, 4:-4].sum():
            continue
        rendered = fixed | glyph
        local = compare_window(src, before, rendered, study.axes, [6, 6, w + 6, h + 6])
        if not local["keep"]:
            continue
        delta = np.asarray(_score(base + _counts(src, rendered))) - start
        if min(delta) < 0:
            continue
        metrics = character_metrics(src[6:-6, 6:-6], rendered[6:-6, 6:-6], original["label"])
        weakest = min(v["exact"] for v in metrics)
        if weakest < 0.58:
            continue
        mass = float(glyph.sum() / max(1, int(src[4:-4, 4:-4].sum())))
        soft, exact = local["after"]
        rank = exact + 1.2 * soft + 0.08 * weakest - 0.01 * abs(mass - 1)
        penalty = float(np.dot(coef, np.abs(np.subtract(q.site, (x, y)))))
        candidates.append(
            dict(
                index=i,
                rank=rank,
                penalty=penalty,
                expected=local["after"],
                gain=delta.tolist(),
                mass=mass,
                weakest=weakest,
            )
        )
    report = dict(
        delivery=False,
        reprint_required=True,
        control_median=median,
        penalty=coef.tolist(),
        eligible=len(candidates),
        proposal=None,
    )
    if not candidates:
        return report
    report["uncorrected"] = max(candidates, key=lambda s: s["rank"])
    # Refuse a reprint when the transfer error consumes the entire exact gain.
    prior = similarity(src[4:-4, 4:-4], before[4:-4, 4:-4])[1]
    robust = [s for s in candidates if s["expected"][1] - s["penalty"] > prior]
    if not robust:
        return report
    winner = max(robust, key=lambda s: s["rank"] - s["penalty"])
    args = deepcopy(study.cells[winner["index"]].args)
    report["selected"] = winner
    report["proposal"] = dict(deepcopy(original), bold=args, label=bold(original["label"], *args))
    return report
