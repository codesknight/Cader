"""Pin two disputed offsets for human review without proposing either identifier.

The two readings can refer to different devices. Estimate their pitches and
test their ink separately, against glyphs from that same line only.
"""

import re
from itertools import combinations

from . import small_notes_adapt as adapt
from . import small_notes_han as han
from . import small_notes_review as notes

_PLAIN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff，。；：、（）《》\x20-\x7e]{16,64}")
_ASCII = re.compile(r"[A-Za-z0-9<>]")
_DIGITS = re.compile(r"[0-9]{2}[A-Za-z0-9][0-9]{2}")


def _line(row, offer):
    text, score = row["grayscale"]
    _, confidence = row["binary"]
    x, y, a, b = row["interval"]
    left, top, right, bottom = row["box"]
    if (
        row["review_only"] is not True
        or row["kind"] != "paragraph"
        or score < 0.9
        or confidence < 0.8
        or not 12 <= b - y <= 22
        or not 0 < a - x <= 1024
        or not (left < right and top < bottom)
        or not _PLAIN.fullmatch(text)
        or len(adapt._HAN.findall(text)) < 4
    ):
        return None
    # Only punctuation positions already verified by the caller can be
    # included in layout measurement. Never change the observed string.
    if offer:
        if offer["reason"] == "dash_dot":
            text = text[:-1]
        elif offer["reason"] == "double_chevron":
            at = offer["at"]
            text = text[:at] + "<" + text[at:]
        else:
            return None
    if _DIGITS.search(text) and len(_ASCII.findall(text)) <= 24:
        return text
    return None


def _offset(k, offer):
    if offer and offer["reason"] == "double_chevron" and offer["at"] < k:
        return k - 1
    return k


def _hits(text, window):
    return [
        text[n : n + 5]
        for n in range(len(text) - 4)
        if text[n : n + 2] == window[:2] and text[n + 3 : n + 5] == window[3:]
    ]


def disputed(row, at):
    """Used only for an already checked position on the unmodified grayscale reading."""
    word = row["grayscale"][0][at - 2 : at + 3]
    return _hits(row["binary"][0], word) != [word]


def _pair(rows, offers):
    if len(rows) > 160:
        return None
    pool = [(i, line) for i, r in enumerate(rows) if (line := _line(r, offers.get(i)))]
    pairs = []
    for (i, s), (j, t) in combinations(pool, 2):
        if len(s) != len(t):
            continue
        diff = [k for k, c in enumerate(s) if t[k] != c]
        if len(diff) <= 1:
            pairs.append((i, s, j, t, diff))
    # Bound pixel work to one, unambiguous comparison for the whole sheet.
    if len(pairs) != 1:
        return None
    i, s, j, t, diff = pairs[0]
    a, b = rows[i], rows[j]
    if not diff or abs(a["deskew"] - b["deskew"]) > 2 or not adapt._disjoint(a, b):
        return None
    for axis, bound in ((0, 0.10), (1, 0.2)):
        d, e = (r["interval"][axis + 2] - r["interval"][axis] for r in (a, b))
        if abs(d - e) > min(d, e) * bound:
            return None
    k = diff[0]
    windows = [line[k - 2 : k + 3] for line in (s, t)]
    if (
        not all(_DIGITS.fullmatch(w) for w in windows)
        or s[k].isalpha() == t[k].isalpha()
        or any(c not in s[:k] + s[k + 1 :] for c in (s[k], t[k]))
    ):
        return None
    remote = [c for n, c in enumerate(s) if abs(n - k) > 1 and _ASCII.fullmatch(c)]
    if sum(u == v for u, v in combinations(remote, 2)) < 3:
        return None
    # Both secondary readings must identify the same unique context. An
    # additional digit disagreement, a third reading or a repeated window
    # is ambiguous. The two originals alone are not evidence of a mistake.
    conflict = False
    for row, own in zip((a, b), windows, strict=True):
        hits = _hits(row["binary"][0], own)
        if _hits(row["grayscale"][0], own) != [own] or len(hits) != 1 or hits[0] not in windows:
            return None
        conflict |= hits[0] != own
    if not conflict:
        return None
    return (i, j), (s, t), k


def candidates(rows, offers):
    pair = _pair(rows, offers)
    if not pair:
        return []
    (i, j), _, k = pair
    return [dict(index=n, at=_offset(k, offers.get(n)), peer=m) for n, m in ((i, j), (j, i))]


def _measure(image, text, k, choices, trim):
    """Rank layouts without the dispute or its neighbours, then compare glyphs."""
    import cv2
    import numpy as np

    if trim:
        edges = np.flatnonzero(np.diff(np.r_[False, (image > 118).any(axis=0), False].astype(int)))
        if len(edges) < 4:
            return None
        image = image[:, : edges[-3]]
    h, w = image.shape
    slots = [n for n, c in enumerate(text) if _ASCII.fullmatch(c)]
    if k not in slots or any(not any(n != k and text[n] == c for n in slots) for c in choices):
        return None
    remote = [n for n in slots if abs(n - k) > 1]
    twins = [(a, b) for a, b in combinations(remote, 2) if text[a] == text[b]]
    if len(twins) < 3:
        return None
    widths = np.array([notes._width(c) for c in text], np.float32)
    starts = widths.cumsum() - widths
    # 11 origins by 27 estimates of terminal whitespace. Remap only the
    # bounded ASCII cells in one call, rather than rerendering a line.
    layouts = np.array(
        [
            (z, (w + d - z) / widths.sum())
            for z in np.arange(-3, 2.1, 0.5)
            for d in np.arange(-2, 11.1, 0.5)
            if 0.66 * h <= (w + d - z) / widths.sum() <= 1.2 * h
        ],
        np.float32,
    )
    if len(layouts) < 32:
        return None
    origin, advance = layouts.T
    grid = starts[slots, None] + widths[slots, None] * (np.arange(12, dtype=np.float32) + 0.5) / 12
    x = advance[:, None] * grid.ravel() + origin[:, None] - 0.5
    mx = np.repeat(x, h - 2, axis=0)
    my = np.broadcast_to(np.tile(np.arange(1, h - 1, dtype=np.float32), len(x))[:, None], mx.shape)
    cells = (
        cv2.remap(image, mx, my, cv2.INTER_LINEAR)
        .reshape(len(x), h - 2, -1, 12)
        .transpose(0, 2, 1, 3)
        .astype(np.float32)
    )
    border = cells[:, np.searchsorted(slots, remote)][:, :, :, [0, -1]].mean(axis=(1, 2, 3))
    z = cells.reshape(len(x), len(slots), -1)
    z = z - z.mean(axis=-1, keepdims=True)
    z /= np.maximum(np.linalg.norm(z, axis=-1, keepdims=True), 1e-3)
    sim = z @ z.transpose(0, 2, 1)
    a, b = np.searchsorted(slots, np.asarray(twins)).T
    quality = sim[:, a, b].mean(axis=-1) - 0.18 * border / 255
    top = np.argsort(-quality, kind="stable")[:32]
    values = sim[top, slots.index(k)]
    scores = [
        values[:, [n for n, v in enumerate(slots) if v != k and text[v] == c]].mean(axis=-1)
        for c in choices
    ]
    return float(quality[top[0]]), layouts[top[0]], scores


def _vote(measurement):
    import numpy as np

    if measurement is None:
        return 0
    merit, _, (p, q) = measurement
    if merit < 0.60:
        return 0
    for vote, x, y in ((1, p, q), (-1, q, p)):
        if np.median(x) >= 0.72 and np.mean(x > y) >= 0.8 and np.median(x - y) >= 0.12:
            return vote
    return 0


def compare(rows, patches, offers):
    """Only return two original positions, with no preferred reading or direction."""
    pair = _pair(rows, offers)
    if not pair:
        return []
    ids, lines, k = pair
    panels = []
    for i in ids:
        x, y, a, b = rows[i]["interval"]
        if patches[i].shape != (b - y + 10, a - x + 10):
            raise ValueError("unbound code crop")
        panels.append(han._views(patches[i][5:-5, 5:-5]))
    choices = tuple(s[k] for s in lines)
    baseline = 0
    supported = 0
    for n, views in enumerate(zip(*panels, strict=True)):
        votes = [
            _vote(_measure(image, text, k, choices, offers.get(i, {}).get("reason") == "dash_dot"))
            for i, image, text in zip(ids, views, lines, strict=True)
        ]
        if not n:
            baseline = votes[0]
            if not baseline or votes[1] != baseline:
                return []
        if -baseline in votes:
            return []
        supported += int(all(v == baseline for v in votes))
    return candidates(rows, offers) if supported >= 6 else []
