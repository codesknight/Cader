"""Estimate local, per-character print fidelity from independent native specimen sheets."""

from itertools import product

import cv2
import numpy as np

from . import text_atlas
from .corpus_audit import digest
from .sheet_feedback import raster
from .sheet_fidelity import similarity
from .small_replay import read

SIZE = (4200, 2970)
SCALES = (0.94, 0.98, 1.0, 1.04, 1.08, 1.12)
WIDTHS = (0.92, 0.96, 1.0, 1.04, 1.08)
PHASES = (0, 0.5)


def specimens(entries, *, bold=False):
    """Unroll bounded variants into upright or rotated columns, preserving the input text."""
    top = left = extent = 0
    for i, entry in enumerate(entries):
        x, y, r, b = entry["box"]
        source = entry["label"]
        if (
            source["type"] != "TEXT"
            or source.get("rotation", 0) not in (0, 270)
            or source.get("align")
            or not 0 < min(r - x, b - y) <= max(r - x, b - y) <= 150
        ):
            raise ValueError("unsupported metric region")
        turn = source.get("rotation", 0)
        width, height = r - x, b - y
        if bold and turn:
            width, height = height, width
        w, h = round(width * 1.25) + 18, round(height * 1.25) + 18
        if w > extent and top:
            top = 0
            left += extent
            extent = 0
        for a, f, u, v in product(SCALES, WIDTHS, PHASES, PHASES):
            if top + h > SIZE[1]:
                top = 0
                left += extent
                extent = 0
            extent = max(extent, w)
            if left + w > SIZE[0]:
                raise ValueError("split measurement sheet")
            q = text_atlas.layout(source, a, f, u, v)
            origin_x, t = left + 8, top + 8
            if bold:
                q = dict(
                    q,
                    type="MTEXT",
                    rotation=0,
                    at=[origin_x + u, -(t + height - 1 + v)],
                    factor=1.0,
                    paragraph=dict(
                        head=1,
                        vertical=2,
                        bottom=True,
                        family=1,
                        track=1,
                        runs=[[q["factor"], 1.0] for _ in source["value"]],
                    ),
                )
            else:
                q["at"] = [q["at"][0] - x + origin_x, q["at"][1] + y - t]
            yield q, (i, a, f, u, v, origin_x, t, left, top, w, h)
            top += h


def batch(entries, *, bold=False):
    return dict(entities=[row for row, _ in specimens(entries, bold=bold)])


def weighted(entries, profiles):
    """Compare physical text faces; rotated inputs use upright calibration probes."""
    top = left = extent = 0
    for i, entry in enumerate(entries):
        x, y, b, r = entry["box"]
        label = entry["label"]
        W, H = (r - y, b - x) if label.get("rotation") else (b - x, r - y)
        w, h = round(W * 1.45) + 22, H + 26
        if extent < w and top:
            top = 0
            left += extent
            extent = 0
        for family, scale, ratio in profiles[entry["window"]]:
            for a, f, track, phase in product(
                (0.96, 1.0, 1.04), (0.96, 1.0, 1.04), (0.93, 1.0, 1.07), (0, 0.25, 0.5, 0.75)
            ):
                if top + h > SIZE[1]:
                    top = 0
                    left += extent
                    extent = 0
                extent = max(extent, w)
                if left + w > SIZE[0]:
                    raise ValueError("split measurement sheet")
                origin_x, t = left + 10, top + 10
                inp = dict(label, rotation=0, at=[origin_x, -(t + H - 1)])
                size = round(a * scale * label["height"], 5)
                count = len(label["value"])
                advance = round(
                    label["factor"] * ratio * f / (a * (1 + (track - 1) * (count - 1) / count)), 5
                )
                runs = [[advance, track if n < count - 1 else 1.0] for n in range(count)]
                result = text_atlas.bold(inp, family, size, runs, phase, phase)
                yield result, (i, family, size, runs, phase, origin_x, t, left, top, w, h)
                top += h


def character_spans(ink, word):
    """Split expected advances at low-ink valleys without reading a reference string."""
    width = ink.shape[1]
    weights = np.array([1 if ch.isascii() else 2 for ch in word], float)
    if not word or width < len(word):
        raise ValueError("unresolved character pitch")
    step = width / weights.sum()
    cuts = [0]
    projection = ink.sum(axis=0)
    for k, expected in enumerate(np.cumsum(weights)[:-1] * step, 1):
        limit = width - (len(word) - k)
        radius = max(1, int(step * 0.36))
        first = max(cuts[-1] + 1, round(expected) - radius)
        final = min(limit, round(expected) + radius)
        mark = min(
            range(min(first, limit), max(first, final) + 1),
            key=lambda i: (
                int(projection[i - 1] + projection[i]) if i < width else ink.shape[0] * 2,
                abs(i - expected),
            ),
        )
        cuts.append(min(limit, mark))
    return list(zip(cuts, cuts[1:] + [width], strict=True))


def character_metrics(source, rendered, label):
    """Keep diagnostic overlap, baseline and ink mass for each expected glyph."""
    turn = label.get("rotation", 0)
    if turn == 270:
        source, rendered = np.rot90(source), np.rot90(rendered)
    if source.shape != rendered.shape or turn not in (0, 270):
        raise ValueError("incompatible glyph planes")
    output = []
    for a, b in character_spans(source, label["value"]):
        expected = source[:, a:b]
        actual = rendered[:, a:b]
        x, y, w, h = cv2.boundingRect(expected)
        origin_x, t, d, v = cv2.boundingRect(actual)
        union = max(1, int(expected.sum() + actual.sum()))
        output.append(
            dict(
                exact=2 * int((actual & expected).sum()) / union,
                ink=float(actual.sum()) / max(1, int(expected.sum())),
                baseline=t + v - y - h,
                width=d - w,
                bearing=origin_x - x,
            )
        )
    return output


def _score(target, render, baseline):
    current = similarity(target, render)
    passes = (
        min(a - b for a, b in zip(current, baseline, strict=True)) >= 0
        and sum(current) - sum(baseline) > 0.003
    )
    return bool(passes), current


def rate(entry, ink, original, view, plate, code, *, weighted_face=False):
    """Search legal placement offsets around measured left/top bearings."""
    box = entry["box"]
    x0, y0, right, bottom = box
    label = entry["label"]
    target = ink[y0 - 2 : bottom + 2, x0 - 2 : right + 2]
    old = original[y0 - 2 : bottom + 2, x0 - 2 : right + 2]
    baseline = similarity(target, old)
    if weighted_face:
        _, family, size, runs, u, origin_x, t, left, top, w, h = code
        v = u
        pad = 10
    else:
        _, a, f, u, v, origin_x, t, left, top, w, h = code
        pad = 8
    sample = plate[top : top + h, left : left + w]
    x, y, width, height = cv2.boundingRect(sample)
    if not width or not x or not y or x + width >= w or y + height >= h:
        return
    glyph = sample[y : y + height, x : x + width]
    rotated = bool(weighted_face and label.get("rotation"))
    if rotated:
        glyph = np.rot90(glyph, -1)
    H, W = target.shape
    gh, gw = glyph.shape
    wx, wy, scale = view
    sx = u + pad - x + wx + (origin_x - SIZE[0] / 2) * scale
    sy = v + pad - y + wy + (t - SIZE[1] / 2) * scale
    for px, py in product(range(min(5, W - gw + 1)), range(min(5, H - gh + 1))):
        if rotated:
            dx = -round(4 * (sy + W - gw - px - 2)) / 4
            dy = round(4 * (sx + py - 2)) / 4
        else:
            dx = round(4 * (sx + px - 2)) / 4
            dy = round(4 * (sy + py - 2)) / 4
        if max(abs(dx), abs(dy)) > 3:
            continue
        canvas = np.zeros_like(target)
        canvas[py : py + gh, px : px + gw] = glyph
        passed, current = _score(target, canvas, baseline)
        rank = (passed, current[1] + 2 * current[0] - 0.0001 * (abs(dx) + abs(dy)))
        params = [family, size, runs, dx, dy] if weighted_face else [a, f, dx, dy]
        yield rank, params, current, baseline, canvas


def predict(entries, profiles, baseline, view, batch_file, native):
    """Choose the best non-regressing, editable candidate per measured window.

    Only source ink, the previous plot and the separately verified specimen plate
    are inputs. Predictions are proposals for a second whole-page print.
    """
    from .sheet_live import verify_entities

    ink, original, plan, _ = baseline
    samples = list(weighted(entries, profiles))
    rows = [row for row, _ in samples]
    report = read(native / "report.json")
    if (
        not rows
        or not report["ok"]
        or read(batch_file) != {"entities": rows}
        or digest(batch_file) != report["batch_sha256"]
        or digest(native / "result.dwg") != report["dwg_sha256"]
        or ink.shape != original.shape
        or len({e["window"] for e in entries}) != len(entries)
    ):
        raise ValueError("unbound specimen batch")
    verify_entities(native, rows, layout=True)
    plate = raster(native, "proof", SIZE)
    best = {}
    for _, code in samples:
        entry = entries[code[0]]
        key = entry["window"]
        x, y, r, b = entry["box"]
        if not (
            3 <= x < r <= ink.shape[1] - 3
            and 3 <= y < b <= ink.shape[0] - 3
            and entry["index"] >= len(plan["label_targets"])
        ):
            raise ValueError("invalid local cell")
        for rank, params, score, previous, canvas in rate(
            entry, ink, original, view, plate, code, weighted_face=True
        ):
            if not rank[0] or (key in best and rank <= best[key][0]):
                continue
            best[key] = (
                rank,
                dict(entry, bold=params, label=text_atlas.bold(entry["label"], *params)),
                dict(
                    window=key,
                    expected=score,
                    previous=previous,
                    characters=character_metrics(
                        ink[y - 2 : b + 2, x - 2 : r + 2], canvas, entry["label"]
                    ),
                ),
            )
    return [best[i][1] for i in sorted(best)], [best[i][2] for i in sorted(best)]
