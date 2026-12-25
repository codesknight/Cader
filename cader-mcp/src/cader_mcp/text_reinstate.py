"""Independent whole-word review after the original content veto.

Use only the image, unaltered proposals, and earlier image-derived labels.
An affirmative vote permits the previous candidate to enter geometry checks.
"""

from collections import defaultdict

import cv2
import numpy as np

from . import cad_ocr, cad_print, cad_sequence
from .sheet_fonts import raster, shape, similarity
from .sheet_spot_read import batched, permitted
from .sheet_spotter import isolate_rules
from .sheet_writeback import reserve
from .small_coexist import neighbors
from .small_replay import SINGLE
from .small_rescue import repeated
from .small_single import load_model
from .small_staged import MODEL

CONFUSABLE = ("O0oQ", "I1il", "B8", "S5", "Z2", "G6", "9g", "A4", "T7", "D0", "E3", "6b")
MAX_WORDS = 256


def _read_view(line, stretch, border, mode):
    h, w = line.shape
    extent = (max(6, round((w + 2 * border) * stretch * 42 / h)), round((h + 2) * 42 / h))
    image = cv2.resize(np.pad(line * 255, ((1, 1), (border, border))), extent, interpolation=mode)
    return cv2.cvtColor(255 - image, cv2.COLOR_GRAY2BGR)


def _strip(mask, box, turn, pad):
    x, y, r, b = box
    if turn:
        image = mask[y - pad : b + pad, x:r]
    else:
        image = mask[y:b, x - pad : r + pad]
    return np.rot90(image, -turn // 90)


def views(clean, box, turn):
    """Unprompted recognition under two resamplings and two expanded crop widths."""
    x, y, r, b = box
    h = r - x if turn else b - y
    border = min(x, y, clean.shape[1] - r, clean.shape[0] - b)
    line = _strip(clean, box, turn, 0)
    nearby = _strip(clean, box, turn, min(h, border))
    outer = _strip(clean, box, turn, min(border, round(1.8 * h)))
    return (
        _read_view(line, 1.5, 1, cv2.INTER_NEAREST),
        _read_view(line, 1, 2, cv2.INTER_LINEAR),
        _read_view(nearby, 1.28, 1, cv2.INTER_CUBIC),
        _read_view(outer, 1.5, 0, cv2.INTER_LINEAR),
    )


def boundaries(ink, clean, box, turn):
    """Test both axial sides for a real transverse rule before adjacent ink."""
    x, y, r, b = box
    h = r - x if turn else b - y
    margin = min(2 * h, x, y, ink.shape[1] - r, ink.shape[0] - b)
    band = _strip(clean, box, turn, margin)
    rules = _strip(ink, box, turn, margin) - band
    minimum = margin
    separated = margin >= 1.8 * h
    for side, wall in (
        (band[:, :margin][:, ::-1], rules[:, :margin][:, ::-1]),
        (band[:, -margin:], rules[:, -margin:]),
    ):
        occupied = np.flatnonzero(side.any(axis=0))
        distance = int(occupied[0]) if len(occupied) else margin
        minimum = min(minimum, distance)
        if distance < 1.8 * h and not (wall[:, :distance].sum(axis=0) >= 0.8 * h).any():
            separated = False
    return minimum / h, separated


def _beats_alternatives(line, value, style, well_split):
    """Render competing readings in the exact same frame and font. No corrections."""
    h, w = line.shape
    if not shape(style, value):
        return False
    observed = similarity(line, raster(style, value, w, h))
    for i, c in enumerate(value):
        for group in CONFUSABLE:
            if c not in group:
                continue
            for substitute in group:
                if substitute == c:
                    continue
                alt = value[:i] + substitute + value[i + 1 :]
                if not shape(style, alt):
                    continue
                score = similarity(line, raster(style, alt, w, h))
                if score > observed or (not well_split and observed - score < 0.01):
                    return False
    return True


def _identity(line, row, style, specialist):
    value = row["binary"][0]
    printed = cad_print.read_line(line)
    base = cad_sequence.read_line(line)
    vote = cad_ocr.join(specialist.classify(cad_ocr.segments(line)))

    def same(q):
        return bool(q and q["text"] == value and q.get("angle", 0) == 0)

    if any(
        q and not same(q) and valid(q)
        for q, valid in (
            (printed, cad_print.accepted),
            (base, cad_sequence.accepted),
            (vote, specialist.accepts),
        )
    ):
        return False
    if value.isdigit() and len(value) >= 3:
        # Consistent OCR can confuse a device prefix with an all-digit label.
        return same(printed) and same(base)
    if value.isascii() and value.isalnum() and not value.isdigit():
        fewer = len(row["characters"]) < len(value)
        if (
            value.isalpha()
            and len(value) > 2
            and fewer
            and not any(map(same, (printed, base, vote)))
        ):
            return False
        return _beats_alternatives(line, value, style, not fewer and not row["weak_cuts"])
    return True


def _reason(ink, clean, entry, row, state, votes, known, peers, specialist):
    if len(votes) != 4:
        return
    label = entry["label"]
    value = label["value"]

    def agrees(v, minimum):
        return v[0] == value and minimum <= v[1] <= 1

    if not all(agrees(v, 0.90) for v in votes[:3]):
        return
    box, turn = row["box"], row["rotation"]
    line = _strip(clean, box, turn, 0)
    if not _identity(line, row, label.get("style", "CADER"), specialist):
        return
    if state == "content_fragment":
        if all(agrees(v, 0.96) for v in votes):
            return "whole_fragment"
        return
    if agrees(votes[3], 0.90):
        return "whole_views"
    if not all(agrees(v, 0.96) for v in votes[:3]):
        return
    outer, confidence = votes[3]
    if not outer or not 0 < confidence <= 1:
        return
    gap, separated = boundaries(ink, clean, box, turn)
    # A confident different string is only compatible with the proposal if
    # the wider read actually merged it with text across a transverse rule.
    if confidence >= 0.90 and (gap >= 1.8 or value not in outer):
        return
    if gap >= 0.7 and separated and (value in known or repeated(line, row, peers[value], clean)):
        return "whole_cell"


def reinstate(ink, before, records, risk, rows, guesses, accepted, states):
    """Reconsider earlier abstentions only; never edit a box, label, or original result."""
    if len(states) != len(rows):
        raise ValueError("different observation counts")
    keep = {e["window"] for e in accepted}
    if len(keep) != len(accepted) or len({q["window"] for q in guesses}) != len(guesses):
        raise ValueError("repeated proposal")
    pending = []
    for g in guesses:
        i = g["window"]
        if type(i) is not int or not 0 <= i < len(rows):
            raise ValueError("unbound trial window")
        row = rows[i]
        text = g["label"]["value"]
        if i in keep or states[i] not in ("content_uncertain", "content_fragment"):
            continue
        if not (
            permitted(text)
            and 2 <= len(text) <= 20
            and row["rotation"] in (0, 90, 270)
            and g["label"].get("rotation", 0) == row["rotation"]
            and row["box"] == g["box"]
            and text == row["binary"][0] == row["grayscale"][0]
            and not row["ambiguity"]
            and row["hits"] >= 2
            and 0.60 <= row["detector"] <= 1
        ):
            continue
        pending.append(g)
    result = list(accepted)
    status = list(states)
    if not pending or cad_print.current() is None or cad_sequence.current() is None:
        return result, status
    specialist = load_model(MODEL, SINGLE)
    clean = isolate_rules(ink)
    existing = before["label_targets"]
    blocked = reserve(
        np.zeros_like(ink), records, existing + [e["box"] for e in accepted], [], risk
    )
    known = {e["value"] for e in before["entities"][: len(existing)]}
    peers = defaultdict(list)
    for row in rows:
        value, p = row["binary"]
        if (
            row["grayscale"][0] == value
            and min(p, row["grayscale"][1]) >= 0.982
            and not row["ambiguity"]
        ):
            peers[value].append(row)
    samples = []
    valid = []
    for g in pending[:MAX_WORDS]:
        row = rows[g["window"]]
        box = row["box"]
        x, y, r, b = box
        if not (3 <= x < r <= ink.shape[1] - 3 and 3 <= y < b <= ink.shape[0] - 3):
            continue
        h, w = (r - x, b - y) if row["rotation"] else (b - y, r - x)
        if not (7 <= h <= 19 and w <= 240 and min(x, y, ink.shape[1] - r, ink.shape[0] - b) >= h):
            continue
        if blocked[y - 2 : b + 2, x - 2 : r + 2].any() or neighbors(ink, clean, box) is None:
            continue
        valid.append(g)
        samples.extend(views(clean, box, row["rotation"]))
    decisions = batched(samples) if samples else []
    if len(decisions) != len(samples):
        return result, status
    for j, g in enumerate(valid):
        i = g["window"]
        x, y, r, b = g["box"]
        if blocked[y - 2 : b + 2, x - 2 : r + 2].any():
            continue
        evidence = _reason(
            ink,
            clean,
            g,
            rows[i],
            states[i],
            decisions[4 * j : 4 * j + 4],
            known,
            peers,
            specialist,
        )
        if evidence:
            result.append(dict(g, content=evidence))
            status[i] = "trial"
            blocked[y:b, x:r] = 1
    return sorted(result, key=lambda g: g["window"]), status
