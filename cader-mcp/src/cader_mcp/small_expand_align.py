"""Find a model-to-pixel similarity using only model strokes and raster rules."""

from collections import Counter

import cv2
import numpy as np

from .corpus_benchmark import projected


def segments(entities, counts):
    if Counter(e["type"] for e in entities) != Counter(counts):
        raise ValueError("unexpected model inventory")
    lines = []
    for part in entities:
        if part["type"] == "LINE":
            lines.append([part["start"][:2], part["end"][:2]])
        elif part["type"] == "LWPOLYLINE":
            points = part["points"]
            lines.extend([a[:2], b[:2]] for a, b in zip(points[:-1], points[1:], strict=True))
    return np.asarray(lines, float).reshape(-1, 2, 2)


def _prominent(values, weights, gap):
    order = np.argsort(-weights, kind="stable")
    # Keep tied grid rules together instead of matching only the left/top
    # part of a regular frame to an arbitrary subset of the other frame.
    capacity = 80 if len(order) > 40 and weights[order[0]] == weights[order[40]] else 40
    keep = []
    for i in order:
        if all(abs(values[i] - values[j]) > gap for j in keep):
            keep.append(i)
            if len(keep) >= capacity:
                break
    return np.array(values[keep]), np.sqrt(weights[keep] / max(weights[keep], default=1.0))


def _axis(train, ink, axis):
    diff = abs(train[:, 1] - train[:, 0])
    ids = (diff[:, axis] < 1e-7) & (diff[:, 1 - axis] > 0)
    position = train[ids, 0, axis] * (1 if axis == 0 else -1)
    coords, inverse = np.unique(position, return_inverse=True)
    total = np.bincount(inverse, weights=diff[ids, 1 - axis])
    if len(coords) < 4:
        return
    cad = _prominent(coords, total, np.median(total) * 0.01)
    shape = (27, 1) if axis == 0 else (1, 27)
    rules = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones(shape, np.uint8))
    density = (rules > 0).sum(axis=axis).astype(float)
    nonzero = np.flatnonzero(density > 30)
    if len(nonzero) < 4:
        return
    pic = _prominent(nonzero, density[nonzero], 5.0)
    if min(len(pic[0]), len(cad[0])) >= 4:
        return cad, pic


def _intervals(pair):
    pos, weight = pair
    n = min(len(pos), 25)
    a, b = np.triu_indices(n, 1)
    lengths = abs(pos[a] - pos[b])
    strong = lengths >= np.median(lengths)
    return lengths[strong], (weight[a] * weight[b])[strong]


def _scales(axes):
    """Vote for scale with inter-rule distances, independent of drawing origin."""
    scales = []
    weights = []
    for cad, pic in axes:
        c, v = _intervals(cad)
        p, u = _intervals(pic)
        scales.extend((p[:, None] / c).ravel())
        weights.extend((u[:, None] * v).ravel())
    values = np.asarray(scales)
    _, group = np.unique(np.rint(np.log(values) * 800), return_inverse=True)
    strengths = np.bincount(group, weights=weights)
    sums = np.bincount(group, weights=np.array(weights) * values)
    return (sums / strengths)[np.argsort(-strengths)[:18]]


def _offsets(axis, scale):
    (cad, cw), (pic, pw) = axis
    d = (pic[:, None] - scale * cad).ravel()
    v = (pw[:, None] * cw).ravel()
    order = np.argsort(d)
    d, v = d[order], v[order]
    right = np.searchsorted(d, d + 6, side="right")
    strength = np.r_[0, v.cumsum()]
    scores = strength[right] - strength[:-1]
    centers = np.r_[0, (d * v).cumsum()]
    return ((centers[right] - centers[:-1]) / scores)[np.argsort(-scores)[:3]]


def _samples(lines):
    return lines[:, :1] + np.linspace(0.12, 0.88, 7)[None, :, None] * np.diff(lines, axis=1)


def _support(points, mask, t):
    h, w = mask.shape
    p = np.rint(projected(points, t))
    x, y = p[..., 0], p[..., 1]
    good = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    found = np.zeros_like(good)
    found[good] = mask[y[good].astype(int), x[good].astype(int)]
    return float(found.mean())


def calibrate(lines, ink):
    """Check on disjoint direct model lines. No native text or OCR involved."""
    if len(lines) < 80 or not np.isfinite(lines).all() or not ink.any():
        return
    # Use a reproducibly disjoint audit partition. Reverse duplicates count once.
    x, y = (lines[:, 1] - lines[:, 0]).T
    backwards = (x < 0) | ((x == 0) & (y < 0))
    canonical = np.where(backwards[:, None, None], lines[:, ::-1], lines)
    keys = np.unique(canonical.reshape(-1, 4), axis=0, return_index=True)[1]
    unique = lines[np.random.default_rng(324).permutation(keys)]
    train, held = unique[::2], unique[1::2]
    if len(held) < 30:
        return
    lo = train.min((0, 1))
    hi = train.max((0, 1))
    if min(hi - lo) <= 0:
        return
    x, y, w, h = cv2.boundingRect(ink)
    center = np.array([x + (w - 1) * 0.5, y + (h - 1) * 0.5])
    ratios = np.array([w - 1, h - 1]) / (hi - lo)
    if min(ratios) <= 0:
        return
    mask = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_CROSS, (7, 7)))
    lengths = np.linalg.norm(train[:, 1] - train[:, 0], axis=1)
    pool = train[np.argsort(-lengths)[:900]]
    samples = _samples(pool)
    sorted_lengths = np.linalg.norm(pool[:, 1] - pool[:, 0], axis=1)
    best = 0.0
    chosen = None

    def consider(scale, tx, ty):
        nonlocal best, chosen
        n = int((sorted_lengths * scale >= 15).sum())
        if n < 30:
            return
        trial = [float(scale), float(tx), float(ty)]
        quality = _support(samples[:n], mask, trial)
        if quality > best:
            best, chosen = quality, trial

    for k in ratios:
        for delta in [1.0, 0.9995, 1.0005, 1.001]:
            s = k * delta
            consider(s, *(center - (hi + lo) * [s, -s] * 0.5))
    if best < 0.95:
        axes = [_axis(train, ink, axis) for axis in (0, 1)]
        if all(axes):
            for s in np.r_[ratios, _scales(axes)]:
                dx, dy = (_offsets(axis, s) for axis in axes)
                for tx in dx:
                    for ty in dy:
                        consider(s, tx, ty)
    if best < 0.88:
        return
    scale = chosen[0]
    audit = held[np.linalg.norm(held[:, 1] - held[:, 0], axis=1) * scale >= 15]
    if len(audit) < 30:
        return
    probes = _samples(audit)
    support = _support(probes, mask, chosen)
    # Reject a solid fill and periodic aliases by demanding local contrast.
    controls = [
        _support(probes, mask, [scale, chosen[1] + u, chosen[2] + v])
        for u, v in ((17, 21), (-17, 21), (17, -21), (-17, -21))
    ]
    if support >= 0.9 and support - max(controls) >= 0.12:
        return dict(
            transform=chosen, support=support, probes=probes.shape[0] * 7, control=max(controls)
        )
