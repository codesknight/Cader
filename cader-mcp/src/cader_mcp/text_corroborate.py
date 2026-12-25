"""Independent thick-stroke check for previously agreeing source and plot readings."""

import re

import cv2
import numpy as np

from .sheet_fonts import shape
from .text_trust import clearance

# Competing spellings are vetoes, never suggestions or additional OCR votes.
_NEAR = (
    "0123456789",
    "OQ0oD",
    "1IlLi",
    "2Z",
    "B8",
    "S5",
    "6Gb",
    "9g",
    "4A",
    "7T",
    "3E",
    "口日目",
    "工王干",
    "电申田",
    "人入大",
    "未末",
    "土士",
    "己已巳",
    "千干",
    "开井",
)


def _alternatives(value):
    for i, c in enumerate(value):
        for other in sorted(set("".join(group for group in _NEAR if c in group)) - {c}):
            yield value[:i] + other + value[i + 1 :]


def _overlap(source, patterns):
    """Soft Dice on both strokes and counters, so a nearly solid blob cannot win."""

    def dice(a, b):
        top = 2 * (a * b).sum(axis=(-1, -2))
        bottom = (a * a + b * b).sum(axis=(-1, -2))
        return top / np.maximum(1e-6, bottom)

    return 0.5 * (dice(source, patterns) + dice(1 - source, 1 - patterns))


def _fit(source, text):
    glyph = shape("CADER", text)
    if glyph is None:
        return None
    h, w = source.shape
    samples = []
    # SimHei masks are rendered at 100 px. Share one pen and raster phase
    # across the whole string, including the most weakly matching character.
    for radius in (3, 5, 7, 9):
        size = 2 * radius + 1
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
        bold = cv2.dilate(np.pad(glyph[0], radius), kernel)
        mask = cv2.resize(bold, (w, h), interpolation=cv2.INTER_AREA)
        padded = np.pad(mask, ((0, 0), (1, 1))).astype(np.float32) / 255
        for start in (1, 0, 2):
            samples.append(cv2.GaussianBlur(padded[:, start : start + w], (3, 3), 0.6))
    scores = _overlap(source, np.stack(samples))
    best = int(np.argmax(scores))
    return float(scores[best]), samples[best]


def _supports(line, text):
    source = cv2.GaussianBlur(line.astype(np.float32), (3, 3), 0.6)
    match = _fit(source, text)
    if not match or match[0] < 0.92:
        return False
    overall, predicted = match
    cuts = np.linspace(0, line.shape[1], len(text) + 1, dtype=int)
    minimum = 0.82 if text.isascii() else 0.88
    for a, b in zip(cuts[:-1], cuts[1:], strict=True):
        if _overlap(source[:, a:b], predicted[:, a:b]) < minimum:
            return False
    for alt in _alternatives(text):
        rival = _fit(source, alt)
        # A one-character difference is diluted by averaging over the entire word.
        if not rival or (overall - rival[0]) * len(text) < 0.015:
            return False
    return True


def corroborate(clean, row, box, initial) -> str:
    """Revisit only glyph vetoes on dual-supported words. Abstain on missing evidence."""
    if initial not in ("uncertain", "fragment"):
        return initial
    text = row.get("value")
    angle = row.get("rotation", 0)
    if (
        not isinstance(text, str)
        or not re.fullmatch(r"[A-Za-z0-9]{2,6}|[一-龥]{3,8}", text)
        or angle not in (0, 90, 180, 270)
        or clean.ndim != 2
        or clean.dtype != np.uint8
    ):
        return initial
    x, y, r, b = box
    if not (0 <= x < r <= clean.shape[1] and 0 <= y < b <= clean.shape[0]):
        return initial
    line = np.rot90(clean[y:b, x:r], -int(angle) // 90)
    h, w = line.shape
    if not (12 <= h <= 64 and 5 * len(text) <= w <= 320 and line.max() == 1):
        return initial
    if not 0.30 <= line.mean() <= 0.80 or cv2.boundingRect(line) != (0, 0, w, h):
        return initial
    # A strong glyph fit can still be a perfectly spelled prefix. For a narrow
    # two-digit label require at least an entire digit advance of empty space.
    gap = clearance(clean, box, angle)
    compact = text.isdigit() and len(text) == 2 and w <= h
    if gap < (0.5 if compact else 0.9):
        return initial
    return "supported" if _supports(line, text) else initial
