"""Confirm single-character proposals on isolated small binary crops."""

import re
from pathlib import Path

import numpy as np

from . import cad_ocr
from .sheet_font_inventory import direct


def load_model(path, sha256):
    """An experiment supplies the expected digest explicitly. Do not discover arbitrary files."""
    file = Path(path).absolute()
    if (
        not isinstance(sha256, str)
        or not re.fullmatch("[0-9a-f]{64}", sha256)
        or not file.is_file()
        or not direct(file)
        or file.resolve(strict=True) != file
        or not file.is_relative_to(Path.cwd().resolve())
        or file.stat().st_size > cad_ocr.MAX_SIZE
    ):
        raise ValueError("unverified single-character model")
    with file.open("rb") as stream:
        return cad_ocr.decode(stream.read(cad_ocr.MAX_SIZE + 1), sha256)


def eligible(line):
    return (
        isinstance(line, np.ndarray)
        and line.dtype in (np.bool_, np.uint8)
        and line.ndim == 2
        and 7 <= line.shape[0] <= 19
        and 0.24 * line.shape[0] <= line.shape[1] <= 1.7 * line.shape[0]
        and line.max() == 1
        and 0.07 <= line.mean() <= 0.72
        and line[0].any()
        and line[-1].any()
        and line[:, 0].any()
        and line[:, -1].any()
    )


def confirm(line, value, model):
    """Never choose content from the proposed label or split a disconnected radical."""
    if model is None or not cad_ocr.valid_symbol(value) or not eligible(line):
        return False
    result = model.classify([line])[0]
    return bool(result and model.accepts(result) and result["text"] == value)


def isolated(ink, box, angle):
    """Veto fragments of spaced words even when the crop reads correctly in isolation."""
    if angle not in (0, 90, 180, 270) or ink.ndim != 2:
        return False
    x, y, r, b = box
    if not (0 <= x < r <= ink.shape[1] and 0 <= y < b <= ink.shape[0]):
        return False
    h = (r - x) if angle % 180 else (b - y)
    if not 7 <= h <= 19:
        return False
    radius = 2 * h
    if angle % 180:
        sides = [ink[max(0, y - radius) : y, x:r][::-1].T, ink[b : b + radius, x:r].T]
    else:
        sides = [ink[y:b, max(0, x - radius) : x][:, ::-1], ink[y:b, r : r + radius]]
    for side in sides:
        # A solitary axial line is not evidence of a text run. Multiple columns
        # spanning half the original height are enough to require manual review.
        if side.any(axis=0).sum() >= 2 and side.any(axis=1).sum() * 2 >= h:
            return False
    return True
