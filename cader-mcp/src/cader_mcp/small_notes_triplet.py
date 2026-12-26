"""Compare three distinct short callouts on existing deskewed crops.

No recognition, previous-page state, files, strings in results, or edits. The
caller has already validated the source image, windows and edge-bar geometry.
"""

import re
from collections import Counter
from itertools import combinations

from . import small_notes_adapt as adapt

_MAX_GROUPS = 8
# Match agent-text-trial.ts independently of the runtime Unicode tables.
# CPython 3.11 (Unicode 14), U+3400..U+9FFF in order, c.isnumeric() or c == "两".
_LABEL = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]{4,12}")
_NUMERIC = frozenset(
    "㐅㒃㠪㭍一七万三两九二五亖亿什仟仨伍佰億兆兩八六十千卄卅卌叁参參叄四壱壹幺廾廿弌弍弎弐拾捌柒漆玖百肆萬貮貳贰阡陆陌陸零"
)


def _plain(row):
    text = row["grayscale"][0]
    return (
        row["kind"] == "callout"
        and row["review_only"] is True
        and _LABEL.fullmatch(text)
        and _NUMERIC.isdisjoint(text)
    )


def candidates(rows, edges):
    """A literal high-confidence peer, a separately flagged bar and one dissenter."""
    if not edges or len(rows) > 160:
        return []
    pool = [i for i, row in enumerate(rows) if _plain(row)]
    references = set(edges.values())
    groups = []
    for bar, literal in edges.items():
        if bar not in pool or literal not in pool or literal in edges:
            continue
        peer, confidence = rows[literal]["grayscale"]
        if confidence < 0.95 or rows[bar]["grayscale"][0][1:] != peer:
            continue
        for i in pool:
            if i in edges or i in references:
                continue
            text = rows[i]["grayscale"][0]
            if len(text) != len(peer):
                continue
            diff = [k for k, c in enumerate(text) if c != peer[k]]
            if len(diff) != 1:
                continue
            if any(
                abs(a["deskew"] - b["deskew"]) > 2 or not adapt._disjoint(a, b)
                for a, b in combinations((rows[i], rows[bar], rows[literal]), 2)
            ):
                continue
            groups.append(dict(index=i, at=diff[0], literal=literal, bar=bar))
            if len(groups) > _MAX_GROUPS:
                return []
    # Abstain on competing references, shared targets or competing dissenters.
    used = Counter(h[k] for h in groups for k in ("index", "literal", "bar"))
    return [h for h in groups if all(used[h[k]] == 1 for k in ("index", "literal", "bar"))]


def _runs(active):
    import numpy as np

    ends = np.flatnonzero(np.diff(np.r_[False, active, False].astype(int)))
    return zip(ends[::2].tolist(), ends[1::2].tolist(), strict=True)


def _bar(patch, x):
    height = patch.shape[0] - 10
    if not 0.35 * height <= x <= 1.35 * height:
        return False
    band = patch[2:-2, 5 : 5 + x]
    spans = list(_runs(band.min(axis=0) > 110))
    if len(spans) != 1:
        return False
    left, end = spans[0]
    return (
        left <= 2
        and end - left < height / 4
        and x - end > height / 4
        and (band[:, end:] > 110).mean() <= 0.36
    )


def _tile(patch, count, needs_bar):
    """Find ink extent independently of text. Require full-width glyph spacing."""
    import cv2
    import numpy as np

    core = patch[5:-5, 5:-5]
    gap = max(2, min(5, round(core.shape[0] * 0.3)))
    spans = []
    for start, end in _runs((core > 107).mean(axis=0) > 0.32):
        if spans and start - spans[-1][1] <= gap:
            spans[-1][1] = end
        else:
            spans.append([start, end])
    if not spans:
        return None
    x, r = max(spans, key=lambda s: s[1] - s[0])
    density = (core[:, x:r] > 128).mean(axis=1)
    active = np.flatnonzero(density > max(0.22, 0.42 * density.max()))
    if len(active) < 5:
        return None
    y, b = int(active[0]), int(active[-1]) + 1
    h, w = b - y, r - x
    if (
        not 9 <= h <= 30
        or w < 0.55 * core.shape[1]
        or abs(w / h - count) > 0.43
        or (needs_bar and not _bar(patch, x))
    ):
        return None
    region = patch[4 + y : 6 + b, 4 + x : 6 + r]
    levels = []
    for scale in (1.0, 0.75, 1.25):
        image = (
            region
            if scale == 1
            else cv2.resize(region, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        )
        line = cv2.resize(image, (20 * count, 20), interpolation=cv2.INTER_LINEAR)
        levels.append([line, *np.split(line, count, axis=1)])
    return w, h, levels


def _similarity(a, b):
    import cv2

    # OpenCV reports a perfect normalized score for a constant inner template,
    # even against its inverse. A contrasting margin alone is insufficient.
    if min(a.std(), b.std(), a[2:-2, 2:-2].std(), b[2:-2, 2:-2].std()) < 18:
        return 0.0

    def compare(left, right):
        scores = cv2.matchTemplate(right, left[2:-2, 2:-2], cv2.TM_CCOEFF_NORMED)
        return cv2.minMaxLoc(scores)[1]

    return (compare(a, b) + compare(b, a)) / 2


def _linked(first, second):
    w, h = first[0] / second[0], first[1] / second[1]
    if not (0.74 <= w <= 1 / 0.74 and 0.75 <= h <= 1 / 0.75 and 0.77 <= w / h <= 1 / 0.77):
        return False
    for (a, *left), (b, *right) in zip(first[2], second[2], strict=True):
        if _similarity(a, b) < 0.65:
            return False
        pieces = [_similarity(u, v) for u, v in zip(left, right, strict=True)]
        if min(pieces) < 0.55 or sum(pieces) / len(pieces) < 0.74:
            return False
    return True


def compare(rows, patches, edges):
    """Only report zero-based indices. Never use a proposed edit as a new source."""
    result = []
    for group in candidates(rows, edges):
        count = len(rows[group["index"]]["grayscale"][0])
        tiles = [_tile(patches[group[k]], count, k == "bar") for k in ("index", "literal", "bar")]
        if all(tiles) and all(_linked(a, b) for a, b in combinations(tiles, 2)):
            result.append(group)
    return result
