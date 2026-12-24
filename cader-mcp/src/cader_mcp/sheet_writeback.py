"""Recover large labels from the source, leaving measured conductors in the vector mask."""

from collections import Counter

import cv2
import numpy as np

from .sheet_fonts import fit
from .sheet_glyph_verify import read_images
from .sheet_instances import adjacent
from .sheet_native import window_key
from .sheet_recovery import Candidate, through_line
from .sheet_spot_read import batched, permitted, view

MAX_WINDOWS = 512


def split(ink, box):
    """Detach only axial runs with a witness outside the OCR window."""
    x, y, r, b = box
    h, w = b - y, r - x
    cap = min(h, w)
    pad = min(112, max(24, cap))
    left, top = max(0, x - pad), max(0, y - pad)
    ox, oy = x - left, y - top
    raw = ink[top : b + pad, left : r + pad]
    rules = np.zeros_like(raw)
    for image, lines, lo, hi in (
        (raw, rules, ox, ox + w),
        (raw.T, rules.T, oy, oy + h),
    ):
        length = max(17, int(1.25 * cap)) | 1
        runs = cv2.morphologyEx(
            image,
            cv2.MORPH_OPEN,
            np.ones((1, length), np.uint8),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        extension = max(5, round(cap * 0.15))
        for i in np.flatnonzero(runs.any(1)):
            for a, c in np.flatnonzero(np.diff(np.r_[0, runs[i], 0])).reshape(-1, 2):
                if a < hi and c > lo and (a <= lo - extension or c >= hi + extension):
                    lines[i, a:c] = 1
    clean = raw - rules
    _, ids, stats, _ = cv2.connectedComponentsWithStats(clean)
    keep = []
    margin = min(10, max(2, round(cap * 0.13)))
    for j, (a, c, d, e, n) in enumerate(stats[1:].tolist(), 1):
        if n < 2 or not (ox <= a + d / 2 < ox + w and oy <= c + e / 2 < oy + h):
            continue
        if (
            min(a, c) < 1
            or a + d >= raw.shape[1]
            or c + e >= raw.shape[0]
            or a < ox - margin
            or c < oy - margin
            or a + d > ox + w + margin
            or c + e > oy + h + margin
        ):
            return
        keep.append(j)
    if not keep:
        return
    mask = np.isin(ids, keep).astype(np.uint8)
    a, c, d, e = cv2.boundingRect(mask)
    roi = np.s_[c : c + e, a : a + d]
    glyph = mask[roi].copy()
    if (
        d < 0.39 * w
        or e < 0.45 * h
        or min(d, e) < 10
        or not 0.035 < glyph.mean() < 0.75
        or not np.array_equal(glyph, clean[roi])
    ):
        return
    # Even a thin, short conductor can be shorter than the morphology kernel.
    # Verify every full run across the *tight* box before consuming any ink.
    u, v = left + a, top + c
    for image, letters, start, stop, first, last in (
        (ink, glyph, u, u + d, v, v + e),
        (ink.T, glyph.T, v, v + e, u, u + d),
    ):
        runs = image[first:last, max(0, start - 4) : stop + 4].all(axis=1)
        if letters[runs].any():
            return
    return [u, v, u + d, v + e], glyph, bool(rules[oy : oy + h, ox : ox + w].any())


def reserve(used, records, targets, second, risk):
    blocked = used.copy()
    boxes = list(targets)
    for rec in records:
        if "shapes" in rec or rec.get("assembly") in ("open_contact", "split_body"):
            boxes.append(rec["bounds"])
        for lead in rec.get("ports", []):
            x, y = lead["start"]
            r, b = lead["end"]
            boxes.append([min(x, r), min(y, b), max(x, r) + 1, max(y, b) + 1])
    if risk and "possible_placeholder_runs" in risk["warnings"]:
        boxes.extend(run["box"] for run in risk["runs"])
    for t in second:
        x, y, r, b, _ = window_key(t)
        boxes.append([x, y, r + 1, b + 1])
    for x, y, r, b in boxes:
        blocked[max(0, y) : max(0, b), max(0, x) : max(0, r)] = 1
    return blocked


def prepare(ink, blocked, proposals, counts):
    seen = set()
    jobs = []
    for t in sorted(proposals, key=lambda t: -t["score"]):
        value = t["text"]
        if not permitted(value) or value != value.strip() or not 0.965 <= t["score"] <= 1:
            continue
        x, y, r, b, turn = window_key(t)
        r += 1
        b += 1
        if not (
            0 < x < r < ink.shape[1]
            and 0 < y < b < ink.shape[0]
            and 24 <= min(r - x, b - y) <= 280
            and max(r - x, b - y) <= 1800
            and turn in (0, 90, 270)
        ):
            continue
        box = [x, y, r, b]
        single = len(value) == 1
        if single and (t["score"] < 0.99 or not value.isalnum()):
            continue
        if blocked[y:b, x:r].any():
            counts["reserved"] += 1
            continue
        if counts["examined"] >= MAX_WINDOWS:
            counts["truncated"] += 1
            continue
        counts["examined"] += 1
        part = split(ink, box)
        if not part:
            counts["inseparable"] += 1
            continue
        target, glyph, separated = part
        a, c, d, e = target
        key = tuple(target), value
        if key in seen or blocked[c:e, a:d].any():
            continue
        seen.add(key)
        # A narrow digit may be upright even if the OCR box suggests a vertical line.
        options = []
        for angle in (0, 90, 270) if single else (turn,):
            styles = fit(np.rot90(glyph, -(angle // 90)), value, styles=("CADER", "CADER_SONG"))
            if styles:
                options.append((styles[0]["score"], angle, styles[0]))
        options.sort(key=lambda s: -s[0])
        if not options or options[0][0] < (0.76 if single else 0.58):
            counts["weak_shape"] += 1
            continue
        score, angle, style = options[0]
        if not 0.59 <= style["ink_ratio"] <= 1.65:
            continue
        if single and angle and len(options) > 1 and score - options[1][0] < 0.06:
            continue
        jobs.append((Candidate(value, t["score"], target, glyph, angle, separated, style), box))
    return jobs


def restore(ink, used, records, targets, proposals, risk, *, reader=read_images):
    """Commit only corroborated content, and consume only the assigned glyph pixels."""
    blocked = reserve(used, records, targets, proposals.get("second", ()), risk)
    counts = Counter()
    labels = proposals["labels"] + proposals.get("local", [])
    jobs = prepare(ink, blocked, labels, counts)
    rows = []
    log = []
    checks = batched([view(t.upright()) for t, _ in jobs], reader)
    disputed = set()
    for i, (t, _) in enumerate(jobs):
        x, y, r, b = t.box
        for j in range(i):
            other = jobs[j][0]
            a, c, d, e = other.box
            if (
                x < d
                and r > a
                and y < e
                and b > c
                and (t.value, t.angle) != (other.value, other.angle)
            ):
                disputed.update((i, j))
    for i, ((t, region), (value, score)) in enumerate(zip(jobs, checks, strict=True)):
        x, y, r, b = t.box
        if i in disputed or blocked[y:b, x:r].any():
            counts["conflict"] += 1
            continue
        numeric = any(c.isdigit() for c in t.value)
        if value != t.value or score < (0.97 if numeric or len(value) == 1 else 0.94):
            counts["reread_veto"] += 1
            continue
        if len(value) == 1:
            from .cad_ocr import current

            if adjacent(ink, t.box, t.angle, wide=not value.isascii()):
                counts["fragment"] += 1
                continue
            # Both OCR crops may share the same mistake. A single glyph
            # requires the independently trained CAD character classifier.
            model = current()
            vote = model.classify([t.upright()])[0] if model else None
            if not vote or vote["text"] != value or not model.accepts(vote):
                counts["character_veto"] += 1
                continue
        row = t.row()
        rows.append(row)
        log.append(
            dict(
                index=len(targets),
                source=region,
                score=t.confidence,
                verify=score,
                fit=t.style["score"],
                separated=t.separated,
                cross=bool(through_line(ink, region)),
                kept=int(ink[y:b, x:r].sum() - t.glyph.sum()),
            )
        )
        used[y:b, x:r] |= t.glyph
        blocked[y:b, x:r] = 1
        targets.append(t.box)
    counts["written"] = len(rows)
    return rows, dict(counts=counts, labels=log)
