"""Review sealed same-page note experiments offline. No OCR, I/O or writable entities."""

import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from itertools import chain, product

from . import small_notes_review as notes

FUSION_VIEWS = ("mean", "strict", "sharp")
EDGE_VIEWS = tuple(product((2, 3, 4), (-1, 0, 1), ("normal", "sharp")))
MAX_READS = 384
_MAX_LINES = 64
_MAX_CHARS = 128
_HAN = re.compile(r"[\u3400-\u9fff]")


def digest(value):
    """Canonical digest for a separately frozen manifest, not proof of its provenance."""
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf8")).hexdigest()


def _require(valid):
    if not valid:
        raise ValueError("unbound, invalid or over-budget note evidence")


def _number(value, low, high):
    return type(value) in (float, int) and low <= value <= high


def _text(text):
    return (
        isinstance(text, str)
        and len(text) <= _MAX_CHARS
        and all(unicodedata.category(c) not in ("Cc", "Cf", "Cs") for c in text)
    )


def _reading(reading):
    text, score = reading
    _require(_text(text) and _number(score, 0, 1))
    return text, score


def _compact(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text) if c.isalnum())


def _partners(rows, lines):
    """Accept only mutual, unique neighbours among *all* eligible paragraph windows."""
    keys = {i: _compact(lines[i]) for i, row in enumerate(rows) if row["kind"] == "paragraph"}
    eligible = {i: s for i, s in keys.items() if len(s) >= 10}
    _require(len(eligible) <= _MAX_LINES and all(len(s) <= _MAX_CHARS for s in eligible.values()))
    links = {}
    for i, s in eligible.items():
        choices = []
        for j, t in eligible.items():
            if i == j:
                continue
            match = SequenceMatcher(None, s, t, autojunk=False)
            if match.quick_ratio() >= 0.78 and match.ratio() >= 0.78:
                choices.append(j)
                if len(choices) > 1:
                    break
        if len(choices) == 1:
            links[i] = choices[0]
    return {i: j for i, j in links.items() if links.get(j) == i}


def _disjoint(first, second):
    def separated(key):
        x, y, r, b = first[key]
        u, v, w, h = second[key]
        return min(r, w) <= max(x, u) or min(b, h) <= max(y, v)

    same_frame = first["frame"] == second["frame"] and first["deskew"] == second["deskew"]
    return separated("box") and (not same_frame or separated("interval"))


def _fused(line, views, originals):
    """Compete over short edit spans, never the neighbour's transcript."""
    _require(isinstance(views, dict) and set(views) == set(FUSION_VIEWS))
    scores = defaultdict(list)
    support = defaultdict(int)
    for name, reading in chain(views.items(), ((None, z) for z in originals)):
        text, score = _reading(reading)
        if score < 0.80:
            continue
        for op, a, b, c, d in SequenceMatcher(None, line, text, autojunk=False).get_opcodes():
            replacement = text[c:d]
            if op == "equal" or b - a > 6 or d - c > 7:
                continue
            if _compact(line[a:b]) == _compact(replacement):
                continue
            edit = (a, b, replacement)
            if name is None:
                support[edit] += 1
            else:
                scores[edit].append(score)
    ranked = [
        (len(v) + 0.15 * support[e] + max(v), e)
        for e, v in scores.items()
        if len(v) >= 2 and max(v) >= 0.91
    ]
    changes = []
    for _, (a, b, text) in sorted(ranked, reverse=True):
        if not any(max(a, x) <= min(b, y) for x, y, _ in changes):
            changes.append((a, b, text))
    if sum(max(b - a, len(t)) for a, b, t in changes) > len(line) // 4:
        return line, False
    result = line
    for a, b, text in sorted(changes, reverse=True):
        result = result[:a] + text + result[b:]
    return (result, all(support[e] for e in changes)) if _text(result) else (line, False)


def _edge(line, group):
    """Only challenge a single weak outside character of a short callout."""
    text, left, right = group["ends"]
    views = group["views"]
    _require(text == line and _number(left, 0, 1) and _number(right, 0, 1))
    _require(len(views) == len(EDGE_VIEWS))
    candidate = line[1:] if left < right else line[:-1]
    votes = []
    for entry, expected in zip(views, EDGE_VIEWS, strict=True):
        pad, shift, mode, reading = entry
        _require(type(pad) is int and type(shift) is int and (pad, shift, mode) == expected)
        word, score = _reading(reading)
        if word == candidate and score > 0.90:
            votes.append((score, pad))
    if not min(left, right) < 0.65 <= max(left, right):
        return line
    if len(votes) < 3 or len({pad for _, pad in votes}) < 2 or max(votes)[0] < 0.94:
        return line
    return candidate


def _local_evidence(item, line, candidate, originals, profile):
    """Check a single substitution using only the target's unfused readings.

    Positions are in pixels relative to the left edge of the deskewed, unpadded crop.
    For an identifier, the result is diagnostic only. No identifiers can be changed.
    """
    fields = {"text", "centers", "clips", "position", "alternatives"}
    _require(set(item) == fields and item["text"] == line)
    centers = item["centers"]
    w, h = profile["width"], profile["height"]
    _require(len(centers) == len(line))
    last = -1
    for x in centers:
        _require(_number(x, 0, w) and x > last)
        last = x
    diffs = [k for k, (a, b) in enumerate(zip(line, candidate, strict=False)) if a != b]
    _require(len(line) == len(candidate) and len(diffs) == 1)
    k = diffs[0]
    _require(type(item["position"]) is int and item["position"] == k)
    han = _HAN.fullmatch(line[k]) and _HAN.fullmatch(candidate[k])
    _require(han or re.fullmatch(r"[A-Za-z0-9]{2}", line[k] + candidate[k]))
    alternatives = {}
    _require(1 <= len(item["alternatives"]) <= 4)
    for char, score in item["alternatives"]:
        _require(_text(char) and len(char) <= 1 and _number(score, 0, 1))
        _require(char not in alternatives)
        alternatives[char] = score
    _require(
        alternatives.get(line[k]) == max(alternatives.values())
        and sum(alternatives.values()) <= 1.001
    )
    found = set()
    seen = set()
    clips = item["clips"]
    _require(1 <= len(clips) <= 32)
    for start, end, marks in clips:
        _require(type(start) is int and type(end) is int and 0 <= start < end <= w)
        _require(end - start in (5 * h, 10 * h) and (start, end) not in seen)
        _require(start <= centers[k] <= end)
        _require(len(marks) <= 32)
        seen.add((start, end))
        last = -1
        for x, char, score in marks:
            _require(_number(x, start, end) and x > last and _text(char) and len(char) == 1)
            _require(_number(score, 0, 1))
            last = x
            if abs(x - centers[k]) < 0.32 * h and char == candidate[k] and score > 0.50:
                found.add(end - start)
    if han:
        return bool(found) and alternatives.get(candidate[k], 0) >= 0.025
    # For identifiers additionally require both scales and adjacent context.
    a, b = max(0, k - 1), min(len(line), k + 2)
    matching = any(
        any(
            m.a <= a and m.a + m.size >= b and m.a == m.b
            for m in SequenceMatcher(None, candidate, text, autojunk=False).get_matching_blocks()
        )
        for text, score in originals
        if score >= 0.80
    )
    return len(found) == 2 and matching


def _pair(index, group, partners, rows, evidence):
    peer = group["partner"]
    _require(type(peer) is int and peer == partners.get(index))
    _require(group["partner_window"] == evidence[peer]["window"])
    _require(_disjoint(rows[index], rows[peer]))
    w = evidence[index]["profile"]["width"]
    pw = evidence[peer]["profile"]["width"]
    _require(0.8 * w < pw < 1.2 * w)
    _require(abs(rows[index]["deskew"] - rows[peer]["deskew"]) <= 5)
    _require(_number(group["quality"], 0.59, 1) and _number(group["fraction"], 0.70, 1))
    return peer


def _check_rows(rows, lines, size):
    w, h = size
    for row, line in zip(rows, lines, strict=True):
        x, y, r, b = row["box"]
        _require(all(type(n) is int for n in row["box"]) and 0 <= x < r <= w and 0 <= y < b <= h)
        _require(_number(row["deskew"], -180, 180) and _text(line))
        _require(type(row["rotation"]) is int and row["rotation"] == round(-row["deskew"]) % 360)
    _require(len({tuple(row["box"]) for row in rows}) == len(rows))


def _groups(inputs, rows, evidence):
    _require(isinstance(inputs, list) and len(inputs) <= _MAX_LINES)
    groups = {}
    last = -1
    budget = 0
    for group in inputs:
        i = group["index"]
        _require(type(i) is int and last < i < len(rows))
        _require(group["window"] == evidence[i]["window"])
        last = i
        fields = {"index", "window", "views"}
        if rows[i]["kind"] == "paragraph":
            fields.update(("partner", "partner_window", "quality", "fraction"))
            budget += len(FUSION_VIEWS)
            if "local" in group:
                fields.add("local")
                budget += 1 + len(group["local"]["clips"])
        else:
            fields.add("ends")
            budget += 1 + len(EDGE_VIEWS)
        _require(set(group) == fields and budget <= MAX_READS)
        groups[i] = group
    return groups, budget


def _review(packet, evidence, cache, expected_sha256):
    _require(set(cache) == {"upstream_sha256", "groups"})
    rows = packet["oblique_rows"]
    groups, budget = _groups(cache["groups"], rows, evidence)
    _require(digest(cache) == expected_sha256)
    layout = notes.review(packet, evidence)
    _require(cache["upstream_sha256"] == digest([layout, evidence]))
    lines = [s["proposal"] for s in layout["suggestions"]]
    _check_rows(rows, lines, packet["size"])
    partners = _partners(rows, lines)

    suggestions = []
    for i, (row, line) in enumerate(zip(rows, lines, strict=True)):
        candidate, supported, peer = line, None, None
        corroborated = False
        if i in groups:
            group = groups[i]
            if row["kind"] == "paragraph":
                peer = _pair(i, group, partners, rows, evidence)
                _require(peer in groups and groups[peer]["partner"] == i)
                originals = [row["binary"], *evidence[i]["views"].values()]
                candidate, corroborated = _fused(line, group["views"], originals)
                if "local" in group:
                    supported = _local_evidence(
                        group["local"], line, candidate, originals, evidence[i]["profile"]
                    )
                    corroborated |= supported
            else:
                _require(3 <= len(_HAN.findall(row["grayscale"][0])) <= 10)
                candidate = _edge(line, group)
                corroborated = True
        # Keep the original non-Han characters and their tokenization. Reject the
        # entire row on a disagreement instead of retaining part of a mixed edit.
        other_changed = _HAN.sub("", candidate) != _HAN.sub("", line)
        protected = other_changed or notes._protected(candidate) != notes._protected(line)
        blocked = protected or (candidate != line and not corroborated)
        suggestions.append(
            dict(
                index=i,
                window=evidence[i]["window"],
                partner=peer,
                original=row["grayscale"][0],
                baseline=line,
                conservative=line if blocked else candidate,
                open_candidate=candidate,
                blocked=blocked,
                blocked_identifier=protected,
                local_identifier_support=supported if protected else None,
                original_support=corroborated if candidate != line else None,
                review_only=True,
            )
        )
    return dict(
        source_sha256=layout["source_sha256"],
        pixels_sha256=layout["pixels_sha256"],
        upstream_sha256=cache["upstream_sha256"],
        cache_sha256=expected_sha256,
        suggestions_sha256=digest(suggestions),
        suggestions=suggestions,
        cached_reads=budget,
        review_only=True,
        delivery=False,
        attempts=0,
    )


def review(packet, evidence, cache, *, expected_sha256):
    """Replay a pre-sealed local cache against an ordered small_notes_review page.

    The caller verifies physical image provenance and provides an independently
    stored digest(cache). Bind cache['upstream_sha256'] to digest([layout, evidence])
    where layout is small_notes_review.review(packet, evidence). Groups are sparse,
    ordered by source index. Missing groups never cause new recognition requests.
    """
    try:
        return _review(packet, evidence, cache, expected_sha256)
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid note cache") from exc
