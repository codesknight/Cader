"""Point out numeric subexpressions in single-pen, path-only PDF reviews.

All codes are indices into the original read-only evidence. An overline and its
adjoining symbol remain part of the drawing, even when only the digit below it
is a candidate for separate text. Do not trim a prefix or overwrite either view.
"""

from itertools import combinations
from math import ceil, floor

import numpy as np

from . import small_run_review as runs
from . import small_stroke_paths as drawing
from . import small_stroke_review, small_vector_groups, small_vector_view
from .small_scale_advice import _gray


def _overline(paths, parts, extra, scale):
    """Check a connected left marker and detached digit below a short top stroke."""
    first, number = parts
    if number != first + 1 or len(extra) != 1:
        return False
    line = next(iter(extra))
    if not 1 <= line - number <= 3:
        return False
    symbol, digit, bar = paths[first], paths[number], paths[line]
    x, y, r, b = digit.box
    if (
        symbol.starts != (0,)
        or not 4 <= len(symbol.points) <= 7
        or bar.starts != (0,)
        or len(bar.points) != 2
        or bar.height > 0.025 * scale
        or not 0.45 * scale <= bar.width <= 1.5 * scale
        or not 0.035 * scale <= x - bar.box[0] <= 0.32 * scale
        or not 0.035 * scale <= bar.box[2] - r <= 0.32 * scale
        or not 0.04 * scale <= y - bar.center <= 0.25 * scale
        or not 0.2 * scale <= symbol.width <= 0.8 * scale
        or not 0.04 * scale <= x - symbol.box[2] <= 0.32 * scale
        or abs(symbol.box[1] - bar.center) > 0.035 * scale
        or not 0 <= symbol.box[3] - b <= 0.25 * scale
    ):
        return False
    left = (bar.box[0], bar.center)
    points = symbol.points
    if np.linalg.norm(points[-1] - left) < np.linalg.norm(points[0] - left):
        points = points[::-1]
    if np.linalg.norm(points[0] - left) > 0.035 * scale:
        return False
    dx, dy = np.diff(points, axis=0).T
    return bool(
        max(dx) <= 0.04 * scale
        and dy[0] >= 0.85 * scale
        and min(dy[1:-1]) < -0.28 * scale
        and dy[-1] > 0.12 * scale
    )


def _disjoint(one, other):
    return any(one[i + 2] <= other[i] or other[i + 2] <= one[i] for i in (0, 1))


def _support(item, digit, box, examples, checks, scale):
    """Match ordered vertices after translation, without normalization by width."""
    evidence = examples.get((len(item.points), item.starts), [])
    if not 3 <= len(evidence) <= 512:
        return []
    shape = item.points - item.points.mean(axis=0)
    found = {}
    for ch, index, reference in evidence:
        distance = np.sqrt(np.mean(np.square(shape - reference)))
        if distance >= 0.065 * scale:
            continue
        if ch != digit:
            return []
        row = checks[index]["observation"]
        if not _disjoint(box, row["box"]):
            return []
        found[index] = row
    if (
        not 3 <= len(found) <= 64
        or len({_gray(row)[0] for row in found.values()}) < 2
        or any(not _disjoint(a["box"], b["box"]) for a, b in combinations(found.values(), 2))
    ):
        return []
    return sorted(found)


def _inspect(row, paths, keys, boxes, examples, checks, scale):
    original, original_score = _gray(dict(grayscale=row["original"]))
    isolated, isolated_score = _gray(dict(grayscale=row["isolated"]))
    # Indices must address the exact code points in the two original strings.
    if original != row["original"][0] or isolated != row["isolated"][0]:
        return None
    parts = row["parts"]
    if not isolated or isolated[-1] not in "0123456789" or len(parts) not in (1, 2):
        return None
    digit = isolated[-1]
    target = paths[parts[-1]]
    if not (
        0.34 * scale <= target.width <= 0.86 * scale
        and 0.8 * scale <= target.height <= 1.25 * scale
        and target.starts == (0,)
        and len(target.points) >= 6
    ):
        return None
    x, y, r, d = row["box"]
    left, top, right, bottom = boxes
    inside = np.flatnonzero(
        (left >= x - 0.25) & (top >= y - 0.25) & (right <= r + 0.25) & (bottom <= d + 0.25)
    )
    seen = {keys[i] for i in inside}
    if not seen.issuperset(parts):
        return None
    extra = seen.difference(parts)
    if len(parts) == 2:
        if (
            len(original) != 2
            or len(isolated) != 2
            or original[-1] != digit
            or min(original_score, isolated_score) < 0.7
            or not _overline(paths, parts, extra, scale)
        ):
            return None
        # This pointer denotes only the numeric component. Never discard the other mark.
        location = dict(reason="under_overline", view="original", at=1)
    else:
        if (
            extra
            or len(original) != 1
            or not "\u3400" <= original <= "\u9fff"
            or len(isolated) != 1
            or isolated_score < 0.94
            or original_score >= 0.80
            or isolated_score - original_score < 0.15
        ):
            return None
        location = dict(reason="isolated_conflict", view="isolated", at=0)
    support = _support(target, digit, row["box"], examples, checks, scale)
    if not support:
        return None
    return dict(**location, detail_indices=support, review_only=True)


def _suggest(paths, scale, checks, rows, blocked):
    keys = sorted(paths)
    ids = [
        i
        for i in keys
        if 0.65 * scale <= paths[i].height <= 1.55 * scale and paths[i].width <= 1.55 * scale
    ]
    if not 1 <= len(ids) <= 12000:
        return []
    examples = drawing._examples(checks, paths, ids, np.asarray([paths[i].box for i in ids]))
    boxes = np.asarray([paths[i].box for i in keys]).T
    result = []
    for index, row in enumerate(rows):
        if index in blocked:
            continue
        hint = _inspect(row, paths, keys, boxes, examples, checks, scale)
        if hint:
            result.append(dict(stroke_index=index, **hint))
    return result


def _validate_parts(gray, paths, profile, occupied, checks, rows):
    # Reconstruct the geometry, including proposal order and failed mask attempts.
    proposals = drawing.select(
        gray, paths, profile, occupied, checks, small_stroke_review.MAX_WINDOWS
    )
    cursor = 0
    for proposal in proposals:
        if drawing.isolate(gray, paths, proposal, profile["height_254"] * 2) is None:
            continue
        row = rows[cursor]
        if (
            any(type(i) is not int for i in row["parts"])
            or row["box"] != proposal["box"]
            or row["parts"] != proposal["parts"]
        ):
            raise ValueError("different digit path sequence")
        cursor += 1
        if cursor == len(rows):
            return
    raise ValueError("missing digit path evidence")


def _extent(row, paths, pen):
    """Estimate the printed glyph extent only. The surrounding marks are protected."""
    # At 508 dpi half the original pen diameter equals its width at 254 dpi.
    x, y, r, b = paths[row["parts"][-1]].box
    rect = [floor(x - pen), floor(y - pen), ceil(r + pen), ceil(b + pen)]
    left, top, right, bottom = row["box"]
    if not (left <= rect[0] < rect[2] <= right and top <= rect[1] < rect[3] <= bottom):
        raise ValueError("digit extent outside original window")
    return rect


def review(raw, parent, detail, strokes, *, expected_sha256, limit=1440):
    """Use the sealed stroke queue before whole-run reads. Do not spend OCR slots."""
    runs._bind(parent, detail, strokes, expected_sha256, limit)
    view = detail["view"]
    if len(view["profiles"]) != 1:
        return None
    output = small_vector_view.render(raw, expected_sha256=view["source_sha256"])
    if output is None or output[1] != view:
        raise ValueError("different digit view")
    gray = output[0]
    groups = small_vector_groups.review(gray, detail, expected_sha256=strokes["packet_sha256"])
    occupied = small_stroke_review._occupied(parent, detail, groups)
    paths = drawing.collect(raw, view)
    profile = view["profiles"][0]
    scale = profile["height_254"] * 2
    _validate_parts(gray, paths, profile, occupied, detail["checks"], strokes["checks"])
    windows, observed = runs._windows(parent, detail, strokes, groups["groups"])
    plans = runs._propose(gray, paths, scale, windows, observed, groups["groups"])
    blocked = {p["index"] for plan in plans for p in plan["parts"] if p["source"] == "stroke"}
    hints = _suggest(paths, scale, detail["checks"], strokes["checks"], blocked)
    for hint in hints:
        row = strokes["checks"][hint["stroke_index"]]
        hint["component_box"] = _extent(row, paths, profile["pen_254"])
    return dict(
        schema="cader.digit-evidence.v1",
        stroke_sha256=expected_sha256,
        view=view,
        boxes=parent["boxes"],
        page_origin=parent["page_origin"],
        checks=hints,
        prior_attempts=strokes["total_attempts"],
        additional_attempts=0,
        total_attempts=strokes["total_attempts"],
        review_only=True,
        delivery=False,
    )
