"""Bounded layout proposals for tight, left-baseline TEXT. Never a print acceptance."""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from pathlib import Path
from statistics import median

VERSION = "cader.small-text.print.v1"
STYLES = ("CADER", "CADER_SONG")


def _sha(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value) is not None


def holdout(data, source_sha256):
    """Pool per-sheet residuals equally. A known source can never train its own proposal."""
    if not _sha(source_sha256) or data.get("schema") != VERSION or not data.get("sheets"):
        raise ValueError("invalid calibration or source digest")
    groups = defaultdict(list)
    for source, sheet in data["sheets"].items():
        if not _sha(source) or not _sha(sheet["proof"]):
            raise ValueError("invalid calibration evidence")
        if source == source_sha256:
            continue
        for name, group in sheet["profiles"].items():
            n, offsets = group["n"], group["offsets"]
            if (
                name not in {f"{style}/{turn}" for style in STYLES for turn in (0, 90, 270)}
                or type(n) is not int
                or n < 1
                or len(offsets) != 4
                or any(type(v) not in (int, float) or not -4 <= v <= 4 for v in offsets)
            ):
                raise ValueError("invalid layout profile")
            if n >= 8:
                groups[name].append(offsets)
    model = {}
    for name, profiles in groups.items():
        dx, dy, dw, dh = zip(*profiles, strict=True)

        def dimension(errors):
            # Only change size if every supporting sheet agrees on its sign.
            if min(errors) <= 0 <= max(errors) or abs(median(errors)) < 0.18:
                return 0.0
            return median(errors)

        model[name] = median(dx), median(dy), dimension(dw), dimension(dh)
    return model


def load_model(path, source_sha256):
    file = Path(path)
    if file.stat().st_size > 1_000_000:
        raise ValueError("oversize layout model")
    return holdout(json.loads(file.read_bytes()), source_sha256)


def features(label, box):
    """Upright page-pixel size and the font's visible left and descent bearings."""
    from .sheet_metrics import bounds

    x, y, r, b = box
    turn = label.get("rotation", 0)
    style = label.get("style", "CADER")
    anchor = {0: [x, 1 - b], 90: [r - 1, 1 - b], 270: [x, -y]}.get(turn)
    w, h = (b - y, r - x) if turn else (r - x, b - y)
    if (
        label.get("type") != "TEXT"
        or label.get("align")
        or style not in STYLES
        or not anchor
        or label.get("at") != anchor
        or not 7 <= h <= 19
        or not 2 <= w <= 240
        or not 0.36 <= label["factor"] <= 1.52
        or not 1 <= label["height"] <= 32
    ):
        return
    glyph = bounds(style, label["value"])
    if glyph:
        scale = label["height"] / glyph.cap
        left, descent = glyph.left * scale * label["factor"], glyph.descent * scale
        return f"{style}/{int(turn)}", w, h, left, descent


def _clamp(v, low, high):
    return max(low, min(high, v))


def compensate(label, box, model, *, allow_scale=False):
    """Shift along the baseline and its normal. Size changes are experimental."""
    result = label.copy()
    inputs = features(label, box)
    if not inputs or inputs[0] not in model:
        return result
    group, w, h, left, descent = inputs
    dx, dy, dw, dh = model[group]
    if not allow_scale:
        dw = dh = 0.0
    # Ink center is measured relative to the target center in upright pixel coordinates.
    # Scaling acts about the bottom-left insertion point, not the ink center.
    sy = h / _clamp(h + dh, h / 1.09, h / 0.91)
    sx = w / _clamp(w + dw, w / 1.09, w / 0.91)
    factor = label["factor"] * _clamp(sx / sy, 0.91, 1.09)
    factor = _clamp(factor, 0.36, 1.52)
    sx = sy * factor / label["factor"]
    du = (w - 1) * (1 - sx) / 2 - sx * (left + dx)
    dv = (1 - h) * (1 - sy) / 2 - sy * (descent + dy)
    distance = math.hypot(du, dv)
    if distance > 2.249:
        du, dv = du * 2.249 / distance, dv * 2.249 / distance
    turn = label.get("rotation", 0)
    tx, ty = {0: (du, -dv), 90: (dv, du), 270: (-dv, -du)}[turn]
    at = [round(label["at"][0] + tx, 4), round(label["at"][1] + ty, 4)]
    if at[0] < 0 or at[1] > 0:
        return result
    result["at"] = at
    if allow_scale:
        result.update(height=round(sy * label["height"], 4), factor=round(factor, 5))
    return result
