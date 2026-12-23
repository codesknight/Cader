"""Replace isolated OCR strokes only. Preserve all crossing, ambiguous or unparsed ink."""

from functools import cache

import cv2
import numpy as np

from .source_index import native_text_candidate, overlap


@cache
def face():
    from PIL import ImageFont

    return ImageFont.truetype("simhei.ttf", 100)


def select_text(ink, records, labels):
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
        used[y - 3 : b + 3, x - 3 : r + 3] |= mask
    return result, used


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
    pixels = cv2.resize(np.asarray(sample), (w, h), interpolation=cv2.INTER_AREA) > 100
    view = canvas[top : top + h, left : left + w]
    view |= pixels[: view.shape[0], : view.shape[1]]
