"""Independent, reference-free content checks. Plot improvement is never a spelling vote."""

from collections import Counter, defaultdict

import cv2
import numpy as np

from . import cad_ocr, cad_print, cad_sequence
from .sheet_spotter import isolate_rules
from .small_rescue import glyph_support, repeated


def clearance(clean, box, angle):
    """Distance to the next stroke along the baseline, in visible character heights."""
    x, y, r, b = box
    if angle % 180:
        h = r - x
        sides = clean[max(0, y - 2 * h) : y, x:r][::-1].T, clean[b : b + 2 * h, x:r].T
    else:
        h = b - y
        sides = clean[y:b, max(0, x - 2 * h) : x][:, ::-1], clean[y:b, r : r + 2 * h]
    return min(
        [2.0] + [int(used[0]) / h for s in sides if len(used := np.flatnonzero(s.any(axis=0)))]
    )


def assess(clean, words, observation, g):
    """Only re-evaluate candidates already accepted by the local OCR pipeline."""
    label = g["label"]
    text = label["value"]
    x, y, r, b = g["box"]
    angle = label.get("rotation", 0)
    if (
        not text
        or angle not in (0, 90, 270)
        or angle != observation["rotation"]
        or g["box"] != observation["box"]
        or observation["ambiguity"]
        or not text == observation["binary"][0] == observation["grayscale"][0]
        or not (0 <= x < r <= clean.shape[1] and 0 <= y < b <= clean.shape[0])
    ):
        return "disagreement"
    line = np.rot90(clean[y:b, x:r], -(angle // 90))
    h, w = line.shape
    if not 7 <= h <= 19 or not line.any():
        return "unreadable"
    vote = cad_ocr.read_line(line)
    same = bool(vote and vote["text"] == text)
    if vote and not same and cad_ocr.accepted(vote):
        return "conflict"
    if len(text) == 1:
        return "single" if g["witness"] == "single" or same else "uncertain"
    gap = clearance(clean, g["box"], angle)
    if gap <= 0.25:
        return "fragment"
    glyph = glyph_support(line, text, label.get("style", "CADER"))
    # Multiple OCR passes on the same truncated box do not corroborate a word.
    if gap < 0.9 and not (same and glyph):
        if observation["hits"] < 3 or any(len(k) > len(text) and k.startswith(text) for k in words):
            return "fragment"
    if g["witness"] in (
        "repeat",
        "model",
        "glyphs",
        "corroborated",
        "repeat_vote",
        "sequence_vote",
        "split_vote",
        "repeat_isolated",
    ):
        return "specialist"
    if g["witness"] != "dual":
        return "uncertain"
    if same or glyph:
        return "character"
    if (
        observation["hits"] >= 3
        and len(text) == len(observation["characters"]) == len(cad_ocr.segments(line))
        and w >= 0.45 * h * len(text)
        and not observation["weak_cuts"]
    ):
        return "segmented"
    return "uncertain"


SUPPORT = frozenset(("character", "specialist", "single", "segmented", "sequence", "repeat"))


def corroborate(clean, row, peers):
    """Only revisit an unresolved whole word. A fragment veto is final."""
    text = row["binary"][0]
    x, y, r, b = row["box"]
    line = np.rot90(clean[y:b, x:r], -(row["rotation"] // 90))
    printed = cad_print.read_line(line)
    base = cad_sequence.read_line(line)
    if any(
        guess and accepts(guess) and guess["text"] != text
        for guess, accepts in ((printed, cad_print.accepted), (base, cad_sequence.accepted))
    ):
        return "conflict"

    def agrees(value):
        return value and value.get("angle", 0) == 0 and value["text"] == text

    if agrees(printed) and agrees(base):
        return "sequence"
    if text.isdigit() and len(text) >= 3:
        return "uncertain"
    if agrees(printed) and row["hits"] >= 3 and printed["score"] >= 0.85:
        return "sequence"
    if (
        len(row["characters"]) >= len(text)
        and row["hits"] >= 2
        and repeated(line, row, peers[text], clean)
    ):
        return "repeat"
    return "uncertain"


def filter_content(ink, plan, rows, guesses, states):
    clean = isolate_rules(ink)
    words = {r["value"] for r in plan["entities"][: len(plan["label_targets"])]}
    peers = defaultdict(list)
    for row in rows:
        if (
            row["binary"][0] == row["grayscale"][0]
            and not row["ambiguity"]
            and min(row["binary"][1], row["grayscale"][1]) >= 0.982
        ):
            peers[row["binary"][0]].append(row)
    result = []
    reasons = list(states)
    for g in guesses:
        i = g["window"]
        reason = assess(clean, words, rows[i], g)
        if reason == "uncertain" and len(g["label"]["value"]) > 1:
            reason = corroborate(clean, rows[i], peers)
        if reason in SUPPORT:
            result.append(dict(g, content=reason))
        else:
            reasons[i] = "content_" + reason
    return result, reasons


def classify_pair(value, a, b, whole):
    """Two consistent OCR readings of a different string also veto the write."""
    if not whole:
        return "fragment"
    if any(s and s != value and 0.93 <= p <= 1 for s, p in (a, b)):
        return "conflict"
    if value and all(s == value and 0.982 <= p <= 1 for s, p in (a, b)):
        return "supported"
    return "uncertain"


def glyph_check(clean, row, box):
    """Only downgrade a dual read. Never promote an unknown or conflicting label."""
    from .text_verifier import evidence

    x, y, r, b = box
    angle = row.get("rotation", 0)
    glyph = np.rot90(clean[y:b, x:r], -(angle // 90))
    match = evidence(glyph, row["value"])
    # An apparently isolated word can still be the prefix of a larger identifier.
    if not match or match[0] < 0.20:
        return "uncertain"
    if clearance(clean, box, angle) < 0.60 and match[0] < 0.75:
        return "fragment"
    return "supported"


_LEGACY = object()


def validate_source(ink, source_gray):
    """Check that the authenticated source decodes to this exact engineering mask."""
    if (
        not isinstance(source_gray, np.ndarray)
        or source_gray.ndim != 2
        or source_gray.dtype != np.uint8
        or not source_gray.size
        or not isinstance(ink, np.ndarray)
        or ink.dtype != np.uint8
        or source_gray.shape != ink.shape
        or not np.array_equal(source_gray < 224, ink)
    ):
        raise ValueError("unbound grayscale source")


def _confirm_recoveries(gray, rows, targets, recoveries, decisions):
    """A corroborated print cannot replace evidence lost during source binarization."""
    from .text_trial_content import _cell, _gray_votes, _score

    pending = []
    for i in recoveries:
        box, angle = targets[i], rows[i].get("rotation", 0)
        if _cell(gray, box, angle):
            pending.append((i, (box, angle)))
    votes = _gray_votes(gray, [cell for _, cell in pending])
    for (i, _), readings in zip(pending, votes, strict=True):
        state = _score(rows[i]["value"], readings)
        if state == "match":
            decisions[i] = "supported"
        elif state == "conflict":
            decisions[i] = "conflict"
        # Absent or uncertain evidence leaves the initial glyph veto in place.


def inspect(
    ink, proof, rows, targets, *, verify_glyphs=False, check_weight=False, source_gray=_LEGACY
):
    """Read the original and reopened plot. Omit source_gray only for historical replay."""
    from .sheet_glyph_verify import read_images

    if source_gray is not _LEGACY:
        validate_source(ink, source_gray)
        if not verify_glyphs or not check_weight:
            raise ValueError("incomplete source review")
    n = len(targets)
    if (
        ink.shape != proof.shape
        or sum(r["type"] in ("TEXT", "MTEXT") for r in rows) != n
        or any(r["type"] not in ("TEXT", "MTEXT") for r in rows[:n])
    ):
        raise ValueError("unbound text review")
    decisions = ["uncertain"] * n
    clean = isolate_rules(ink)
    printed = isolate_rules(proof)
    pending = []
    images = []

    def flush():
        votes = read_images(images)
        if len(votes) == len(images):
            for k, (i, whole) in enumerate(pending):
                decisions[i] = classify_pair(
                    rows[i]["value"], votes[2 * k], votes[2 * k + 1], whole
                )
        images.clear()
        pending.clear()

    for i, box in enumerate(targets[:1800]):
        x, y, r, b = box
        turn = rows[i].get("rotation", 0)
        if (
            turn not in (0, 90, 180, 270)
            or not (2 <= x < r <= ink.shape[1] - 2 and 2 <= y < b <= ink.shape[0] - 2)
            or rows[i]["type"] not in ("TEXT", "MTEXT")
        ):
            continue
        h, w = (b - y, r - x) if turn % 180 == 0 else (r - x, b - y)
        if not (7 <= h <= 160 and h * 0.16 <= w <= min(720, h * 18)):
            continue
        area = np.s_[y - 2 : b + 2, x - 2 : r + 2]
        if not (clean[area].any() and printed[area].any()):
            continue
        pending.append((i, clearance(clean, box, turn) > 0.25))
        for image in (clean, printed):
            line = np.rot90(image[area], -(turn // 90))
            enlarged = cv2.resize(
                255 - line * 255, (round((w + 4) * 48 / (h + 4)), 48), interpolation=cv2.INTER_CUBIC
            )
            images.append(cv2.cvtColor(enlarged, cv2.COLOR_GRAY2BGR))
        if len(images) >= 32:
            flush()
    if images:
        flush()
    if verify_glyphs:
        from .text_corroborate import corroborate as check_strokes

        recoveries = []
        for i, state in enumerate(decisions):
            if state == "supported":
                decisions[i] = glyph_check(clean, rows[i], targets[i])
                if check_weight and decisions[i] in ("uncertain", "fragment"):
                    checked = check_strokes(clean, rows[i], targets[i], decisions[i])
                    if checked == "supported" and source_gray is not _LEGACY:
                        recoveries.append(i)
                    else:
                        decisions[i] = checked
        if recoveries:
            _confirm_recoveries(source_gray, rows, targets, recoveries, decisions)
    counts = Counter(decisions)
    summary = {name: counts[name] for name in ("supported", "fragment", "conflict", "uncertain")}
    return dict(total=n, **summary), decisions
