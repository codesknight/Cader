"""Local re-recognition for narrow engineering lettering and crowded labels."""

import cv2
import numpy as np

from .sheet_decision import safe
from .sheet_native import window_key


def crops(ink, prior):
    reserved = {window_key(t) for t in prior.get("second", ())}
    active = {}
    for group in ("labels", "local", "discovery"):
        for t in prior.get(group, ()):
            key = window_key(t)
            if key in reserved or not 0.72 <= t["score"] < 0.965 or not 1 <= len(t["text"]) <= 24:
                continue
            x, y, r, b, angle = key
            if angle not in (0, 90) or not (
                0 <= x < r < ink.shape[1] and 0 <= y < b < ink.shape[0]
            ):
                continue
            w, h = r + 1 - x, b + 1 - y
            if angle:
                w, h = h, w
            if not (8 <= h <= 86 and h * 0.58 <= w <= min(530, 18 * h)):
                continue
            chinese = any("\u3400" <= c <= "\u9fff" for c in t["text"])
            if not chinese and (h > 30 or t["text"].isdigit()):
                continue
            active[key] = (not chinese, abs(t["score"] - 0.90), t["text"])
    for key in sorted(active, key=active.get)[:128]:
        x, y, r, b, angle = key
        pad = 16
        a, c = max(0, x - pad), max(0, y - pad)
        roi = ink[c : b + 1 + pad, a : r + 1 + pad]
        length = max(36, round(2.55 * min(r + 1 - x, b + 1 - y)))
        lines = np.zeros_like(roi)
        for shape in [(1, length), (length, 1)]:
            lines |= cv2.morphologyEx(
                roi,
                cv2.MORPH_OPEN,
                np.ones(shape, np.uint8),
                borderType=cv2.BORDER_CONSTANT,
                borderValue=0,
            )
        img = (roi & (1 - lines))[y - c : b - c + 1, x - a : r - a + 1]
        left, top, w, h = cv2.boundingRect(img)
        if min(w, h) < 7 or w < img.shape[1] * 0.58 or h < img.shape[0] * 0.55:
            continue
        tight = img[top : top + h, left : left + w]
        if not 0.055 < tight.mean() < 0.65:
            continue
        if angle:
            tight = np.rot90(tight, -1)
        yield (x + left, y + top, x + left + w, y + top + h, angle), active[key][2], tight


def read_twice(ink, prior):
    from rapidocr.ch_ppocr_rec.typings import TextRecInput

    from .sheet_ocr import engine

    material = list(crops(ink, prior))
    if not material:
        return
    model = engine()._load_rec_model()
    for start in range(0, len(material), 16):
        inputs = []
        batch = material[start : start + 16]
        for _, _, glyph in batch:
            h, w = glyph.shape
            for scale, margin in [(1.18, 5), (1.52, 8)]:
                width = min(960, round(scale * w * 42 / h))
                img = cv2.resize(glyph * 255, (width, 42), interpolation=cv2.INTER_CUBIC)
                image = np.pad(img, ((margin, margin), (10, 10)))
                inputs.append(cv2.cvtColor(255 - image, cv2.COLOR_GRAY2BGR))
        out = model(TextRecInput(img=inputs))
        readings = list(zip(out.txts, out.scores, strict=True))
        if len(readings) != len(inputs):
            raise ValueError("missing OCR readings")
        for i, (box, old, _) in enumerate(batch):
            (a, s), (b, t) = readings[2 * i : 2 * i + 2]
            yield dict(
                box=box,
                prior=old,
                first=a.strip(),
                other=b.strip(),
                confidence=min(float(s), float(t)),
            )


def additions(readings):
    """Only propose unambiguous labels. Native recovery still verifies the original pixels."""
    seen = {}
    for reading in readings:
        old, value = reading["prior"], reading["first"]
        score = reading["confidence"]
        if (
            value != reading["other"]
            or not safe(value)
            or "\ufffd" in value
            or not 0.93 <= score <= 1
        ):
            continue
        if value != old and (
            score < 0.96
            or any(c.isdigit() for c in old + value)
            or not any("\u3400" <= c <= "\u9fff" for c in value)
        ):
            continue
        x, y, r, b, angle = reading["box"]
        box = (x, y, r, b, angle)
        choices = seen.setdefault(box, {})
        choices[value] = max(choices.get(value, 0), score)
    rows = []
    for (x, y, r, b, angle), choices in seen.items():
        if len(choices) != 1:
            continue
        text, score = next(iter(choices.items()))
        rows.append(
            dict(
                text=text,
                angle=angle,
                score=score,
                quad=[[x, y], [r - 1, y], [r - 1, b - 1], [x, b - 1]],
            )
        )
    return rows
