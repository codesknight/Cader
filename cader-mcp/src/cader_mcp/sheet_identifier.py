"""Corroborate a single nonnumeric OCR symbol in repeated thin-stroke identifiers."""

import re
from unicodedata import category

import cv2
import numpy as np

from .sheet_fonts import fit, raster, similarity
from .sheet_glyph_verify import _reread, read_images


def _peer(ink, labels, box, value, turn, line):
    """Require another isolated occurrence, never a similar prefix or a nearby number."""
    from .sheet_native import isolate, window_key

    x, y, r, b = box
    for candidate in labels:
        if candidate["text"] != value or not 0.86 <= candidate["score"] <= 1:
            continue
        a, c, m, n, angle = window_key(candidate)
        m, n = m + 1, n + 1
        if angle != turn or (a < r and m > x and c < b and n > y):
            continue
        if not (
            0 <= a < m <= ink.shape[1]
            and 0 <= c < n <= ink.shape[0]
            and 0.7 <= (m - a) / (r - x) <= 1.5
            and 0.7 <= (n - c) / (b - y) <= 1.5
        ):
            continue
        left, top = max(0, a - 24), max(0, c - 24)
        roi = ink[top : n + 24, left : m + 24]
        item = isolate(roi, np.zeros_like(roi), [a - left, c - top, m - left, n - top])
        if not item or item[2]:
            continue
        other = np.rot90(item[1], -(turn // 90))
        if other.shape == line.shape and similarity(line, other) >= 0.85:
            return True
    return False


def _reads(line):
    # Restore hairlines for recognition only. Neither the visual tests nor the
    # reserved ink mask use the dilated image.
    enlarged = cv2.resize(line * 255, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR)
    widened = cv2.dilate(np.pad(enlarged, 2), np.ones((3, 3), np.uint8))
    if (
        cv2.connectedComponents((widened > 100).astype(np.uint8))[0]
        != cv2.connectedComponents(line)[0]
    ):
        return ()
    return read_images(
        [
            cv2.cvtColor(
                255 - np.pad(widened, round(widened.shape[0] * margin)), cv2.COLOR_GRAY2BGR
            )
            for margin in (0.1, 0.2)
        ]
    )


def _slot_score(image, area, style, text):
    rendered = raster(style, text, *image.shape[::-1])
    return similarity(image[area], rendered[area])


def _proof(line, old, value, slot, *, styles=("CADER_TXT",)):
    # Keep the original baseline and advances in the disputed slot: normalizing
    # a symbol by its own bounds would hide distinctions such as size and case.
    for scale in (3, 1):
        image = cv2.resize(line, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
        previous = fit(image, old)
        trial = fit(image, value, styles=styles)
        if not trial or not previous:
            return
        proposed = trial[0]
        styles = (proposed["style"],)
        if not 0.65 < proposed["ink_ratio"] < 1.5 or proposed["score"] < max(
            0.67, previous[0]["score"] + 0.045
        ):
            return
        start, end = slot
        area = np.s_[:, start * scale : end * scale]

        prior = max(_slot_score(image, area, option["style"], old) for option in previous)
        if _slot_score(image, area, proposed["style"], value) < max(0.67, prior + 0.045):
            return
    return proposed


def verify_identifier(ink, box, glyph, turn, old, value, labels):
    """Keep every digit unchanged. Only a symbol-to-letter correction is eligible."""
    if (
        turn not in (0, 90, 270)
        or not 2 <= len(value) <= 16
        or len(old) != len(value)
        or not value.isascii()
        or not value.isalnum()
        or not any(c.isdigit() for c in value)
    ):
        return
    changed = [i for i, c in enumerate(old) if c != value[i]]
    if len(changed) != 1:
        return
    i = changed[0]
    if category(old[i]) not in ("Sm", "So") or old[i].isnumeric() or not value[i].isalpha():
        return
    line = np.ascontiguousarray(np.rot90(glyph, -(turn // 90)))
    if line.shape[0] < 20:
        return
    runs = np.flatnonzero(np.diff(np.r_[False, line.any(0), False])).reshape(-1, 2)
    if len(runs) != len(value):
        return
    start = 0 if i == 0 else (runs[i - 1, 1] + runs[i, 0]) // 2
    end = line.shape[1] if i + 1 == len(value) else (runs[i, 1] + runs[i + 1, 0]) // 2
    if not _peer(ink, labels, box, value, turn, line):
        return
    proof = _proof(line, old, value, (start, end))
    if not proof:
        return
    reads = _reads(line)
    if len(reads) == 2 and all(text == value and 0.95 <= score <= 1 for text, score in reads):
        return proof


_TOKEN = re.compile(r"[A-Za-z0-9]+(?:[./-][A-Za-z0-9]+)*")


def _pattern(text):
    # Keep prefixes, separators and digit positions literal. Never parse a number.
    return tuple(None if "0" <= c <= "9" else c for c in text)


def _neighbor_evidence(labels, box, turn, old, value, span):
    """Compare aligned, physically distinct labels. A matching pattern alone cannot vote."""
    from .sheet_native import window_key

    x, y, r, b = box
    cap = r - x if turn else b - y
    prior, proposed = _pattern(old), _pattern(value)
    support = []
    contrary = False
    same_format = False
    for peer in labels:
        text = peer["text"]
        if len(text) != len(value) or not 0.90 <= peer["score"] <= 1:
            continue
        a, c, m, n, angle = window_key(peer)
        m, n = m + 1, n + 1
        if angle != turn or (a < r and m > x and c < b and n > y):
            continue
        dx, dy = abs(a + m - x - r) / 2, abs(c + n - y - b) / 2
        along, across = (dy, dx) if turn else (dx, dy)
        if (
            along > cap / 2
            or across > 12 * cap
            or not 0.7 <= (m - a) / (r - x) <= 1.5
            or not 0.7 <= (n - c) / (b - y) <= 1.5
        ):
            continue
        pattern = _pattern(text)
        if pattern == prior and (prior != proposed or text[span] == old[span]):
            contrary = True
        if pattern != proposed:
            continue
        same_format = True
        if text[span] == value[span]:
            support.append((peer["score"], a, c, m, n))
    if contrary:
        return "conflict" if same_format else "prior"
    # Duplicate OCR crops never count as two independent locations.
    locations = []
    for score, a, c, m, n in sorted(support, reverse=True):
        if not locations and score < 0.95:
            break
        if not any(a < u and m > p and c < v and n > q for p, q, u, v in locations):
            locations.append((a, c, m, n))
        if len(locations) == 2:
            return "repeated"
    return "pattern_only" if same_format else "sparse"


def _glyphs(line, text):
    runs = np.flatnonzero(np.diff(np.r_[False, line.any(0), False])).reshape(-1, 2)
    if len(runs) != len(text):
        return
    for char, (left, right) in zip(text, runs, strict=True):
        part = line[:, left:right]
        x, y, w, h = cv2.boundingRect(part)
        yield char, part[y : y + h, x : x + w]


def _template_check(ink, box, turn, old, value, labels, target):
    """Never promote a vote based on resemblance after resizing a narrow glyph."""
    from .sheet_native import isolate, window_key

    seen = set()
    x, y, r, b = box
    cap = target.shape[0]
    checked = 0
    for label in labels:
        text = label["text"]
        if not 0.95 <= label["score"] <= 1 or (old not in text and value not in text):
            continue
        a, c, m, n, angle = window_key(label)
        m, n = m + 1, n + 1
        if angle != turn or (a < r and m > x and c < b and n > y):
            continue
        if not (
            0 <= a < m <= ink.shape[1]
            and 0 <= c < n <= ink.shape[0]
            and 0.7 * cap <= (m - a if turn else n - c) <= 2.2 * cap
            and max(m - a, n - c) <= 940
        ):
            continue
        checked += 1
        if checked > 256:
            return "limit"
        left, top = max(0, a - 24), max(0, c - 24)
        roi = ink[top : n + 24, left : m + 24]
        item = isolate(roi, np.zeros_like(roi), [a - left, c - top, m - left, n - top])
        if not item or item[2]:
            continue
        line = np.rot90(item[1], -(turn // 90))
        for char, glyph in _glyphs(line, text):
            if char in (old, value) and np.array_equal(glyph, target):
                seen.add(char)
        if len(seen) > 1:
            return "conflict"
    if old in seen:
        return "prior"
    return "alternate" if value in seen else "absent"


def verify_context(ink, glyph, box, turn, old, value, labels, audit):
    """Test a supplied alternate against local peers and native rendering, never fill gaps."""
    from .sheet_decision import safe

    if turn not in (0, 90, 270) or not safe(value) or len(old) != len(value):
        return "structure", None
    changes = [i for i, c in enumerate(old) if value[i] != c]
    if len(changes) != 1:
        return "structure", None
    i = changes[0]
    token = next((m for m in _TOKEN.finditer(value) if m.start() <= i < m.end()), None)
    if (
        not token
        or len(token.group()) < 3
        or not (re.search("[A-Za-z]", token.group()) and re.search("[0-9]", token.group()))
    ):
        return "structure", None
    span = slice(*token.span())
    evidence = _neighbor_evidence(labels, box, turn, old, value, span)
    if evidence != "repeated":
        return evidence, None

    line = np.ascontiguousarray(np.rot90(glyph, -(turn // 90)))
    runs = np.flatnonzero(np.diff(np.r_[False, line.any(0), False])).reshape(-1, 2)
    if len(runs) != len(value) or line.shape[0] < 12:
        return "bounds", None
    crops = [(line, value)]
    if token.group() != value:
        start, end = runs[span.start, 0], runs[span.stop - 1, 1]
        sub = line[:, start:end]
        x, y, w, h = cv2.boundingRect(sub)
        crops.append((sub[y : y + h, x : x + w], token.group()))
    for crop, expected in crops:
        reads = _reread(crop)
        if len(reads) != 2 or not all(s == expected and 0.95 <= p <= 1 for s, p in reads):
            return "read_veto", None
    target = list(_glyphs(line, value))[i][1]
    template = _template_check(ink, box, turn, old[i], value[i], labels, target)
    audit["id_template_" + template] += 1
    start = 0 if not i else (runs[i - 1, 1] + runs[i, 0]) // 2
    end = line.shape[1] if i + 1 == len(value) else (runs[i, 1] + runs[i + 1, 0]) // 2
    proof = _proof(line, old, value, (start, end), styles=None)
    if proof and template != "alternate":
        return "template_veto", None
    return ("supported", proof) if proof else ("visual_veto", None)
