"""Optional whole-line CAD OCR. The deployed recognizer only needs NumPy and OpenCV."""

import hashlib
import json
import struct
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from .sheet_font_inventory import direct

MODEL = Path(".cader/skills/cad-sequence-ocr/sequence.bin")
PINNED_SHA256 = "802ed537190d38604b07265b9e420390866fe1a4df36df8453f08df44b427a22"
MAGIC = b"CADCTC01"
LIMIT = 12 * 1024**2
HEIGHT = 24
WIDTH = 192
LAYERS = ((16, 3, 3), (32, 3, 3), (64, 3, 3), (96, 3, 3), (128, 3, 3), (128, 1, 3))


def prepare(mask, scale=1.0):
    """Trim with ink alone, without using the target string or any boxes."""
    x, y, w, h = cv2.boundingRect(mask)
    if h < 4 or w < 2 or w / h > 30:
        return None
    target_width = min(WIDTH - 8, max(3, round(w * 20 * scale / h)))
    resized = cv2.resize(
        mask[y : y + h, x : x + w] * 255, (target_width, 20), interpolation=cv2.INTER_LINEAR
    )
    canvas = np.zeros((HEIGHT, WIDTH), np.uint8)
    canvas[2:22, 4 : 4 + target_width] = resized
    return canvas, (target_width + 9) // 2, x, target_width / w


def shapes(classes):
    c = 1
    for out, h, w in (*LAYERS, (classes + 1, 1, 1)):
        yield (out, c, h, w)
        yield (out,)
        c = out


def encode(arrays, meta):
    head = json.dumps(meta, sort_keys=True, allow_nan=False).encode()
    return (
        MAGIC
        + struct.pack("<I", len(head))
        + head
        + b"".join(x.astype("<f4").tobytes() for x in arrays)
    )


def decode(raw, expected):
    if not (
        12 < len(raw) <= LIMIT and raw[:8] == MAGIC and hashlib.sha256(raw).hexdigest() == expected
    ):
        raise ValueError("unapproved sequence model")
    start = 12 + struct.unpack_from("<I", raw, 8)[0]
    if start > min(65536, len(raw)):
        raise ValueError("sequence header size")
    meta = json.loads(raw[12:start])
    chars = meta["alphabet"]
    if (
        not isinstance(chars, str)
        or not 2 <= len(set(chars)) == len(chars) <= 1024
        or not chars.isprintable()
    ):
        raise ValueError("sequence alphabet")
    if not 0 < meta["score"] <= 1 or not 0 <= meta["margin"] <= 1:
        raise ValueError("invalid sequence gate")
    arrays = []
    for shape in shapes(len(chars)):
        count = int(np.prod(shape))
        values = np.frombuffer(raw, dtype="<f4", count=count, offset=start).reshape(shape)
        if not np.isfinite(values).all():
            raise ValueError("non-finite sequence weights")
        arrays.append(values)
        start += count * 4
    if start != len(raw):
        raise ValueError("wrong sequence size")
    return arrays, meta


def collapse(logits, alphabet):
    """Best CTC path, collapsing repeated frames before removing blanks."""
    ids = np.argmax(logits, axis=1)
    active = np.flatnonzero((ids != 0) & np.r_[True, ids[1:] != ids[:-1]])
    if not len(active):
        return None
    logp = logits - logits.max(axis=1, keepdims=True)
    probs = 1 / np.exp(logp).sum(axis=1)
    ends = np.flatnonzero((ids != 0) & np.r_[ids[:-1] != ids[1:], True])
    peaks = np.array([probs[i : j + 1].max() for i, j in zip(active, ends, strict=True)])
    return dict(
        text="".join(alphabet[k - 1] for k in ids[active]),
        score=float(peaks.min()),
        mean=float(np.exp(np.log(peaks).mean())),
    )


def forward(x, arrays):
    """Conv/BN fusion occurs at export. Only numeric tensors enter this fixed graph."""
    for i in range(len(LAYERS) + 1):
        weight, bias = arrays[2 * i : 2 * i + 2]
        channels, _, h, w = weight.shape
        if w == 3:
            py = int(i < 4)
            padded = np.pad(x, ((0, 0), (py, py), (1, 1)))
            windows = np.lib.stride_tricks.sliding_window_view(padded, (h, w), axis=(1, 2))
            height, width = windows.shape[1:3]
            matrix = windows.transpose(1, 2, 0, 3, 4).reshape(height * width, -1)
        else:
            height, width = x.shape[1:]
            matrix = x.reshape(x.shape[0], -1).T
        product = matrix @ weight.reshape(channels, -1).T
        product += bias
        if i == len(LAYERS):
            return product
        np.maximum(product, 0, out=product)
        if i < 3:
            stride = 2 if i == 0 else 1
            product = product.reshape(height // 2, 2, width // stride, stride, channels).max(
                axis=(1, 3)
            )
        x = product.reshape(-1, width // 2 if i == 0 else width, channels).transpose(2, 0, 1)
    raise RuntimeError("invalid graph")


def infer(mask, model):
    if not isinstance(mask, np.ndarray) or mask.ndim != 2 or not 0 < mask.size <= 1_000_000:
        return None
    mask = (mask > 0).astype(np.uint8)
    _, _, w, h = cv2.boundingRect(mask)
    if min(w, h) < 2 or max(w, h) < 4:
        return None
    turns = (0, 2) if w > h * 1.25 else (1, 3) if h > w * 1.25 else (0, 1, 2, 3)
    arrays, meta = model
    readings = []
    for turn in turns:
        item = prepare(np.ascontiguousarray(np.rot90(mask, -turn)))
        if not item:
            continue
        x, n, _, _ = item
        logits = forward(x[None, :, : 2 * (n + 9)].astype(np.float32) / 255, arrays)
        result = collapse(logits[:n], meta["alphabet"])
        if result is not None:
            readings.append(dict(result, angle=90 * turn))
    if not readings:
        return None
    best = max(readings, key=lambda r: r["mean"])
    other = max((r["mean"] for r in readings if r["text"] != best["text"]), default=0)
    return dict(best, margin=best["mean"] - other)


@lru_cache(maxsize=2)
def _load(path, expected, stat):
    with path.open("rb") as stream:
        return decode(stream.read(LIMIT + 1), expected)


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
        if stat.st_size > LIMIT:
            return None
        return _load(path, PINNED_SHA256, (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return None


def read_line(ink):
    """Read a binary crop; angle is the counterclockwise rotation in the input."""
    model = current()
    return infer(ink, model) if model else None


def passes(result, meta):
    return bool(
        isinstance(result, dict)
        and isinstance(result.get("text"), str)
        and len(result["text"].strip()) >= 2
        and all(c in meta["alphabet"] for c in result["text"])
        and type(result.get("score")) in (float, int)
        and meta["score"] <= result["score"] <= 1
        and type(result.get("margin")) in (float, int)
        and meta["margin"] <= result["margin"] <= 1
    )


def accepted(result):
    model = current()
    return bool(model and passes(result, model[1]))
