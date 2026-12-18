"""Read-only optical stroke evidence. Never edits CAD or accepts a drawing.

Binary skeleton distance loses antialias ink mass. Integrate isolated grayscale
normal profiles instead; crowded/weak/variable profiles remain unproven.
"""

import math


def estimate_stroke_width(gray, points, current_width, *, closed=False):
    import numpy as np

    image = np.asarray(gray)
    if image.ndim != 2 or min(image.shape) < 8:
        raise ValueError("STROKE_IMAGE_INVALID")
    xy = np.asarray(points, dtype=float)
    if (
        xy.ndim != 2
        or xy.shape[1] != 2
        or not 2 <= len(xy) <= 2048
        or not np.isfinite(xy).all()
        or not math.isfinite(current_width)
        or not 0.25 <= current_width <= 20
    ):
        raise ValueError("STROKE_GEOMETRY_INVALID")
    path = np.vstack([xy, xy[:1]]) if closed else xy
    segments, seen = [], set()
    margin = max(1.25, current_width)
    for a, b in zip(path, path[1:], strict=False):
        key = tuple(sorted((tuple(a), tuple(b))))
        length = float(np.linalg.norm(b - a))
        if key in seen or length < 2 * margin + 1:
            continue
        seen.add(key)
        direction = (b - a) / length
        normal = np.array([-direction[1], direction[0]])
        for t in np.linspace(margin, length - margin, min(16, max(2, int(length)))):
            segments.append((a + t * direction, normal))
    if len(segments) > 128:
        segments = [segments[i] for i in np.linspace(0, len(segments) - 1, 128).astype(int)]
    radius = min(10.0, max(3.0, current_width * 2 + 2))
    offsets = np.arange(-radius, radius + 0.0625, 0.125)
    samples = []
    for center, normal in segments:
        coords = center + offsets[:, None] * normal
        x, y = coords[:, 0], coords[:, 1]
        if (
            x.min() < 0
            or y.min() < 0
            or x.max() >= image.shape[1] - 1
            or y.max() >= image.shape[0] - 1
        ):
            continue
        x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
        dx, dy = x - x0, y - y0
        values = (
            image[y0, x0] * (1 - dx) * (1 - dy)
            + image[y0, x0 + 1] * dx * (1 - dy)
            + image[y0 + 1, x0] * (1 - dx) * dy
            + image[y0 + 1, x0 + 1] * dx * dy
        ) / 255
        ink = 1 - values
        foreground = ink > 0.12
        groups = int(np.count_nonzero(foreground & ~np.r_[False, foreground[:-1]]))
        if values[:4].min() < 0.97 or values[-4:].min() < 0.97 or ink.max() < 0.75 or groups != 1:
            continue
        width = float(np.sum((ink[:-1] + ink[1:]) * 0.0625))
        samples.append({"center": center.tolist(), "width": round(width, 6)})
    widths = [s["width"] for s in samples]
    median = float(np.median(widths)) if widths else None
    mad = float(np.median(np.abs(np.asarray(widths) - median))) if widths else None
    clear = (
        len(samples) >= 4
        and len(samples) >= len(segments) * 0.5
        and median is not None
        and 0.25 <= median <= 20
        and 0.5 * current_width <= median <= 2.5 * current_width
        and mad <= max(0.1, median * 0.15)
    )
    return {
        "method": "isolated-gray-normal-ink-mass/1",
        "status": "clear" if clear else "uncertain",
        "current_width": current_width,
        "proposed_width": round(median, 6) if clear else None,
        "observed_median": median,
        "median_absolute_deviation": mad,
        "sample_attempts": len(segments),
        "valid_samples": samples,
        "geometry_unchanged": True,
        "quality_accepted": False,
    }
