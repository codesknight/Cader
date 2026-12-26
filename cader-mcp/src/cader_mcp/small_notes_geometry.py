"""Read-only geometry alternatives for *original* shallow oblique observations.

Callers retain both source readings and their existing layout suggestions. This
module neither reads earlier results nor promotes alternatives to writable rows.
"""

import math
import re
from statistics import median

from . import small_notes_adapt as adapt
from . import small_notes_code as code
from . import small_notes_dash as dash
from . import small_notes_han as han
from . import small_notes_review as notes
from . import small_notes_route as route
from . import small_notes_triplet as triplet

_TITLES = re.compile(r"(?<!<)(<{1,2})([^<>\r\n]{2,30})>>(?!>)")
_HAN_LABEL = re.compile(r"[\u3400-\u9fff]{5,12}")
_NUMERAL = frozenset("一二三四五六七八九十百千万两壹贰叁肆伍陆柒捌玖拾零")


def _pitch(rows, index):
    """Median full-width advance from other high-confidence, comparable lines."""
    row = rows[index]
    height = row["interval"][3] - row["interval"][1]
    values = []
    sampled = []
    for other in rows:
        text, confidence = other["grayscale"]
        x, y, end, bottom = other["interval"]
        if (
            other["kind"] == "paragraph"
            and abs(other["deskew"] - row["deskew"]) <= 2
            and abs(bottom - y - height) <= 2
            and confidence >= 0.93
            and len(adapt._HAN.findall(text)) >= 8
            and adapt._disjoint(row, other)
        ):
            pitch = (end - x) / notes._width(text)
            if 0.55 * height <= pitch <= 1.32 * height and all(
                adapt._disjoint(other, prior) for prior in sampled
            ):
                values.append(pitch)
                sampled.append(other)
    if len(values) < 3:
        return None
    center = median(values)
    tolerance = min(0.12 * center, max(0.075 * center, 2 * median(abs(v - center) for v in values)))
    stable = [v for v in values if abs(v - center) < tolerance]
    if len(stable) >= 3:
        return median(stable), len(stable)
    return None


def _correlation(a, b):
    """Normalized correlation of equal-size blocks, excluding low contrast."""
    n = len(a)
    x, y = sum(a), sum(b)
    xx = n * sum(v * v for v in a) - x * x
    yy = n * sum(v * v for v in b) - y * y
    if min(xx, yy) < (40 * n) ** 2:
        return -1
    xy = n * sum(u * v for u, v in zip(a, b, strict=True)) - x * y
    return xy / math.sqrt(xx * yy)


def _vertex(block, span):
    """Check that ink at the middle extends left of both ends of the stroke."""
    lines = [block[i : i + span] for i in range(0, len(block), span)]
    mass = list(map(sum, lines))
    floor = max(127.5, 0.3 * max(mass))
    active = [i for i, weight in enumerate(mass) if weight > floor]
    if len(active) < 0.4 * len(lines) or active[-1] - active[0] < 4:
        return -1
    midpoint = (active[-1] + active[0]) / 2
    center = [i for i in active if abs(i - midpoint) <= 1]
    if not center:
        return -1

    def mean_x(ids):
        def centroid(i):
            return sum(x * v for x, v in enumerate(lines[i])) / mass[i]

        return sum(map(centroid, ids)) / len(ids)

    return (min(mean_x(active[:2]), mean_x(active[-2:])) - mean_x(center)) / span


def _double_stroke(ink, expected, pitch):
    """Fit two repeated left-pointing half cells near an estimated text position."""
    best = None
    for span in range(max(4, round(0.37 * pitch)), round(0.63 * pitch) + 1):
        left = max(0, round(expected - 0.7 * pitch))
        right = min(len(ink[0]) - 2 * span, round(expected + 0.7 * pitch))
        for x in range(left, right + 1):
            a = [v for row in ink for v in row[x : x + span]]
            b = [v for row in ink for v in row[x + span : x + 2 * span]]
            score = _correlation(a, b)
            if score < 0.8:
                continue
            shape = min(_vertex(a, span), _vertex(b, span))
            if shape < 0.18:
                continue
            quality = score + 0.3 * shape - 0.01 * abs(x - expected)
            if best is None or quality > best[0]:
                best = quality, x, span, score, shape
    if best:
        _, x, span, score, shape = best
        return dict(x=x, span=span, correlation=round(score, 4), vertex=round(shape, 4))
    return None


def _bracket(rows, i, patch):
    """Only repair a single missing left marker inside a repeated title pattern."""
    text = rows[i]["grayscale"][0]
    if notes._balanced(text) or text.count("<") != 3 or text.count(">") != 4:
        return None
    matches = list(_TITLES.finditer(text))
    if len(matches) != 2:
        return None
    missing, intact = sorted(matches, key=lambda m: len(m[1]))
    at = missing.start()
    other, confidence = rows[i]["binary"]
    if (
        not all(adapt._HAN.fullmatch(c) for c in missing[2][:2])
        or confidence < 0.7
        or not other.startswith(("《" + missing[2][:2], "<<" + missing[2][:2]), at)
        or (at and text[at - 1] not in "：:、，。；（( \u3000")
    ):
        return None
    candidate = text[:at] + "<" + text[at:]
    if not notes._balanced(candidate):
        return None
    sample = _pitch(rows, i)
    if not sample:
        return None
    pitch, count = sample
    width = (patch.shape[1] - 10) / notes._width(candidate)
    if not (8 <= pitch <= 22 and abs(width / pitch - 1) <= 0.15):
        return None
    ink = [row[5:-5] for row in patch.tolist()[5:-5]]
    ref = intact.start() + int(intact.start() > at)
    first, second = (
        _double_stroke(ink, notes._width(candidate[:k]) * width, pitch) for k in (at, ref)
    )
    if (
        not first
        or not second
        or first["span"] != second["span"]
        or abs(first["x"] - second["x"]) < 2 * pitch
    ):
        return None

    def block(mark):
        x = mark["x"]
        return [v for row in ink for v in row[x : x + 2 * mark["span"]]]

    agreement = _correlation(block(first), block(second))
    if agreement < 0.78:
        return None
    return candidate, dict(
        at=at,
        pitch=round(pitch, 4),
        calibration_lines=count,
        missing=first,
        reference=second,
        similarity=round(agreement, 4),
    )


def _edge(rows, i, patch):
    """Flag a possible extraneous initial Han glyph, never a number or suffix."""
    row = rows[i]
    text, confidence = row["grayscale"]
    other, score = row["binary"]
    if (
        not _HAN_LABEL.fullmatch(text)
        or not 0.65 <= confidence < 0.95
        or score < 0.65
        or text[0] in _NUMERAL
        or text[0] in other
        or len(set(text[1:]) & set(other)) < 2
        or notes._protected(other) != notes._protected(text)
    ):
        return None
    candidate = text[1:]
    h, w = (v - 10 for v in patch.shape)
    peers = [
        j
        for j, r in enumerate(rows)
        if r["kind"] == "callout"
        and r["grayscale"][0] == candidate
        and r["grayscale"][1] >= 0.95
        and abs(r["deskew"] - row["deskew"]) <= 2
        and abs(r["interval"][3] - r["interval"][1] - h) <= h / 4
        and adapt._disjoint(row, r)
    ]
    if not peers or w < h * 2:
        return None
    # Measure the line *outside* both ends of the nominal character height.
    ink = [line[5:-5] for line in patch.tolist()]
    core = ink[5:-5]
    band = [sum(line[x] > 116 for line in core) for x in range(round(h * 0.75))]
    start = next((x for x, n in enumerate(band) if n >= 0.85 * h), None)
    if start is None or start > 1:
        return None
    end = start + 1
    while end < len(band) and band[end] >= 0.85 * h:
        end += 1
    if end - start >= h / 4 or not 0.8 < (w - end) / len(candidate) / h < 1.35:
        return None
    if sum(band[end:]) > 0.32 * h * (len(band) - end):
        return None
    if not any(all(line[x] > 116 for line in ink[2:-2]) for x in range(start, end)):
        return None
    # Reject a bar beside a blank margin, even if a neighbouring transcript fits.
    if sum(max(col) > 116 for col in zip(*core, strict=True)) < w / 3:
        return None
    return candidate, dict(
        at=0, start=start, width=end - start, height=h, confirmed_extent=h + 6, peers=peers
    )


def review(
    raw,
    packet,
    *,
    expected_sha256,
    packet_sha256,
    with_triplets=False,
    with_dash=False,
    with_han=False,
    with_codes=False,
):
    """Verify current PNG and packet, then return independent review-only offers.

    No recognizer is loaded. The caller supplies trusted digests. Alternatives are
    conditional on the original grayscale string and cannot override other edits.
    """
    try:
        used, rows, patches = route._inputs(raw, packet, expected_sha256, packet_sha256)
        glyphs = han.compare(rows, patches) if with_han else {}
        partners = (
            dash.compare(
                raw,
                packet,
                rows,
                patches,
                expected_sha256=expected_sha256,
                packet_sha256=packet_sha256,
            )
            if with_dash
            else {}
        )
        alternatives = []
        for i, (row, patch) in enumerate(zip(rows, patches, strict=True)):
            if not 18 <= patch.shape[0] <= 38:
                continue
            text, other = row["grayscale"][0], row["binary"][0]
            if i in glyphs:
                peer, at = glyphs[i]
                reason = "han_glyph"
                candidate = text[:at] + rows[peer]["grayscale"][0][at] + text[at + 1 :]
                evidence = dict(at=at, reference=peer)
            elif i in partners:
                reason = "dash_dot"
                candidate = text[:-1]
                evidence = dict(at=len(text) - 1, reference=partners[i])
            else:
                title = row["kind"] == "paragraph"
                result = (_bracket if title else _edge)(rows, i, patch)
                if not result:
                    continue
                candidate, evidence = result
                reason = "double_chevron" if title else "left_bar"
            if not adapt._text(candidate) or notes._protected(candidate) != notes._protected(text):
                continue
            alternatives.append(
                dict(
                    index=i,
                    window=notes.window_key(packet, row),
                    original=text,
                    alternative=candidate,
                    binary=other,
                    evidence=evidence,
                    reason=reason,
                    identifier_disagreement=notes._protected(text) != notes._protected(other),
                    content_changed=notes._letters(candidate) != notes._letters(text),
                    review_only=True,
                )
            )
        report = dict(
            schema="cader.notes-geometry.v1",
            source_sha256=expected_sha256,
            packet_sha256=packet_sha256,
            checked=len(rows),
            alternatives=alternatives,
            alternatives_sha256=adapt.digest(alternatives),
            attempts=0,
            total_attempts=used,
            review_only=True,
            delivery=False,
        )
        if with_triplets:
            edges = {
                item["index"]: item["evidence"]["peers"][0]
                for item in alternatives
                if item["reason"] == "left_bar"
            }
            groups = triplet.compare(rows, patches, edges)
            report.update(triplets=groups, triplets_sha256=adapt.digest(groups))
        if with_codes:
            offers = {
                entry["index"]: dict(reason=entry["reason"], at=entry["evidence"]["at"])
                for entry in alternatives
            }
            offsets = code.compare(rows, patches, offers)
            report.update(identifier_offsets=offsets, offsets_sha256=adapt.digest(offsets))
        return report
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid notes geometry observations") from exc
