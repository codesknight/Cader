"""Local edits on Cader's pixel-derived plan only. No reference CAD is an input."""

import numpy as np

from .sheet_recovery import Candidate
from .sheet_spot_read import permitted
from .sheet_spotter import isolate_rules
from .sheet_writeback import reserve


def neighbors(ink, clean, box):
    """Allow ink outside the label only if long-line removal leaves the whole glyph intact."""
    x, y, r, b = box
    if min(x, y, ink.shape[1] - r, ink.shape[0] - b) < 3 or x >= r or y >= b:
        return None
    glyph = ink[y:b, x:r]
    if not np.array_equal(glyph, clean[y:b, x:r]):
        return None
    if clean[y - 2 : b + 2, x - 2 : r + 2].sum() != glyph.sum():
        return None
    return bool(ink[y - 2 : b + 2, x - 2 : r + 2].sum() != glyph.sum())


def inspect(ink, clean, blocked, row, confirm=None):
    from . import cad_ocr
    from .sheet_fonts import fit

    value, p = row["binary"]
    alt, q = row["grayscale"]
    box = row["box"]
    turn = row["rotation"]
    if not (
        value == alt
        and permitted(value)
        and len(value) <= 20
        and all(c.isalnum() or c in ".+-_/" for c in value)
        and turn in (0, 90, 270)
        and not row["ambiguity"]
        and 0.982 <= min(p, q) <= max(p, q) <= 1
        and 0.42 <= row["detector"] <= 1
        and len(box) == 4
        and all(type(a) is int for a in box)
    ):
        return "uncertain"
    x, y, r, b = box
    contact = neighbors(ink, clean, box)
    if contact is None:
        return "inseparable"
    if blocked[y - 2 : b + 2, x - 2 : r + 2].any():
        return "protected"
    glyph = ink[y:b, x:r]
    line = np.rot90(glyph, -(turn // 90))
    h, w = line.shape
    if not (
        7 <= h <= 19
        and 0.24 * h <= w <= min(240, 1.7 * h * len(value))
        and w >= 0.22 * h * len(value)
        and 0.07 <= line.mean() <= 0.72
    ):
        return "size"
    reading = cad_ocr.read_line(line)
    witness = "dual"
    if reading and cad_ocr.accepted(reading):
        if reading["text"] != value:
            return "contradiction"
        witness = "model"
    elif len(value) == 1:
        if confirm is None or not confirm(line, value):
            return "unconfirmed"
        witness = "single"
    if len(value) == 1:
        from .small_single import isolated

        if not isolated(ink, box, turn):
            return "fragment"
    styles = fit(line, value)
    if (
        not styles
        or styles[0]["score"] < (0.79 if witness == "model" else 0.825)
        or not (0.6 <= styles[0]["ink_ratio"] <= 1.6 and 0.36 <= styles[0]["factor"] <= 1.52)
    ):
        return "fit"
    style = styles[0]
    label = Candidate(value, min(p, q), box, glyph, turn, contact, style).row()
    # A common row of cells does not establish justification. Preserve the
    # independent baseline inferred from the visible ink, including at 90/270 degrees.
    return dict(box=box, label=label, contact=contact, witness=witness, fit=style["score"])


def propose(ink, data, records, risk, rows, confirm=None, used=None):
    clean = isolate_rules(ink)
    targets = data["label_targets"]
    blocked = reserve(np.zeros_like(ink) if used is None else used, records, targets, [], risk)
    proposals = []
    outcomes = []
    for i, row in enumerate(rows):
        decision = inspect(ink, clean, blocked, row, confirm)
        if isinstance(decision, str):
            outcomes.append(decision)
            continue
        x, y, r, b = row["box"]
        blocked[y:b, x:r] = 1
        proposals.append(dict(decision, window=i))
        outcomes.append("trial")
    return proposals, outcomes


def apply(ink, used, records, targets, labels, rows, risk, confirm):
    """Mask only verified foreground. Re-vectorize the unmodified surrounding ink."""
    proposals, outcomes = propose(
        ink, dict(entities=labels, label_targets=targets), records, risk, rows, confirm, used
    )
    for entry in proposals:
        box = entry["box"]
        x, y, r, b = box
        entry["index"] = len(labels)
        labels.append(entry["label"])
        targets.append(box)
        used[y:b, x:r] |= ink[y:b, x:r]
    return dict(accepted=proposals, outcomes=outcomes)
