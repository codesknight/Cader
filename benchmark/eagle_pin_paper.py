"""Read the vector primitives of one registered schematic publication.

The detector takes positioned pin spans, with no symbol names, pin functions,
net assignments or expected dot locations. Distances here are PDF points.
This describes one export style, never the drawing rules of a CAD product.
"""

import math
from dataclasses import dataclass
from typing import NamedTuple

from walrus_sheet import require

RED = (128 / 255, 0, 0)
GREEN = (0, 128 / 255, 0)
LIMIT = 0.12
# Standard cubic control distance for a quarter of a unit circle.
KAPPA = 4 * (math.sqrt(2) - 1) / 3


def _same(a, b):
    return abs(a - b) < 0.00001


def _color(actual, expected):
    return (
        isinstance(actual, tuple)
        and len(actual) == 3
        and all(_same(v, w) for v, w in zip(actual, expected, strict=True))
    )


def _point(p):
    require(len(p) == 2 and all(math.isfinite(v) for v in p), "invalid page point")
    return tuple(p)


def _style(obj, width, filled):
    require(
        obj["stroke"] is True
        and obj["fill"] is filled
        and obj["dash"] == ([], 0)
        and _same(obj["linewidth"], width),
        "unexpected stroke",
    )


def _circle(obj):
    """Check the four knots, both tangents of every cubic and explicit closure."""
    path = obj["path"]
    require(
        [cmd[0] for cmd in path] == ["m", "c", "c", "c", "c", "h"]
        and [len(cmd) for cmd in path] == [2, 4, 4, 4, 4, 1]
        and obj["pts"] == [cmd[-1] for cmd in path[:-1]] + [path[0][1]],
        "unexpected circular path",
    )
    first, bottom, opposite, top, last = map(_point, obj["pts"][:5])
    x, y = first
    radius = (x - opposite[0]) / 2
    center = (x - radius, y)
    require(
        radius > 0
        and math.dist(last, first) < 1e-5
        and math.dist(bottom, (center[0], y + radius)) < 1e-5
        and math.dist(top, (center[0], y - radius)) < 1e-5
        and _same(opposite[1], y),
        "non-circular knots",
    )
    for a, (_, p, q, b) in zip(obj["pts"][:4], path[1:5], strict=True):
        # Page axes have y pointing down. In this edition the first knot is
        # rightmost and the four quadrants progress clockwise.
        def control(t, scale):
            return t[0] - scale * (t[1] - y), t[1] + scale * (t[0] - center[0])

        require(
            math.dist(_point(p), control(a, KAPPA)) < 0.00005
            and math.dist(_point(q), control(b, -KAPPA)) < 0.00005,
            "non-circular control",
        )
    return center, radius


class Line(NamedTuple):
    a: tuple
    b: tuple
    width: float


@dataclass(frozen=True)
class Ring:
    center: tuple
    radius: float


class Trace(NamedTuple):
    ring: Ring
    tip: tuple
    length: float


def strokes(view):
    """Separate filled junctions from unfilled symbols before measuring pins."""

    def turn(p):
        x, y = _point(p)
        return view.height - y, -x

    lines = []
    for item in view.lines:
        if not _color(item["stroking_color"], RED):
            continue
        a, b = item["pts"]
        require(item["path"] == [("m", a), ("l", b)], "unexpected path")
        _style(item, item["linewidth"], False)
        lines.append(Line(turn(a), turn(b), item["linewidth"]))
    marks = []
    rings = []
    for item in view.curves:
        if _color(item["stroking_color"], GREEN):
            _style(item, 0, True)
            require(_color(item["non_stroking_color"], GREEN), "junction fill")
            center, r = _circle(item)
            require(_same(r, 1.56), "junction radius")
            marks.append(turn(center))
        elif _color(item["stroking_color"], RED) and not item["fill"]:
            center, r = _circle(item)
            if _same(item["linewidth"], 0.78) and _same(r, 7.74):
                # The four unrelated large circular contours in this publication.
                continue
            _style(item, 0.48, False)
            rings.append(Ring(turn(center), r))
    return lines, rings, marks


def verify_marks(expected, centers):
    """Bijection between XML junctions and filled circles, separate from pin ink."""
    used = set()
    for point in expected:
        hits = [i for i, p in enumerate(centers) if math.dist(point, p) <= LIMIT]
        require(len(hits) == 1 and hits[0] not in used, "unbound junction")
        used.add(hits[0])
    require(len(used) == len(centers), "additional junction")


def _lead(start, end, axis, lines):
    found = []
    for i, line in enumerate(lines):
        for a, b in ((line.a, line.b), (line.b, line.a)):
            if math.dist(a, start) > LIMIT:
                continue
            dx, dy = b[0] - a[0], b[1] - a[1]
            if (
                abs(dx * axis[1] - dy * axis[0]) > 1e-5
                or dx * axis[0] + dy * axis[1] <= LIMIT
            ):
                continue
            found.append((i, b))
    require(len(found) == 1, "ambiguous lead")
    i, tip = found[0]
    require(
        _same(lines[i].width, 0.48)
        and math.dist(start, tip) <= math.dist(start, end) + LIMIT,
        "wrong lead",
    )
    return i, tip


def classify(spans, lines, rings):
    """Match each directed span to one stroke and at most one outline."""
    used = set()
    seen = set()
    dots = {}
    for index, (start, end) in enumerate(spans):
        size = math.dist(start, end)
        require(
            size > 0 and (start[0] == end[0]) != (start[1] == end[1]), "invalid pin"
        )
        axis = tuple((b - a) / size for a, b in zip(start, end, strict=True))
        i, tip = _lead(start, end, axis, lines)
        require(i not in used, "shared stroke")
        used.add(i)
        if math.dist(tip, end) <= LIMIT:
            continue
        # A shortened line must meet the near rim. The far rim reaches the
        # symbol body. Infer the radius from the page, not from an XML role.
        hits = []
        for k, ring in enumerate(rings):
            x, y = ring.center
            r = ring.radius
            near = (x - axis[0] * r, y - axis[1] * r)
            far = (x + axis[0] * r, y + axis[1] * r)
            if (
                r > LIMIT
                and math.dist(near, tip) <= LIMIT
                and math.dist(far, end) <= LIMIT
            ):
                hits.append(k)
        require(len(hits) == 1 and hits[0] not in seen, "missing or ambiguous outline")
        seen.add(hits[0])
        dots[index] = Trace(rings[hits[0]], tip, math.dist(lines[i].a, lines[i].b))
    require(len(seen) == len(rings), "unused outline")
    return dots
