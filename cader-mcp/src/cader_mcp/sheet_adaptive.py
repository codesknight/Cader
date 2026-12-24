"""Choose a local typeface from independent nearby labels and anchored ink trials."""

import re
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np

from .sheet_fonts import face_for, installed_txt, shape, similarity

# Existing approved styles only. Never select a symbol font by filename or a
# repeated string by itself. Keep verified TXT and composed BIGFONT untouched.
_STROKES = ("CADER_SIMPLEX", "CADER_TXT")
_FACES = ("CADER", "CADER_SONG", "CADER_ISO")
_TEXT = re.compile(r"[A-Za-z0-9().:/+_-]{2,24}|[\u4e00-\u9fff]{2,16}")


@dataclass
class Label:
    index: int
    row: dict
    glyph: np.ndarray
    turn: int
    across: float
    along: float
    u: float
    v: float
    style: str
    trial: dict | None = None

    @property
    def height(self):
        return self.glyph.shape[0]


def _label(ink, i, row, box):
    value = row.get("value", "")
    turn = row.get("rotation", 0)
    style = row.get("style", "CADER")
    if (
        row.get("type") != "TEXT"
        or not _TEXT.fullmatch(value)
        or not any(c.isalnum() for c in value)
        or turn not in (0, 90, 270)
        or row.get("align") not in (None, "CENTER", "MIDDLE_CENTER")
        or style not in _FACES + _STROKES
        or not (0.31 <= row["factor"] <= 1.75 and 5 <= row["height"] <= 145)
    ):
        return
    x, y, r, b = box
    if not (0 <= x < r <= ink.shape[1] and 0 <= y < b <= ink.shape[0]):
        return
    w, h = (b - y, r - x) if turn else (r - x, b - y)
    if not 10 <= h <= 105 or not 7 <= w <= min(700, 17 * h):
        return
    g = np.ascontiguousarray(np.rot90(ink[y:b, x:r], -int(turn) // 90))
    if not 0.035 < g.mean() < 0.62:
        return
    px, up = row["at"]
    if turn == 90:
        u, v = b - 1 + up, px - x
    elif turn == 270:
        u, v = -up - y, r - 1 - px
    else:
        u, v = px - x, -up - y
    cx, cy = (x + r) / 2, (y + b) / 2
    return Label(i, row, g, turn, cx if turn else cy, cy if turn else cx, u, v, style)


@lru_cache(maxsize=384)
def _parts(style, text):
    """Return the tight raster and the left and right bearings in design units."""
    if style in _STROKES and not text.isascii():
        return
    if style == "CADER_TXT" and not text.isalnum():
        return
    parts = shape(style, text)
    if parts is None:
        return
    mask, cap, descent = parts
    if style in _STROKES:
        return mask, cap, 0, 0, 0
    if style != "CADER_ISO":
        from .sheet_metrics import bounds

        m = bounds(style, text)
        if not m:
            return
        return mask, cap, descent, m.left, m.advance - m.left - m.width
    face = face_for(style)
    if not face:
        return
    bitmap, (dx, _) = face.getmask2(text, mode="L", anchor="ls")
    alpha = np.asarray(bitmap, dtype=np.uint8).reshape(bitmap.size[::-1])
    left = dx + cv2.boundingRect(alpha)[0]
    return mask, cap, descent, left, face.getlength(text) - left - mask.shape[1]


def _trial(label, parts, height, factor):
    """Compare both the tight glyph shape and its ink at the fixed CAD anchor."""
    mask, cap, descent, left, right = parts
    h, w = label.glyph.shape
    sy = height / cap
    sx = sy * factor
    width = round(mask.shape[1] * sx)
    size = round(mask.shape[0] * sy)
    if not 0.78 * w <= width <= 1.22 * w or not 0.78 * h <= size <= 1.22 * h:
        return
    alignment = label.row.get("align")
    if alignment:
        x = label.u - (width - 1) / 2 + (left - right) * sx / 2
    else:
        x = label.u + sx * left
    y = label.v - size + 1 + sy * descent
    if alignment == "MIDDLE_CENTER":
        y += (height - 1) / 2
    x, y = round(x), round(y)
    spread = max(-x, -y, x + width - w, y + size - h, 0)
    pad = min(18, max(5, round(0.4 * h)))
    if spread > pad:
        return
    sample = cv2.resize(mask, (width, size), interpolation=cv2.INTER_AREA)
    target = np.pad(label.glyph, pad)
    image = np.zeros_like(target)
    # A print includes antialiased edges. Also check the harder threshold
    # independently, so one favourable antialiasing rule cannot decide alone.
    scores = []
    for threshold in (40, 100):
        image[y + pad : y + pad + size, x + pad : x + pad + width] = sample > threshold
        if not scores:
            ratio = float(image.sum() / label.glyph.sum())
        scores.append(similarity(target, image))
    return dict(
        score=round(sum(scores) / 2, 5), hard=scores[1], ratio=round(ratio, 3), spread=spread
    )


def _near(label, seed):
    if seed.index == label.index:
        return False
    h = label.height
    if abs(h - seed.height) > max(2, h * 0.15):
        return False
    along = abs(label.along - seed.along)
    across = abs(label.across - seed.across)
    if max(along, across) > 32 * h:
        return False
    offset = abs(label.glyph.shape[1] - seed.glyph.shape[1]) / 2
    return (across <= 0.32 * h and along >= h) or (
        across >= h and min(along, abs(along - offset)) <= 0.35 * h
    )


def _group(label):
    return label.turn, label.row["value"].isascii()


def _propose(label, seeds):
    votes = defaultdict(list)
    for peer in seeds:
        if _near(label, peer):
            votes[peer.style].append(peer)
    if not votes:
        return
    style, peers = max(votes.items(), key=lambda pair: len(pair[1]))
    n = sum(map(len, votes.values()))
    if len(peers) < 2 or len(peers) * 3 < 2 * n:
        return
    value = label.row["value"]
    if style == "CADER_TXT" and not (value.isascii() and value.isalnum()):
        return
    initial = label.trial
    if not initial or initial["score"] >= 0.70:
        return
    after = _parts(style, value)
    if after is None:
        return
    h, w = label.glyph.shape
    mask, cap, _, _, _ = after
    scale = h / mask.shape[0]
    height = round(cap * scale, 4)
    factor = w / mask.shape[1] / scale
    if not (0.31 <= factor <= 1.75 and 0.76 <= height / label.row["height"] <= 1.29):
        return
    peers = [p for p in peers if 0.79 <= factor / p.row["factor"] <= 1.26]
    if len(peers) < 2:
        return
    # A thin SHX preview has a minimum pen width, so its antialiased
    # coverage should be compared with verified strokes at this same size.
    density = float(np.median([p.trial["ratio"] for p in peers]))
    # Measure the candidate independently of the votes and reject ink
    # starvation, heavy overprinting or intrusion into a neighbouring cell.
    best = None
    for step in (0, -1, 1, -2, 2):
        if abs(step) > 0.075 * w:
            continue
        stretch = round(factor * (w + step) / w, 5)
        if not 0.31 <= stretch <= 1.75:
            continue
        q = _trial(label, after, height, stretch)
        if (
            q
            and 0.56 <= q["ratio"] <= (2.1 if style == "CADER_TXT" else 1.64)
            and 0.75 <= q["ratio"] / density <= 1.28
            and q["spread"] <= max(initial["spread"], 1)
            and q["score"] >= max(0.75, initial["score"] + 0.095)
            and q["hard"] >= initial["hard"] + 0.06
            and (not best or q["score"] > best["score"])
        ):
            best = dict(q, style=style, height=height, factor=stretch)
    if not best:
        return
    return dict(
        index=label.index,
        prior={k: label.row.get(k, "CADER") for k in ("style", "height", "factor")},
        base=initial["score"],
        density=round(density, 3),
        witnesses=[p.index for p in peers[:8]],
        support=len(peers),
        **best,
    )


def _preview(ink, row, box):
    """Make an independent, fixed-window preview. Missing ink cannot approve a change."""
    from .sheet_feedback import coverage
    from .sheet_text import paint_text

    x, y, r, b = box
    left, top = max(0, x - 6), max(0, y - 6)
    window = ink[top : b + 6, left : r + 6]
    canvas = np.zeros_like(window)
    px, up = row["at"]
    paint_text(canvas, dict(row, at=[px - left, up + top]))
    if canvas.any():
        return coverage(window, canvas)["f1"]


def _updated(row, edit):
    result = dict(row, height=edit["height"], factor=edit["factor"])
    if edit["style"] == "CADER":
        result.pop("style", None)
    else:
        result["style"] = edit["style"]
    return result


def adapt(ink, rows, targets, *, supplementary=0, detected=0):
    """Apply a single non-cascading pass. Keep all text and anchor fields intact."""
    if len(targets) != len(rows) or not 0 <= detected <= supplementary <= len(rows):
        raise ValueError("unbound adaptive labels")
    txt = any(row.get("style") == "CADER_TXT" for row in rows) and bool(installed_txt())
    seeds = defaultdict(list)
    candidates = []
    for i, (row, box) in enumerate(zip(rows, targets, strict=True)):
        label = _label(ink, i, row, box)
        if not label or (label.style == "CADER_TXT" and not txt):
            continue
        parts = _parts(label.style, row["value"])
        if parts is None:
            continue
        trial = _trial(label, parts, row["height"], row["factor"])
        if not trial:
            continue
        label.trial = trial
        if label.style in _FACES and trial["score"] < 0.70:
            candidates.append(label)
        if label.style == "CADER_ISO":
            continue
        if trial["score"] >= 0.75 and 0.63 <= trial["ratio"] <= (
            2.1 if label.style == "CADER_TXT" else 1.5
        ):
            seeds[_group(label)].append(label)
    edits = []
    for label in candidates:
        peers = seeds[_group(label)]
        if detected and label.index < len(rows) - detected:
            peers = [peer for peer in peers if peer.index < len(rows) - detected]
        edit = _propose(label, peers)
        if edit:
            box = targets[label.index]
            before = _preview(ink, label.row, box)
            after = _preview(ink, _updated(label.row, edit), box)
            if before is None or after is None or after < before:
                continue
            edit.update(preview_before=before, preview_after=after)
            edit["supplementary"] = label.index >= len(rows) - supplementary
            edits.append(edit)
    for edit in edits:
        row = rows[edit["index"]]
        revised = _updated(row, edit)
        row.pop("style", None)
        row.update(revised)
    return edits
