"""Measure transfer of Chinese MTEXT spacing from an independent AutoCAD print.

The calibration page contains only repeated synthetic glyphs. Measurements apply
to upright specimens on the matching A3 plot grid, never to source CAD edits.
"""

import re
import shutil
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from .sheet_paragraph import content
from .small_spaced import _groups, _spacing

SIZE = (5940, 4200)
_LETTERS = "图电量原配路"
_FACES = (1, 2, 3)
_TRACK = (0.92, 1.0, 1.10)
# A3 physical size versus the integer-point media box used by this plotter.
_X = 420 * 72 / (25.4 * 1191)
_Y = 297 * 72 / (25.4 * 842)


def _mtext(face, value, height, width, track, point):
    row = dict(
        type="MTEXT",
        value=value,
        layer="LABELS",
        at=point,
        height=height,
        factor=1,
        paragraph=dict(head=1, vertical=2, spaced=face, track=track, width=width),
    )
    content(row)
    return row


def specimens():
    """Each adjacent pair has identical glyphs to cancel unknown side bearings."""
    samples = product(_LETTERS, _FACES, _TRACK, (11, 14, 18), (0.76, 1, 1.14), range(1, 5))
    for n, (glyph, face, track, height, width, gap) in enumerate(samples):
        x = n % 32 * 184 + 21
        y = n // 32 * 66 + 43
        value = glyph + " " * gap + glyph
        yield _mtext(face, value, height, width, track, [x, -y])


@dataclass(frozen=True)
class Metric:
    face: int
    track: float
    spaces: int
    advance: float
    center: float
    bottom: float
    height: float
    width: float
    density: float

    def __post_init__(self):
        if (
            type(self.face) is not int
            or self.face not in _FACES
            or type(self.spaces) is not int
            or not 1 <= self.spaces <= 4
            or type(self.track) is not float
            or self.track not in _TRACK
            or not 1.25 <= self.advance <= 5
            or not 0.2 <= self.center <= 1.2
            or not -0.4 <= self.bottom <= 0.4
            or not 1 <= self.height <= 1.8
            or not 0.7 <= self.width <= 1.9
            or not 0 < self.density < 1
        ):
            raise ValueError("invalid font measurement")


def _pair(page, s):
    x, z = s["at"]
    y = -z
    tile = page[y - 43 : y + 23, x - 16 : x + 168]
    left, top, width, height = cv2.boundingRect(tile)
    if min(left, top, 184 - left - width, 66 - top - height) < 3:
        raise ValueError("clipped specimen")
    split = left + width // 2
    start, t, a, b = cv2.boundingRect(tile[:, :split])
    r, u, c, d = cv2.boundingRect(tile[:, split:])
    first = start + a / 2
    second = split + r + c / 2
    size = s["height"]
    unit = size * s["paragraph"]["width"]
    if (
        min(a, b, c, d) < 4
        or abs(a - c) > 3
        or abs(t - u) > 2
        or abs(b - d) > 2
        or not 1.0 <= height / size <= 1.8
        or not 1.25 <= (second - first) / unit <= 5.0
    ):
        raise ValueError("unstable repeated glyph")
    return (
        (second - first) / unit,
        (first + x - 16 - x * _X) / unit,
        (top + height + y - 43 - y * _Y) / size,
        height / size,
        (a + c) / (2 * unit),
        int(tile.sum()) / ((a + c) * height),
    )


def _measure(page):
    if (
        not isinstance(page, np.ndarray)
        or page.dtype != np.uint8
        or page.shape != SIZE[::-1]
        or page.max() != 1
    ):
        raise ValueError("expected a binary A3 proof")
    groups = {}
    for sample in specimens():
        fmt = sample["paragraph"]
        key = fmt["spaced"], fmt["track"], len(sample["value"]) - 2
        groups.setdefault(key, []).append(_pair(page, sample))
    metrics = []
    for key, group in sorted(groups.items()):
        if np.std(group, axis=0)[0] > 0.085:
            raise ValueError("unstable font advance")
        metrics.append(Metric(*key, *map(float, np.median(group, axis=0))))
    # Increasing the number of literal spaces must increase center distance.
    for start in range(0, len(metrics), 4):
        steps = np.diff([m.advance for m in metrics[start : start + 4]])
        if steps.min() < 0.22 or steps.max() > 0.91 or np.ptp(steps) > 0.12:
            raise ValueError("inconsistent space measurement")
    return tuple(metrics)


def calibrate(batch, native, expected_pdf):
    """Bind a caller-pinned pilot PDF to the synthetic batch and DWG readback."""
    return _measure(_read_proof(batch, native, expected_pdf, list(specimens())))


def _read_proof(batch, native, expected_pdf, samples):
    from .corpus_audit import digest
    from .sheet_feedback import raster
    from .sheet_live import verify_entities
    from .small_replay import read

    report = read(native / "report.json")
    if (
        report.get("ok") is not True
        or report.get("verified_entities") != len(samples)
        or report.get("counts") != {"MTEXT": len(samples)}
        or report.get("correction_passes") != 0
        or report.get("redraw_passes") != 1
        or report.get("dwg_sha256") != digest(native / "result.dwg")
        or report.get("batch_sha256") != digest(batch)
        or read(batch) != {"entities": samples}
    ):
        raise ValueError("unverified calibration batch")
    verify_entities(native, samples, layout=True)
    with TemporaryDirectory(dir=native.parent) as tmp:
        target = Path(tmp) / "proof.pdf"
        shutil.copyfile(native / "proof.pdf", target)
        if digest(target) != expected_pdf:
            raise ValueError("changed calibration PDF")
        return raster(Path(tmp), "proof", SIZE)


@dataclass(frozen=True)
class Hypothesis:
    """Offsets use upright pixel coordinates relative to the top left of the crop."""

    metric: Metric
    value: str
    shape: tuple[int, int]
    size: float
    width: float
    dx: float
    bottom: float
    cost: float

    def specimen(self, left, top):
        """Compensate for the measured A3 grid at this neutral specimen site."""
        if not (
            type(left) is int
            and type(top) is int
            and 8 <= left <= SIZE[0] - self.shape[1] - 8
            and 8 <= top <= SIZE[1] - self.shape[0] - 8
        ):
            raise ValueError("invalid specimen site")
        return _mtext(
            self.metric.face,
            self.value,
            self.size,
            self.width,
            self.metric.track,
            [round((left + self.dx) / _X, 5), -round((top + self.bottom) / _Y, 5)],
        )

    def place(self, registration, box):
        """Undo the frozen print transform only for the proposed new entity."""
        from .spaced_proof import validate_label
        from .text_phase_fit import _device

        _device(registration.size, 600, (1191, 842))
        w, h = registration.size
        x, y, r, b = box
        if (
            any(type(c) is not int for c in box)
            or not 3 <= x < r <= w - 3
            or not 3 <= y < b <= h - 3
            or (b - y, r - x) != self.shape
        ):
            raise ValueError("different caption area")
        wx, wy, scale = registration.applied
        at = [
            round((x + self.dx) / _X * (1 + scale) + wx - w / 2 * scale, 5),
            -round((y + self.bottom) / _Y * (1 + scale) + wy - h / 2 * scale, 5),
        ]
        label = _mtext(
            self.metric.face,
            self.value,
            round(self.size * (1 + scale), 5),
            self.width,
            self.metric.track,
            at,
        )
        validate_label(label, box)
        return label


def predict(gray, value, pitch, metrics):
    """Rank print hypotheses for evenly spaced Han captions without OCR or reference labels."""
    if (
        not isinstance(gray, np.ndarray)
        or gray.dtype != np.uint8
        or gray.ndim != 2
        or not 12 <= gray.shape[0] <= 24
        or not 12 <= gray.shape[1] <= 212
        or type(pitch) not in (int, float)
        or not 7 <= pitch <= 28
        or not isinstance(value, str)
        or not re.fullmatch(r"[\u3400-\u9fff](?: {1,4}[\u3400-\u9fff]){1,7}", value)
        or len(value) > 24
        or len(set(re.findall(" +", value))) != 1
        or _spacing(gray, value.replace(" ", ""), pitch) != value
    ):
        raise ValueError("unmeasurable caption")
    groups = _groups(gray, pitch * 0.30)
    centers = np.mean(groups, axis=1)
    if len(groups) != len(value.replace(" ", "")):
        raise ValueError("unresolved glyphs")
    distance = float((centers[-1] - centers[0]) / (len(centers) - 1))
    if np.max(np.abs(centers - centers[0] - np.arange(len(centers)) * distance)) > 0.21 * pitch:
        raise ValueError("uneven glyph centers")
    gap = len(re.search(" +", value)[0])
    ink = gray < 224
    _, top, _, height = cv2.boundingRect(ink.astype(np.uint8))
    width = float(np.mean([r - start for start, r in groups]))
    density = int(ink.sum()) / (height * width * len(groups))
    candidates = []
    if (
        not isinstance(metrics, tuple)
        or len(metrics) != 36
        or any(not isinstance(m, Metric) for m in metrics)
        or {(m.face, m.track, m.spaces) for m in metrics}
        != set(product(_FACES, _TRACK, range(1, 5)))
    ):
        raise ValueError("incomplete measurement set")
    for m in metrics:
        if m.spaces != gap:
            continue
        unit = distance / m.advance
        size = height / m.height
        factor = unit / size
        if not 0.48 <= factor <= 1.55:
            continue
        dx = float(centers[0]) - unit * m.center
        bottom = top + height - size * m.bottom
        if abs(dx) > 3 or abs(bottom - gray.shape[0] + 1) > 3:
            continue
        # First align the character centers. Then minimize departure from
        # the observed glyph widths and the average foreground coverage.
        cost = abs(m.width * unit - width) / width + 0.55 * abs(m.density - density)
        candidates.append(
            Hypothesis(
                m, value, gray.shape, round(size, 5), round(factor, 5), dx, bottom, float(cost)
            )
        )
    return sorted(candidates, key=lambda p: (p.cost, p.metric.face, p.metric.track))


def refine(hypotheses, registration, box, actual, printed):
    """Recenter isolated samples using the first measured print's vertical drift.

    Only propose new specimens, keeping every original character. The caller
    still has to rank actual prints and independently check the final page.
    """
    from .spaced_proof import validate_label

    if (
        not hypotheses
        or not isinstance(actual, np.ndarray)
        or not np.array_equal([box[3] - box[1] + 4, box[2] - box[0] + 4], actual.shape)
    ):
        raise ValueError("different print bounds")
    for image in (actual, printed):
        if (
            not isinstance(image, np.ndarray)
            or image.shape != actual.shape
            or image.dtype != np.uint8
            or image.max() != 1
        ):
            raise ValueError("invalid correction mask")
    if actual.sum() != actual[2:-2, 2:-2].sum():
        raise ValueError("shared caption margin")
    left, top, width, height = cv2.boundingRect(actual)
    start, measured, w, h = cv2.boundingRect(printed)
    drift = top + height / 2 - measured - h / 2
    horizontal = left + width / 2 - start - w / 2
    if abs(drift) > 2.5 or abs(h - height) > 3 or abs(horizontal) > 2.5 or abs(width - w) > 4:
        raise ValueError("unreliable baseline")
    for prediction in hypotheses:
        if prediction.value != hypotheses[0].value:
            raise ValueError("changed specimen text")
        try:
            row = prediction.place(registration, box)
        except ValueError:
            continue
        x, y = row["at"]
        fmt = row["paragraph"]
        for size, stretch, dx, dy in product(
            (1, 0.965), (1, 0.983, 1.017), (0, -0.75 if horizontal < 0 else 0.75), (0, -0.5, 0.5)
        ):
            trial = dict(
                row,
                at=[round(x + dx, 5), round(y - drift - dy, 5)],
                height=round(row["height"] * size, 5),
                paragraph=dict(fmt, width=round(fmt["width"] * stretch / size, 5)),
            )
            if trial == row:
                continue
            try:
                validate_label(trial, box)
            except ValueError:
                continue
            yield trial
