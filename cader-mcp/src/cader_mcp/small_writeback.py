"""Conservative small-label trial. Never replace a native label or a reserved wire."""

from collections import Counter

import numpy as np


def restore(ink, used, records, targets, observations, risk=None):
    from . import cad_ocr
    from .sheet_fonts import fit
    from .sheet_recovery import Candidate
    from .sheet_spot_read import permitted
    from .sheet_writeback import reserve

    blocked = reserve(used, records, targets, [], risk)
    counts = Counter()
    accepted = []
    evidence = []
    for row in observations:
        value, p = row["binary"]
        alt, q = row["grayscale"]
        angle = row["rotation"]
        x, y, r, b = row["box"]
        if not (
            value == alt
            and permitted(value)
            and 1 <= len(value) <= 20
            and all(c.isalnum() or c in ".+-_/" for c in value)
            and not row["ambiguity"]
            and 0.982 <= min(p, q) <= max(p, q) <= 1
            and 0.42 <= row["detector"] <= 1
            and angle in (0, 90, 270)
            and all(type(k) is int for k in (x, y, r, b))
            and 3 <= x < r <= ink.shape[1] - 3
            and 3 <= y < b <= ink.shape[0] - 3
        ):
            counts["uncertain"] += 1
            continue
        if blocked[y - 2 : b + 2, x - 2 : r + 2].any():
            counts["reserved"] += 1
            continue
        glyph = ink[y:b, x:r]
        if ink[y - 2 : b + 2, x - 2 : r + 2].sum() != glyph.sum():
            counts["contact"] += 1
            continue
        line = np.rot90(glyph, -(angle // 90))
        h, w = line.shape
        if not (
            7 <= h <= 19
            and 0.24 * h <= w <= min(240, 1.7 * h * len(value))
            and w >= 0.22 * h * len(value)
            and 0.07 <= line.mean() <= 0.72
        ):
            counts["size"] += 1
            continue
        result = cad_ocr.read_line(line)
        confirmed = bool(result and result["text"] == value and cad_ocr.accepted(result))
        if (len(value) == 1 and not confirmed) or (
            result and cad_ocr.accepted(result) and result["text"] != value
        ):
            counts["character"] += 1
            continue
        fits = fit(line, value)
        if (
            not fits
            or fits[0]["score"] < (0.79 if confirmed else 0.825)
            or not (0.6 <= fits[0]["ink_ratio"] <= 1.6 and 0.36 <= fits[0]["factor"] <= 1.52)
        ):
            counts["ink"] += 1
            continue
        candidate = Candidate(value, min(p, q), row["box"], glyph, angle, False, fits[0])
        accepted.append(candidate.row())
        evidence.append(
            dict(
                index=len(targets),
                box=row["box"],
                confidence=min(p, q),
                score=fits[0]["score"],
                confirmed=confirmed,
                rotation=angle,
            )
        )
        targets.append(row["box"])
        used[y:b, x:r] |= glyph
        blocked[y:b, x:r] = 1
    return accepted, dict(counts=dict(counts), accepted=evidence)
