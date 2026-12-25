"""Measure local glyph size variants with a separately plotted AutoCAD specimen sheet."""

from itertools import product

import cv2
import numpy as np

from .corpus_audit import digest
from .sheet_feedback import raster
from .small_replay import read

SCALES = (0.88, 0.92, 0.96, 1.0, 1.04, 1.08, 1.12)
PHASES = (0, 0.5)
FINE = tuple(i / 100 for i in range(92, 109))
PITCH = 68
SIZE = (9362, 6622)


def bold(label, family, height, runs, dx, dy):
    """Restore weight and individual advances on a single editable string."""
    from .sheet_paragraph import content

    if (
        label["type"] != "TEXT"
        or label.get("rotation", 0) not in (0, 270)
        or label.get("align")
        or not 2 <= len(label["value"]) <= 8
        or not label["value"].isalnum()
        or type(height) not in (float, int)
        or not 0.75 * label["height"] <= height <= 1.25 * label["height"]
    ):
        raise ValueError("invalid bold glyph layout")
    result = dict(
        layout(label, 1, 1, dx, dy),
        type="MTEXT",
        height=height,
        factor=1,
        paragraph=dict(head=1, vertical=2, bottom=True, family=1, bold=family, track=1, runs=runs),
    )
    content(result)
    if any(not 0.44 * label["factor"] <= w <= 1.6 * label["factor"] for w, _ in runs):
        raise ValueError("excess advance adjustment")
    return result


def paragraph(label, height, first, tracking, last, dx, dy, family=0):
    """Bounded two-glyph layout. Never take raw MTEXT or formatting codes as input."""
    from .sheet_paragraph import content

    if (
        label["type"] != "TEXT"
        or label.get("rotation")
        or label.get("align")
        or type(family) is not int
        or family not in (0, 2)
        or (family == 2 and label.get("style") != "CADER_SONG")
        or len(label["value"]) != 2
        or not label["value"].isalnum()
        or any(
            type(q) not in (float, int) or not np.isfinite(q)
            for q in (height, first, tracking, last)
        )
        or not 0.88 * label["height"] <= height <= 1.12 * label["height"]
        or not 0.76 <= tracking <= 1.4
        or not all(0.75 * label["factor"] <= w <= 1.25 * label["factor"] for w in (first, last))
    ):
        raise ValueError("invalid glyph pair")
    result = dict(
        layout(label, 1, 1, dx, dy),
        type="MTEXT",
        height=height,
        factor=1,
        paragraph=dict(
            head=1,
            vertical=2,
            bottom=True,
            family=family,
            track=1,
            runs=[[first, tracking], [last, 1]],
        ),
    )
    content(result)
    return result


def attachment_specimen(row):
    """Sample the same glyph pair twice at each subpixel phase on a blank A3 sheet."""
    from .sheet_paragraph import content

    content(row)
    if not row["paragraph"].get("bottom") or len(row["value"]) != 2 or row["height"] > 22:
        raise ValueError("unsupported measurement")
    fields = row["paragraph"].copy()
    fields.pop("bottom")
    for i, j in product(range(48), range(40)):
        phase = (i * 40 + j) / 1920
        x, y = 80 + 100 * j + phase, -80 - 100 * i - phase
        yield dict(row, at=[x, y])
        yield dict(row, at=[x + 4400, y], paragraph=fields)


def measured_advance(row, batch, folder):
    """Only permit a stable, reprinted, one-line extent. No CAD reference coordinates."""
    data = list(attachment_specimen(row))
    proof = _verified(data, batch, folder)

    def center(sample):
        x, y = map(round, sample["at"])
        y = -y
        crop = proof[y - 35 : y + 34, x - 38 : x + 46]
        a, b, w, h = cv2.boundingRect(crop)
        if not w * h or not a or not b or a + w >= crop.shape[1] or b + h >= crop.shape[0]:
            raise ValueError("clipped measurement")
        return np.array([x - 38 + a + (w - 1) / 2, y - 35 + b + (h - 1) / 2])

    offsets = np.array(
        [
            center(start) - center(mid) + [4400, 0]
            for start, mid in zip(data[::2], data[1::2], strict=True)
        ]
    )
    dx, dy = offsets.mean(axis=0)
    if max(offsets.std(axis=0)) > 1 or abs(dy + row["height"] / 2) > 0.25:
        raise ValueError("unstable anchor measurement")
    return round(float(dx) * 8) / 8


def middle(row, box, half_width):
    """Change attachment using measured half-advance and nominal single-line height."""
    x, y, right, bottom = box
    if (
        row["type"] != "MTEXT"
        or not row["paragraph"].get("bottom")
        or type(half_width) not in (int, float)
        or not 0 < half_width <= 32
        or round(half_width * 8) != half_width * 8
    ):
        raise ValueError("invalid measured width")
    px, py = row["at"]
    point = [px + half_width, py + row["height"] / 2]
    if max(abs(point[0] - (x + right) / 2), abs(point[1] + (y + bottom) / 2)) > 3:
        raise ValueError("unbound middle anchor")
    fields = row["paragraph"].copy()
    fields.pop("bottom")
    return dict(row, at=point, paragraph=fields)


def layout(label, h, f, dx, dy):
    """Compensate position and glyph dimensions only. Keep style, direction and content."""
    if (
        type(h) not in (float, int)
        or type(f) not in (float, int)
        or h not in SCALES + FINE
        or f not in SCALES + FINE
        or not all(
            type(v) in (float, int) and abs(v) <= 3 and 4 * v == round(4 * v) for v in (dx, dy)
        )
    ):
        raise ValueError("invalid atlas adjustment")
    x, y = label["at"]
    return dict(
        label,
        at=[x + dx, y - dy],
        height=round(label["height"] * h, 5),
        factor=round(label["factor"] * f, 6),
    )


def pair_specimen(entry):
    """Measure a single two-character word with independent width and advance."""
    label = entry["label"]
    x, y, r, b = entry["box"]
    if not (0 < r - x <= 34 and 0 < b - y <= 19):
        raise ValueError("oversized atlas pair")
    widths = label["factor"]
    heights = [label["height"] + delta for delta in (-1, -0.5, 0, 0.5, 1)]
    leading = [round(widths / 0.05 - 1 + j) * 0.05 for j in range(8)]
    trailing = [round(widths / 0.1 - 2 + j) * 0.1 for j in range(5)]
    spacing = (0.76, 0.80, 0.84, 0.88, 0.92, 0.96, 1.0)
    n = 0
    for height, first, last, tracking, phase in product(
        heights, leading, trailing, spacing, (0, 0.25, 0.5, 0.75)
    ):
        if (
            height < 0.88 * label["height"]
            or height > 1.12 * label["height"]
            or min(first, last) < max(0.25, 0.75 * widths)
            or max(first, last) > min(2, 1.25 * widths)
        ):
            continue
        left, top = 15 + 80 * (n % 115), 15 + 80 * (n // 115)
        row = paragraph(label, height, round(first, 4), tracking, round(last, 4), phase, phase)
        row["at"] = [row["at"][0] + left - x, row["at"][1] - top + y]
        yield row, (0, height, round(first, 4), phase, phase, left, top)
        n += 1


def specimen(entries, *, fine=False, pairs=False):
    if pairs:
        if len(entries) != 1 or fine:
            raise ValueError("one pair per atlas")
        yield from pair_specimen(entries[0])
        return
    columns = SIZE[0] // PITCH
    scales = FINE if fine else SCALES
    phases = (0, 0.25, 0.5, 0.75) if fine else PHASES
    for i, g in enumerate(entries):
        row = g["label"]
        x, y, r, b = g["box"]
        if row["type"] != "TEXT" or not 0 < max(r - x, b - y) <= 34 or "align" in row:
            raise ValueError("oversized atlas sample")
        for j, (h, f, u, v) in enumerate(product(scales, scales, phases, phases)):
            n = i * len(scales) ** 2 * len(phases) ** 2 + j
            left, top = PITCH * (n % columns) + 15, PITCH * (n // columns) + 15
            if top + 50 > SIZE[1]:
                raise ValueError("atlas full")
            label = layout(row, h, f, u, v)
            label["at"] = [label["at"][0] + left - x, label["at"][1] - top + y]
            yield label, (i, h, f, u, v, left, top)


def verified(entries, batch, folder, *, fine=False, pairs=False):
    return _verified(
        [label for label, _ in specimen(entries, fine=fine, pairs=pairs)], batch, folder
    )


def _verified(expected, batch, folder):
    from .sheet_live import verify_entities

    data = read(batch)
    report = read(folder / "report.json")
    if (
        not report["ok"]
        or digest(batch) != report["batch_sha256"]
        or digest(folder / "result.dwg") != report["dwg_sha256"]
        or data != {"entities": expected}
        or report["verified_entities"] != len(data["entities"])
    ):
        raise ValueError("unbound specimen print")
    verify_entities(folder, data["entities"], layout=True)
    return raster(folder, "proof", SIZE)


def rank(entries, targets, views, proof, *, fine=False, pairs=False):
    """Choose using source pixels and measured glyphs only. Never accept without reprinting."""
    best = [{} for entry in entries]
    if proof.shape != SIZE[::-1] or not len(entries) == len(targets) == len(views):
        raise ValueError("different specimen grid")
    for label, (i, h, f, u, v, left, top) in specimen(entries, fine=fine, pairs=pairs):
        ink = targets[i]
        if not ink.any():
            raise ValueError("empty atlas target")
        height, width = ink.shape
        sample = proof[top - 12 : top + height + 12, left - 12 : left + width + 12]
        if not sample.any():
            continue
        x, y, w, b = cv2.boundingRect(sample)
        if abs(w - width) > 4 or abs(b - height) > 4:
            continue
        glyph = sample[y : y + b, x : x + w]
        wx, wy, scale = views[i]
        # Invert the measured uncalibrated specimen position before snapping
        # to the half-pixel grid. The actual plot may still quantize differently.
        sx = u + 12 - x + wx + (left - SIZE[0] / 2) * scale
        sy = v + 12 - y + wy + (top - SIZE[1] / 2) * scale
        canvas = np.pad(ink, 5)
        kernel = np.ones((3, 3), np.uint8)
        near = cv2.dilate(canvas, kernel)
        for a, c in product(range(-2, 3), repeat=2):
            precision = 4 if fine else 2
            dx = round((a + sx) * precision) / precision
            dy = round((c + sy) * precision) / precision
            if max(abs(dx), abs(dy)) > 3 or abs(a + w - width) > 2 or abs(c + b - height) > 2:
                continue
            render = np.zeros_like(canvas)
            render[5 + c : 5 + c + b, 5 + a : 5 + a + w] = glyph
            exact = 2 * int((render & canvas).sum()) / (int(render.sum()) + int(canvas.sum()))
            support = int((render & near).sum()) / int(render.sum())
            recall = int((canvas & cv2.dilate(render, kernel)).sum()) / int(canvas.sum())
            score = exact + 2 * min(recall, support) - 0.01 * (abs(dx) + abs(dy))
            if pairs:
                (_, tracking), (last, _) = label["paragraph"]["runs"]
                key = (h, f, tracking, last, dx, dy)
            else:
                key = (h, f, dx, dy)
            best[i][key] = max(score, best[i].get(key, -1))
    return [sorted(scores, key=scores.get, reverse=True) for scores in best]
