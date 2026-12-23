"""Recheck unclaimed words against source strokes, typography and a fresh local read."""

from collections import defaultdict
from dataclasses import dataclass

import cv2
import numpy as np

from .sheet_decision import safe
from .sheet_fonts import fit, fit_hz, similarity
from .sheet_glyph_verify import read_images

MAX_FITS = 280
MAX_READS = 112


def tight_word(ink, box):
    """Detach short grid lines only when the stroke extends outside the proposed word."""
    x, y, r, b = box
    w, h = r - x, b - y
    cap = min(w, h)
    pad = min(32, max(12, cap))
    left, top = max(0, x - pad), max(0, y - pad)
    raw = ink[top : b + pad, left : r + pad]
    a, c = x - left, y - top
    long = max(17, round(cap * 1.28)) | 1
    rules = np.zeros_like(raw)
    for turn in (False, True):
        u, start, stop = (raw.T, c, c + h) if turn else (raw, a, a + w)
        stripes = cv2.morphologyEx(
            u,
            cv2.MORPH_OPEN,
            np.ones((1, long), np.uint8),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        # Mark individual runs, never all dark pixels along a scanline.
        for i in np.flatnonzero(stripes.any(1)):
            ranges = np.flatnonzero(np.diff(np.r_[0, stripes[i], 0])).reshape(-1, 2)
            for lft, end in ranges:
                if lft <= start - 3 or end >= stop + 3:
                    if turn:
                        rules[lft:end, i] = 1
                    else:
                        rules[i, lft:end] = 1
    clean = raw - rules
    _, ids, stats, _ = cv2.connectedComponentsWithStats(clean)
    chosen = []
    margin = min(6, max(2, round(cap * 0.21)))
    for i, (u, t, d, e, n) in enumerate(stats[1:].tolist(), 1):
        if n < 2 or not (a <= u + d / 2 < a + w and c <= t + e / 2 < c + h):
            continue
        if (
            min(u, t) < 1
            or u + d >= raw.shape[1]
            or t + e >= raw.shape[0]
            or u < a - margin
            or t < c - margin
            or u + d > a + w + margin
            or t + e > c + h + margin
        ):
            return
        chosen.append(i)
    if not chosen:
        return
    mask = np.isin(ids, chosen).astype(np.uint8)
    u, t, d, e = cv2.boundingRect(mask)
    if min(d, e) < 6 or d < 0.46 * w or e < 0.44 * h or max(d, e) > 15 * min(d, e):
        return
    area = np.s_[t : t + e, u : u + d]
    glyph = mask[area]
    if not 0.045 < glyph.mean() < 0.7 or (clean[area] - glyph).any() or (glyph & rules[area]).any():
        return
    return (
        [left + u, top + t, left + u + d, top + t + e],
        glyph,
        bool(rules[c : c + h, a : a + w].any()),
    )


@dataclass
class Candidate:
    value: str
    confidence: float
    box: list
    glyph: np.ndarray
    angle: int
    separated: bool
    style: dict
    duplicate: bool = False

    def upright(self):
        return np.rot90(self.glyph, -(self.angle // 90))

    def preview(self):
        direction = self.upright()
        enlarged = cv2.resize(direction * 255, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR)
        border = max(2, round(enlarged.shape[0] * 0.15))
        return cv2.cvtColor(255 - np.pad(enlarged, border), cv2.COLOR_GRAY2BGR)

    def row(self):
        x, y, r, b = self.box
        style = self.style
        at = {0: [x, 1 - b], 90: [r - 1, 1 - b], 270: [x, -y]}[self.angle]
        result = dict(
            type="TEXT",
            layer="LABELS",
            value=self.value,
            at=at,
            height=style["height"],
            factor=style["factor"],
        )
        if self.angle:
            result["rotation"] = self.angle
        if style["style"] != "CADER":
            result["style"] = style["style"]
        return result


def fitted(glyph, value, angle):
    line = np.rot90(glyph, -(angle // 90))
    options = fit(line, value)
    hz = fit_hz(line, value)
    if hz and hz["score"] >= 0.64:
        options.append(hz)
    if value.isascii() and value.isalnum():
        options.extend(fit(line, value, styles=("CADER_TXT",)))
    usable = [f for f in options if 0.5 <= f["ink_ratio"] <= 2.0 and f["score"] >= 0.53]
    return max(usable, key=lambda f: f["score"], default=None)


def repeated(item, peers):
    """Look for a spatially independent shape, never infer a missing digit by context."""
    x, y, r, b = item.box
    for peer in peers:
        a, c, d, e = peer.box
        if not (r <= a or b <= c or x >= d or y >= e):
            continue
        if (
            peer.confidence >= 0.97
            and peer.style["score"] >= 0.65
            and peer.glyph.shape == item.glyph.shape
            and similarity(peer.glyph, item.glyph) >= 0.85
        ):
            return True
    return False


def through_line(ink, box):
    """A conductor traversing the tight word must survive subsequent vector thinning."""
    x, y, r, b = box
    pad = 6
    h, w = ink.shape
    return (x >= pad and r + pad <= w and ink[y:b, x - pad : r + pad].all(axis=1).any()) or (
        y >= pad and b + pad <= h and ink[y - pad : b + pad, x:r].all(axis=0).any()
    )


def rescue(ink, used, protected, labels, targets, second, audit):
    from .sheet_native import isolate, window_key

    # Source pixels may be empty between letters. Reserve whole labels as
    # well as existing entity masks, conductors, ports and disputed windows.
    occupied = used.copy()
    for x, y, r, b in [*targets, *protected]:
        occupied[max(0, y) : b, max(0, x) : r] = 1
    for other in second:
        x, y, r, b, _ = window_key(other)
        occupied[max(0, y) : b + 1, max(0, x) : r + 1] = 1
    candidates = []
    seen = set()
    peers = defaultdict(list)
    fits = 0
    for t in sorted(labels, key=lambda t: -t["score"]):
        value = t["text"]
        if not 0.8 <= t["score"] <= 1 or not safe(value) or "\ufffd" in value:
            continue
        x, y, r, b, angle = window_key(t)
        r += 1
        b += 1
        if not (
            1 <= x < r < ink.shape[1] - 1
            and 1 <= y < b < ink.shape[0] - 1
            and 6 <= min(r - x, b - y) <= 110
            and max(r - x, b - y) <= 650
            and angle in (0, 90, 270)
        ):
            continue
        if occupied[y:b, x:r].any():
            continue
        region = [x, y, r, b]
        part = isolate(ink, used, region)
        if not part:
            part = tight_word(ink, region)
        if not part:
            continue
        box, glyph, separated = part
        a, c, d, e = box
        key = (tuple(box), value, angle)
        if key in seen or occupied[c:e, a:d].any():
            continue
        seen.add(key)
        fits += 1
        if fits > MAX_FITS:
            break
        style = fitted(glyph, value, angle)
        if not style:
            continue
        item = Candidate(value, t["score"], box, glyph, angle, separated, style)
        peers[value, angle].append(item)
        candidates.append(item)
    for item in candidates:
        item.duplicate = repeated(item, peers[item.value, item.angle])
    candidates.sort(key=lambda t: (t.duplicate, t.confidence + t.style["score"]), reverse=True)
    candidates = candidates[:MAX_READS]
    results = []
    for start in range(0, len(candidates), 16):
        batch = candidates[start : start + 16]
        readings = read_images([item.preview() for item in batch])
        audit["local_requests"] += len(batch)
        if len(readings) != len(batch):
            audit["local_unavailable"] += len(batch)
            continue
        for item, (text, score) in zip(batch, readings, strict=True):
            # Re-reading is a veto, never a replacement for this OCR proposal.
            if text.strip() != item.value or not 0.92 <= score <= 1:
                continue
            strong = item.confidence >= 0.96 or item.duplicate or score >= 0.98
            if item.style["score"] < (0.54 if strong else 0.61):
                continue
            if any(ch.isdigit() for ch in item.value) and min(item.confidence, score) < 0.86:
                continue
            x, y, r, b = item.box
            if occupied[y:b, x:r].any():
                continue
            if through_line(ink, item.box):
                audit["local_through_line"] += 1
                continue
            used[y:b, x:r] |= item.glyph
            occupied[y:b, x:r] = 1
            targets.append(item.box)
            results.append(item.row())
            audit["local_recovered"] += 1
            audit["local_separated"] += int(item.separated)
            audit["local_repeated"] += int(item.duplicate)
    return results
