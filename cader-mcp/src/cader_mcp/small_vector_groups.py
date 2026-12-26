"""Propose disjoint, spaced runs from the extra fragments in a sealed PDF review.

The gap scale is estimated independently for each run from other baselines
on the same page. The result indexes the original views. No OCR, spelling,
paragraph boundaries, native entities or edit decisions are produced here.
"""

import hashlib
from collections import defaultdict
from statistics import median

import numpy as np

from .small_scale_advice import _gray
from .small_scale_pairs import _bounds, digest


def _bind(gray, packet, pin):
    view = packet["view"]
    checks = packet["checks"]
    counts = packet["prior_attempts"], packet["additional_attempts"], packet["total_attempts"]
    if (
        digest(packet) != pin
        or packet["schema"] != "cader.vector-review.v1"
        or any(p["review_only"] is not True or p["delivery"] is not False for p in (view, packet))
        or any(type(n) is not int or not 0 <= n <= 1440 for n in counts)
        or counts[1] != len(checks)
        or sum(counts[:2]) != counts[2]
        or view["dpi"] != 508
        or not isinstance(gray, np.ndarray)
        or gray.ndim != 2
        or gray.dtype != np.uint8
        or not 0 < gray.size <= 64_000_000
        or list(gray.shape[::-1]) != view["size"]
        or hashlib.sha256(np.ascontiguousarray(gray)).hexdigest() != view["pixels_sha256"]
    ):
        raise ValueError("unbound vector review")
    rows = [c["observation"] for c in checks]
    boxes = _bounds(rows, view["size"])
    seen = set()
    extra = {}
    for i, check in enumerate(checks):
        rank, link = check["rank"], check["primary"]
        if (
            check["review_only"] is not True
            or type(rank) is not int
            or not 0 <= rank < 1440
            or rank in seen
            or (link is None) != (check["reason"] == "additional")
            or (link is not None and (type(link) is not int or not 0 <= link < counts[0]))
        ):
            raise ValueError("invalid fragment provenance")
        seen.add(rank)
        if link is None:
            word, weight = _gray(rows[i])
            other, conf = _gray({"grayscale": rows[i]["binary"]})
            if word and len(word) <= 32 and not any(c.isspace() for c in word):
                extra[i] = (word, word == other and min(weight, conf) >= 0.94)
    return rows, boxes, extra


def _axis(row, width, height):
    x, y, r, b = row["box"]
    return {
        0: (x, y, r, b),
        90: (height - b, x, height - y, r),
        180: (width - r, height - b, width - x, height - y),
        270: (y, width - r, b, width - x),
    }[row["rotation"]]


def _chains(image, axis):
    """Reject a whole ambiguous fork, including its possible continuations."""
    forward = defaultdict(list)
    previous = defaultdict(list)
    for i, (x, y, r, b) in axis.items():
        for j, (left, t, u, v) in axis.items():
            gap = left - r
            if gap <= 0:
                continue
            h = (b - y + v - t) / 2
            if (
                0.15 * h <= gap <= 1.85 * h
                and abs(y - t) + abs(b - v) <= 0.42 * h
                and u - x < 17 * h
                and not (image[min(y, t) : max(b, v), r:left] < 224).any()
            ):
                forward[i].append(j)
                previous[j].append(i)
    for start in forward:
        if start in previous:
            continue
        chain = [start]
        while len(chain) <= 3:
            choices = forward.get(chain[-1], [])
            if not choices:
                if len(chain) > 1:
                    yield chain
                break
            if len(choices) > 1 or len(previous[choices[0]]) != 1:
                break
            chain.append(choices[0])


def _runs(gray, boxes, axis, extra):
    for chain in _chains(gray, axis):
        positions = [axis[i] for i in chain]
        y = min(t for _, t, _, _ in positions)
        b = max(v for _, _, _, v in positions)
        h = median(v - t for _, t, _, v in positions)
        if b - y > 1.25 * h or positions[-1][2] - positions[0][0] > 18 * h:
            continue
        parts = boxes[chain]
        left, top = parts[:, :2].min(axis=0)
        right, bottom = parts[:, 2:].max(axis=0)
        intersects = (
            (boxes[:, 0] < right)
            & (boxes[:, 1] < bottom)
            & (boxes[:, 2] > left)
            & (boxes[:, 3] > top)
        )
        if int(intersects.sum()) != len(chain):
            continue
        gaps = [axis[j][0] - axis[i][2] for i, j in zip(chain[:-1], chain[1:], strict=True)]
        pitches = [(axis[i][2] - axis[i][0]) / len(extra[i][0]) for i in chain]
        # Fit one typical separator from other consistent runs. Each run
        # contributes at most one vote, even when it contains two gaps.
        reliable = all(extra[i][1] and len(extra[i][0]) >= 2 for i in chain)
        pitch = median(pitches)
        vote = None
        if reliable and 0.35 * h <= pitch <= 1.15 * h and max(pitches) <= 1.6 * min(pitches):
            typical = [g / h for g in gaps if 0.65 * pitch <= g <= 1.5 * pitch]
            if typical:
                vote = median(typical)
        yield chain, list(map(int, (left, top, right, bottom))), h, gaps, pitch, vote


def review(gray, packet, *, expected_sha256):
    """Index fragments in reading order. Retain all individual observations."""
    rows, boxes, extra = _bind(gray, packet, expected_sha256)
    proposals = []
    for turn in (0, 90, 180, 270):
        axis = {}
        for i in extra:
            if rows[i]["rotation"] != turn:
                continue
            x, y, r, b = rect = _axis(rows[i], *gray.shape[::-1])
            if 7 <= b - y <= 24 and 3 <= r - x <= 400:
                axis[i] = rect
        runs = list(_runs(np.rot90(gray, -(turn // 90)), boxes, axis, extra))
        for parts, box, height, gaps, pitch, _ in runs:
            votes = [
                vote
                for other, _, h, _, advance, vote in runs
                if other != parts
                and vote is not None
                and abs(h - height) <= 0.15 * min(h, height)
                and abs(pitch - advance) <= 0.35 * min(pitch, advance)
            ]
            if len(votes) < 4:
                continue
            gap = median(votes)
            if median(abs(v - gap) for v in votes) > 0.18 * gap:
                continue
            distances = [g / (gap * height) for g in gaps]
            spaces = [round(n) for n in distances]
            if any(
                s not in (1, 2) or abs(n - s) > 0.38 for n, s in zip(distances, spaces, strict=True)
            ):
                continue
            proposals.append(
                dict(
                    parts=parts,
                    rotation=turn,
                    box=box,
                    spaces=spaces,
                    gaps=gaps,
                    witnesses=len(votes),
                    separator_px=round(gap * height, 3),
                    review_only=True,
                )
            )
    return dict(
        schema="cader.vector-groups.v1",
        source_sha256=expected_sha256,
        total_attempts=packet["total_attempts"],
        groups=proposals,
        review_only=True,
        delivery=False,
    )
