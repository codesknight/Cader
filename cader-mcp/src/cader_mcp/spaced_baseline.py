"""Shift a wide-spaced MTEXT insertion point without changing the text or font.

Keep the original mask and the measured pilot separate. Only the final printed
sheet can verify that the limited choice of native alignment preserved the ink.
"""

from dataclasses import dataclass
from itertools import product
from statistics import median

import cv2
import numpy as np

from .spaced_metrics import _X, _Y, SIZE, _mtext, _read_proof
from .spaced_proof import validate_label


def specimens():
    """Probe column attachment and inline alignment separately from nominal size."""
    cases = [(7, 1, None, 2)]
    cases.extend(product((4, 7), (1.0, 1.2, 1.4), (0.8, 0.9, 1.0, 1.1, 1.25), (0, 1, 2)))
    n = 0
    for glyph, face, size in product("电图路", (1, 2, 3), (12, 14)):
        word = "   ".join([glyph] * 3)
        for left, head, body, vertical in cases:
            x, y = n % 30 * 195 + 35, n // 30 * 75 + 45
            height = round(size / (body or 1), 5)
            origin = [round(x / _X, 5), -round(y / _Y, 5)]
            label = _mtext(face, word, height, 1, 1, origin)
            if body is not None:
                label["paragraph"].update(body=body, left=left, head=head, vertical=vertical)
            yield label
            n += 1


@dataclass(frozen=True)
class Bearings:
    """Empirical body shifts per nominal height for the three supported faces."""

    lower: tuple[float, ...]
    middle: tuple[float, ...]

    def __post_init__(self):
        if (
            not isinstance(self.lower, tuple)
            or not isinstance(self.middle, tuple)
            or len(self.lower) != 3
            or len(self.middle) != 3
            or not all(
                0 <= mid <= low <= 0.32 and low > 0
                for low, mid in zip(self.lower, self.middle, strict=True)
            )
        ):
            raise ValueError("unstable alignment calibration")


def _measure(ink):
    if ink.shape != SIZE[::-1] or ink.dtype != np.uint8 or ink.max() != 1:
        raise ValueError("invalid alignment proof")
    shifts = {}
    for sample in specimens():
        p = sample["paragraph"]
        face = p["spaced"]
        x = round(sample["at"][0] * _X)
        y = round(-sample["at"][1] * _Y)
        tile = ink[y - 45 : y + 30, x - 15 : x + 172]
        lft, top, w, h = cv2.boundingRect(tile)
        if min(lft, top, w, h, 187 - lft - w, 75 - top - h) <= 0:
            raise ValueError("incomplete alignment proof")
        if "body" not in p:
            control = lft, top, w, h, int(tile.sum())
        elif p["body"] == p["head"] == 1 and p["left"] == 7:
            left, base, width, height, mass = control
            if (
                max(abs(left - lft), abs(w - width), abs(h - height)) > 2
                or abs(int(tile.sum()) / mass - 1) > 0.16
            ):
                raise ValueError("inconsistent calibration glyph")
            rate = (top - base + (h - height) / 2) / sample["height"]
            shifts.setdefault((p["vertical"], face), []).append(rate)

    def profile(mode):
        return tuple(median(shifts[mode, i]) for i in (1, 2, 3))

    if any(abs(d) > 0.07 for d in profile(2)):
        raise ValueError("shifted alignment controls")
    return Bearings(profile(0), profile(1))


def calibrate(batch, native, expected_pdf):
    return _measure(_read_proof(batch, native, expected_pdf, list(specimens())))


def propose(label, box, bearings):
    """Pick the closest predicted insertion point to the source lower-left bearing.

    The source bearing is a geometric prior. It does not establish the position
    of a missing CAD anchor. Only a uniform left-attached caption is eligible.
    """
    validate_label(label, box)
    p = label["paragraph"]
    if "body" in p or not isinstance(bearings, Bearings):
        raise ValueError("initial alignment required")
    if not 11 <= label["height"] <= 15:
        raise ValueError("outside measured size range")
    x, y = label["at"]
    target = 1 - box[3]
    choices = [(abs(target - y), None)]
    for mode, rates in enumerate((bearings.lower, bearings.middle)):
        shift = label["height"] * rates[p["spaced"] - 1]
        trial = dict(
            label, at=[x, round(y + shift, 5)], paragraph=dict(p, body=1, left=7, vertical=mode)
        )
        distance = abs(target - trial["at"][1])
        if distance + 0.25 < choices[0][0]:
            validate_label(trial, box)
            choices.append((distance, trial))
    return min(choices, key=lambda q: q[0])[1]


def samples(label, box, bearings):
    """Scan one device pixel around each measured height correction.

    Only keep movements toward the lower-left bearing. Do not vary width,
    font, height, horizontal coordinate or the string during the scan.
    """
    original = label["at"]
    if propose(label, box, bearings) is None:
        return
    target = 1 - box[3]
    p = label["paragraph"]
    for mode, rates in enumerate((bearings.lower, bearings.middle)):
        shift = label["height"] * rates[p["spaced"] - 1]
        for i in range(-20, 21):
            y = round(original[1] + shift + i / 20, 5)
            if abs(y - target) + 0.25 >= abs(original[1] - target):
                continue
            trial = dict(
                label,
                at=[original[0], y],
                paragraph=dict(p, body=1, left=7, vertical=mode),
            )
            validate_label(trial, box)
            yield trial


def choose(label, box, bearings, previous, prints):
    """Require an exact local control and choose only same-ink specimens.

    Prints must contain the unmodified control followed by every sample in
    order. Source and specimen masks include the two-pixel evaluation margin.
    This is not a delivery verdict. Verify the positions again on a new sheet.
    """
    shape = (box[3] - box[1] + 4, box[2] - box[0] + 4)

    def valid(mask):
        return (
            isinstance(mask, np.ndarray)
            and mask.shape == shape
            and mask.dtype == np.uint8
            and mask.max() == 1
            and mask.min() == 0
        )

    if not valid(previous):
        raise ValueError("invalid prior print")
    comparison = iter(prints)
    control = next(comparison, None)
    if not valid(control) or not np.array_equal(previous, control):
        raise ValueError("cannot reproduce the printed control")
    choices = []
    for trial, mask in zip(samples(label, box, bearings), comparison, strict=True):
        if not valid(mask):
            raise ValueError("invalid candidate print")
        if np.array_equal(previous, mask):
            choices.append(trial)
    return min(choices, key=lambda row: abs(row["at"][1] + box[3] - 1), default=None)
