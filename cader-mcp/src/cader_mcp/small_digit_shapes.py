"""Screen read-only numeric hints against independently encoded SHX outlines.

The page supplies a claim and a path, never the labels of the reference bank.
Conflicts and unknowns cannot generate a replacement or an editing instruction.
"""

import hashlib
import string
from dataclasses import dataclass
from zipfile import BadZipFile

import cv2
import numpy as np

from . import font_pack, small_digit_evidence, small_stroke_paths
from .small_scale_pairs import digest

# Fixed versions from the local CAD font skill, independent of drawing and OCR names.
_FONTS = {
    "bold.shx": "4d03ff3e64d05b8910cc84f16c9729d71379dc263bd62d6a3b222fb957beb313",
    "complex.shx": "69ffdd1cb63e964686185dc8c17c13b3e04b6572d7c98e5fb4a5999dc177a274",
    "engineering.shx": "a2bec848f23447550490ac3aa8446b434622c4bea53ed87a3a02d9c1223dac5d",
    "gbeitc.shx": "5bb2466b3370d4200358729531c7492dc859887aff2475f29d103cfc8893ec80",
    "gbenor.shx": "256a35002a3fc51dd233a2d680a8e812129f443936374cdb1b408c94c2345b2e",
    "isocp.shx": "6708468108f41f9a5c8ce1c62184cf8955793a65bd1dc6c3df6bc3042f58a799",
    "isoct.shx": "b51c1237c4594b9c0b0557f95b083087fd9fca96b704696da9a817db1ba8659a",
    "italic.shx": "387575cac2cb16d2af0a930fe8894c8ea63229c7ecf8a570c5bd9e9432626e59",
    "monotxt.shx": "fdfc9cd1a6e8379e38fb7238579bb135cff91b5e717d21569395a3f40387ea5f",
    "romans.shx": "b22f4abadf72c9184c6c33dbf159b504cc09185a4c24102223afbe58b400f9bd",
    "simplex.shx": "83fc2d06ea09881ff998e4e81a9bc4b13a4825bc30308b32be6a972cd9a1f5e9",
    "tssdeng.shx": "ad342b3a0ae26923c7a4fd1f7f885bdd5cddac8d10b48cbd41c490bfe05745b5",
    "txt.shx": "2280abc0bc7b827c21ae43a651a8dfbc14873550ff61b123a72773a5dbce0d8f",
}
_CODES = string.digits + string.ascii_letters
_SIDE = 48
_MAX_DISTANCE = 0.065
_DIGIT_MARGIN = 0.025
_LETTER_MARGIN = 0.035


@dataclass(frozen=True)
class _Bank:
    codes: str
    ink: np.ndarray
    squared: np.ndarray


def _mask(points, starts):
    """Translate and scale each axis. Preserve pen lifts and open contours."""
    xy = np.asarray(points, dtype=np.float64)
    if (
        xy.ndim != 2
        or xy.shape[1] != 2
        or not 2 <= len(xy) <= 1024
        or not np.isfinite(xy).all()
        or np.max(np.abs(xy)) > 1e7
        or not 1 <= len(starts) <= 64
        or starts[0] != 0
        or any(type(k) is not int for k in starts)
        or any(b - a < 2 for a, b in zip(starts, (*starts[1:], len(xy)), strict=True))
    ):
        return None
    span = np.ptp(xy, axis=0)
    if span.min() <= 1e-6:
        return None
    pixels = np.rint((xy - xy.min(axis=0)) * (_SIDE - 1) / span).astype(np.int32)
    mask = np.zeros((_SIDE, _SIDE), np.uint8)
    cv2.polylines(mask, np.split(pixels, starts[1:]), False, 1, 1)
    return mask


def _glyphs(raw):
    from ezdxf.fonts.shapefile import GlyphCache, shx_load

    source = shx_load(raw)
    cache = GlyphCache(source)
    for code in _CODES:
        if ord(code) not in source.shapes:
            continue
        points = []
        starts = []
        for outline in cache.get_text_glyph_paths(code, 100):
            for segment in outline.sub_paths():
                line = [(p.x, -p.y) for p in segment.flattening(0.65)]
                if len(line) > 1:
                    starts.append(len(points))
                    points.extend(line)
        raster = _mask(points, starts)
        if raster is not None:
            yield code, raster


def _features(masks):
    ink = np.stack([m.ravel() for m in masks]).astype(np.float32)
    distances = np.stack(
        [cv2.distanceTransform(1 - m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE).ravel() for m in masks]
    )
    return ink / ink.sum(axis=1)[:, None], np.square(distances / (_SIDE - 1))


def _bank(templates):
    # Multiple fonts may trace exactly the same outline. Keep all competing codes.
    unique = {}
    for code, mask in templates:
        unique.setdefault((code, mask.tobytes()), mask)
    if not unique:
        return None
    codes = "".join(c for c, _ in unique)
    return _Bank(codes, *_features(list(unique.values())))


def _load():
    try:
        bundle = font_pack.current()
        if bundle is None:
            return None
        templates = []
        for name, expected in _FONTS.items():
            if expected not in bundle.matches(name):
                return None
            raw = bundle.raw(expected)
            if hashlib.sha256(raw).hexdigest() != expected:
                return None
            templates.extend(_glyphs(raw))
    except (OSError, KeyError, ValueError, BadZipFile, ImportError):
        return None
    bank = _bank(templates)
    if bank is None or not set(_CODES).issubset(bank.codes):
        return None
    return bank


def _distances(bank, masks):
    """Worse of the two directed RMS distances, penalizing missing and extra ink."""
    ink, squared = _features(masks)
    return np.sqrt(np.maximum(ink @ bank.squared.T, squared @ bank.ink.T))


def _verdict(codes, scores, claimed):
    if len(claimed) != 1 or claimed not in string.digits:
        raise ValueError("expected one ASCII digit")
    own = other = letter = float("inf")
    for code, score in zip(codes, scores, strict=True):
        if not np.isfinite(score) or score < 0:
            raise ValueError("invalid shape distance")
        if code == claimed:
            own = min(own, float(score))
        elif code in string.digits:
            other = min(other, float(score))
        else:
            letter = min(letter, float(score))
    if not np.isfinite([own, other, letter]).all():
        return "unknown"
    if (other <= _MAX_DISTANCE and other + _DIGIT_MARGIN <= own) or (
        letter <= _MAX_DISTANCE and letter + _LETTER_MARGIN <= own
    ):
        return "conflict"
    if own > _MAX_DISTANCE:
        return "unknown"
    if other - own < _DIGIT_MARGIN or letter - own < _LETTER_MARGIN:
        return "ambiguous"
    return "supported"


def _filter(checks, rows, paths, bank):
    outcomes = ["unavailable" if bank is None else "unknown"] * len(checks)
    if bank is None:
        return outcomes
    chosen = []
    masks = []
    for i, record in enumerate(checks):
        row = rows[record["stroke_index"]]
        item = paths[row["parts"][-1]]
        mask = _mask(item.points, item.starts)
        if mask is not None:
            digit = row[record["view"]][0][record["at"]]
            chosen.append((i, digit))
            masks.append(mask)
    if masks:
        for (index, digit), scores in zip(chosen, _distances(bank, masks), strict=True):
            outcomes[index] = _verdict(bank.codes, scores, digit)
    return outcomes


def review(raw, parent, detail, strokes, *, expected_sha256, limit=1440):
    """Rebuild the original numeric evidence and return only independently supported hints."""
    packet = small_digit_evidence.review(
        raw, parent, detail, strokes, expected_sha256=expected_sha256, limit=limit
    )
    if packet is None:
        return None
    checks = packet["checks"]
    if checks:
        paths = small_stroke_paths.collect(raw, packet["view"])
        verdicts = _filter(checks, strokes["checks"], paths, _load())
    else:
        verdicts = []
    kept = []
    held = []
    for row, status in zip(checks, verdicts, strict=True):
        if status == "supported":
            kept.append(row)
        else:
            held.append(dict(stroke_index=row["stroke_index"], reason=status, review_only=True))
    return dict(
        packet,
        schema="cader.digit-shapes.v1",
        evidence_sha256=digest(packet),
        reference_sha256=digest(_FONTS),
        checks=kept,
        withheld=held,
    )
