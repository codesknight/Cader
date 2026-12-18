"""Bounded, unclassified source-circle measurements; never a drawing plan."""

import math

SAMPLES = 256


def _profile(density, circle):
    import cv2
    import numpy as np

    cx, cy, radius = circle
    angles = np.arange(SAMPLES) * (2 * math.pi / SAMPLES)
    directions = np.column_stack((np.cos(angles), np.sin(angles)))
    offsets = np.linspace(-3, 3, 49)
    points = np.array([cx, cy]) + (radius + offsets[:, None, None]) * directions
    height, width = density.shape
    observed = (
        (points[:, :, 0] >= 0)
        & (points[:, :, 0] <= width - 1)
        & (points[:, :, 1] >= 0)
        & (points[:, :, 1] <= height - 1)
    ).all(axis=0)
    values = cv2.remap(
        density.astype(np.float32),
        points[:, :, 0].astype(np.float32),
        points[:, :, 1].astype(np.float32),
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
    )
    mass = values.sum(axis=0) / 8
    shifts = (values * offsets[:, None]).sum(axis=0) / np.maximum(values.sum(axis=0), 1e-9)
    usable = observed & (mass >= 0.25) & (mass < 4.5) & (np.abs(shifts) < 2.5)
    return directions, observed, usable, shifts, mass


def _measure(density, initial):
    import numpy as np

    circle = np.array(initial, dtype=float)
    for _ in range(3):
        directions, _, usable, shifts, _ = _profile(density, circle)
        if usable.sum() < SAMPLES // 4:
            return None
        design = np.column_stack((directions, np.ones(SAMPLES)))
        correction = np.linalg.lstsq(design[usable], shifts[usable], rcond=None)[0]
        residual = np.abs(shifts - design @ correction)
        limit = max(0.25, 2.5 * float(np.median(residual[usable])))
        inliers = usable & (residual <= limit)
        if inliers.sum() < SAMPLES // 4:
            return None
        correction = np.linalg.lstsq(design[inliers], shifts[inliers], rcond=None)[0]
        if not np.isfinite(correction).all() or np.max(np.abs(correction)) > 3:
            return None
        circle += correction
        if circle[2] <= 0 or np.max(np.abs(circle - initial)) > 4:
            return None
    _, observed, usable, shifts, mass = _profile(density, circle)
    supported = usable & (np.abs(shifts) <= 1)
    observable, count = int(observed.sum()), int(supported.sum())
    if observable < SAMPLES * 0.65 or count / observable < 0.85:
        return None
    width = float(np.median(mass[supported]))
    if not 0.25 <= width <= 20:
        return None
    return {
        "center": [float(circle[0]), float(circle[1])],
        "radius": float(circle[2]),
        "effective_ink_width": width,
        "observable_angles": observable,
        "supported_angles": count,
        "support_fraction": count / observable,
        "fit_residual_pixels": float(np.median(np.abs(shifts[supported]))),
    }


def source_circle_observations(density, left, top):
    """Measure circular ink without classifying a glyph, symbol, net or intent."""
    import cv2
    import numpy as np

    density = np.asarray(density, dtype=float)
    if (
        density.ndim != 2
        or not 0 < min(density.shape) <= max(density.shape) <= 512
        or not np.isfinite(density).all()
        or density.min() < 0
        or density.max() > 1
    ):
        raise ValueError("SOURCE_CIRCLE_OBSERVATION_INPUT_INVALID")
    height, width = density.shape
    size = min(height, width)
    detected = None
    if size >= 12 and density.max() > 0:
        gray = np.rint(255 * (1 - density)).astype(np.uint8)
        detected = cv2.HoughCircles(
            cv2.GaussianBlur(gray, (3, 3), 0.7),
            cv2.HOUGH_GRADIENT,
            1,
            max(5, size / 8),
            param1=80,
            param2=13,
            minRadius=max(4, int(size / 10)),
            maxRadius=max(5, int(size / 2)),
        )
    raw = [] if detected is None else detected[0]
    measured = []
    for initial in raw[:64]:
        value = _measure(density, initial)
        if value is None:
            continue
        x, y = value["center"]
        if not 0 <= x < width or not 0 <= y < height:
            continue
        value["center"] = [round(x + left, 6), round(y + top, 6)]
        value["radius"] = round(value["radius"], 6)
        value["effective_ink_width"] = round(value["effective_ink_width"], 6)
        x, y = value["center"]
        radius = value["radius"]
        value["extent_inside_bounds"] = (
            x - radius >= left
            and x + radius < left + width
            and y - radius >= top
            and y + radius < top + height
        )
        measured.append(value)
    measured.sort(
        key=lambda c: (-c["support_fraction"], c["fit_residual_pixels"], c["center"], c["radius"])
    )
    unique = []
    for value in measured:
        if not any(
            math.dist(value["center"], old["center"]) < 0.75
            and abs(value["radius"] - old["radius"]) < 0.75
            for old in unique
        ):
            unique.append(value)
    return {
        "contract": "source-circle-observations/1",
        "coordinate_system": "original-source-pixels",
        "sample_count": SAMPLES,
        "detected_count": len(raw),
        "evaluated_count": min(64, len(raw)),
        "measured_count": len(unique),
        "truncated": len(raw) > 64 or len(unique) > 16,
        "candidates": unique[:16],
        "not_source_approval": True,
        "meaning": (
            "Incomplete unclassified circular-ink measurements, "
            "possibly glyphs or partial objects. "
            "Widths are median grayscale radial mass; intersections may affect them. "
            "Out-of-box extents are not complete shapes in this query. No chosen plan, "
            "semantic classification, source approval, CAD authority or quality acceptance."
        ),
    }
