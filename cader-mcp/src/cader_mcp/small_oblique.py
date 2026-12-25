"""Recover slightly inclined notes and callouts from source pixels only.

All coordinates remain in the original raster. These proposals are for OCR
review only. A rectangular bounding box is not a safe deletion mask for a
slanted line of text.
"""

from collections import Counter

import cv2
import numpy as np


def _spans(active):
    return np.flatnonzero(np.diff(np.r_[False, active, False])).reshape(-1, 2).tolist()


def zones(gray):
    h, w = gray.shape
    if min(w, h) < 64:
        return []
    binary = (gray < 150).astype("uint8")
    transitions = np.zeros_like(binary)
    transitions[:, 1:] = cv2.absdiff(binary[:, :-1], binary[:, 1:])
    # Reduce before converting to float to cap memory at large page sizes.
    size = (w // 4, h // 4)
    texture = cv2.resize(transitions * 255, size, interpolation=cv2.INTER_AREA)
    texture = cv2.boxFilter(texture, cv2.CV_32F, (6, 3))
    hot = (texture > 255 * 0.18).astype("uint8")
    dense = cv2.morphologyEx(hot, cv2.MORPH_CLOSE, np.ones((6, 8), np.uint8))
    areas = cv2.connectedComponentsWithStats(dense)[2][1:]
    result = []
    for x, y, width, height, mass in areas.tolist():
        if not (width >= 6 and height >= 2 and mass >= 15 and width * height <= 48000):
            continue
        result.append(
            (
                round(x * w / size[0]),
                round(y * h / size[1]),
                round((x + width) * w / size[0]),
                round((y + height) * h / size[1]),
                mass,
            )
        )
    return sorted(result, key=lambda a: -a[-1])[:480]


def _rotate(image, theta):
    h, w = image.shape
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), theta, 1)
    return cv2.warpAffine(image, matrix, (w, h)), matrix


def direction(patch):
    """Find the angle maximizing horizontal projection contrast of vertical edges."""
    edge = cv2.absdiff(patch[:, 1:], patch[:, :-1])

    def contrast(t):
        rotated, _ = _rotate(edge, t)
        return float(rotated.mean(axis=1).std())

    neutral = contrast(0)
    best = max(range(-16, 17), key=lambda t: contrast(t / 4))
    best = max(range(best * 10 - 9, best * 10 + 10), key=lambda t: contrast(t / 40))
    return best / 40, contrast(best / 40) / max(neutral, 0.1)


def _bands(edges):
    hist = edges.mean(axis=1)
    contrast = np.maximum(0, hist - np.percentile(hist, 15))
    high = np.percentile(contrast, 83)
    if high < 7:
        return []
    smooth = np.convolve(contrast, [0.12, 0.76, 0.12], mode="same")
    bands = []
    for a, b in _spans(smooth > high * 0.4):
        if b - a < 8:
            continue
        q = np.arange(a + 8, b - 7)
        valleys = q[
            (smooth[q - 1] > smooth[q]) & (smooth[q] <= smooth[q + 1]) & (smooth[q] < high * 0.64)
        ]
        cuts = [a]
        for j in valleys:
            if j - cuts[-1] >= 9:
                cuts.append(int(j))
        cuts.append(b)
        bands.extend((s, t) for s, t in zip(cuts, cuts[1:], strict=False) if 8 <= t - s <= 24)
    return bands


def _pieces(edges, s, t):
    col = edges[s:t].mean(axis=0)
    spans = _spans(np.convolve(col, np.ones(7) / 7, mode="same") > 10)
    merged = []
    for a, b in spans:
        if merged and a - merged[-1][1] <= 1.7 * (t - s):
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged if b - a >= (t - s) * 0.9 and col[a:b].mean() > 20]


def _paragraph(edges):
    bands = _bands(edges)
    if len(bands) < 3:
        return []
    typical = int(np.median([t - s for s, t in bands]))
    # Short lines can be invisible in the full width projection. Look for
    # texture between adjacent rows and above the first occupied baseline.
    extra = []
    for (_, end), (begin, _) in zip(bands, bands[1:], strict=False):
        if 0.65 * typical <= begin - end <= 1.35 * typical:
            extra.append((end + 1, begin))
    lines = [(s, t, a, b) for s, t in bands + extra for a, b in _pieces(edges, s, t)]
    if len(lines) < 3:
        return []
    first = bands[0][0]
    margin = int(np.median([a for s, t, a, b in lines if b - a > typical * 5] or [lines[0][2]]))
    left = max(0, margin - 12)
    head = edges[: first - 1, left : margin + min(80, typical * 4)]
    if head.size:
        for s, t in _spans(head.mean(axis=1) > 7):
            if not 0.6 * typical <= t - s <= 1.35 * typical:
                continue
            columns = np.flatnonzero(head[s:t].mean(axis=0) > 15)
            if len(columns) > 4:
                lines.append((s, t, left + int(columns[0]), left + int(columns[-1]) + 1))
    return lines


def _candidate(bounds, theta, shape, line, kind):
    x0, y0, x1, y1 = bounds
    h, w = y1 - y0, x1 - x0
    s, t, a, b = line
    inverse = cv2.getRotationMatrix2D((w / 2, h / 2), -theta, 1)
    quad = np.array([[a, s, 1], [b, s, 1], [b, t, 1], [a, t, 1]]) @ inverse.T + [x0, y0]
    x, y = np.floor(quad.min(axis=0)).astype(int).tolist()
    r, d = np.ceil(quad.max(axis=0)).astype(int).tolist()
    if not (3 <= x < r <= shape[1] - 3 and 3 <= y < d <= shape[0] - 3 and b - a <= 1024):
        return
    return dict(
        box=[x, y, r, d],
        rotation=round(-theta) % 360,
        deskew=theta,
        polygon=quad.round(4).tolist(),
        kind=kind,
        review_only=True,
        frame=bounds,
        interval=[a, s, b, t],
    )


def _extract(gray, zone, theta):
    x, y, u, v, _ = zone
    x0, y0, x1, y1 = (
        max(0, x - 48),
        max(0, y - 50),
        min(gray.shape[1], u + 36),
        min(gray.shape[0], v + 32),
    )
    patch, _ = _rotate(255 - gray[y0:y1, x0:x1], theta)
    edges = cv2.absdiff(patch[:, 1:], patch[:, :-1])
    lines = _paragraph(edges)
    results = []
    for line in lines:
        row = _candidate([x0, y0, x1, y1], theta, gray.shape, line, "paragraph")
        if row:
            results.append(row)
    return results


def _callouts(gray, zone, theta):
    x, y, u, v, _ = zone
    if not (20 <= u - x <= 164 and 6 <= v - y <= 80):
        return
    left, top = max(0, x - 24), max(0, y - 22)
    right, bottom = min(gray.shape[1], u + 20), min(gray.shape[0], v + 18)
    aligned, _ = _rotate(255 - gray[top:bottom, left:right], theta)
    edges = cv2.absdiff(aligned[:, 1:], aligned[:, :-1])
    for s, t in _bands(edges):
        if not y - top - 1 <= (s + t) / 2 <= v - top + 1:
            continue
        col = edges[s:t].mean(axis=0)
        for a, d in _pieces(edges, s, t):
            if d - a < 1.2 * (t - s) or col[a:d].mean() < 25:
                continue
            support = _spans(np.convolve(col, np.ones(9) / 9, mode="same") > 26)
            pieces = [(j, k) for j, k in support if j >= a - 2 and k <= d + 2 and k - j >= 7]
            if not pieces:
                continue
            a, d = max(a, pieces[0][0]), min(d, pieces[-1][1])
            if d - a < 1.2 * (t - s):
                continue
            row = _candidate([left, top, right, bottom], theta, gray.shape, (s, t, a, d), "callout")
            if row:
                yield row


def _columns(regions):
    """Bridge word gaps only where two narrow columns share a vertical extent."""
    candidates = [
        z for z in regions if 72 <= z[2] - z[0] < 180 and z[3] - z[1] >= 45 and z[-1] >= 160
    ]
    pairs = []
    for x, y, r, b, m in candidates:
        for u, v, s, d, n in candidates:
            if 0 <= u - r <= 56 and min(b, d) - max(y, v) >= 0.8 * max(b - y, d - v):
                pairs.append((x, min(y, v), s, max(b, d), m + n))
    return regions + sorted(pairs, key=lambda z: -z[-1])


def propose(gray, limit=160):
    """Reserve a bounded fraction of OCR for multi-line evidence of real page tilt."""
    if gray.dtype != np.uint8 or gray.ndim != 2 or not 0 < gray.size <= 64000000:
        raise ValueError("invalid source raster")
    if type(limit) is not int or not 0 <= limit <= 240:
        raise ValueError("invalid oblique budget")
    if not limit:
        return []
    regions = zones(gray)
    votes = Counter()
    observations = []
    budget = 1_750_000
    examined = 0
    for z in _columns(regions):
        x, y, u, v, mass = z
        if u - x < 180 or v - y < 45 or mass < 180 or (u - x) * (v - y) > budget:
            continue
        if examined >= 20:
            break
        budget -= (u - x) * (v - y)
        examined += 1
        theta, gain = direction(gray[y:v, x:u])
        if abs(theta) < 0.65 or gain < 1.055 or abs(theta) > 4:
            continue
        group = _extract(gray, z, theta)
        if len(group) < 3:
            continue
        observations.extend(group)
        votes[round(theta)] += 1
    if votes and votes.most_common(1)[0][1] >= 2:
        mode = votes.most_common(1)[0][0]
        # Use a robust angle shared by several distant text blocks for short labels.
        tilt = float(
            np.median(list({e["deskew"] for e in observations if round(e["deskew"]) == mode}))
        )
        for z in regions:
            observations.extend(_callouts(gray, z, tilt))
    accepted = []
    for entry in observations:
        x, y, u, v = entry["box"]
        if any(
            max(0, min(u, r) - max(x, a)) * max(0, min(v, b) - max(y, t))
            > 0.7 * max((u - x) * (v - y), (r - a) * (b - t))
            for a, t, r, b in (e["box"] for e in accepted)
        ):
            continue
        accepted.append(entry)
        if len(accepted) >= limit:
            break
    return accepted


def recognize(gray, entries):
    """Sample the oriented quadrilaterals in their own baseline coordinate system."""
    from .small_read import _read

    if not entries:
        return []
    gray_views = []
    binary_views = []
    last = None
    for entry in entries:
        left, top, right, bottom = entry["frame"]
        key = (left, top, right, bottom, entry["deskew"])
        if last != key:
            patch, _ = _rotate(255 - gray[top:bottom, left:right], entry["deskew"])
            last = key
        x, y, u, v = entry["interval"]
        roi = 255 - patch[y:v, x:u]
        padded = np.pad(roi, 2, constant_values=255)
        gray_views.append(cv2.resize(padded, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC))
        binary_views.append(cv2.threshold(padded, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1])
    binary = _read(binary_views)
    smooth = _read(gray_views)
    return [dict(e, binary=p, grayscale=q) for e, p, q in zip(entries, binary, smooth, strict=True)]
