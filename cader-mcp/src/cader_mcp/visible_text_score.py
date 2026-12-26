"""Score registered, visible native labels against frozen image-only detections.

Only the box and reading direction determine a match. Both recognition variants
use the very same pairs. Neither an unmatched proposal nor an unmatched label
is evidence of an incorrect transcription on a partially annotated page.
"""

import math
import re
import unicodedata
from collections import Counter, defaultdict

import numpy as np
from scipy.optimize import linear_sum_assignment

_SIZE = ("below_10", "10_to_14", "15_plus")
_SCRIPT = ("han", "digit", "identifier", "only_digits", "single", "multi")
_FONT = ("available", "missing", "unknown")
_MISS = ("no_overlap", "low_iou", "wrong_direction", "competition")
_METRICS = (
    "reference",
    "pairs",
    "unpaired",
    *_MISS,
    "covered",
    "oriented_coverage",
    "multiple_eligible",
    "baseline",
    "adaptive",
    "grayscale",
    "baseline_or_gray",
    "agree",
    "agree_wrong",
    "changed",
    "gained",
    "lost",
    "changed_both_wrong",
)


def _normalize(word):
    if not isinstance(word, str):
        raise ValueError("invalid transcript")
    return unicodedata.normalize("NFC", word.strip())


def _geometry(items, size):
    w, h = size
    if type(w) is not int or type(h) is not int or not 0 < max(w, h) <= 1_000_000 or min(w, h) <= 0:
        raise ValueError("invalid sheet size")
    boxes = []
    angles = []
    for row in items:
        box = row["box"]
        x, y, r, b = box
        turn = row["rotation"]
        if (
            any(type(z) is not int for z in box)
            or not 0 <= x < r <= w
            or not 0 <= y < b <= h
            or type(turn) not in (float, int)
            or not 0 <= turn < 360
            or turn != int(turn)
        ):
            raise ValueError("invalid registered geometry")
        boxes.append(box)
        angles.append(int(turn))
    return np.asarray(boxes, dtype=np.int64).reshape(-1, 4), np.asarray(angles, dtype=np.int64)


def _assign(edges):
    """Solve each connected component on its own, including isolated ambiguities."""
    reverse = defaultdict(list)
    for i, neighbors in edges.items():
        for j in neighbors:
            reverse[j].append(i)
    visited = set()
    chosen = {}
    for start in edges:
        if start in visited:
            continue
        left, right = set(), set()
        stack = [start]
        while stack:
            i = stack.pop()
            if i in left:
                continue
            left.add(i)
            for j in edges[i]:
                if j not in right:
                    right.add(j)
                    stack.extend(reverse[j])
        visited.update(left)
        lhs, rhs = sorted(left), sorted(right)
        if len(lhs) == len(rhs) == 1:
            chosen[start] = rhs[0]
            continue
        # One more pair is worth more than every possible change in total IoU.
        bonus = min(len(lhs), len(rhs)) + 1
        costs = np.zeros((len(lhs), len(rhs)))
        cols = {j: n for n, j in enumerate(rhs)}
        for n, i in enumerate(lhs):
            for j, iou in edges[i].items():
                costs[n, cols[j]] = bonus + iou
        a, b = linear_sum_assignment(costs, maximize=True)
        for ii, jj in zip(a, b, strict=True):
            if costs[ii, jj]:
                chosen[lhs[ii]] = rhs[jj]
    return chosen


def geometry(reference, observations, size):
    """Maximize cardinality, then total IoU at a fixed inclusive one-half cutoff."""
    left, theta = _geometry(reference, size)
    right, angles = _geometry(observations, size)
    area = (right[:, 2] - right[:, 0]) * (right[:, 3] - right[:, 1])
    edges = {}
    rows = []
    for i, (x, y, r, b) in enumerate(left):
        intersection = np.maximum(
            0, np.minimum(r, right[:, 2]) - np.maximum(x, right[:, 0])
        ) * np.maximum(0, np.minimum(b, right[:, 3]) - np.maximum(y, right[:, 1]))
        expected = (r - x) * (b - y)
        union = expected + area - intersection
        overlap = 2 * intersection >= union
        same = theta[i] == angles
        valid = np.flatnonzero(overlap & same)
        if valid.size:
            edges[i] = {int(j): float(intersection[j] / union[j]) for j in valid}
        cover = 2 * intersection >= expected
        miss = (
            "competition"
            if valid.size
            else "wrong_direction"
            if overlap.any()
            else "low_iou"
            if intersection.any()
            else "no_overlap"
        )
        rows.append(
            dict(
                status=miss,
                covered=bool(cover.any()),
                oriented_coverage=bool((cover & same).any()),
                eligible=int(valid.size),
            )
        )
    for i, j in _assign(edges).items():
        rows[i].update(status="paired", candidate=j, iou=edges[i][j])
    return rows


def _groups(row, word):
    h = row["height"]
    if (
        type(h) not in (int, float)
        or not math.isfinite(h)
        or h <= 0
        or row["font_status"] not in _FONT
        or not word
    ):
        raise ValueError("invalid native reference")
    yield "all"
    yield _SIZE[0] if h < 10 else _SIZE[1] if h < 15 else _SIZE[2]
    yield "rotated" if row["rotation"] else "horizontal"
    yield "font_" + row["font_status"]
    yield "single" if len(word) == 1 else "multi"
    if re.search(r"[\u3400-\u9fff]", word):
        yield "han"
    if any(c.isdigit() for c in word):
        yield "digit"
        if re.search("[A-Za-z]", word):
            yield "identifier"
        if word.isdigit():
            yield "only_digits"


def score(reference, observations, adaptive, size):
    """Return counts and matching indices, never the private label strings."""
    if len(observations) != len(adaptive):
        raise ValueError("unbound adaptation")
    identifiers = [row["id"] for row in reference]
    if any(type(k) not in (int, str) or k == "" for k in identifiers) or len(
        set(identifiers)
    ) != len(identifiers):
        raise ValueError("duplicate or invalid reference")
    links = geometry(reference, observations, size)
    values = [
        (_normalize(obs["binary"][0]), _normalize(obs["grayscale"][0]), _normalize(alt))
        for obs, alt in zip(observations, adaptive, strict=True)
    ]
    groups = ("all", *_SIZE, *_SCRIPT, "rotated", "horizontal", *("font_" + f for f in _FONT))
    totals = {tag: Counter(dict.fromkeys(_METRICS, 0)) for tag in groups}
    for ref, row in zip(reference, links, strict=True):
        word = _normalize(ref["value"])
        events = Counter(
            reference=1,
            covered=int(row["covered"]),
            oriented_coverage=int(row["oriented_coverage"]),
            multiple_eligible=int(row["eligible"] > 1),
        )
        if row["status"] != "paired":
            events["unpaired"] = events[row["status"]] = 1
        else:
            base, gray, after = values[row["candidate"]]
            changed = base != after
            same = bool(base) and base == gray
            events.update(
                pairs=1,
                baseline=int(base == word),
                adaptive=int(after == word),
                grayscale=int(gray == word),
                baseline_or_gray=int(word in (base, gray)),
                agree=int(same),
                agree_wrong=int(same and base != word),
                changed=int(changed),
                gained=int(changed and after == word),
                lost=int(changed and base == word),
                changed_both_wrong=int(changed and word not in (after, base)),
            )
            row.update(
                baseline=base == word,
                adaptive=after == word,
                grayscale=gray == word,
                changed=changed,
            )
        for tag in _groups(ref, word):
            totals[tag].update(events)
    summary = totals["all"]
    return dict(
        groups={k: dict(v) for k, v in totals.items()},
        rows=links,
        candidates=len(values),
        unpaired_candidates=len(values) - summary["pairs"],
        changed_candidates=sum(a != b for a, _, b in values),
    )
