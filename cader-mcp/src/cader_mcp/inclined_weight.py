"""Estimate per-character widths and tracking on an isolated three-glyph specimen.

The input seed is a prevalidated, bottom-attached trial with one uniform width.
No source labels, DXF, plot or credentials are read here. Verify the device and
the printed specimen order separately before computing a proposal.
"""

from copy import deepcopy
from itertools import product

import numpy as np

from .inclined_plate import _Sample
from .inclined_proof import validate_edit
from .local_proof import _counts, _score
from .sheet_spotter import isolate_rules
from .small_print_gate import compare_window
from .text_phase_fit import _calibrate, _device, _mask, _patch, _sites


def _variants(seed, local):
    width = seed["paragraph"]["runs"][0][0]
    a, b = seed["at"]
    sizes = (0.97, 0.99, 1.0, 1.02, 1.04)
    advances = (0.965, 0.9875, 1.0, 1.024, 1.05)
    weights = (
        (1, 1, 1),
        (1.055, 1.055, 1.08),
        (1.10, 1.10, 1.18),
        (1.08, 1, 1.12),
        (1.0, 1.08, 1.12),
        (1.04, 1.12, 1.18),
        (1.12, 1.04, 1.18),
        (1.075, 1.075, 1.26),
    )
    if local:
        sizes = sizes[1:]
        advances = advances[1:4]
        weights = weights[:6]
    offsets = (-0.42, 0, 0.42)
    for scale, pitch, body, dx, dy in product(sizes, advances, weights, offsets, offsets):
        runs = [
            [round(width * pitch * s / scale, 5), round(1 / s, 5) if k < 2 else 1]
            for k, s in enumerate(body)
        ]
        label = dict(
            seed,
            at=[round(a + dx, 5), round(b + dy, 5)],
            height=round(seed["height"] * scale, 5),
            paragraph=dict(seed["paragraph"], runs=runs),
        )
        if label != seed:
            yield label


def _layout(edit, size, window, dpi, points, local):
    validate_edit(edit)
    _device(size, dpi, points)
    seed = edit["label"]
    if (
        type(local) is not bool
        or seed["type"] != "MTEXT"
        or len(seed["value"]) != 3
        or len(window) != 3
        or any(type(v) not in (int, float) or v != 0 for v in window)
    ):
        raise ValueError("unmeasured weight trial")
    runs = seed["paragraph"]["runs"]
    if runs != [[runs[0][0], 1]] * 3:
        raise ValueError("nonuniform weight seed")
    width, height = size
    x, y, r, b = edit["box"]
    if not (16 < x < r < width - 16 and 16 < y < b < height - 16):
        raise ValueError("clipped weight specimen")
    xs = _sites(width, points[0], x, r - x, 27)
    ys = _sites(height, points[1], y, b - y, 28)
    spots = sorted(product(xs, ys), key=lambda p: p[0][0] + p[1][0])
    units = dpi / 25.4 * min(420 / width, 297 / height)
    labels = list(_variants(seed, local))
    cells = []
    i = 0
    for sx, sy in spots:
        if i == len(labels):
            break
        if local and (abs(sx[2]) > 0.18 * width or abs(sy[2]) > 0.45 * height):
            continue
        control = len(cells) % (32 if local else 89) == 0
        label = seed if control else labels[i]
        if not control:
            i += 1
            validate_edit(dict(edit, label=label))
        a, c = label["at"]
        sample = dict(label, at=[round(a + sx[1] / units, 7), round(c - sy[1] / units, 7)])
        cells.append(_Sample(label, sample, (x + sx[2], y + sy[2]), control))
    if i != len(labels) or cells[0].site != (x, y) or cells[0].sample != seed:
        raise ValueError("insufficient grid for weight study")
    return cells


def specimens(edit, size, *, window, dpi, points, local=False):
    """Generate a separate plate. A local plate needs its own controls and actual print."""
    return [deepcopy(q.sample) for q in _layout(edit, size, window, dpi, points, local)]


def predict(first, edit, verified, plate, *, window, dpi, points, local=False):
    """Rank against a reopened base. Do not substitute this for a real same-site reprint."""
    ink, before, _, identity = first
    size = ink.shape[::-1]
    cells = _layout(edit, size, window, dpi, points, local)
    for image in (ink, before, plate):
        _mask(image, size)
    if not identity or verified != [c.sample for c in cells]:
        raise ValueError("unverified weight specimens")
    x, y, r, b = edit["box"]
    w, h = r - x, b - y
    control = _patch(plate, (x, y), w, h)
    coef, median = _calibrate(cells, plate, control, (x, y), w, h)
    ref, old, axes = (
        _patch(image, (x, y), w, h) for image in (ink, before, ink - isolate_rules(ink))
    )
    counts = _counts(ink, before)
    initial = np.asarray(_score(counts))
    others = counts - _counts(ref, old)
    wins = []
    for j, c in enumerate(cells):
        if c.control:
            continue
        glyph = _patch(plate, c.site, w, h)
        if not glyph.any() or glyph[4:-4, 4:-4].sum() != glyph.sum():
            continue
        # Include unchanged neighbouring ink in the page contribution. A plate
        # has only the new glyph. It cannot replace the old dilation halo.
        rendered = old.copy()
        rendered[4:-4, 4:-4] = glyph[4:-4, 4:-4]
        check = compare_window(ref, old, rendered, axes, [6, 6, 6 + w, 6 + h])
        if not check["keep"]:
            continue
        delta = np.asarray(_score(others + _counts(ref, rendered))) - initial
        if min(delta) < 0:
            continue
        soft, hard = check["after"]
        penalty = float(coef @ np.abs(np.subtract(c.site, (x, y))))
        wins.append(
            dict(
                index=j,
                label=c.label,
                expected=check["after"],
                gain=delta.tolist(),
                score=hard + 0.45 * soft - penalty,
            )
        )
    return dict(
        delivery=False,
        reprint_required=True,
        eligible=len(wins),
        control_median=median,
        controls=sum(q.control for q in cells),
        proposal=max(wins, key=lambda q: q["score"], default=None),
    )
