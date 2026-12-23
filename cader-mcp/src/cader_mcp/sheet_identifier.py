"""Corroborate a single nonnumeric OCR symbol in repeated thin-stroke identifiers."""

from unicodedata import category

import cv2
import numpy as np

from .sheet_fonts import fit, raster, similarity
from .sheet_glyph_verify import read_images


def _peer(ink, labels, box, value, turn, line):
    """Require another isolated occurrence, never a similar prefix or a nearby number."""
    from .sheet_native import isolate, window_key

    x, y, r, b = box
    for candidate in labels:
        if candidate["text"] != value or not 0.86 <= candidate["score"] <= 1:
            continue
        a, c, m, n, angle = window_key(candidate)
        m, n = m + 1, n + 1
        if angle != turn or (a < r and m > x and c < b and n > y):
            continue
        if not (
            0 <= a < m <= ink.shape[1]
            and 0 <= c < n <= ink.shape[0]
            and 0.7 <= (m - a) / (r - x) <= 1.5
            and 0.7 <= (n - c) / (b - y) <= 1.5
        ):
            continue
        left, top = max(0, a - 24), max(0, c - 24)
        roi = ink[top : n + 24, left : m + 24]
        item = isolate(roi, np.zeros_like(roi), [a - left, c - top, m - left, n - top])
        if not item or item[2]:
            continue
        other = np.rot90(item[1], -(turn // 90))
        if other.shape == line.shape and similarity(line, other) >= 0.85:
            return True
    return False


def _reads(line):
    # Restore hairlines for recognition only. Neither the visual tests nor the
    # reserved ink mask use the dilated image.
    enlarged = cv2.resize(line * 255, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR)
    widened = cv2.dilate(np.pad(enlarged, 2), np.ones((3, 3), np.uint8))
    if (
        cv2.connectedComponents((widened > 100).astype(np.uint8))[0]
        != cv2.connectedComponents(line)[0]
    ):
        return ()
    return read_images(
        [
            cv2.cvtColor(
                255 - np.pad(widened, round(widened.shape[0] * margin)), cv2.COLOR_GRAY2BGR
            )
            for margin in (0.1, 0.2)
        ]
    )


def _slot_score(image, area, style, text):
    rendered = raster(style, text, *image.shape[::-1])
    return similarity(image[area], rendered[area])


def _proof(line, old, value, slot):
    # Keep the original baseline and advances in the disputed slot: normalizing
    # a symbol by its own bounds would hide distinctions such as size and case.
    for scale in (3, 1):
        image = cv2.resize(line, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
        previous = fit(image, old)
        trial = fit(image, value, styles=("CADER_TXT",))
        if not trial or not previous:
            return
        proposed = trial[0]
        if not 0.65 < proposed["ink_ratio"] < 1.5 or proposed["score"] < max(
            0.67, previous[0]["score"] + 0.045
        ):
            return
        start, end = slot
        area = np.s_[:, start * scale : end * scale]

        prior = max(_slot_score(image, area, option["style"], old) for option in previous)
        if _slot_score(image, area, "CADER_TXT", value) < max(0.67, prior + 0.045):
            return
    return proposed


def verify_identifier(ink, box, glyph, turn, old, value, labels):
    """Keep every digit unchanged. Only a symbol-to-letter correction is eligible."""
    if (
        turn not in (0, 90, 270)
        or not 2 <= len(value) <= 16
        or len(old) != len(value)
        or not value.isascii()
        or not value.isalnum()
        or not any(c.isdigit() for c in value)
    ):
        return
    changed = [i for i, c in enumerate(old) if c != value[i]]
    if len(changed) != 1:
        return
    i = changed[0]
    if category(old[i]) not in ("Sm", "So") or old[i].isnumeric() or not value[i].isalpha():
        return
    line = np.ascontiguousarray(np.rot90(glyph, -(turn // 90)))
    if line.shape[0] < 20:
        return
    runs = np.flatnonzero(np.diff(np.r_[False, line.any(0), False])).reshape(-1, 2)
    if len(runs) != len(value):
        return
    start = 0 if i == 0 else (runs[i - 1, 1] + runs[i, 0]) // 2
    end = line.shape[1] if i + 1 == len(value) else (runs[i, 1] + runs[i + 1, 0]) // 2
    if not _peer(ink, labels, box, value, turn, line):
        return
    proof = _proof(line, old, value, (start, end))
    if not proof:
        return
    reads = _reads(line)
    if len(reads) == 2 and all(text == value and 0.95 <= score <= 1 for text, score in reads):
        return proof
