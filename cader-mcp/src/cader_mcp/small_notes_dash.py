"""Check whether two apparent final colons are cuts through one dash-dot line.

Only for bound, read-only shallow observations. No OCR, text substitution, file
access, or CAD commands. An isolated colon cannot trigger this comparison.
"""

import hashlib
import re
from itertools import combinations

from . import small_notes_adapt as adapt
from . import small_notes_review as notes

_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
_THRESHOLD = 118
_MAX_PAIRS = 8
_MAX_AREA = 2_000_000


def eligible(row):
    """Both observations must show a colon following existing sentence punctuation."""
    text, confidence = row["grayscale"]
    other, score = row["binary"]
    return (
        row["kind"] == "paragraph"
        and row["review_only"] is True
        and 10 <= len(text) <= 128
        and text[-1] in ":："
        and text[-2] in "。.!！?？"
        and (_HAN.fullmatch(text[-3]) is not None or text[-3] in ")）>】》")
        and other.endswith(text[-2:])
        and confidence >= 0.88
        and score >= 0.78
        and len(_HAN.findall(text)) >= 4
        and notes._balanced(text)
        and notes._protected(text) == notes._protected(text[:-1])
    )


def _dimensions(row):
    x, y, u, v = row["frame"]
    a, b, r, s = row["interval"]
    left, top, right, bottom = row["box"]
    return (
        0 <= x < u
        and 0 <= y < v
        and 0 <= left < right
        and 0 <= top < bottom
        and v - y <= 4096
        and 0 <= a < r <= u - x
        and 0 <= b < s <= v - y
        and 10 <= s - b <= 28
        and 4 * (s - b) <= r - a <= 1024
    )


def _height(row):
    return row["interval"][3] - row["interval"][1]


def _aligned(a, b):
    height = min(_height(a), _height(b))
    return (
        a["frame"] == b["frame"]
        and a["deskew"] == b["deskew"]
        and abs(_height(a) - _height(b)) <= 2
        and abs(a["interval"][2] - b["interval"][2]) <= 0.35 * height
        and abs(a["interval"][1] - b["interval"][1]) >= 2 * height
        and adapt._disjoint(a, b)
    )


def pairs(rows):
    """Use mutually unique partners only. Bound the cost before decoding the page."""
    if len(rows) > 160:
        return []
    pool = [i for i, row in enumerate(rows) if eligible(row) and _dimensions(row)]
    if len(pool) > 2 * _MAX_PAIRS:
        return []
    matches = [(i, j) for i, j in combinations(pool, 2) if _aligned(rows[i], rows[j])]
    seen = [index for pair in matches for index in pair]
    unique = [(i, j) for i, j in matches if seen.count(i) == seen.count(j) == 1]
    area = 0
    for i, _ in unique:
        x, y, u, v = rows[i]["frame"]
        area += (u - x) * (v - y)
    return unique if area <= _MAX_AREA else []


def _runs(mask):
    import numpy as np

    ends = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(int)))
    return list(zip(ends[::2].tolist(), ends[1::2].tolist(), strict=True))


def _tail(image, row):
    """Return the common stripe search interval only for two detached ink components."""
    import cv2

    x, y, r, b = row["interval"]
    body = image[y:b, x:r] > _THRESHOLD
    h = b - y
    spans = _runs(body.any(axis=0))
    if len(spans) < 2:
        return None
    start, end = spans[-1]
    if (
        start - spans[-2][1] < 1.1 * h
        or end - start > 0.45 * h
        or r - x - end > 0.35 * h
        or body[:, :start].sum() < h * h
    ):
        return None
    count, _, stats, _ = cv2.connectedComponentsWithStats(
        body[:, start:end].astype("uint8"), connectivity=8
    )
    if count != 3 or min(stats[1:, 4]) < 3:
        return None
    return x + start, x + end


def _phase(row, runs):
    """A dot is inside the row and the following dash continues below it."""
    _, y, _, b = row["interval"]
    h = b - y
    for k in (1, 3, 5):
        lft, end = runs[k]
        begin, stop = runs[k + 1]
        if y <= lft < end <= y + 0.65 * h and y + 0.5 * h < begin < b and stop - b >= 0.5 * h:
            return k
    return None


def _period(first, second, runs):
    """Three equally spaced dots, bracketed by four long segments."""
    h = (_height(first) + _height(second)) / 2
    if min(b - a for a, b in runs[::2]) < h:
        return False
    dots = runs[1::2]
    lengths = [b - a for a, b in dots]
    if min(lengths) < 2 or max(lengths) > 0.42 * h or max(lengths) - min(lengths) > 2:
        return False
    for k in (1, 3, 5):
        left = runs[k][0] - runs[k - 1][1]
        right = runs[k + 1][0] - runs[k][1]
        if not 0.18 * h <= min(left, right) <= max(left, right) <= 0.74 * h:
            return False
        if abs(left - right) > max(3, 0.21 * h):
            return False
    p = dots[1][0] - dots[0][0]
    q = dots[2][0] - dots[1][0]
    if not 3 * h <= min(p, q) <= max(p, q) <= 12 * h or abs(p - q) > max(2, 0.05 * min(p, q)):
        return False
    a, b = _phase(first, runs), _phase(second, runs)
    return a is not None and b is not None and a != b


def _support(image, first, second):
    a, b = _tail(image, first), _tail(image, second)
    if not a or not b:
        return False
    # Two adjacent center columns must agree even though only two of every
    # three horizontal pixels need to survive antialiasing.
    previous = None
    for x in range(max(a[0], b[0], 1), min(a[1], b[1], image.shape[1] - 1)):
        active = (image[:, x - 1 : x + 2] > _THRESHOLD).sum(axis=1) >= 2
        if active.mean() <= 0.60:
            continue
        spans = _runs(active)
        if not any(_period(first, second, spans[n : n + 7]) for n in range(len(spans) - 6)):
            continue
        if previous == x - 1:
            return True
        previous = x
    return False


def _image(raw, size):
    # The caller's _inputs already verified the PNG, dimensions and source hash.
    import cv2
    import numpy as np

    width, height = size
    if (
        not raw.startswith(b"\x89PNG\r\n\x1a\n")
        or raw[12:16] != b"IHDR"
        or not 0 < width * height <= 64_000_000
        or int.from_bytes(raw[16:20], "big") != width
        or int.from_bytes(raw[20:24], "big") != height
    ):
        raise ValueError("unbound dash-dot PNG header")
    gray = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
    if gray is None or list(gray.shape[::-1]) != size:
        raise ValueError("unexpected dash-dot image size")
    if np.median(gray[np.ix_([0, -1], [0, -1])]) < 128:
        return 255 - gray
    return gray


def compare(raw, packet, rows, patches, *, expected_sha256, packet_sha256):
    """Reuse already validated rows. Only return reciprocal indices; no new text."""
    candidates = pairs(rows)
    if not candidates:
        return {}
    if (
        not isinstance(raw, bytes)
        or not 0 < len(raw) <= 64_000_000
        or hashlib.sha256(raw).hexdigest() != expected_sha256
        or adapt.digest(packet) != packet_sha256
        or packet["source_sha256"] != expected_sha256
        or packet["pixels_sha256"] != expected_sha256
        or packet["review_only"] is not True
        or packet.get("delivery", False) is not False
        or packet["oblique_rows"][: len(rows)] != rows
        or len(rows) != len(patches)
    ):
        raise ValueError("unbound dash-dot comparison")
    import numpy as np

    from .small_oblique import _rotate

    gray = _image(raw, packet["size"])
    result = {}
    for i, j in candidates:
        first, second = rows[i], rows[j]
        x, y, u, v = first["frame"]
        if u > gray.shape[1] or v > gray.shape[0]:
            raise ValueError("dash-dot frame outside page")
        image, _ = _rotate(255 - gray[y:v, x:u], first["deskew"])
        for k in (i, j):
            lft, top, r, b = rows[k]["interval"]
            if not np.array_equal(image[top:b, lft:r], patches[k][5:-5, 5:-5]):
                raise ValueError("dash-dot crop changed")
        if _support(image, first, second):
            result[i], result[j] = j, i
    return result
