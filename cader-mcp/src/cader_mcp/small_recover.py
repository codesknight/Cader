"""Reconsider withheld small text on the source image. No benchmark input or CAD writes."""

from collections import defaultdict

import numpy as np

from . import cad_ocr, cad_print, cad_sequence
from .sheet_fonts import fit
from .sheet_recovery import Candidate
from .sheet_spot_read import permitted
from .sheet_spotter import isolate_rules
from .sheet_writeback import reserve
from .small_coexist import neighbors
from .small_replay import SINGLE
from .small_rescue import glyph_support, repeated
from .small_single import isolated, load_model
from .small_staged import MODEL


def _eligible(row, shape):
    value, p = row["binary"]
    other, q = row["grayscale"]
    box = row["box"]
    if not (
        value == other
        and permitted(value)
        and len(value) <= 20
        and all(c.isalnum() or c in ".+-_/" for c in value)
        and row["rotation"] in (0, 90, 270)
        and row["ambiguity"] is False
        and 0.87 <= p <= 1
        and 0.87 <= q <= 1
        and max(p, q) >= 0.92
        and 0.42 <= row["detector"] <= 1
        and len(box) == 4
        and all(type(t) is int for t in box)
    ):
        return False
    x, y, r, b = box
    return 3 <= x < r <= shape[1] - 3 and 3 <= y < b <= shape[0] - 3


def _supports(result, value, score, margin):
    return bool(
        result
        and result["text"] == value
        and result.get("angle", 0) == 0
        and result["score"] >= score
        and result["margin"] >= margin
    )


def _witness(line, row, style, duplicate, full, specialist):
    """A model contradiction vetoes a window, even when the trial would plot well."""
    value, p = row["binary"]
    confidence = min(p, row["grayscale"][1])
    score = style["score"]
    pieces = cad_ocr.segments(line)
    generic = cad_ocr.join(cad_ocr.classify(pieces))
    focused = cad_ocr.join(specialist.classify(pieces))
    if any(
        result and result["text"] != value and accepted(result)
        for result, accepted in ((generic, cad_ocr.accepted), (focused, specialist.accepts))
    ):
        return
    letters = _supports(generic, value, 0.89, 0.01) and _supports(focused, value, 0.90, 0.01)
    if len(value) == 1:
        if (
            full
            and duplicate
            and confidence >= 0.98
            and score >= 0.85
            and letters
            and glyph_support(line, value, style["style"])
        ):
            return "single_vote"
        return

    printed = cad_print.read_line(line)
    base = cad_sequence.read_line(line)
    # The two sequence models share a backbone. Count them as one witness.
    if any(
        accepted(result) and (result["text"] != value or result["angle"] != 0)
        for result, accepted in ((printed, cad_print.accepted), (base, cad_sequence.accepted))
    ):
        return
    if (
        _supports(printed, value, 0.96, 0.05)
        and _supports(base, value, 0.85, 0.025)
        and score >= 0.71
    ):
        return "sequence_vote"
    if (
        letters
        and score >= 0.72
        and (
            duplicate
            or _supports(printed, value, 0.80, 0)
            or glyph_support(line, value, style["style"])
        )
    ):
        return "split_vote"
    if not duplicate:
        return
    if score >= 0.70 and (
        _supports(focused, value, 0.88, 0.01)
        or _supports(printed, value, 0.92, 0.05)
        or glyph_support(line, value, style["style"])
    ):
        return "repeat_vote"
    # A recurring fragment of a much longer identifier is still a fragment.
    # With no third reading, insist on two glyph heights of axial clearance.
    if (
        full
        and row["detector"] >= 0.60
        and ((confidence >= 0.98 and score >= 0.70) or (confidence >= 0.89 and score >= 0.80))
    ):
        return "repeat_isolated"


def propose(ink, before, records, risk, rows, states, guesses):
    """Only propose extra labels. Keep all baseline windows and earlier trials reserved."""
    if len(rows) != len(states):
        raise ValueError("different observation count")
    available = []
    peers = defaultdict(list)
    existing = {q["window"] for q in guesses}
    for i, row in enumerate(rows):
        if not _eligible(row, ink.shape):
            continue
        if min(row["binary"][1], row["grayscale"][1]) >= 0.96:
            peers[row["binary"][0]].append(row)
        if i not in existing and states[i] in ("fit", "uncertain", "unconfirmed"):
            available.append(i)
    if (
        not available
        or cad_ocr.current() is None
        or cad_print.current() is None
        or cad_sequence.current() is None
    ):
        return []
    specialist = load_model(MODEL, SINGLE)
    reserved = before["label_targets"] + [q["box"] for q in guesses]
    blocked = reserve(np.zeros_like(ink), records, reserved, [], risk)
    clean = isolate_rules(ink)
    choices = []
    for i in available:
        row = rows[i]
        box = row["box"]
        x, y, r, b = box
        turn = row["rotation"]
        value, p = row["binary"]
        contact = neighbors(ink, clean, box)
        if contact is None or blocked[y - 2 : b + 2, x - 2 : r + 2].any():
            continue
        glyph = ink[y:b, x:r]
        line = np.rot90(glyph, -turn // 90)
        h, w = line.shape
        if not (
            8 <= h <= 15
            and 0.2 * h * len(value) <= w <= min(200, 1.7 * h * len(value))
            and 0.07 <= line.mean() <= 0.72
        ):
            continue
        # Use the unobstructed area near the label even on a densely ruled sheet.
        left, top = max(0, x - h), max(0, y - h)
        if not isolated(
            clean[top : b + h, left : r + h], [x - left, y - top, r - left, b - top], turn
        ):
            continue
        full = isolated(clean, box, turn)
        if not full and (len(value) == 1 or not value.isalnum()):
            continue
        styles = [
            s
            for s in fit(line, value)
            if s["score"] >= 0.70 and 0.36 <= s["factor"] <= 1.52 and 0.6 <= s["ink_ratio"] <= 1.6
        ]
        if not styles:
            continue
        style = styles[0]
        duplicate = repeated(line, row, peers[value], ink)
        witness = _witness(line, row, style, duplicate, full, specialist)
        if not witness:
            continue
        label = Candidate(
            value, min(p, row["grayscale"][1]), box, glyph, turn, contact, style
        ).row()
        choices.append(
            dict(
                window=i,
                box=box,
                label=label,
                fit=style["score"],
                contact=contact,
                witness=witness,
                recover=states[i],
            )
        )
        blocked[y:b, x:r] = 1
    return choices
