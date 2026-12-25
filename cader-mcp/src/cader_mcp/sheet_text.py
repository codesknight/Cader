"""Replace isolated OCR strokes only. Preserve all crossing, ambiguous or unparsed ink."""

from functools import cache

import cv2
import numpy as np

from .source_index import native_text_candidate, overlap


@cache
def face():
    from PIL import ImageFont

    return ImageFont.truetype("simhei.ttf", 100)


def select_text(ink, records, labels, enhanced=False, targets=None, local=()):
    """Return typed primitives and a mask containing only assigned source pixels."""
    used = np.zeros_like(ink)
    protected = [
        r["bounds"]
        for r in records
        if "shapes" in r or r.get("assembly") in ("open_contact", "split_body")
    ]
    result = []
    for label in sorted(labels, key=lambda v: -v["score"]):
        value = label["text"]
        if (
            label["score"] < 0.95
            or not 2 <= len(value) <= 80
            or not value.isprintable()
            or any(c in value for c in '{}\\%"')
            or any(ord(c) > 65535 for c in value)
        ):
            continue
        q = np.asarray(label["quad"])
        if abs(q[1, 1] - q[0, 1]) > 4 or abs(q[3, 0] - q[0, 0]) > 4:
            continue
        x, y = q.min(0).tolist()
        r, b = (q.max(0) + 1).tolist()
        if not (
            3 <= x < r < ink.shape[1] - 3
            and 3 <= y < b < ink.shape[0] - 3
            and 9 <= b - y <= 144
            and r - x <= 1100
        ):
            continue
        box = [x, y, r, b]
        if not native_text_candidate(dict(label, bounds=box)) or any(
            overlap(box, p) > 0 for p in protected
        ):
            continue
        if used[y:b, x:r].any():
            continue
        patch = ink[y - 3 : b + 3, x - 3 : r + 3]
        _, ids, stats, _ = cv2.connectedComponentsWithStats(patch)
        included = []
        bad = False
        for j, (a, c, w, h, _) in enumerate(stats[1:].tolist(), 1):
            if a >= r - x + 3 or c >= b - y + 3 or a + w <= 3 or c + h <= 3:
                continue
            if (
                a < 1
                or c < 1
                or a + w >= patch.shape[1]
                or c + h >= patch.shape[0]
                or w > 2.2 * (b - y)
                or h > 2 * (r - x)
                or w > 0.8 * (r - x)
                and h < 0.25 * (b - y)
            ):
                bad = True
                break
            included.append(j)
        if bad or not included or len(included) < 0.35 * sum(c.isalnum() for c in value):
            continue
        mask = np.isin(ids, included).astype(np.uint8)
        a, c, w, h = cv2.boundingRect(mask)
        if w < 0.68 * (r - x) or h < 0.55 * (b - y) or not 0.025 < mask.sum() / (w * h) < 0.7:
            continue
        left, top = x - 3 + a, y - 3 + c
        # Fit the font's measured capital box rather than the OCR detector padding.
        font = face()
        x1, y1, x2, y2 = font.getbbox(value)
        cap = font.getbbox("H")
        height = round(h * (cap[3] - cap[1]) / max(1, y2 - y1), 3)
        factor = round(w * (y2 - y1) / max(1, h * (x2 - x1)), 4)
        if not 0.55 <= factor <= 1.65:
            continue
        natural_width = not value.isascii() and 0.87 <= factor <= 1.13
        # Single unwrapped MTEXT for natural-width mixed-script annotations.
        row = dict(
            type="MTEXT" if natural_width else "TEXT",
            layer="LABELS",
            value=value,
            height=height,
            factor=1 if natural_width else factor,
            at=[left, -top if natural_width else -(top + h - 1)],
        )
        result.append(row)
        if targets is not None:
            targets.append([left, top, left + w, top + h])
        used[y - 3 : b + 3, x - 3 : r + 3] |= mask
    if enhanced:
        result.extend(recover_labels(ink, used, protected, labels, targets))
        result.extend(compact_labels(ink, used, protected, labels, targets))
        result.extend(compact_labels(ink, used, protected, local, targets, native=True))
    return result, used


def recover_labels(ink, used, protected, labels, targets=None):
    """Second pass for tightly bounded glyphs. Keep touching grid/wire components."""
    from .sheet_semantics import designator

    for label in sorted(labels, key=lambda item: -item["score"]):
        text = label["text"]
        if (
            label["score"] < 0.92
            or not 2 <= len(text) <= 80
            or not text.isprintable()
            or any(c in '{}\\%"' or ord(c) > 65535 for c in text)
        ):
            continue
        q = np.asarray(label["quad"])
        x, y = q.min(0).tolist()
        r, b = (q.max(0) + 1).tolist()
        w, h = r - x, b - y
        vertical = h > 1.35 * w
        if not (
            5 <= x < r < ink.shape[1] - 5
            and 5 <= y < b < ink.shape[0] - 5
            and 9 <= min(w, h) <= 144
            and max(w, h) <= 1100
        ):
            continue
        if not (
            vertical
            or designator(text)
            or any("\u3400" <= c <= "\u9fff" for c in text)
            or (label["score"] >= 0.97 and text.isascii())
        ):
            continue
        if any(overlap([x, y, r, b], p) > 0 for p in protected):
            continue
        if used[y:b, x:r].any() or abs(q[1, 1] - q[0, 1]) > 5 or abs(q[3, 0] - q[0, 0]) > 5:
            continue
        patch = ink[y - 5 : b + 5, x - 5 : r + 5]
        _, ids, stats, _ = cv2.connectedComponentsWithStats(patch)
        keep = []
        for i, (a, c, d, e, area) in enumerate(stats[1:].tolist(), 1):
            if min(a, c) < 1 or a + d >= w + 10 or c + e >= h + 10 or area < 2:
                continue
            if 5 <= a + d / 2 < w + 5 and 5 <= c + e / 2 < h + 5 and max(d, e) < 2.2 * min(w, h):
                keep.append(i)
        if len(keep) < max(2, 0.55 * sum(ch.isalnum() for ch in text)):
            continue
        mask = np.isin(ids, keep).astype(np.uint8)
        a, c, d, e = cv2.boundingRect(mask)
        if d < 0.65 * w or e < 0.55 * h or not 0.05 < mask.sum() / (d * e) < 0.68:
            continue
        if np.any((patch - mask)[c : c + e, a : a + d]) or np.any(
            mask & used[y - 5 : b + 5, x - 5 : r + 5]
        ):
            continue
        # Re-use horizontal glyph sizing after removing only exterior grid lines.
        glyphs = mask[c : c + e, a : a + d]
        if vertical:
            glyphs = np.rot90(glyphs)
        rows, _ = select_text(
            np.pad(glyphs, 5),
            [],
            [
                dict(
                    text=text,
                    score=1,
                    quad=[
                        [5, 5],
                        [glyphs.shape[1] + 4, 5],
                        [glyphs.shape[1] + 4, glyphs.shape[0] + 4],
                        [5, glyphs.shape[0] + 4],
                    ],
                )
            ],
        )
        if not rows:
            continue
        row = rows[0]
        left, top = x - 5 + a, y - 5 + c
        if vertical:
            sample = np.zeros((glyphs.shape[0] + 10, glyphs.shape[1] + 10), np.uint8)
            row.update(type="TEXT", at=[5, -(glyphs.shape[0] + 4)])
            paint_text(sample, row)
            predicted = sample[5:-5, 5:-5]
            down, up = [int((predicted & view).sum()) for view in (glyphs, glyphs[::-1, ::-1])]
            if abs(down - up) < 0.035 * glyphs.sum():
                continue
            row.update(
                rotation=270 if down > up else 90,
                at=[left, -top] if down > up else [left + d - 1, -(top + e - 1)],
            )
        else:
            row["at"] = [left, -top if row["type"] == "MTEXT" else -(top + e - 1)]
        used[y - 5 : b + 5, x - 5 : r + 5] |= mask
        if targets is not None:
            targets.append([left, top, left + d, top + e])
        yield row


def _inclined_preview(canvas, pixels, at, rotation):
    """Rotate a left-baseline glyph in a bounded tile around its insertion point."""
    h, w = pixels.shape
    matrix = cv2.getRotationMatrix2D((0.0, float(h - 1)), rotation, 1.0)
    matrix[:, 2] += [at[0], -at[1] - h + 1]
    corners = np.array([[0, 0, 1], [w - 1, 0, 1], [0, h - 1, 1], [w - 1, h - 1, 1]]) @ matrix.T
    x, y = np.maximum(0, np.floor(corners.min(axis=0)).astype(int))
    r, b = np.minimum(canvas.shape[::-1], np.ceil(corners.max(axis=0)).astype(int) + 1)
    if x >= r or y >= b:
        return
    matrix[:, 2] -= [x, y]
    tile = cv2.warpAffine(
        pixels.astype(np.uint8), matrix, (int(r - x), int(b - y)), flags=cv2.INTER_NEAREST
    )
    canvas[y:b, x:r] |= tile != 0


def paint_text(canvas, row):
    """Approximate font rendering for preview. Native text accuracy is scored separately."""
    from PIL import Image, ImageDraw

    font = face()
    x, y, r, b = font.getbbox(row["value"])
    sample = Image.new("L", (r - x, b - y))
    ImageDraw.Draw(sample).text((-x, -y), row["value"], font=font, fill=255)
    cap = font.getbbox("H")
    scale = row["height"] / (cap[3] - cap[1])
    w = max(1, round((r - x) * scale * row["factor"]))
    h = max(1, round((b - y) * scale))
    left, up = map(round, row["at"])
    top = -up if row["type"] == "MTEXT" else -up - h + 1
    if "style" in row:
        from .sheet_fonts import raster, shape

        glyph, cap_height, _ = shape(row["style"], row["value"])
        h = max(1, round(glyph.shape[0] * row["height"] / cap_height))
        w = max(1, round(glyph.shape[1] * row["height"] * row["factor"] / cap_height))
        top = -up - h + 1
        pixels = raster(row["style"], row["value"], w, h)
    else:
        pixels = cv2.resize(np.asarray(sample), (w, h), interpolation=cv2.INTER_AREA) > 100
    rotation = row.get("rotation", 0)
    if rotation % 90 and row.get("paragraph", {}).get("inclined"):
        runs = row["paragraph"]["runs"]
        advance = sum(scale * track for scale, track in runs) / len(runs)
        mask = cv2.resize(pixels.astype(np.uint8), (max(1, round(w * advance)), h))
        _inclined_preview(canvas, mask, row["at"], rotation)
        return
    if rotation % 90 and row["type"] == "TEXT" and "align" not in row:
        _inclined_preview(canvas, pixels, row["at"], rotation)
        return
    if rotation:
        pixels = np.rot90(pixels, int(rotation // 90))
        h, w = pixels.shape
        if rotation == 90:
            left -= w - 1
            top = -up - h + 1
        else:
            top = -up
        top = max(0, top)
        left = max(0, left)
    if "align" in row:
        from .sheet_alignment import origin

        left, top = origin(row, h if rotation else w, w if rotation else h)
        left, top = max(0, left), max(0, top)
    view = canvas[top : top + h, left : left + w]
    view |= pixels[: view.shape[0], : view.shape[1]]


def compact_labels(ink, used, protected, labels, targets, native=False):
    """Rescue compressed annotations only when a measured glyph fit supports them."""
    from .sheet_semantics import designator

    for label in sorted(labels, key=lambda t: -t["score"]):
        text = label["text"]
        chinese = any("\u3400" <= ch <= "\u9fff" for ch in text)
        tag = designator(text)
        if (
            not 1 <= len(text) <= 48
            or not text.isprintable()
            or any(ch in '{}\\%"' or ord(ch) > 65535 for ch in text)
        ):
            continue
        single = len(text) == 1
        if single and not chinese:
            continue
        if native:
            if (
                single
                or not any(ch.isalnum() for ch in text)
                or label["score"] < (0.84 if label["confirmed"] else 0.94)
            ):
                continue
        elif label["score"] < (0.99 if single else 0.92 if tag else 0.95 if chinese else 0.98):
            continue
        q = np.asarray(label["quad"])
        x, y = q.min(0).tolist()
        r, b = (q.max(0) + 1).tolist()
        w, h = r - x, b - y
        if not (
            6 <= x < r < ink.shape[1] - 6
            and 6 <= y < b < ink.shape[0] - 6
            and 8 <= min(w, h) <= 112
            and max(w, h) <= 1000
        ):
            continue
        if not (native or tag or chinese or (text.isalnum() and min(w, h) <= 40)):
            continue
        if used[y:b, x:r].any() or any(overlap([x, y, r, b], p) > 0 for p in protected):
            continue
        roi = np.s_[y - 6 : b + 6, x - 6 : r + 6]
        patch = ink[roi]
        _, ids, stats, _ = cv2.connectedComponentsWithStats(patch)
        keep = [
            i
            for i, (a, c, d, e, n) in enumerate(stats[1:].tolist(), 1)
            if n >= 2
            and a > 0
            and c > 0
            and a + d < w + 12
            and c + e < h + 12
            and 6 <= a + d / 2 < w + 6
            and 6 <= c + e / 2 < h + 6
            and max(d, e) < 2 * min(w, h)
        ]
        if len(keep) < max(1, len(text) * 0.45):
            continue
        mask = np.isin(ids, keep).astype(np.uint8)
        a, c, d, e = cv2.boundingRect(mask)
        if d < 0.54 * w or e < 0.52 * h or min(d, e) < 6 or not 0.05 < mask.sum() / (d * e) < 0.65:
            continue
        if np.any(mask & used[roi]) or np.any((patch - mask)[c : c + e, a : a + d]):
            continue
        # A single large ideograph is often part of a stacked heading. Keep its ink:
        # without the rest of the line we cannot infer font bearings or baseline.
        if single and max(d, e) > 0.02 * min(ink.shape):
            continue
        glyph = mask[c : c + e, a : a + d]
        vertical = label["angle"] == 90 if native else e > 1.35 * d and not single
        if vertical:
            glyph = np.rot90(glyph)
        gh, gw = glyph.shape
        font = face()
        origin, t, u, v = font.getbbox(text)
        cap = font.getbbox("H")
        factor = gw * (v - t) / max(1, gh * (u - origin))
        if not 0.32 <= factor <= 1.75:
            continue
        row = dict(
            type="TEXT",
            value=text,
            layer="LABELS",
            at=[0, 1 - gh],
            height=round(gh * (cap[3] - cap[1]) / max(1, v - t), 3),
            factor=round(factor, 4),
        )
        sample = np.zeros_like(glyph, order="C")
        paint_text(sample, row)

        # Independent pixel agreement in both directions rejects nearby wire strokes.
        def support(view, sample=sample):
            k = np.ones((3, 3), np.uint8)
            return min(
                float((sample & cv2.dilate(view, k)).sum() / max(1, sample.sum())),
                float((view & cv2.dilate(sample, k)).sum() / max(1, view.sum())),
            )

        normal = support(glyph)
        reverse = support(glyph[::-1, ::-1]) if vertical else 0
        if native and (reverse if vertical else normal) < (0.53 if label["confirmed"] else 0.6):
            continue
        if max(normal, reverse) < (0.69 if single else 0.53 if tag else 0.6):
            continue
        left, top = x - 6 + a, y - 6 + c
        if vertical:
            if native:
                if normal > reverse + 0.04:
                    continue
                normal = 0
            elif abs(normal - reverse) < 0.025:
                continue
            row.update(
                rotation=270 if normal > reverse else 90,
                at=[left, -top] if normal > reverse else [left + d - 1, -(top + e - 1)],
            )
        else:
            row["at"] = [left, -(top + e - 1)]
        used[roi] |= mask
        if targets is not None:
            targets.append([left, top, left + d, top + e])
        yield row
