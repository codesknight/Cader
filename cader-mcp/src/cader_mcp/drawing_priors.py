"""Bounded P2 inference for source-only repair queries. No CAD or reference answers."""

import hashlib
import json
from pathlib import Path

import numpy as np

ASSET = Path(".cader/cache/drawing-priors/v1.json")
CATEGORIES = {
    "接地型": "ground",
    "触点与开关型": "contact",
    "指示灯型": "indicator",
    "变压器与耦合绕组型": "transformer",
    "穿心互感器型": "current-transformer",
    "二极管型": "diode",
    "线圈与绕组型": "coil",
    "熔断器型": "fuse",
    "电容器组型": "capacitor",
    "仪表与交流源型": "meter",
    "星形连接型": "star",
    "插接触头型": "connector",
}
BINS = 12 * 8 * 3


def checked_model(data):
    if (
        not isinstance(data, dict)
        or set(data) != {"version", "lines", "templates"}
        or type(data["version"]) is not int
        or data["version"] not in (1, 2)
        or not isinstance(data["lines"], list)
        or not isinstance(data["templates"], list)
    ):
        raise ValueError("invalid prior")
    if len(data["lines"]) != BINS or any(
        type(p) is not int or not 0 <= p <= 100 for p in data["lines"]
    ):
        raise ValueError("invalid table")
    if not 1 <= len(data["templates"]) <= 160:
        raise ValueError("invalid templates")
    seen = set()
    for t in data["templates"]:
        fields = {"category", "edges"}
        if data["version"] == 2:
            fields.add("basis")
            if not isinstance(t, dict) or t.get("basis") not in ("registered", "vector"):
                raise ValueError("invalid evidence")
        if set(t) != fields or t["category"] not in CATEGORIES.values():
            raise ValueError("invalid category")
        a = np.asarray(t["edges"])
        if (
            not 2 <= len(a) <= 400
            or a.shape[1:] != (2, 2)
            or a.dtype.kind not in "iu"
            or a.min() < -500
            or a.max() > 500
            or np.any(np.all(a[:, 0] == a[:, 1], axis=1))
            or np.ptp(a.reshape(-1, 2), axis=0).min() < 80
        ):
            raise ValueError("invalid shape")
        key = a.tobytes()
        if key in seen:
            raise ValueError("duplicate template")
        seen.add(key)
    return data


def load_prior():
    """Fixed private asset. Never interpolate model-supplied paths or load executable weights."""
    try:
        expanded = ASSET.with_name("v2.json")
        path = expanded if expanded.exists() else ASSET
        with path.open("rb") as f:
            raw = f.read(1_000_001)
        if len(raw) > 1_000_000:
            return None
        checksum, body = raw.split(b"\n", 1)
        if checksum != hashlib.sha256(body).hexdigest().encode():
            return None
        model = checked_model(json.loads(body))
        if model["version"] != (2 if path == expanded else 1):
            return None
        return model, checksum.decode()
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return None


def features(ink):
    """Classify each foreground pixel by its two continuous axial spans and edge contact."""

    def spans(mask):
        pos = np.arange(mask.shape[1], dtype=np.int32)
        first = np.maximum.accumulate(np.where(mask, -1, pos), axis=1) + 1
        last = (
            np.minimum.accumulate(np.where(mask, mask.shape[1], pos)[:, ::-1], axis=1)[:, ::-1] - 1
        )
        return last - first + 1, (first == 0).astype(np.int32) + (last == mask.shape[1] - 1)

    x, a = spans(ink)
    y, b = spans(ink.T)
    longer = np.maximum(x, y.T)
    width = np.minimum(x, y.T).clip(1, 8) - 1
    contact = np.where(x >= y.T, a, b.T)
    bins = np.searchsorted([3, 5, 8, 12, 16, 24, 32, 48, 64, 96, 160], longer, side="right")
    return (bins * 8 + width) * 3 + contact


def suppress(pixels, model):
    """Return a second OCR view only. The original still controls isolation and approval."""
    import cv2

    if min(pixels.shape[:2]) < 16 or max(pixels.shape[:2]) > 512:
        return None
    gray = cv2.cvtColor(pixels, cv2.COLOR_BGR2GRAY)
    background = 255 if np.median(gray) >= 128 else 0
    ink = gray < 160 if background else gray > 95
    idx = features(ink)
    remove = ink & (np.asarray(model["lines"])[idx] >= 88) & (idx >= 4 * 24)
    count = int(remove.sum())
    if count < 12 or ink.sum() - count < 12 or count > 0.85 * ink.sum():
        return None
    clean = pixels.copy()
    clean[remove] = background
    return clean, count


def stroke_width(patch, fit):
    """Fit visible width independently of CAD acceptance. Account for raster pen expansion."""
    import cv2

    length = np.linalg.norm(fit[:, 0] - fit[:, 1], axis=1).sum()
    estimate = float(patch.sum() / length)
    if not 0.25 <= estimate <= 20:
        return None
    points = np.rint(fit).astype(np.int32)

    def loss(width):
        rendered = np.zeros_like(patch)
        for segment in points:
            cv2.polylines(rendered, [segment], False, 255, max(1, round(width)), cv2.LINE_AA)
        return float(np.abs(rendered / 255 - patch).sum()) + length * abs(width - estimate) * 0.25

    # Compare the nearest pen sizes but keep continuous width within 20% of ink mass.
    options = [estimate]
    for pen in range(max(1, round(estimate) - 1), min(20, round(estimate) + 1) + 1):
        adjusted = max(pen - 0.49, min(pen + 0.49, estimate))
        if abs(adjusted - estimate) <= estimate * 0.2:
            options.append(adjusted)
    return round(min(options, key=loss), 2)


def primitives(patch, fit, origin):
    """Recover a full 36-chord P2 circle only if the ring closes and fits the source."""
    lengths = np.linalg.norm(fit[:, 0] - fit[:, 1], axis=1)
    lines = fit
    result = []
    if 36 <= len(fit) <= 51:
        order = lengths.argsort()
        chords = fit[order[:36]]
        vertices, counts = np.unique(chords.reshape(-1, 2), axis=0, return_counts=True)
        if len(vertices) != 36 or not np.all(counts == 2):
            return []
        center = vertices.mean(axis=0)
        vectors = vertices - center
        radii = np.linalg.norm(vectors, axis=1)
        radius = round(float(radii.mean()), 3)
        angles = np.sort(np.arctan2(vectors[:, 1], vectors[:, 0]))
        gaps = np.diff(np.r_[angles, angles[0] + 2 * np.pi])
        if (
            radius < 3
            or np.ptp(radii) > 0.02 * radius
            or np.max(np.abs(gaps - np.pi / 18)) > 0.02
            or np.max(np.abs(lengths[order[:36]] / radius - 2 * np.sin(np.pi / 36))) > 0.02
        ):
            return []
        center = center.round(3)
        if np.any(center - radius < 0) or np.any(center + radius >= patch.shape[::-1]):
            return []
        result.append({"kind": "circle", "center": (center + origin).tolist(), "radius": radius})
        lines = fit[order[36:]]
    if len(lines) + len(result) > 16 or np.any(
        np.linalg.norm(lines[:, 0] - lines[:, 1], axis=1) < 2
    ):
        return []
    width = stroke_width(patch, fit)
    if width is None:
        return []
    result.extend(
        {"kind": "line", "start": a, "end": b} for a, b in np.round(lines + origin, 3).tolist()
    )
    return [dict(shape, width=width) for shape in result]


def interior_box(ink):
    """Ignore straight leads only up to their first junction, for localization only."""
    import cv2

    trimmed = ink.copy()
    for view in (trimmed, trimmed.T):
        for side in (view, view[:, ::-1]):
            rows = np.flatnonzero(side[:, 0])
            if not len(rows) or len(rows) > 24:
                continue
            for band in np.split(rows, np.flatnonzero(np.diff(rows) > 1) + 1):
                a, b = int(band[0]), int(band[-1]) + 1
                if a == 0 or b == len(side) or b - a > 5:
                    continue
                stop = np.flatnonzero(
                    (side[a:b].min(axis=0) == 0) | (side[a - 1] > 0) | (side[b] > 0)
                )
                if stop.size and stop[0] >= 3:
                    side[a:b, : stop[0]] = 0
    return cv2.boundingRect(trimmed)


class Matcher:
    """Compare tight whole-query and connected-component boxes to quarter-turn variants."""

    def __init__(self, model):
        import cv2

        self.bank = None
        if model["version"] == 2:
            from .symbol_search import Bank

            self.bank = Bank(model["templates"])
            return

        self.variants = []
        masks = []
        for template in model["templates"]:
            edges = np.asarray(template["edges"], dtype=float) * [1, -1]
            for _ in range(4):
                mask = np.zeros((48, 48), np.uint8)
                for a, b in np.rint(edges * 43 / 1000 + 23.5).astype(int):
                    cv2.line(mask, a, b, 1)
                masks.append(mask)
                self.variants.append((template["category"], edges))
                edges = edges[..., ::-1] * [-1, 1]
        self.masks = np.array(masks)
        self.envelopes = np.array([cv2.dilate(m, np.ones((3, 3), np.uint8)) for m in masks])
        self.mass = self.masks.sum(axis=(1, 2))

    def match(self, ink, origin):
        import cv2
        from skimage.morphology import skeletonize

        if not 16 <= min(ink.shape) or max(ink.shape) > 480 or not ink.any():
            return None
        ink = (ink != 0).astype(np.uint8)
        if self.bank is not None:
            return self.bank.find(ink, origin)
        _, _, stats, _ = cv2.connectedComponentsWithStats(ink)
        boxes = [cv2.boundingRect(ink)]
        if ink[[0, -1]].any() or ink[:, [0, -1]].any():
            boxes.append(interior_box(ink))
        boxes.extend(
            tuple(map(int, r[:4]))
            for r in sorted(stats[1:], key=lambda r: -int(r[4]))
            if min(r[2:4]) >= 12
        )
        best = None
        for x, y, w, h in list(dict.fromkeys(boxes))[:6]:
            if min(w, h) < 12 or x == 0 or y == 0 or x + w >= ink.shape[1] or y + h >= ink.shape[0]:
                continue
            patch = ink[y : y + h, x : x + w]
            core = skeletonize(patch > 0)
            if core.sum() < 18:
                continue
            thickness = max(1, min(8, round(patch.sum() / core.sum())))
            size = max(w, h) - thickness
            scale = 43 / size
            offset = np.array([w - 1, h - 1]) / 2
            points = np.rint((np.argwhere(core)[:, ::-1] - offset) * scale + 23.5).astype(int)
            if np.any(points < 0) or np.any(points >= 48):
                continue
            mask = np.zeros((48, 48), np.uint8)
            mask[points[:, 1], points[:, 0]] = 1
            wide = cv2.dilate(mask, np.ones((5 if size < 40 else 3,) * 2, np.uint8))
            recall = (self.masks * wide).sum((1, 2)) / self.mass
            precision = (self.envelopes * mask).sum((1, 2)) / mask.sum()
            scores = np.minimum(recall, precision)
            i = int(scores.argmax())
            category, edges = self.variants[i]
            if scores[i] < 0.91 or any(
                self.variants[j][0] != category for j in np.flatnonzero(scores >= scores[i] - 0.035)
            ):
                continue
            if best and best["similarity"] >= scores[i]:
                continue
            fit = edges * size / 1000 + offset
            if np.any(fit < 0) or np.any(fit > [w - 1, h - 1]):
                continue
            skeleton = np.zeros_like(patch)
            for a, b in np.rint(fit).astype(int):
                cv2.line(skeleton, a, b, 1)
            if np.any(skeleton > cv2.dilate(patch, np.ones((3, 3), np.uint8))):
                continue
            ox, oy = origin[0] + x, origin[1] + y
            best = {
                "category": category,
                "similarity": round(float(scores[i]), 4),
                "bounds": [ox, oy, ox + w, oy + h],
                "shapes": primitives(patch, fit, [ox, oy]),
                "not_source_approval": True,
            }
        return best
