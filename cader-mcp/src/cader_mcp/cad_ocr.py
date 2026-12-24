"""Optional, source-independent character suggestions for upright binary CAD crops."""

import hashlib
import json
import math
import re
import struct
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from .sheet_font_inventory import direct

MODEL = Path(".cader/skills/cad-character-ocr/characters.bin")
PINNED_SHA256 = "343aa5e5b385f6c1de381292bcd646aac113668f37e50982926de248d08e14dc"
MAGIC = b"CADHOG01"
MAX_SIZE = 40 * 1024**2
DIMENSIONS = 468
MAX_GLYPHS = 48


def tight(image):
    mask = (np.asarray(image) > 0).astype(np.uint8)
    if mask.ndim != 2 or not mask.size:
        return None
    x, y, w, h = cv2.boundingRect(mask)
    if min(h, w) < 2 or h < 5 or not 0.09 <= w / h <= 1.65:
        return None
    glyph = mask[y : y + h, x : x + w]
    if not 0.035 <= glyph.mean() <= 0.92:
        return None
    return glyph


def histogram(pixels):
    # Unsigned gradients in 4x4 cells. Interpolate between adjacent directions,
    # normalize overlapping 2x2-cell blocks and cap large edge responses.
    dy, dx = np.gradient(pixels.astype(np.float32))
    mag = np.hypot(dx, dy)
    ori = (np.arctan2(dy, dx) % np.pi) * (9 / np.pi)
    low = ori.astype(np.int32)
    delta = ori - low
    v = np.arange(24) // 6
    start = (4 * v[:, None] + v) * 9
    h = np.bincount((start + low % 9).ravel(), (mag * (1 - delta)).ravel(), minlength=144)
    h += np.bincount((start + (low + 1) % 9).ravel(), (mag * delta).ravel(), minlength=144)
    cells = h.reshape(4, 4, 9)
    blocks = np.concatenate(
        [cells[i : i + 3, j : j + 3] for i in range(2) for j in range(2)], axis=2
    )
    blocks /= np.maximum(np.linalg.norm(blocks, axis=2, keepdims=True), 1e-6)
    blocks = np.minimum(blocks, 0.25)
    blocks /= np.maximum(np.linalg.norm(blocks, axis=2, keepdims=True), 1e-6)
    return blocks.ravel().astype(np.float32)


def feature(image):
    """Unit vector of gradients and coarse occupancy, independent of CAD width factor."""
    glyph = tight(image)
    if glyph is None:
        return None
    scaled = cv2.resize(glyph * 255, (22, 22), interpolation=cv2.INTER_AREA)
    pixels = np.pad(scaled, 1)
    gradient = histogram(pixels)
    intensity = (
        cv2.resize(pixels, (12, 12), interpolation=cv2.INTER_AREA).ravel().astype(np.float32)
    )
    gradient /= max(1e-6, float(np.linalg.norm(gradient)))
    intensity /= max(1e-6, float(np.linalg.norm(intensity)))
    return np.concatenate((gradient * math.sqrt(0.56), intensity * math.sqrt(0.44)))


def segments(line):
    """Split on blank columns only. Never infer characters from an expected string."""
    word = (np.asarray(line) > 0).astype(np.uint8)
    if word.ndim != 2 or not word.size or word.size > 1_000_000:
        return []
    x, y, w, h = cv2.boundingRect(word)
    if h < 5:
        return []
    word = word[y : y + h, x : x + w]
    runs = np.flatnonzero(np.diff(np.r_[0, word.any(axis=0), 0])).reshape(-1, 2)
    if not 1 <= len(runs) <= MAX_GLYPHS:
        return []
    return [word[:, i:j] for i, j in runs]


def valid_symbol(c):
    return (
        isinstance(c, str)
        and len(c) == 1
        and (c.isascii() and c.isalnum() or "\u4e00" <= c <= "\u9fff")
    )


class Classifier:
    """Use multiple normalized prototypes per label; scores are cosine similarities."""

    def __init__(self, labels, centers, score, margin):
        if (
            not 2 <= len(set(labels)) <= len(labels) <= 12000
            or not all(valid_symbol(c) for c in labels)
            or centers.shape != (len(labels), DIMENSIONS)
            or not np.allclose(np.linalg.norm(centers, axis=1), 1, atol=0.0001)
            or not np.isfinite(centers).all()
            or (centers < 0).any()
            or not 0 < score <= 1
            or not 0 <= margin <= 1
        ):
            raise ValueError("invalid OCR model")
        self.centers = centers
        self.codes = np.asarray([ord(c) for c in labels])
        self.score = score
        self.margin = margin

    def classify(self, glyphs):
        result = [None] * len(glyphs)
        for start in range(0, len(glyphs), 32):
            batch = [
                (start + j, feature(image)) for j, image in enumerate(glyphs[start : start + 32])
            ]
            valid = [(j, v) for j, v in batch if v is not None]
            if not valid:
                continue
            scores = np.einsum("ik,jk->ij", np.stack([v for _, v in valid]), self.centers)
            for (j, _), row in zip(valid, scores, strict=True):
                best = int(np.argmax(row))
                code = self.codes[best]
                score = min(1.0, float(row[best]))
                row[self.codes == code] = -1
                other = int(np.argmax(row))
                result[j] = dict(
                    text=chr(code),
                    score=score,
                    margin=max(0.0, score - float(row[other])),
                    alternate=chr(self.codes[other]),
                )
        return result

    def accepts(self, result):
        if not isinstance(result, dict):
            return False
        if "chars" in result:
            chars = result["chars"]
            return (
                isinstance(chars, list)
                and 0 < len(chars) <= MAX_GLYPHS
                and all(isinstance(t, dict) and "chars" not in t and self.accepts(t) for t in chars)
                and result.get("text") == "".join(t["text"] for t in chars)
            )
        return (
            valid_symbol(result.get("text"))
            and isinstance(result.get("score"), (float, int))
            and self.score <= result["score"] <= 1
            and isinstance(result.get("margin"), (float, int))
            and self.margin <= result["margin"] <= 1
        )


def encode(model, provenance):
    header = json.dumps(
        dict(
            labels="".join(map(chr, model.codes)),
            score=model.score,
            margin=model.margin,
            training=provenance,
        ),
        sort_keys=True,
    ).encode()
    return MAGIC + struct.pack("<I", len(header)) + header + model.centers.astype("<f4").tobytes()


def decode(raw, expected):
    if (
        not 12 < len(raw) <= MAX_SIZE
        or not raw.startswith(MAGIC)
        or hashlib.sha256(raw).hexdigest() != expected
    ):
        raise ValueError("wrong OCR model digest")
    offset = 12 + struct.unpack_from("<I", raw, 8)[0]
    if offset > min(len(raw), 256_000):
        raise ValueError("invalid OCR header")
    data = json.loads(raw[12:offset])
    labels = data["labels"]
    if not isinstance(labels, str) or len(raw) - offset != len(labels) * DIMENSIONS * 4:
        raise ValueError("wrong OCR model shape")
    centers = np.frombuffer(raw, dtype="<f4", offset=offset).reshape(-1, DIMENSIONS)
    return Classifier(labels, centers, data["score"], data["margin"])


@lru_cache(maxsize=2)
def _load(path, expected, fingerprint):
    with path.open("rb") as stream:
        return decode(stream.read(MAX_SIZE + 1), expected)


def current():
    """Use only the pinned, workspace-local numeric model. Absence is an abstention."""
    try:
        path = MODEL.absolute()
        if (
            not re.fullmatch("[0-9a-f]{64}", PINNED_SHA256)
            or not path.is_file()
            or not direct(path)
            or path.resolve(strict=True) != path
            or not path.is_relative_to(Path.cwd().resolve())
        ):
            return None
        stat = path.stat()
        if stat.st_size > MAX_SIZE:
            return None
        return _load(path, PINNED_SHA256, (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return None


def classify(glyphs):
    model = current()
    return model.classify(glyphs) if model else [None] * len(glyphs)


def recognize(glyph):
    return classify([glyph])[0]


def join(chars):
    if not chars or not all(chars):
        return None
    return dict(
        text="".join(t["text"] for t in chars),
        score=min(t["score"] for t in chars),
        margin=min(t["margin"] for t in chars),
        chars=chars,
    )


def read_line(line):
    return join(classify(segments(line)))


def accepted(result):
    model = current()
    return bool(model and model.accepts(result))
