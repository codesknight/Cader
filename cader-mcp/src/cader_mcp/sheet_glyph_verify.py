"""Verify isolated Chinese substitutions against the selected CAD bigfont and local OCR."""

from functools import cache
from pathlib import Path

import cv2
import numpy as np

from .sheet_fonts import fit_hz


@cache
def _recognizer():
    # An optional check must never trigger RapidOCR's automatic model download.
    import rapidocr

    path = Path(rapidocr.__file__).parent / "models" / "PP-OCRv6_rec_small.onnx"
    if path.is_file():
        return rapidocr.RapidOCR(
            params={
                "Rec.model_path": str(path),
                "EngineConfig.onnxruntime.intra_op_num_threads": 2,
                "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            }
        )._load_rec_model()


def read_images(images):
    """Run local recognition without a candidate string, failing closed on model errors."""
    try:
        from rapidocr.ch_ppocr_rec.typings import TextRecInput

        rec = _recognizer()
        if rec is None:
            return ()
        output = rec(TextRecInput(img=images))
        return tuple(zip(output.txts, output.scores, strict=True))
    except Exception:
        # Backend and model errors are a veto on this optional correction.
        return ()


def _reread(line):
    """Read the tight and padded crops without either proposed string."""
    return read_images(
        [
            cv2.cvtColor(255 - 255 * np.pad(line, pad), cv2.COLOR_GRAY2BGR)
            for pad in (0, round(line.shape[0] * 0.15))
        ]
    )


def _improvement(patch, old, new, margin):
    for image in (cv2.resize(patch, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST), patch):
        previous = fit_hz(image, old)
        proposed = fit_hz(image, new)
        if (
            not previous
            or not proposed
            or not 0.65 < proposed["ink_ratio"] < 1.5
            or proposed["score"] < 0.67
            or proposed["score"] <= previous["score"] + margin
        ):
            return
    return proposed


def verify(glyph, turn, value, alternate):
    """Return the exact style used for the proof, or abstain. Never edit identifiers."""
    if (
        turn not in (0, 90, 270)
        or not 3 <= len(value) <= 16
        or len(value) != len(alternate)
        or any(c.isnumeric() or not "\u4e00" <= c <= "\u9fff" for c in value + alternate)
    ):
        return
    changed = [j for j, c in enumerate(value) if c != alternate[j]]
    if len(changed) != 1:
        return
    j = changed[0]
    line = np.rot90(glyph, -(turn // 90))
    # Require exactly one distinct ink run per character. Never split a touching pair.
    edges = np.diff(np.r_[False, line.any(axis=0), False])
    runs = np.flatnonzero(edges).reshape(-1, 2)
    if len(runs) != len(value) or line.shape[0] < 10:
        return
    widths = runs[:, 1] - runs[:, 0]
    pitch = line.shape[1] / len(value)
    if min(widths) < 6 or any(
        abs((start + end) / 2 - (i + 0.5) * pitch) > 0.25 * pitch
        for i, (start, end) in enumerate(runs)
    ):
        return
    left, right = runs[j]
    char = line[:, left:right]
    # Whole-line averaging dilutes a one-glyph change. Demand the full margin on
    # that glyph and a strict improvement on the entire line, at both scales.
    if not _improvement(char, value[j], alternate[j], 0.045):
        return
    line_fit = _improvement(line, value, alternate, 0)
    if not line_fit:
        return
    reads = _reread(line)
    if len(reads) == 2 and all(text == alternate and 0.95 <= score <= 1 for text, score in reads):
        return line_fit
