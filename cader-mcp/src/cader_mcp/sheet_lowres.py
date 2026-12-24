"""Restore unclaimed soft-edged word runs from the source's darker ink."""

from collections import Counter

import cv2
import numpy as np

from .sheet_fonts import fit
from .sheet_glyph_verify import read_images
from .sheet_instances import adjacent
from .sheet_native import window_key
from .sheet_recovery import Candidate
from .sheet_spot_read import batched, permitted, view
from .sheet_writeback import reserve, split

LIMIT = 256


def _mask(ink, target, glyph):
    """Recover the foreground fringe, without consuming axial runs into or through the box."""
    x, y, r, b = target
    # Work in a padded neighbourhood. A rule needs visible support outside the text.
    pad = max(20, b - y)
    a, c = max(0, x - pad), max(0, y - pad)
    patch = ink[c : b + pad, a : r + pad]
    u, v = x - a, y - c
    middle = np.s_[v : b - c, u : r - a]
    rules = np.zeros_like(patch)
    for image, keep, start, stop in ((patch, rules, u, r - a), (patch.T, rules.T, v, b - c)):
        n = min(stop - start + 6, max(15, round(1.25 * (b - y)))) | 1
        opened = cv2.morphologyEx(
            image,
            cv2.MORPH_OPEN,
            np.ones((1, n), np.uint8),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        for i in np.flatnonzero(opened.any(1)):
            for left, right in np.flatnonzero(np.diff(np.r_[0, opened[i], 0])).reshape(-1, 2):
                if left < stop and right > start and (left <= start - 4 or right >= stop + 4):
                    keep[i, left:right] = 1
    core = np.zeros_like(patch)
    core[middle] = glyph
    if (core & rules).sum() > 0.10 * core.sum():
        return
    halo = cv2.dilate(core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    consume = halo & patch & (1 - rules)
    z, t, w, h = cv2.boundingRect(consume)
    if not w or not h:
        return
    return [a + z, c + t, a + z + w, c + t + h], consume[t : t + h, z : z + w].copy()


def _prepare(ink, gray, blocked, labels, counts):
    seen = set()
    for t in sorted(labels, key=lambda t: -t["score"]):
        value = t["text"]
        if (
            not permitted(value)
            or not 2 <= len(value) <= 12
            or not value[-1].isalnum()
            or value != value.strip()
            or not 0.85 <= t["score"] <= 1
        ):
            continue
        x, y, r, b, turn = window_key(t)
        r += 1
        b += 1
        if turn or not (
            4 < x < r < ink.shape[1] - 4
            and 4 < y < b < ink.shape[0] - 4
            and 24 <= b - y <= 180
            and 20 <= r - x <= 1200
        ):
            continue
        if blocked[y:b, x:r].mean() > 0.15:
            continue
        patch = gray[y:b, x:r]
        if np.count_nonzero((patch >= 125) & (patch < 224)) < max(15, 0.08 * ink[y:b, x:r].sum()):
            continue
        if counts["examined"] >= LIMIT:
            counts["truncated"] += 1
            break
        counts["examined"] += 1
        a, c = max(0, x - 112), max(0, y - 112)
        source = gray[c : b + 112, a : r + 112]
        part = split((source < 125).astype(np.uint8), [x - a, y - c, r - a, b - c])
        if not part:
            continue
        (u, v, d, e), glyph, separated = part
        box = [a + u, c + v, a + d, c + e]
        token = tuple(box), value
        if token in seen or e - v < 20 or not 0.25 <= glyph.mean() <= 0.70:
            continue
        seen.add(token)
        options = fit(glyph, value, styles=("CADER", "CADER_SONG"))
        # Two spaced ideographs can hide intentional literal spaces.
        minimum = 0.76 if not value.isascii() and len(value) == 2 else 0.56
        style = next(
            (s for s in options if 0.50 <= s["ink_ratio"] <= 1.6 and s["score"] >= minimum), None
        )
        if not style:
            continue
        if not value.isascii() and adjacent(ink, box, 0):
            counts["fragment"] += 1
            continue
        mask = _mask(ink, box, glyph)
        if not mask:
            continue
        (left, t0, d0, e0), _ = mask
        if blocked[t0:e0, left:d0].any():
            continue
        tighter = (source[v:e, u:d] < 85).astype(np.uint8) & glyph
        if tighter.sum() < glyph.sum() * 0.58:
            continue
        yield Candidate(value, t["score"], box, glyph, 0, separated, style), tighter, mask


def _conflict(t, strong):
    """Do not replace a disputed or incomplete part of another strong reading."""
    x, y, r, b = t.box
    for value, (a, c, d, e, _) in strong:
        if value == t.value:
            continue
        overlap = max(0, min(d + 1, r) - max(a, x)) * max(0, min(e + 1, b) - max(c, y))
        if overlap >= 0.65 * (r - x) * (b - y):
            return True
    return False


def _repeated_layout(boxes):
    """Look for eight disjoint confirmed words of a common size across rows and columns."""
    for height in {b - y for _, y, _, b in boxes}:
        group = []
        for x, y, r, b in boxes:
            if 10 * abs(b - y - height) > height:
                continue
            if any(x < d and r > a and y < e and b > c for a, c, d, e in group):
                continue
            group.append((x, y, r, b))
        if len(group) < 8:
            continue
        starts, tops, ends, bottoms = zip(*group, strict=True)
        if max(starts) >= min(ends) and max(tops) >= min(bottoms):
            return True
    return False


def restore(ink, used, records, targets, proposals, risk, *, gray=None, reader=read_images):
    """Use only input evidence. Commit new rows after two matching local rereads."""
    counts = Counter(written=0)
    log = []
    rows = []
    if gray is None or gray.shape != ink.shape or gray.dtype != np.uint8:
        return rows, dict(counts=counts, labels=log)
    blocked = reserve(used, records, targets, proposals.get("second", ()), risk)
    labels = proposals["labels"] + proposals.get("local", [])
    strong = [(t["text"], window_key(t)) for t in labels if 0.99 <= t["score"] <= 1]
    jobs = list(_prepare(ink, gray, blocked, labels, counts))
    passes = [
        batched([view(line if alt else t.glyph, alt) for t, line, _ in jobs], reader)
        for alt in (False, True)
    ]
    pending = []
    for i, (t, _, (bounds, pixels)) in enumerate(jobs):
        x, y, r, b = bounds
        if (
            blocked[y:b, x:r].any()
            or _conflict(t, strong)
            or any(
                other.value != t.value and x < d and y < e and r > a and b > c
                for other, _, _ in jobs
                for a, c, d, e in [other.box]
            )
        ):
            counts["conflict"] += 1
            continue
        if (
            any(v[i][0] != t.value or v[i][1] < 0.94 for v in passes)
            or max(v[i][1] for v in passes) < 0.98
        ):
            counts["reread_veto"] += 1
            continue
        pending.append((t, bounds, pixels, min(v[i][1] for v in passes)))
        blocked[y:b, x:r] = 1
    counts["corroborated"] = len(pending)
    if not _repeated_layout([t.box for t, _, _, _ in pending]):
        counts["deferred_layout"] = len(pending)
        return rows, dict(counts=counts, labels=log)
    for t, (x, y, r, b), pixels, confidence in pending:
        rows.append(t.row())
        log.append(
            dict(
                index=len(targets),
                score=t.confidence,
                fit=t.style["score"],
                verify=confidence,
                separated=t.separated,
            )
        )
        used[y:b, x:r] |= pixels
        targets.append(t.box)
    counts["written"] = len(rows)
    return rows, dict(counts=counts, labels=log)
