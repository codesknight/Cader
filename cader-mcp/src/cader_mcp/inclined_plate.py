"""Measure small inclined TEXT on the same printer grid as a successful private trial.

This local predictor never sends a batch, executes an edit, or promotes an edit.
The caller supplies a verified frozen trial and a separate verified specimen plot.
"""

from dataclasses import dataclass
from itertools import product

import numpy as np

from .inclined_proof import validate_edit
from .local_proof import _counts, _score
from .sheet_spotter import isolate_rules
from .small_print_gate import compare_window
from .text_phase_fit import _calibrate, _device, _mask, _patch, _sites


@dataclass(frozen=True)
class _Sample:
    label: dict
    sample: dict
    site: tuple[int, int]
    control: bool


def _layout(edit, size, window, dpi, points):
    validate_edit(edit)
    if edit["label"]["type"] != "TEXT":
        raise ValueError("uniform width grid requires TEXT")
    _device(size, dpi, points)
    # For a shifted/scaled plot the printer phase must first be remeasured.
    if len(window) != 3 or any(type(v) not in (int, float) or v != 0 for v in window):
        raise ValueError("unmeasured print window")
    width, height = size
    x, y, r, b = edit["box"]
    if not (16 < x < r < width - 16 and 16 < y < b < height - 16):
        raise ValueError("clipped specimen")
    old = edit["label"]
    px, py = old["at"]
    xs = _sites(width, points[0], x, r - x, 19)
    ys = _sites(height, points[1], y, b - y, 22)
    grid = sorted(product(xs, ys), key=lambda p: p[0][0] + p[1][0])
    sizes = (0.94, 0.955, 0.97, 0.985, 1, 1.015, 1.03)
    advances = (0.97, 0.98, 0.99, 1, 1.01, 1.02, 1.03)
    positions = (-0.6, -0.3, 0, 0.3, 0.6, 0.9)
    options = sorted(
        product(sizes, advances, positions, positions), key=lambda p: abs(p[0] - 1) + abs(p[1] - 1)
    )
    units = dpi / 25.4 * min(420 / width, 297 / height)
    cells = []
    next_variant = 0
    for j, (sx, sy) in enumerate(grid):
        if next_variant == len(options):
            break
        control = j % 73 == 0
        if control:
            target = old
        else:
            scale, stretch, dx, dy = options[next_variant]
            next_variant += 1
            target = dict(
                old,
                height=round(old["height"] * scale, 5),
                factor=round(old["factor"] * stretch / scale, 5),
                at=[round(px + dx, 5), round(py + dy, 5)],
            )
            validate_edit(dict(edit, label=target))
        u, v = target["at"]
        sample = dict(target, at=[round(u + sx[1] / units, 7), round(v - sy[1] / units, 7)])
        cells.append(_Sample(target, sample, (x + sx[2], y + sy[2]), control))
    if next_variant != len(options) or cells[0].site != (x, y) or cells[0].sample != old:
        raise ValueError("insufficient measured grid or unsupported precision")
    return cells


def specimens(edit, size, *, window, dpi, points):
    """Return a detached series of proposals including controls in known positions."""
    return [q.sample for q in _layout(edit, size, window, dpi, points)]


def predict(first, second, edit, verified, plate, *, decision, reading, window, dpi, points):
    """Refine one passing print. The returned label still needs full-page validation."""
    ink, before, original, initial = first
    other, actual, after, record = second
    size = ink.shape[::-1]
    cells = _layout(edit, size, window, dpi, points)
    for img in (ink, before, other, actual, plate):
        _mask(img, size)
    n = len(original["label_targets"])
    local = decision["local"]
    if (
        not initial
        or record.get("frozen") != initial
        or not np.array_equal(ink, other)
        or original["source"] != after["source"]
        or edit.get("index") != n
        or after["entities"][:n] != original["entities"][:n]
        or after["entities"][n] != edit["label"]
        or after["label_targets"] != original["label_targets"] + [edit["box"]]
        or decision["print_pass"] is not True
        or decision["delivery"] is not False
        or decision["reprint"] != [edit["window"]]
        or local["before"] != initial
        or local["after"] != record
        or local["existing_changes"]
        or local["outside"]
        or reading != ["match"]
        or len(local["rows"]) != 1
        or local["rows"][0]["index"] != n
        or local["rows"][0]["window"] != edit["window"]
        or verified != [q.sample for q in cells]
    ):
        raise ValueError("unverified inclined control")
    x, y, r, b = edit["box"]
    w, h = r - x, b - y
    axes = ink - isolate_rules(ink)
    ref, old, trial, lines = (_patch(img, (x, y), w, h) for img in (ink, before, actual, axes))
    box = [6, 6, 6 + w, 6 + h]
    active = compare_window(ref, old, trial, lines, box)
    if not active["keep"] or active["after"] != list(local["rows"][0]["after"]):
        raise ValueError("unmatched local control")
    fixed = old & trial
    fixed[6:-6, 6:-6] = 0
    coef, median = _calibrate(cells, plate, trial & (1 - fixed), (x, y), w, h)
    total = _counts(ink, before)
    base = np.array(_score(total))
    others = total - _counts(ref, old)
    winners = []
    for j, c in enumerate(cells):
        if c.control or c.label == edit["label"]:
            continue
        mark = _patch(plate, c.site, w, h)
        if not mark.any() or mark[4:-4, 4:-4].sum() != mark.sum():
            continue
        rendered = fixed | mark
        candidate = compare_window(ref, old, rendered, lines, box)
        if not candidate["keep"]:
            continue
        soft, exact = candidate["after"]
        if exact < active["after"][1] + 0.005 or soft < active["after"][0]:
            continue
        delta = np.array(_score(others + _counts(ref, rendered))) - base
        if min(delta) < 0:
            continue
        penalty = float(coef @ np.abs(np.subtract(c.site, (x, y))))
        winners.append(
            dict(
                index=j,
                score=exact + soft - penalty,
                expected=candidate["after"],
                penalty=penalty,
                delta=delta.tolist(),
                label=c.label,
            )
        )
    return dict(
        delivery=False,
        reprint_required=True,
        eligible=len(winners),
        control_median=median,
        controls=sum(q.control for q in cells),
        proposal=max(winners, key=lambda q: q["score"], default=None),
    )
