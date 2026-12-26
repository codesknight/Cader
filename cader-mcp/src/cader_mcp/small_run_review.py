"""Read-only PDF run recovery across low-resolution, calibrated and isolated views.

Only a contiguous sequence of drawn strokes may link windows. A clear separator
uses spacing measured on other runs. Missing ink between fragments requires a
fresh whole-window observation. Neither route edits the input observations.
"""

from collections import defaultdict
from dataclasses import dataclass
from statistics import median

import numpy as np

from . import small_read, small_stroke_paths, small_stroke_review, small_vector_view
from . import small_vector_groups as grouping
from .small_scale_advice import _gray
from .small_scale_pairs import _bounds, digest

MAX_REREADS = 8


@dataclass(frozen=True)
class _Window:
    source: str
    index: int
    box: tuple
    rotation: int
    length: int


@dataclass(frozen=True)
class _Span:
    first: int
    last: int
    ink: tuple


def _bind(parent, detail, strokes, expected, limit):
    if digest(strokes) != expected:
        raise ValueError("unbound stroke receipt")
    small_stroke_review._budget(parent, detail, strokes["packet_sha256"], limit)
    if (
        strokes["schema"] != "cader.stroke-review.v1"
        or strokes["review_only"] is not True
        or strokes["delivery"] is not False
        or strokes["view"] != detail["view"]
        or strokes["boxes"] != parent["boxes"]
        or strokes["page_origin"] != parent["page_origin"]
        or any(
            type(strokes[k]) is not int
            for k in ("total_attempts", "prior_attempts", "additional_attempts")
        )
        or strokes["prior_attempts"] != detail["total_attempts"]
        or strokes["additional_attempts"] != len(strokes["checks"])
        or not 0 < len(strokes["checks"]) <= small_stroke_review.MAX_WINDOWS
        or strokes["total_attempts"] != strokes["prior_attempts"] + len(strokes["checks"])
        or strokes["total_attempts"] > limit
        or any(c["review_only"] is not True or c["rotation"] != 0 for c in strokes["checks"])
    ):
        raise ValueError("incompatible run evidence")
    _bounds(strokes["checks"], detail["view"]["size"])


def _window(source, index, row):
    word, _ = _gray(row)
    return _Window(source, index, tuple(row["box"]), row["rotation"], len(word))


def _windows(parent, detail, strokes, groups):
    size, target = parent["size"], detail["view"]["size"]
    old = []
    for i, row in enumerate(parent["rows"]):
        box = [round(a * c / b) for a, b, c in zip(row["box"], size * 2, target * 2, strict=True)]
        old.append(_window("primary", i, dict(row, box=box)))
    observed = [_window("detail", i, c["observation"]) for i, c in enumerate(detail["checks"])]
    grouped = {i for g in groups for i in g["parts"]}
    windows = old + [
        observed[i]
        for i, c in enumerate(detail["checks"])
        if c["primary"] is None and i not in grouped
    ]
    for i, group in enumerate(groups):
        length = sum(observed[k].length for k in group["parts"]) + sum(group["spaces"])
        windows.append(_Window("group", i, tuple(group["box"]), group["rotation"], length))
    for i, c in enumerate(strokes["checks"]):
        windows.append(_window("stroke", i, dict(c, grayscale=c["original"])))
    return windows, observed


def _locate(windows, paths, scale):
    ids = [
        i
        for i, p in paths.items()
        if 0.60 * scale <= p.height <= 1.75 * scale and p.width <= 1.4 * scale
    ]
    if not 1 <= len(ids) <= 12000:
        return {}
    rects = np.asarray([paths[i].box for i in ids])
    left, top, right, bottom = rects.T
    spans = {}
    for index, window in enumerate(windows):
        x, y, r, b = window.box
        if window.rotation or not 0.75 * scale <= b - y <= 2.2 * scale or r - x < 4:
            continue
        slots = np.flatnonzero(
            (left >= x - 1)
            & (right <= r + 1)
            & (top >= y - 1)
            & (bottom <= b + 1)
            & (bottom - top >= 0.44 * (b - y))
        )
        if not len(slots):
            continue
        ink = rects[slots]
        start, end = np.median(ink[:, 1]), np.median(ink[:, 3])
        if max(start - y, b - end) > max(5, 0.50 * (end - start)):
            continue
        bounds = (ink[:, 0].min(), start, ink[:, 2].max(), end)
        spans[index] = _Span(ids[slots[0]], ids[slots[-1]], tuple(map(float, bounds)))
    return spans


def _inside(box, rect):
    x, y, r, b = box
    return rect[0] >= x - 0.5 and rect[1] >= y - 0.5 and rect[2] <= r + 0.5 and rect[3] <= b + 0.5


def _bridge(paths, a, b, left, right, union, scale):
    """An intervening segment must belong to a fragment or a local missing glyph."""
    if not 1 <= b.first - a.last <= 9:
        return None
    stage, middle = 0, False
    previous = left[2]
    for k in range(a.last + 1, b.first):
        item = paths.get(k)
        if item is None:
            return None
        if _inside(left, item.box):
            if stage:
                return None
        elif _inside(right, item.box):
            stage = 2
        else:
            if (
                stage == 2
                or not _inside(union, item.box)
                or item.width > 1.45 * scale
                or item.height > 1.45 * scale
                or item.box[2] < previous - 0.50 * scale
                or item.box[0] >= right[0]
                or item.box[2] <= left[2]
            ):
                return None
            stage = 1
            previous = max(previous, item.box[2])
            middle |= item.height >= 0.6 * scale
    if middle:
        return "read"
    return "blank" if previous == left[2] else None


def _unit(a, b, scale):
    h = ((a.ink[3] - a.ink[1]) + (b.ink[3] - b.ink[1])) / 2
    return (b.ink[0] - a.ink[2] - 0.15 * scale) / h


def _witnesses(observed, paths, groups, scale):
    spans = _locate(observed, paths, scale)
    for group in groups:
        members = group["parts"]
        votes = []
        for i, j, n in zip(members[:-1], members[1:], group["spaces"], strict=True):
            if i not in spans or j not in spans:
                continue
            a, b = spans[i], spans[j]
            mode = _bridge(paths, a, b, observed[i].box, observed[j].box, group["box"], scale)
            value = _unit(a, b, scale) / n
            if mode == "blank" and 0.45 <= value <= 1.25:
                votes.append(value)
        if votes:
            yield group["box"], median(votes)


def _links(gray, paths, scale, windows, boxes):
    spans = _locate(windows, paths, scale)
    for i, a in spans.items():
        x, y, r, b = windows[i].box
        if not windows[i].length:
            continue
        # Filter the adjacent interval before looking at drawing order.
        for j0 in np.flatnonzero((boxes[:, 0] >= r) & (boxes[:, 0] <= r + 3 * scale)):
            j = int(j0)
            if (
                j not in spans
                or not windows[j].length
                or max(windows[i].length, windows[j].length) < 2
            ):
                continue
            other = spans[j]
            if max(abs(a.ink[k] - other.ink[k]) for k in (1, 3)) > 0.24 * scale:
                continue
            left, top, end, base = windows[j].box
            if end - x >= 24 * scale:
                continue
            union = (x, min(top, y), end, max(base, b))
            mode = _bridge(paths, a, other, windows[i].box, windows[j].box, union, scale)
            if not mode:
                continue
            gap = _unit(a, other, scale)
            start_y = round(max(a.ink[1], other.ink[1]))
            end_y = round(min(a.ink[3], other.ink[3]))
            middle = gray[start_y:end_y, r:left]
            filled = bool(middle.size and (middle < 224).mean(axis=0).max() >= 0.5)
            if mode == "blank":
                if filled or not 0.25 <= gap <= 2.30:
                    continue
            elif not filled or gap < 1.3:
                continue
            # A table edge or longer wire crossing both margins defeats either case.
            strip = gray[max(0, union[1] - 3) : union[3] + 3, r:left]
            if strip.size and (strip < 224).all(axis=0).any():
                continue
            yield i, j, None if mode == "read" else gap


def _propose(gray, paths, scale, windows, observed, groups):
    votes = list(_witnesses(observed, paths, groups, scale))
    if len(votes) < 4:
        return []
    boxes = np.asarray([w.box for w in windows])
    edges = {}
    incoming = defaultdict(list)
    outgoing = defaultdict(list)
    for i, j, gap in _links(gray, paths, scale, windows, boxes):
        outgoing[i].append(j)
        incoming[j].append(i)
        edges[i, j] = gap
    plans = []
    for root in outgoing:
        if root in incoming:
            continue
        chain = [root]
        while chain[-1] in outgoing and len(chain) < 5:
            choices = outgoing[chain[-1]]
            if len(choices) != 1 or len(incoming[choices[0]]) != 1:
                break
            chain.append(choices[0])
        if chain[-1] in outgoing or not 2 <= len(chain) <= 4:
            continue
        selected = boxes[chain]
        x, y = selected[:, :2].min(axis=0)
        r, b = selected[:, 2:].max(axis=0)
        hits = (boxes[:, 0] < r) & (boxes[:, 2] > x) & (boxes[:, 1] < b) & (boxes[:, 3] > y)
        if hits.sum() != len(chain) or b - y > 2 * scale or r - x > 26 * scale:
            continue
        peers = [v for (a, t, u, d), v in votes if x >= u or y >= d or r <= a or b <= t]
        if len(peers) < 4:
            continue
        pitch = median(peers)
        if median(abs(v - pitch) for v in peers) > 0.25 * pitch:
            continue
        gaps = [edges[i, j] for i, j in zip(chain[:-1], chain[1:], strict=True)]
        spaces = [None if s is None else round(s / pitch) for s in gaps]
        if None in spaces and len(chain) != 2:
            continue
        plans.append(
            dict(
                parts=[dict(source=windows[i].source, index=windows[i].index) for i in chain],
                box=list(map(int, (x, y, r, b))),
                rotation=0,
                spaces=spaces,
                witnesses=len(peers),
                unit=round(pitch, 6),
                review_only=True,
            )
        )
    return plans


def review(raw, parent, detail, strokes, *, expected_sha256, limit=1440):
    """Return fragment references and optional fresh observations, never edits."""
    _bind(parent, detail, strokes, expected_sha256, limit)
    view = detail["view"]
    if len(view["profiles"]) != 1:
        return None
    output = small_vector_view.render(raw, expected_sha256=view["source_sha256"])
    if output is None or output[1] != view:
        raise ValueError("different run view")
    gray = output[0]
    grouped = grouping.review(gray, detail, expected_sha256=strokes["packet_sha256"])
    small_stroke_review._occupied(parent, detail, grouped)
    groups = grouped["groups"]
    windows, observed = _windows(parent, detail, strokes, groups)
    paths = small_stroke_paths.collect(raw, view)
    scale = view["profiles"][0]["height_254"] * 2
    plans = _propose(gray, paths, scale, windows, observed, groups)
    remaining = min(MAX_REREADS, limit - strokes["total_attempts"])
    todo = [p for p in plans if None in p["spaces"]][:remaining]
    if todo:
        clean = small_read.without_rules((gray < 224).astype(np.uint8))
        requests = [dict(box=p["box"].copy(), rotation=0) for p in todo]
        observations = small_read.recognize(gray, clean, requests)
        for plan, row in zip(todo, observations, strict=True):
            if row["box"] != plan["box"] or row["rotation"] != 0:
                raise ValueError("different whole-run geometry")
            plan["observation"] = row
    proposals = [p for p in plans if None not in p["spaces"] or "observation" in p]
    return dict(
        schema="cader.run-review.v1",
        stroke_sha256=expected_sha256,
        view=view,
        runs=proposals,
        prior_attempts=strokes["total_attempts"],
        additional_attempts=len(todo),
        total_attempts=strokes["total_attempts"] + len(todo),
        review_only=True,
        delivery=False,
    )
