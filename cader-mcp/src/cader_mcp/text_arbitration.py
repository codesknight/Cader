"""Compare competing original OCR reads using new crops and independent glyph evidence."""

import cv2
import numpy as np

from . import cad_ocr, cad_print, cad_sequence, text_verifier
from .sheet_spot_read import permitted
from .sheet_spotter import isolate_rules
from .text_trust import clearance


def _valid(text):
    return permitted(text) and len(text) <= 20 and all(c.isalnum() or c in ".+-_/" for c in text)


def _eligible(row, shape):
    a, p = row["binary"]
    b, q = row["grayscale"]
    x, y, u, v = row["box"]
    turn = row["rotation"]
    if (
        turn not in (0, 90, 270)
        or not 3 <= x < u <= shape[1] - 3
        or not 3 <= y < v <= shape[0] - 3
        or not all(type(d) in (int, float) and 0 <= d <= 1 for d in (p, q, row["detector"]))
    ):
        return False
    h, w = (v - y, u - x) if not turn else (u - x, v - y)
    return (
        7 <= h <= 19
        and 0.2 * h <= w <= min(240, 17 * h)
        and (a != b or min(p, q) < 0.982)
        and max(p, q) >= 0.90
        and (_valid(a) or _valid(b))
        and not row["ambiguity"]
        and row["hits"] >= 2
        and row["detector"] >= 0.40
    )


def _view(gray, box, angle, *, wide):
    x, y, r, b = box
    h = b - y if angle % 180 == 0 else r - x
    margin = max(2, round(h * 0.48)) if wide else 0
    dx, dy = (margin, 1) if angle % 180 == 0 else (1, margin)
    patch = gray[max(0, y - dy) : b + dy, max(0, x - dx) : r + dx]
    line = np.rot90(patch, -(angle // 90))
    if not wide:
        line = cv2.addWeighted(line, 1.7, cv2.GaussianBlur(line, (3, 3), 0.9), -0.7, 0)
    crop = np.pad(line, (2 if wide else 1), constant_values=255)
    scaled = cv2.resize(
        crop,
        (max(2, round(crop.shape[1] * 48 / crop.shape[0])), 48),
        interpolation=cv2.INTER_LANCZOS4,
    )
    return cv2.cvtColor(scaled, cv2.COLOR_GRAY2BGR)


def views(gray, rows, indices):
    from .sheet_glyph_verify import read_images

    # These correlated views assess stability. They are not separate models.
    result = {}
    for start in range(0, len(indices), 16):
        keys = indices[start : start + 16]
        images = [
            _view(gray, rows[i]["box"], rows[i].get("rotation", 0), wide=wide)
            for i in keys
            for wide in (True, False)
        ]
        votes = read_images(images)
        if len(votes) == len(images):
            for j, i in enumerate(keys):
                result[i] = [
                    (s.strip(), float(p))
                    for s, p in votes[2 * j : 2 * j + 2]
                    if isinstance(s, str) and 0 <= p <= 1
                ]
    return result


def verify_glyph(gray, ink, text):
    # Recover thin strokes that are filled in when antialiased ink is thresholded at 224.
    masks = [ink]
    if gray.min() < gray.max():
        threshold, alt = cv2.threshold(gray, 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        if threshold < 224:
            masks.append(alt)
    scores = [v for mask in masks if (v := text_verifier.evidence(mask, text))]
    return max(scores, key=lambda p: p[0]) if scores else (0.0, None)


def analyze(gray, ink, rows, *, limit=384):
    if gray.dtype != np.uint8 or gray.shape != ink.shape or not np.array_equal(ink, gray < 224):
        raise ValueError("unbound grayscale")
    clean = isolate_rules(ink)
    indices = [i for i, row in enumerate(rows) if _eligible(row, ink.shape)]
    indices.sort(
        key=lambda i: (
            rows[i]["hits"] < 3,
            -max(rows[i]["binary"][1], rows[i]["grayscale"][1]),
            -rows[i]["detector"],
            i,
        )
    )
    indices = indices[:limit]
    repeat = views(gray, rows, indices)
    for i in indices:
        row = rows[i]
        x, y, u, v = row["box"]
        angle = row["rotation"]
        line = np.rot90(clean[y:v, x:u], -angle // 90)
        patch = np.rot90(gray[y:v, x:u], -angle // 90)
        if not line.any():
            continue
        values = list(dict.fromkeys(t for t, _ in (row["binary"], row["grayscale"]) if _valid(t)))
        scores = {t: verify_glyph(patch, line, t)[0] for t in values}
        independent = []
        for model in (cad_ocr, cad_print, cad_sequence):
            vote = model.read_line(line)
            if vote and vote.get("angle", 0) == 0:
                independent.append((vote["text"], float(vote["score"]), bool(model.accepted(vote))))
        yield (
            i,
            dict(
                visual=scores,
                models=independent,
                views=repeat.get(i, []),
                gap=clearance(clean, row["box"], angle),
            ),
        )


def decide(row, signals):
    """Return a review recommendation and a separate, stricter eligibility decision."""
    if row["ambiguity"] or len(signals["views"]) != 2:
        return
    (wide, p), (sharp, q) = signals["views"]
    if not _valid(wide) or wide != sharp or not all(0.93 <= score <= 1 for score in (p, q)):
        return
    reads = (row["binary"], row["grayscale"])
    score = max((z for value, z in reads if value == wide), default=0)
    if not 0.93 <= score <= 1 or len(wide) < 2:
        return
    if any(s != wide and strong for s, _, strong in signals["models"]):
        return
    x, y, u, v = row["box"]
    h, w = (v - y, u - x) if row["rotation"] == 0 else (u - x, v - y)
    if not 0.24 * h * len(wide) <= w <= 1.12 * h * len(wide) or signals["gap"] <= 0.5:
        return
    support = any(s == wide and z >= 0.85 for s, z, _ in signals["models"])
    visual = signals["visual"].get(wide, 0.0)
    rival = max((s for value, s in signals["visual"].items() if value != wide), default=0.0)
    other = max((s for value, s in reads if value != wide), default=0.0)
    if (rival > visual + 0.18 or other > score + 0.02) and not support:
        return
    if row["hits"] < 3 and not support:
        return
    # A repeat read is not proof of a correctly spelled whole word.
    clear = signals["gap"] >= 0.90 and min(p, q, score) >= 0.96
    writable = (
        visual >= 0.08
        and visual + 0.08 >= rival
        and (clear or support)
        and (support or (score >= other + 0.02 or visual >= rival + 0.15))
        and (not wide.isdigit() or support or (visual >= 0.40 and len(wide) >= 3))
    )
    # With no competing transcription there is no discriminative margin.
    # Repeating an ambiguous number in the same OCR family is not corroboration.
    if reads[0][0] == reads[1][0] and not support and (wide.isdigit() or visual < 0.20):
        writable = False
    return dict(
        value=wide,
        score=score,
        visual=visual,
        alternate=rival,
        specialist=support,
        eligible=writable,
    )


def extend(gray, ink, before, records, risk, rows, guesses, states, *, weighted=False):
    from .sheet_fonts import fit
    from .sheet_recovery import Candidate
    from .sheet_writeback import reserve
    from .small_coexist import neighbors

    keep = {g["window"] for g in guesses}
    blocked = reserve(
        np.zeros_like(ink), records, before["label_targets"] + [g["box"] for g in guesses], [], risk
    )
    clean = isolate_rules(ink)
    result = list(guesses)
    reasons = list(states)
    reports = {}
    for i, signals in sorted(analyze(gray, ink, rows)):
        if i in keep or states[i] != "uncertain":
            continue
        row = rows[i]
        decision = decide(row, signals)
        if not decision:
            continue
        if weighted:
            from .text_stroke_trial import weight_vote

            decision["weight_checked"] = True
            if not decision["eligible"] and weight_vote(clean, row, decision):
                decision.update(eligible=True, weight_recovered=True)
        reports[str(i)] = decision
        reasons[i] = "arbitration_review"
        if not decision["eligible"]:
            continue
        box = row["box"]
        x, y, u, v = box
        turn = row["rotation"]
        contact = neighbors(ink, clean, box)
        if contact is None or blocked[y - 2 : v + 2, x - 2 : u + 2].any():
            reasons[i] = "arbitration_protected"
            continue
        glyph = ink[y:v, x:u]
        line = np.rot90(glyph, -turn // 90)
        value = decision["value"]
        styles = fit(line, value)
        if not styles or not 0.07 <= line.mean() <= 0.88:
            continue
        style = styles[0]
        # Compare darkness on the original antialiased pixels, not only its thick binary mask.
        mass = float((255 - gray[y:v, x:u]).sum()) / 255
        ratio = style["ink_ratio"] * float(line.sum()) / max(1, mass)
        if not (
            0.36 <= style["factor"] <= 1.52 and 0.55 <= ratio <= 1.68 and style["score"] >= 0.68
        ):
            reasons[i] = "arbitration_fit"
            continue
        label = Candidate(value, decision["score"], box, glyph, turn, contact, style).row()
        result.append(
            dict(
                window=i,
                box=box,
                label=label,
                contact=contact,
                fit=style["score"],
                witness="arbitration",
                arbitration=decision,
                content="adjudicated",
            )
        )
        reasons[i] = "trial"
        blocked[y:v, x:u] = 1
    return sorted(result, key=lambda g: g["window"]), reasons, reports
