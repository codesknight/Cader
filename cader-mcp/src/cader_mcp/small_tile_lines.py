"""Offline review of horizontal annotation lines in a bounded grayscale CAD tile.

Group components at two gap scales. Width-class transitions in the tentative OCR
can guide cuts, but only an actual reading of the final patch supplies its text.
Coordinates are half-open, in the input raster. No reference files or CAD input.
"""

import math
import re
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from statistics import median

import cv2
import numpy as np

Box = tuple[int, int, int, int]
Reader = Callable[[list[np.ndarray]], Sequence[Sequence]]
Reading = tuple[str, float]
MAX_WINDOWS = 500
MAX_COMPONENTS = 3000


def _span(parts: Sequence[Box]) -> Box:
    return (
        min(b[0] for b in parts),
        min(b[1] for b in parts),
        max(b[2] for b in parts),
        max(b[3] for b in parts),
    )


def _inside(box: Box, parent: Box) -> bool:
    x, y, a, b = box
    return parent[0] <= x and parent[1] <= y and a <= parent[2] and b <= parent[3]


def _overlap(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _area(box: Box) -> int:
    return (box[2] - box[0]) * (box[3] - box[1])


def _usable(box: Box) -> bool:
    w, h = box[2] - box[0], box[3] - box[1]
    return 2 <= w <= min(900, 64 * (h + 4)) and 2 <= h <= 44 and w * h >= 7


def _cy(box: Box) -> float:
    return (box[1] + box[3]) / 2


@dataclass(slots=True)
class _Band:
    parts: list[Box]
    right: int
    mid: float
    height: float
    top: int
    bottom: int
    marks: list[Box] = field(default_factory=list)

    @classmethod
    def start(cls, box: Box):
        return cls([box], box[2], _cy(box), box[3] - box[1], box[1], box[3])

    def distance(self, box: Box, em: int) -> float:
        gap = box[0] - self.right
        height = box[3] - box[1]
        shift = abs(_cy(box) - self.mid)
        compact = min(self.height, height)
        if (
            gap > 2.35 * em
            or shift > 0.34 * em
            or max(self.height, height) > 1.65 * compact
            or min(self.bottom, box[3]) - max(self.top, box[1]) < 0.45 * compact
        ):
            return math.inf
        return shift + 0.06 * max(gap, 0)

    def extend(self, box: Box):
        self.parts.append(box)
        self.right = max(self.right, box[2])
        tail = self.parts[-8:]
        self.mid = median(_cy(p) for p in tail)
        self.height = median(p[3] - p[1] for p in tail)
        self.top = min(p[1] for p in tail)
        self.bottom = max(p[3] for p in tail)

    def mark_distance(self, box: Box, em: int) -> float:
        if (
            box[2] < self.parts[0][0] - 0.5 * em
            or box[0] > self.right + 0.5 * em
            or abs(_cy(box) - self.mid) > 0.62 * em
        ):
            return math.inf
        nearest = math.inf
        for p in self.parts:
            gap = max(0, box[0] - p[2], p[0] - box[2])
            overlap = min(box[3], p[3]) - max(box[1], p[1])
            if gap <= 0.47 * em and overlap >= -1:
                nearest = min(nearest, gap + 0.16 * abs(_cy(box) - _cy(p)) + 0.4 * max(0, -overlap))
        return nearest

    def windows(self, gap: int):
        """Only columns in this local line can bridge a gap."""
        boxes = sorted(self.parts + self.marks)
        current = boxes[0]
        for box in boxes[1:]:
            if box[0] - current[2] >= gap:
                yield current
                current = box
            else:
                current = _span((current, box))
        yield current


def _components(mask):
    # Count before requesting stats. Very noisy tiles can have millions of islands.
    if cv2.connectedComponents(mask)[0] > MAX_COMPONENTS + 1:
        return None
    return cv2.connectedComponentsWithStats(mask)[2][1:]


def _em(stats):
    w, h = stats[:, 2], stats[:, 3]
    heights = h[(h >= 7) & (h <= 30) & (w >= 3) & (w <= 120)]
    if len(heights) < 8:
        return 14
    peak = int(np.convolve(np.bincount(heights, minlength=35), [1, 2, 1], "same").argmax())
    return max(8, min(28, round(float(np.median(heights[np.abs(heights - peak) <= 2])))))


def _without_rules(ink, length):
    k = int(round(length)) | 1
    lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, k), np.uint8))
    lines |= cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((k, 1), np.uint8))
    return ink & ~lines


def _nearest(costs):
    cost, index = min(((d, i) for i, d in enumerate(costs)), default=(math.inf, None))
    return index if math.isfinite(cost) else None


def _bands(stats, em: int):
    lines = []
    marks = []
    for x, y, width, height, area in sorted(stats.tolist()):
        if (
            area < 2
            or width > 60 * em
            or height > 2.65 * em
            or (width >= 2.5 * em and height <= 0.21 * em)
            or (height >= 1.65 * em and width <= 0.21 * em)
        ):
            continue
        box = (x, y, x + width, y + height)
        if height < 0.53 * em or area < 0.032 * em**2:
            marks.append(box)
            continue
        which = _nearest(line.distance(box, em) for line in lines)
        if which is None:
            lines.append(_Band.start(box))
        else:
            lines[which].extend(box)
    # Punctuation should not establish the initial row baseline.
    for box in marks:
        which = _nearest(line.mark_distance(box, em) for line in lines)
        if which is not None:
            lines[which].marks.append(box)
        elif _area(box) >= 0.038 * em**2 and _usable(box):
            lines.append(_Band.start(box))
    return lines


def _seeds(ink, limit):
    raw = _components(ink)
    if raw is None or not len(raw):
        return [], []
    cleaned = _without_rules(ink, 4 * _em(raw))
    stats = _components(cleaned)
    if stats is None or not len(stats):
        return [], []
    em = _em(stats)
    bands = _bands(stats, em)

    def at(fraction):
        gap = max(2, round(fraction * em))
        boxes = {b for line in bands for b in line.windows(gap) if _usable(b)}
        return sorted(boxes, key=lambda b: (b[1], b[0], b[3], b[2]))[:limit]

    return at(0.84), at(0.21)


def _fill(gray, boxes: Iterable[Box], cache: dict[Box, Reading], read: Reader):
    """Bound crop allocation and call the recognizer only for previously unseen boxes."""
    missing = sorted(
        set(boxes) - cache.keys(), key=lambda b: ((b[2] - b[0] + 4) / (b[3] - b[1] + 4), b)
    )
    for start in range(0, len(missing), 3):
        batch = missing[start : start + 3]
        crops = []
        for x, y, a, b in batch:
            source = np.pad(gray[y:b, x:a], 2, constant_values=255)
            crops.append(cv2.resize(source, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC))
        for box, (text, score) in zip(batch, read(crops), strict=True):
            if (
                not isinstance(text, str)
                or len(text) > 2048
                or type(score) not in (int, float)
                or not (0 <= score <= 1)
            ):
                raise ValueError("invalid OCR reading")
            cache[box] = (text, float(score))


def _compact(value: str) -> str:
    return "".join(unicodedata.normalize("NFC", value).split())


def _han(value: str) -> bool:
    return re.search(r"[\u3400-\u9fff]", value) is not None


def _advance(text):
    return [1.0 if unicodedata.east_asian_width(c) in ("F", "W") or _han(c) else 0.5 for c in text]


def _pitch(cache):
    estimates = []
    for (x, y, a, b), (value, score) in cache.items():
        text = _compact(value)
        if not _han(text) or len(text) < 4 or score < 0.75 or b - y > 23:
            continue
        count = sum(_advance(text)) - (0.67 if text[-1] in "，。、；：" else 0)
        width = (a - x) / count
        if 7 <= width <= 20:
            estimates.append(width)
    return median(estimates) if estimates else 12.0


def _cut(ink, box, expected, pitch):
    """Prefer an empty column near the estimated transition, then a thin stroke."""
    x, y, a, b = box
    lo = max(x + 1, math.floor(expected - 0.37 * pitch))
    hi = min(a - 1, math.ceil(expected + 0.37 * pitch))
    options = []
    for pos in range(lo, hi + 1):
        left, right = ink[y:b, pos - 1], ink[y:b, pos]
        crossed = int((left & right).sum())
        error = abs(pos - expected)
        cost = (
            0.85 * crossed + 0.25 * min(int(left.sum()), int(right.sum())) + error / (pitch * 0.30)
        )
        options.append((cost, error, pos, crossed))
    if not options:
        return None
    _, error, pos, crossed = min(options)
    if error > pitch * 0.44 or crossed > max(2, pitch * 0.19):
        return None
    return pos


def _roles(text):
    roles = []
    for ch in text:
        if _han(ch):
            role = "cjk"
        elif ch.isalnum():
            role = "roman"
        elif unicodedata.east_asian_width(ch) in ("F", "W"):
            role = "cjk"
        else:
            role = roles[-1] if roles else "roman"
        roles.append(role)
    return roles


_DECIMAL = re.compile(r"[+\-±]?\d+(?:[.,]\d+)+(?:[%°])?")
_PREFIX = re.compile(r"[(（]?\d{1,4}[.,，、。:：)）]")


def _divide(ink, box, text, pitch):
    single = [(box, "cjk" if _han(text) else "roman", text)]
    if not text or _PREFIX.fullmatch(text):
        return [(box, "marker", text)]
    roles = _roles(text)
    x, y, a, b = box
    if len(set(roles)) == 1 or a - x < 6:
        return single
    widths = _advance(text)
    if text[-1] in "，。、；：！？.,:":
        widths[-1] = 0.32
    spacing = (a - x) / sum(widths)
    if not 0.70 <= spacing / pitch <= 1.30:
        return single
    edges = [(x, 0)]
    for i in range(1, len(text)):
        if roles[i - 1] == roles[i]:
            continue
        pos = _cut(ink, box, x + spacing * sum(widths[:i]), pitch)
        if pos is not None and pos - edges[-1][0] >= 2 and a - pos >= 2:
            edges.append((pos, i))
    if len(edges) == 1:
        return single
    edges.append((a, len(text)))
    pieces = []
    for (left, begin), (right, end) in zip(edges, edges[1:], strict=False):
        yy, xx = np.nonzero(ink[y:b, left:right])
        if len(xx) < 3:
            return single
        part = (
            left + int(xx.min()),
            y + int(yy.min()),
            left + int(xx.max()) + 1,
            y + int(yy.max()) + 1,
        )
        if not _usable(part):
            return single
        pieces.append((part, roles[begin], text[begin:end]))
    return pieces


def _continuous(first, second, pitch):
    a, role, text = first
    b, other, _ = second
    gap = b[0] - a[2]
    if gap < 0 or role != other or role == "marker":
        return False
    if role == "roman":
        return gap < pitch * 0.52
    if abs(a[3] - b[3]) > pitch * 0.34:
        return False
    if text and text[-1] in "，。、；：！？”’（）,.;:":
        span = b[0] - a[0]
        return gap <= pitch * 0.90 and abs(span - sum(_advance(text)) * pitch) <= max(
            1.6, 0.018 * span
        )
    return gap <= pitch * 0.20


def _partition(parent, fragments, cache, ink, pitch):
    # A crop budget can stop midway through a row. Do not substitute a partial
    # set of children for the entire row when it loses an outer edge.
    if fragments and _span(fragments) != parent:
        return [parent]
    text = _compact(cache[parent][0])
    if _DECIMAL.fullmatch(unicodedata.normalize("NFKC", text)) or (
        not _han(text) and parent[2] - parent[0] < pitch * 7 and not _PREFIX.fullmatch(text)
    ):
        return [parent]
    result = []
    for child in sorted(fragments) or [parent]:
        for item in _divide(ink, child, _compact(cache[child][0]), pitch):
            if result and _continuous(result[-1], item, pitch):
                last = result.pop()
                item = (_span((last[0], item[0])), item[1], last[2] + item[2])
            result.append(item)
    return [p[0] for p in result]


def _append_disjoint(chosen, options, limit):
    for box in sorted(set(options), key=lambda b: (-_area(b), b)):
        if len(chosen) >= limit:
            return
        if not any(_overlap(box, prior) for prior in chosen):
            chosen.append(box)


def _combine(ink, parents, fine, cache, limit):
    pitch = _pitch(cache)
    cleaned = _without_rules(ink, pitch * 5)
    primary = []
    contained = set()
    for parent in parents:
        children = [b for b in fine if _inside(b, parent)]
        contained.update(children)
        primary.extend(_partition(parent, children, cache, cleaned, pitch))
    chosen = []
    _append_disjoint(chosen, primary, limit)
    count = len(chosen)
    # Over-wide coarse rows may have been rejected. Keep remaining independent
    # fragments only if no accepted partition already occupies their pixels.
    _append_disjoint(chosen, set(fine) - contained, limit)
    return chosen[:count], chosen[count:]


def detect(
    gray: np.ndarray, *, reader: Reader | None = None, limit: int = MAX_WINDOWS
) -> list[dict]:
    """Read a single horizontal tile. Return review-only observations in original pixels.

    At most two seed sets and one final set of up to limit crops are read.
    A supplied reader accepts batches of grayscale crops and returns (text, score)
    pairs in input order. The default uses the existing local OCR engine.
    """
    if (
        not isinstance(gray, np.ndarray)
        or gray.ndim != 2
        or gray.dtype != np.uint8
        or min(gray.shape) <= 0
        or max(gray.shape) > 2048
        or type(limit) is not int
        or not 1 <= limit <= MAX_WINDOWS
    ):
        raise ValueError("expected uint8 grayscale tile and bounded proposal limit")
    ink = (gray < 155).astype(np.uint8)
    parents, fine = _seeds(ink, limit)
    if not parents and not fine:
        return []
    if reader is None:
        from .small_read import _read

        reader = _read
    cache = {}
    _fill(gray, parents + fine, cache, reader)
    primary, extra = _combine(ink, parents, fine, cache, limit)
    _fill(gray, primary + extra, cache, reader)
    return [
        dict(box=list(box), rotation=0, grayscale=list(cache[box]), review_only=True, kind=kind)
        for kind, boxes in (("tile_line", primary), ("tile_line_orphan", extra))
        for box in sorted(boxes, key=lambda b: (b[1], b[0]))
    ]
