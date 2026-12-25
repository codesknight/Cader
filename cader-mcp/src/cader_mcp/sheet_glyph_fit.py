"""Fit individual advance widths from a native plot without changing the text or anchor."""

import math

import cv2
import numpy as np

from .sheet_fidelity import similarity
from .sheet_metrics import bounds


def spans(image, count):
    """Use whitespace only. Do not invent a split through a connected component."""
    active = np.any(image, axis=0)
    transitions = np.flatnonzero(np.diff(np.r_[False, active, False]))
    if len(transitions) != count * 2:
        return
    result = []
    for lo, hi in transitions.reshape(-1, 2):
        _, y, w, h = cv2.boundingRect(image[:, lo:hi])
        if w < 3 or h < 4:
            return
        result.append((float((lo + hi - 1) / 2), y + (h - 1) / 2, w, h))
    return np.array(result, float)


def stroke(mask):
    """Estimate typical stroke width from the distance to a local medial ridge."""
    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    peaks = (dist == cv2.dilate(dist, np.ones((3, 3), np.uint8))) & (dist > 0)
    return float(np.median(2 * dist[peaks])) if peaks.any() else 0.0


def evaluate(ref, raw, n):
    a, b = spans(ref, n), spans(raw, n)
    if a is None or b is None:
        return
    gap = (
        np.diff(a[:, 0] - b[:, 0]) - np.convolve(a[:, 2] - b[:, 2], [0.5, 0.5], "valid")
        if n > 1
        else np.zeros(1)
    )
    return dict(
        gap=float(np.abs(gap).mean()),
        stroke=abs(stroke(ref) - stroke(raw)),
        center=float(np.linalg.norm(a[:, :2] - b[:, :2], axis=1).mean()),
    )


def choose_face(text, ref, raw):
    ratio = stroke(ref) / max(1, stroke(raw))
    if ratio < 0.9:
        # Keep the native Song trial. An inline SimSun override in mixed
        # sheets produced different glyphs in unrelated cells after reopening.
        return 0
    if ratio > 1.08 and text.isascii() and not text.isdigit():
        return 3
    return 1 if ratio > 1.03 else 0


def fit(row, ref, raw, mode):
    """Invert measured centre offsets to successive pen advances, including the final bearing.

    Each character is centred within its pitch. Changing its width moves the
    centre by half the pitch difference. The last advance controls the global
    origin through the middle attachment. All adjustments must survive replot.
    """
    text = row["value"]
    n = len(text)
    if not 1 <= n <= 8 or any(c.isspace() for c in text):
        return
    a, b = spans(ref, n), spans(raw, n)
    if a is None or b is None or not raw.any() or similarity(ref, raw)[0] < 0.36:
        return
    if any(not (0.45 < x < 2.2) for x in a[:, 2] / b[:, 2]):
        return
    p = row["paragraph"]
    old = np.array(p.get("runs") or [[row["factor"], p["track"]] for _ in text], float)
    if "tail" in p:
        old[-1, 1] = p["tail"]
    face = p.get("family", 0)
    original = row["height"]
    metrics = [bounds("CADER", ch) for ch in text]
    if not all(metrics):
        return
    pitches = np.array([m.advance / m.cap for m in metrics]) * original * old[:, 0]
    if min(pitches) < 6:
        return
    nominal = np.array([ch.isalnum() for ch in text])
    if not any(nominal):
        return
    sy = np.median(a[nominal, 3] / b[nominal, 3])
    if not 0.8 < sy < 1.25:
        return
    sx = np.clip(a[:, 2] / b[:, 2], 0.78, 1.29)
    if mode == "face":
        face = choose_face(text, ref, raw)
        if not face:
            return
    if mode == "spaced":
        # Explore a stronger stroke only when the print lost mass.
        strength = np.clip(math.sqrt(float(ref.sum()) / max(1, int(raw.sum()))) - 1, -0.045, 0.075)
        sx *= 1 + strength
        sy *= 1 + strength * 0.42
    if mode in ("adjusted", "spaced"):
        sx = 1 + 0.72 * (sx - 1)
    sy = float(np.clip(sy, 0.91, 1.1))
    err = a[:, 0] - b[:, 0]
    shifts = pitches * (sx - 1)
    advance = pitches * old[:, 1]
    advance[:-1] += np.diff(err - shifts / 2)
    advance[-1] += shifts[-1] - 2 * err[-1]
    tracking = np.clip(advance / (pitches * sx), 0.76, 1.4)
    widths = old[:, 0] * sx / sy
    if min(widths) < 0.26 or max(widths) > 1.9:
        return
    size = round(original * sy, 5)
    dy = float(np.median((b[:, 1] - a[:, 1])[nominal]))
    head = min(1.44, max(1.0, 1 + ((p["head"] - 1) * original + 2 * dy) / size))
    pairs = [
        [round(float(w), 5), round(float(t), 5)] for w, t in zip(widths, tracking, strict=True)
    ]
    return dict(
        row,
        height=size,
        factor=round(float(widths.mean()), 5),
        paragraph=dict(
            vertical=2,
            head=round(head, 5),
            track=round(float(tracking.mean()), 5),
            runs=pairs,
            family=face,
        ),
    )
