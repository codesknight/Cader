"""Recover a supported full-width window before recognizing its fragments.

This step can only widen one unused-by-primary slot. It has no access to
decoded readings, reference labels, absolute engineering coordinates or CAD.
"""

from collections import Counter

import numpy as np

from .small_scale_pairs import _bounds

MAX_RANKED = 4096


def _intersection(boxes, box):
    left = np.maximum(boxes[:, :2], box[:2])
    right = np.minimum(boxes[:, 2:], box[2:])
    return np.prod(np.maximum(0, right - left), axis=1)


def _areas(boxes):
    return np.prod(boxes[:, 2:] - boxes[:, :2], axis=1)


def recover(parent, view, features, model, ranked, choices, scores):
    """Return replacements keyed by slot rank, preserving all attempt counts."""
    if not features or len(ranked) > MAX_RANKED or len(features) > 8192 or not choices:
        return {}
    primary = _bounds(parent["rows"], parent["size"])
    primary = primary * np.asarray(view["size"] * 2) / np.asarray(parent["size"] * 2)
    boxes = _bounds(ranked, view["size"])
    areas, old = _areas(boxes), _areas(primary)
    heights = [2 * t["height_254"] for t in view["profiles"]]
    active = dict(choices)
    free = {i for i, link in choices if link is None}
    if not free:
        return {}
    likelihood = scores([q["features"] for q in features], model)
    proposals = []
    for q, weight in zip(features, likelihood, strict=True):
        x, y, r, b = rect = q["box"]
        w, h = (r - x, b - y) if not q["rotation"] else (b - y, r - x)
        if (
            weight < 0.18
            or not 7 <= h <= 19
            or not 1.5 * h <= w <= 17 * h
            or min(abs(h / target - 1) for target in heights) > 0.45
        ):
            continue
        # Every intersected detection must be almost entirely inside the run.
        # Include the unspent tail of the ranking to catch competing neighbors.
        intersection = _intersection(boxes, rect)
        ids = np.flatnonzero(intersection)
        if len(ids) not in (2, 3):
            continue
        members = [int(i) for i in ids]
        taken = active.keys() & set(members)
        if len(taken) != 1 or not taken <= free:
            continue
        rank = taken.pop()
        area = w * h
        if (
            any(ranked[j]["rotation"] != q["rotation"] for j in members)
            or (intersection[ids] < 0.92 * areas[ids]).any()
            or not 0.24 * area <= intersection[rank] <= 0.80 * area
            or intersection[ids].max() > 0.85 * area
            or (_intersection(primary, rect) > 0.34 * np.minimum(old, area)).any()
        ):
            continue
        proposal = dict(box=rect, rotation=q["rotation"], detector=float(weight), hits=q["hits"])
        proposals.append((rank, members, proposal))
    counts = Counter(i for _, members, _ in proposals for i in members)
    unique = [
        (rank, members, obs)
        for rank, members, obs in proposals
        if all(counts[i] == 1 for i in members)
    ]
    possible = _bounds([obs for _, _, obs in unique], view["size"])
    return {
        rank: (obs, dict(slot_box=ranked[rank]["box"], members=members))
        for rank, members, obs in unique
        if np.count_nonzero(_intersection(possible, obs["box"])) == 1
    }
