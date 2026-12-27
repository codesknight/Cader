"""Clearance check for large axis-aligned panels in monochrome A3 proofs."""

from itertools import combinations

import numpy as np


def _runs(mask):
    limit = mask.shape[1] * 0.20
    for y in np.flatnonzero(mask.sum(axis=1) >= limit):
        changes = np.flatnonzero(np.diff(mask[y], prepend=False, append=False))
        for a, b in changes.reshape(-1, 2):
            if b - a >= limit:
                yield int(a), int(b - 1), int(y)


def inspect_frames(image, expected):
    """Require a 5 mm clear exterior band, allowing 0.5 mm for the border.

    Coordinates are inclusive pixels measured from the upper left. A detected
    rectangle is a panel candidate, not a verified sheet or title block.
    """
    if type(expected) is not int or expected < 1 or image.ndim != 2:
        raise ValueError("expected a positive frame count and grayscale proof")
    mask = image < 160
    h, w = mask.shape
    unit = w / 420
    tol = max(1, round(unit * 0.5))
    band = round(unit * 5)
    frames = []
    for (left, r, t), (x, u, b) in combinations(_runs(mask), 2):
        if b - t < h * 0.25 or max(abs(left - x), abs(r - u)) > tol:
            continue
        if any(
            max(abs(a - k) for a, k in zip(f["box"], (left, t, r, b), strict=True))
            <= tol
            for f in frames
        ):
            continue
        if not all(
            mask[t : b + 1, max(0, c - tol) : c + tol + 1].any(axis=1).all()
            for c in [left, r]
        ):
            continue
        issues = []
        if min(left, t, w - 1 - r, h - 1 - b) < band:
            issues.append("insufficient_margin")
        for name, crop in (
            ("left", mask[t : b + 1, max(0, left - band) : max(0, left - tol)]),
            ("right", mask[t : b + 1, r + tol + 1 : r + band + 1]),
            ("top", mask[max(0, t - band) : max(0, t - tol), left : r + 1]),
            ("bottom", mask[b + tol + 1 : b + band + 1, left : r + 1]),
        ):
            if crop.any():
                issues.append(name)
        frames.append(dict(box=[left, t, r, b], issues=issues))
    return dict(
        frames=frames,
        ok=len(frames) == expected and not any(f["issues"] for f in frames),
    )


def inspect_nested_sheet(image):
    """Separate binding-strip annotations from marks beyond the outer sheet.

    The input must be an A3 raster rotated to landscape. Require exactly one
    large outer contour enclosing one inner contour. No title-block approval.
    """
    if image.ndim != 2 or abs(image.shape[1] / image.shape[0] - 420 / 297) > 0.01:
        raise ValueError("expected landscape A3")
    h, w = image.shape
    frames = inspect_frames(image, 2)["frames"]
    large = [
        f["box"]
        for f in frames
        if f["box"][2] - f["box"][0] > 0.75 * w and f["box"][3] - f["box"][1] > 0.75 * h
    ]
    result = dict(ok=False, contours=large, exterior=None)
    if len(large) != 2:
        return result
    (left, t, r, b), (x, y, u, v) = sorted(large, key=lambda f: f[1])
    tol = max(1, round(w / 840))
    if min(x - left, y - t, r - u, b - v, left, t, w - r - 1, h - b - 1) <= tol:
        return result
    ink = image < 235
    outside = dict(
        left=ink[:, : left - tol],
        right=ink[:, r + tol + 1 :],
        top=ink[: t - tol, left - tol : r + tol + 1],
        bottom=ink[b + tol + 1 :, left - tol : r + tol + 1],
    )
    result["exterior"] = {k: int(np.count_nonzero(v)) for k, v in outside.items()}
    result["ok"] = not any(result["exterior"].values())
    return result
