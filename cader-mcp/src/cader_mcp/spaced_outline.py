"""Recover an MTEXT baseline from filled AutoCAD pilot outlines.

Use only a verified local A3 test plate. Its searchable PDF text is invisible.
A proposal still requires a fresh same-site plot, DWG readback and independent
content review. There is no permission to write or deliver here.
"""

import io
import re
from dataclasses import dataclass

import numpy as np

from .spaced_baseline import samples
from .spaced_device import read_glyphs
from .spaced_proof import validate_label
from .text_phase_fit import _device

_CLIP = rb"q 0 0 m 9921 0 l 9921 7015 l 0 7015 l 0 0 l W n "
_BLACK = _CLIP + rb"0 0 0 RG 0 0 0 rg /DeviceGray CS /GT255 gs "
_GLYPH = re.compile(rb"q 1 0 0 1 (\d{1,4}) (\d{1,4}) cm ([-\d mlh]+)f Q")
_FONT = rb"/F\d+ \d+(?:\.\d+)? Tf"
_SEARCH = re.compile(
    rb" BT 1 0 0 1 \d+ \d+ Tm -?\d+(?:\.\d+)? Tc \d+(?:\.\d+)? Tz 3 Tr <[a-fA-F0-9]+> Tj ET"
)


@dataclass(frozen=True)
class Outline:
    topology: tuple[bytes, ...]
    points: np.ndarray


def _decode(stream, labels):
    """Restrict paint to this driver's integer polygon template. Reject other paths."""
    data = b" ".join(stream.split())
    runs = _SEARCH.split(data)
    if len(runs) != len(labels) + 1 or runs[-1] != b" EMC Q":
        raise ValueError("missing invisible text or unsupported paint")
    restart = True
    output = []
    for i, (run, label) in enumerate(zip(runs[:-1], labels, strict=True)):
        prefix = b" Q " + _BLACK if restart else b" "
        if i == 0:
            prefix = b"0.12 0 0 0.12 0 0 cm " + _BLACK + b"/OC /oc1 BDC "
        if not run.startswith(prefix):
            raise ValueError("unexpected device transform")
        pos = len(prefix)
        marks = []
        paths = []
        for _ in label["value"].split():
            m = _GLYPH.match(run, pos)
            if not m:
                raise ValueError("missing filled glyph")
            x, y, body = m.groups()
            pts = re.findall(rb"(-?\d{1,4}) (-?\d{1,4}) ([ml]) ", body)
            commands = re.sub(rb"-?\d{1,4} -?\d{1,4} ([ml]) ", rb"\1", body).replace(b" ", b"")
            if len(pts) != len(commands.replace(b"h", b"")) or not re.fullmatch(
                rb"(?:ml{2,}h+)+", commands
            ):
                raise ValueError("unsupported polygon")
            marks.append(commands)
            paths.extend((int(x) + int(a), int(y) + int(b)) for a, b, _ in pts)
            if run[m.end() : m.end() + 1] != b" ":
                raise ValueError("invalid path separator")
            pos = m.end() + 1
        rest = run[pos:]
        restart = rest.startswith(b"EMC Q ")
        pattern = rb"EMC Q " + _CLIP + _FONT + rb" /OC /oc1 BDC" if restart else _FONT
        xy = np.array(paths, dtype=np.int32)
        if (
            not re.fullmatch(pattern, rest)
            or not len(paths)
            or np.any(xy <= 0)
            or np.any(xy >= [9921, 7015])
        ):
            raise ValueError("unrecognized or clipped paint")
        output.append(Outline(tuple(marks), xy))
    return output


def read_plate(raw, expected_pdf, labels):
    """Read a hash-pinned, readback-verified local specimen in emission order."""
    from pdfminer.pdfpage import PDFPage
    from pdfminer.pdftypes import resolve1

    read_glyphs(raw, expected_pdf, labels)
    (page,) = PDFPage.get_pages(io.BytesIO(raw))
    stream = b"\n".join(resolve1(c).get_data() for c in page.contents)
    if len(stream) > 32_000_000:
        raise ValueError("oversized pilot")
    return _decode(stream, labels)


def _series(labels, registration, printed, paths):
    _device(registration.size, 600, (1191, 842))
    w, h = registration.size
    units = 600 / 25.4 * min(420 / w, 297 / h)
    wx, wy, ws = registration.applied
    if not paths or len(paths) != len(labels):
        raise ValueError("missing pilot samples")
    control = paths[0]
    travel = []
    offsets = []
    for label, device, outline in zip(labels, printed, paths, strict=True):
        pos = np.asarray(device["at"], dtype=float)
        if (
            pos.shape != (2,)
            or not np.isfinite(pos).all()
            or device != dict(label, at=device["at"], height=round(label["height"] / (1 + ws), 7))
            or outline.topology != control.topology
            or outline.points.shape != control.points.shape
            or outline.points.ndim != 2
            or outline.points.shape[1] != 2
            or outline.points.dtype != np.int32
            or np.any(outline.points <= 0)
            or np.any(outline.points >= [9921, 7015])
        ):
            raise ValueError("pilot style or contour mismatch")
        expected = (np.asarray(label["at"]) + [w / 2 * ws - wx, wy - h / 2 * ws]) / (1 + ws)
        shift = pos - expected
        if not travel and abs(shift[1]) > 1e-6:
            raise ValueError("misplaced control")
        travel.append(pos - printed[0]["at"])
        offsets.append(outline.points - control.points)
    at = np.asarray(travel)
    delta = np.asarray(offsets)
    if (
        not len(control.points)
        or np.ptp(delta, axis=1).max() > 1
        or np.max(abs(delta[:, :, 0] - at[:, 0, None] * units)) > 2
    ):
        raise ValueError("nonrigid pilot")
    return units, at[:, 1], delta[:, :, 1]


def predict(original, box, bearings, registration, printed, paths):
    """Fit physical dots per unit and two alignment shifts from a coarse plate."""
    labels = [original, *samples(original, box, bearings)]
    units, y, dy = _series(labels, registration, printed, paths)
    mode = np.array([q["paragraph"]["vertical"] for q in labels])
    design = np.column_stack([y, mode == 0, mode == 1])
    mean = dy.mean(axis=1)
    beta, _, rank, _ = np.linalg.lstsq(design, mean, rcond=None)
    slope, low, mid = beta
    if (
        rank != 3
        or min(sum(mode == 0), sum(mode == 1)) < 5
        or abs(slope / units - 1) > 0.0005
        or np.max(abs(design @ beta - mean)) > 0.1
        or not low < mid < 0
    ):
        raise ValueError("unstable outline fit")
    x, old = original["at"]
    target = 1 - box[3]
    choices = []
    for v, bias in enumerate((low, mid)):
        move = float(-bias / slope * (1 + registration.applied[2]))
        proposed = round(old + move, 5)
        dist = abs(proposed - target)
        scan = [q["at"][1] for q in labels if q["paragraph"]["vertical"] == v]
        if dist + 0.25 < abs(old - target) and min(scan) <= proposed <= max(scan):
            result = dict(
                original,
                at=[x, proposed],
                paragraph=dict(original["paragraph"], body=1, left=7, vertical=v),
            )
            validate_label(result, box)
            choices.append((dist, v, result))
    return min(choices)[2] if choices else None


def refine(original, box, trial, registration, labels, printed, paths, control):
    """Check a horizontal sweep. Return a tested position or an unresolved bracket.

    All test marks share the original physical Y up to the small movement under
    test. Repositioning them vertically on the plate changes rounding behavior.
    """
    validate_label(original, box)
    validate_label(trial, box)
    x, y = trial["at"]
    if (
        "body" in original["paragraph"]
        or "body" not in trial["paragraph"]
        or trial
        != dict(
            original,
            at=[original["at"][0], y],
            paragraph=dict(
                original["paragraph"], body=1, left=7, vertical=trial["paragraph"]["vertical"]
            ),
        )
        or not 3 <= len(labels) <= 256
        or labels[0] != original
    ):
        raise ValueError("invalid alignment sweep")
    _, travel, delta = _series(labels, registration, printed, paths)
    if (
        control.topology != paths[0].topology
        or not np.array_equal(control.points[:, 1], paths[0].points[:, 1])
        or np.ptp(control.points[:, 0] - paths[0].points[:, 0]) > 1
    ):
        raise ValueError("different control ink")
    levels = []
    for i, mark in enumerate(labels[1:], 1):
        validate_label(mark, box)
        z = mark["at"][1]
        if (
            mark != dict(trial, at=[x, z])
            or abs(z - y) > 0.04
            or abs(z + box[3] - 1) + 0.25 >= abs(original["at"][1] + box[3] - 1)
            or abs(travel[i] - (z - original["at"][1]) / (1 + registration.applied[2])) > 1e-6
        ):
            raise ValueError("changed style or physical row")
        levels.append(z)
    shifts = delta[1:]
    sign = np.sign(levels[-1] - levels[0])
    if (
        not np.all(sign * np.diff(levels) > 0)
        or np.abs(shifts).max() > 1
        or np.any(sign * np.diff(shifts, axis=0) < 0)
    ):
        raise ValueError("unordered sweep")
    hits = np.flatnonzero((shifts == 0).all(axis=1))
    if hits.size:
        return labels[1 + hits[len(hits) // 2]], None
    edges = np.flatnonzero(np.diff(np.sign(shifts.sum(axis=1))))
    if len(edges) != 1:
        return None, None
    j = int(edges[0])
    return None, tuple(sorted(levels[j : j + 2]))
