"""Local CAD text instance detector. Only the fixed numeric network sees a region."""

import hashlib
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from .sheet_font_inventory import direct

MODEL = Path(".cader/skills/cad-instance-detector/regions.bin")
PINNED_SHA256 = "bb81cc53753c74d70224ee61cc86f78befa0f2a89237d7832f91c8da50e3c33f"
SHAPES = ((208, 48), (48,), (48, 1), (1,))
SIZE = 4 * sum(int(np.prod(s)) for s in SHAPES)


def features(roi):
    """Eight horizontal and vertical ink statistics plus a normalized stroke map."""
    image = roi.astype(np.float32)
    h, w = image.shape
    pixels = cv2.resize(image, (16, 12), interpolation=cv2.INTER_AREA).ravel()
    extra = []
    for plane in (image, image.T):
        trace = plane.mean(axis=0)
        edges = np.count_nonzero(plane[1:] != plane[:-1], axis=0)
        extra.extend(
            [
                trace.mean(),
                trace.std(),
                trace.max(),
                (trace > 0.86).mean(),
                (trace == 0).mean(),
                min(edges.mean() / 6, 2),
                min(edges.max() / 10, 2),
                min(plane.shape[1] / plane.shape[0], 10) / 5,
            ]
        )
    return np.concatenate([pixels, np.asarray(extra, np.float32)])


def predict(matrix, model):
    mean, scale, weight, bias, out, last = model
    hidden = np.maximum(0, ((matrix - mean) * scale) @ weight + bias)
    return 1 / (1 + np.exp(-np.clip((hidden @ out + last).ravel(), -30, 30)))


def encode(model):
    return b"".join(np.asarray(m, dtype="<f4").tobytes() for m in model)


def decode(raw, expected):
    if len(raw) != SIZE + 2 * 208 * 4 or hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("unbound detector")
    arr = np.frombuffer(raw, dtype="<f4")
    if not np.isfinite(arr).all():
        raise ValueError("invalid detector")
    model = []
    start = 0
    for shape in ((208,), (208,), *SHAPES):
        end = start + int(np.prod(shape))
        model.append(arr[start:end].reshape(shape))
        start = end
    return tuple(model)


@lru_cache(maxsize=2)
def _load(path, expected, identity):
    with path.open("rb") as stream:
        return decode(stream.read(65536), expected)


def current():
    try:
        path = MODEL.absolute()
        if (
            not PINNED_SHA256
            or not path.is_file()
            or not direct(path)
            or path.resolve(strict=True) != path
            or not path.is_relative_to(Path.cwd().resolve())
        ):
            return None
        stat = path.stat()
        return _load(path, PINNED_SHA256, (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
    except (OSError, ValueError, RuntimeError):
        return None
