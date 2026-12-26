"""Read-only comparison of one disputed Han glyph on two bound paragraph crops.

The only candidate characters are observed on this page. Fixed Windows font
versions match the local calibration. Missing evidence gives no recommendation.
"""

import hashlib
import io
import os
import re
from itertools import combinations
from pathlib import Path
from statistics import median

from . import small_notes_adapt as adapt
from . import small_notes_triplet as triplet

_MAX_PAIRS = 4
_PARAGRAPH = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff，。；：]{12,64}")
_PUNCTUATION = "，。；："
# Local data files only. Never use a font path supplied in OCR text or a drawing.
_FONTS = {
    "simhei.ttf": "9b1959db3b3abeb7efdaec26edf7dfe871a6039de8d614af7248575207be629e",
    "simsun.ttc": "1526ac24375f51f6eb73bc2d3f8072dbe4a80a3a65217677c9d9a84f67dab2ab",
    "simkai.ttf": "95b3e69321f4e55f6ecf36b29d1e31a0c1205acfde0117df6472a17494c3cbd2",
    "simfang.ttf": "fb8fd25dd5ffb09951f54d2038b7a44405659dcf7db059f502a34d62e4d689ee",
    "msyh.ttc": "d79c55e68b1131eea0cc1c47be4f572d964f28c682e143db2ad09c1e4cb07a3f",
    "msyhbd.ttc": "4508821b3dffe01f0ef5e5326a3e60df705a44633858811f67b6982dce3f6ee6",
    "STFANGSO.TTF": "e6326459e8e60e436c7d60e34d273bda3ba4eea2d2a5b309ff8f1b73200f2e38",
    "STSONG.TTF": "c5cc2ed5e2c0e6385013fe82d950eee6960d805bd602b86c53ff454783f382c4",
}


def _plain(text):
    return _PARAGRAPH.fullmatch(text) is not None and triplet._NUMERIC.isdisjoint(text)


def _eligible(row):
    text, score = row["grayscale"]
    binary, confidence = row["binary"]
    x, y, a, b = row["interval"]
    left, top, right, bottom = row["box"]
    return (
        row["review_only"] is True
        and row["kind"] == "paragraph"
        and score >= 0.9
        and confidence >= 0.82
        and len(text) == len(binary)
        and _plain(text)
        and _plain(binary)
        and left < right
        and top < bottom
        and 12 <= b - y <= 22
        and 10 <= (a - x) / len(text) <= 18
        and all(
            a == b or (a not in _PUNCTUATION and b not in _PUNCTUATION)
            for a, b in zip(text, binary, strict=True)
        )
    )


def _compatible(first, second):
    x, y, r, b = first["interval"]
    lft, top, end, low = second["interval"]
    return (
        abs(first["deskew"] - second["deskew"]) <= 2
        and abs((b - y) - (low - top)) <= 2
        and abs((r - x) - (end - lft)) <= 0.08 * min(r - x, end - lft)
        and adapt._disjoint(first, second)
    )


def _supports(row, k):
    s, t = row["grayscale"][0], row["binary"][0]
    return s[k - 1 : k + 2] == t[k - 1 : k + 2]


def candidates(rows):
    """Require unique, disjoint paragraphs. Ban numbers and cross-line cascades."""
    if len(rows) > 160:
        return {}
    pool = [i for i, row in enumerate(rows) if _eligible(row)]
    related = {i: [] for i in pool}
    for i, j in combinations(pool, 2):
        s, t = rows[i]["grayscale"][0], rows[j]["grayscale"][0]
        if len(s) != len(t):
            continue
        diff = [k for k, c in enumerate(s) if c != t[k]]
        if len(diff) <= 1:
            # A second exact duplicate also makes the intended source ambiguous.
            at = diff[0] if diff else None
            related[i].append((j, at))
            related[j].append((i, at))
    result = {}
    for i, links in related.items():
        if len(links) != 1:
            continue
        j, k = links[0]
        if len(related[j]) != 1 or k is None:
            continue
        target, anchor = rows[i], rows[j]
        text, other = target["grayscale"][0], target["binary"][0]
        if (
            not 2 <= k < len(text) - 2
            or not _compatible(target, anchor)
            or not _supports(anchor, k)
            or anchor["grayscale"][1] < 0.95
            or anchor["binary"][1] < 0.90
            or any(anchor[q][1] <= target[q][1] for q in ("grayscale", "binary"))
            or text[k] == other[k]
            or text[k - 1] != other[k - 1]
            or text[k + 1] != other[k + 1]
            or any(
                c in _PUNCTUATION
                for r in (target, anchor)
                for c in r["grayscale"][0][k - 1 : k + 2]
            )
        ):
            continue
        result[i] = (j, k)
    return result if len(result) <= _MAX_PAIRS else {}


def _font_bytes(name):
    root = os.environ.get("WINDIR", "")
    if (
        name not in _FONTS
        or os.name != "nt"
        or not re.fullmatch(r"[A-Za-z]:[\\/]Windows", root, re.IGNORECASE)
        or root.casefold() != os.environ.get("SystemRoot", "").casefold()
    ):
        return None
    path = Path(root) / "Fonts" / name
    if path.resolve(strict=True) != path or not path.is_file():
        return None
    if not 0 < path.stat().st_size <= 24_000_000:
        return None
    with path.open("rb") as f:
        data = f.read(24_000_001)
    return data if hashlib.sha256(data).hexdigest() == _FONTS[name] else None


def _forms(mask):
    import cv2
    import numpy as np

    image = np.asarray(mask, np.uint8).reshape(*mask.size[::-1])
    x, y, w, h = cv2.boundingRect(image)
    if min(w, h) < 12:
        return {}
    forms = {}
    for scale in (0.93, 1.05):
        base = cv2.resize(
            image[y : y + h, x : x + w],
            (round(24 * scale), round(27 * scale)),
            interpolation=cv2.INTER_AREA,
        )
        for stroke in (2, 4, 5):
            ink = cv2.dilate(base, np.ones((stroke, stroke), np.uint8))
            ref = cv2.GaussianBlur(ink, (5, 5), 1.15)
            # Dense glyphs can become solid under a thick stroke. Do not let
            # an uninformative template contribute a spurious perfect match.
            if ref.std() >= 12:
                forms[scale, stroke] = ref
    return forms


def _comparable(variants):
    """Each candidate must compete at the same sizes and stroke widths."""
    common = set.intersection(*(set(forms) for forms in variants.values()))
    if {scale for scale, _ in common} != {0.93, 1.05}:
        return {}
    return {c: [forms[key] for key in sorted(common)] for c, forms in variants.items()}


def _templates(chars):
    from PIL import ImageFont

    # Release each file after its small glyph masks have been rendered.
    bank = {c: [] for c in chars}
    for name in _FONTS:
        data = _font_bytes(name)
        if data is None:
            return None
        face = ImageFont.truetype(io.BytesIO(data), 96)
        seen = {bytes(face.getmask("\uffff", mode="L"))}
        variants = {}
        for c in chars:
            mask = face.getmask(c, mode="L")
            bitmap = bytes(mask)
            if not bitmap or bitmap in seen:
                return None
            seen.add(bitmap)
            variants[c] = _forms(mask)
        matched = _comparable(variants)
        if not matched:
            return None
        for c in chars:
            bank[c].append(matched[c])
        del face, data
    return bank


def _views(patch):
    import cv2
    import numpy as np

    yield patch
    for gain in (0.9, 1.1):
        yield cv2.convertScaleAbs(patch, alpha=gain)
    yield cv2.GaussianBlur(patch, (3, 3), 0.55)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        matrix = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]])
        yield cv2.warpAffine(patch, matrix, patch.shape[::-1])


def _tiles(row, patch, k):
    import cv2

    s = row["grayscale"][0]
    x, y, a, b = row["interval"]
    if patch.shape != (b - y + 10, a - x + 10):
        raise ValueError("unbound paragraph crop")
    # This candidate set contains only full-width characters. Allow for a terminal mark.
    span = len(s) - (0.58 if s[-1] in _PUNCTUATION else 0)
    center = round(5 + (k + 0.5) * (a - x) / span)
    for view in _views(patch):
        yield cv2.resize(
            view[3:-3, center - 10 : center + 10], (40, 40), interpolation=cv2.INTER_CUBIC
        )


def _fit(tile, forms):
    import cv2

    return max(cv2.minMaxLoc(cv2.matchTemplate(tile, g, cv2.TM_CCOEFF_NORMED))[1] for g in forms)


def _vote(tile, bank, choices):
    """Compare against the strongest rival per font, including a third binary reading."""
    if tile.std() < 18 or tile[8:-8, 10:-10].std() < 18:
        return -1
    scores, gaps = [], []
    for n in range(len(_FONTS)):
        score, *others = [_fit(tile, bank[c][n]) for c in choices]
        scores.append(score)
        gaps.append(score - max(others))
    if median(gaps) <= 0:
        return -1
    return int(sum(v > 0 for v in gaps) >= 6 and median(gaps) > 0.06 and median(scores) >= 0.70)


def _choices(rows, i, j, k):
    a, b = rows[i], rows[j]
    choices = list(dict.fromkeys((b["grayscale"][0][k], a["grayscale"][0][k], a["binary"][0][k])))
    return choices


def compare(rows, patches):
    """Consume the in-memory observations already bound by geometry.review."""
    pairs = candidates(rows)
    if not pairs:
        return {}
    options = {i: _choices(rows, i, j, k) for i, (j, k) in pairs.items()}
    try:
        bank = _templates(sorted({c for choices in options.values() for c in choices}))
    except (ImportError, OSError, ValueError, RuntimeError):
        return {}
    if not bank:
        return {}
    approved = {}
    for i, (j, k) in pairs.items():
        positive = 0
        views = zip(_tiles(rows[i], patches[i], k), _tiles(rows[j], patches[j], k), strict=True)
        for n, tiles in enumerate(views):
            state = min(_vote(t, bank, options[i]) for t in tiles)
            if state < 0 or (not n and state == 0):
                break
            positive += state
        else:
            if positive >= 6:
                approved[i] = (j, k)
    return approved
