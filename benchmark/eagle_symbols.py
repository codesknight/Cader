"""Compare native block contours to source symbol primitives, independent of the writer."""

import math
from collections import Counter

from walrus_sheet import require


def canonical(x):
    require(math.isfinite(x), "non-finite symbol coordinate")
    return round(float(x), 8)


def pair(node, side=""):
    return tuple(canonical(float(node.attrib[a + side])) for a in "xy")


def expected_shape(obj, *, supply_review=False):
    tag = obj.tag
    if tag == "pin":
        x, y = pair(obj)
        if obj.get("length") == "point":
            return "point", (x, y)
        length = {"short": 2.54, "middle": 5.08}[obj.attrib["length"]]
        dx, dy = {"R0": (1, 0), "R90": (0, 1), "R180": (-1, 0), "R270": (0, -1)}[
            obj.get("rot", "R0")
        ]
        return (
            "line",
            (x, y),
            (canonical(x + dx * length), canonical(y + dy * length)),
        )
    if tag == "circle":
        return ("circle", pair(obj), canonical(float(obj.attrib["radius"])))
    if tag == "polygon":
        return (
            "path",
            True,
            tuple(
                (*pair(v), canonical(float(v.get("curve", "0"))))
                for v in obj.findall("vertex")
            ),
        )
    x, y = pair(obj, "1")
    u, v = pair(obj, "2")
    if tag == "wire":
        if "curve" in obj.attrib:
            return (
                "path",
                False,
                ((x, y, canonical(float(obj.attrib["curve"]))), (u, v, 0)),
            )
        return ("line", (x, y), (u, v))
    if tag == "rectangle":
        if supply_review and obj.get("rot") == "R90":
            # Independent construction from the new half-extents. SOLID stores
            # the second edge in the opposite order from a polygon perimeter.
            mx, my = (x + u) / 2, (y + v) / 2
            dx, dy = (v - y) / 2, (u - x) / 2
            left, right = canonical(mx - dx), canonical(mx + dx)
            bottom, top = canonical(my - dy), canonical(my + dy)
            return (
                "rectangle",
                (right, bottom),
                (right, top),
                (left, bottom),
                (left, top),
            )
        allowed = ("R0", "R180") if supply_review else ("R0",)
        require(obj.get("rot", "R0") in allowed, "unsupported rotated fill")
        return ("rectangle", (x, y), (u, y), (x, v), (u, v))
    require(tag == "frame", "unknown shape")
    return ("path", True, ((x, y, 0), (x, v, 0), (u, v, 0), (u, y, 0)))


def flat(point):
    require(point.z == 0, "nonplanar symbol")
    return (canonical(point.x), canonical(point.y))


def observed_shape(entity):
    d = entity.dxf
    require(
        tuple(d.extrusion) == (0, 0, 1) and not d.invisible, "hidden or tilted symbol"
    )
    kind = entity.dxftype()
    if kind == "POINT":
        return "point", flat(d.location)
    if kind == "LINE":
        return ("line", flat(d.start), flat(d.end))
    if kind == "CIRCLE":
        return ("circle", flat(d.center), canonical(d.radius))
    if kind == "SOLID":
        return ("rectangle", flat(d.vtx0), flat(d.vtx1), flat(d.vtx2), flat(d.vtx3))
    require(kind == "LWPOLYLINE" and d.elevation == 0, "unsupported path")
    vertices = []
    for x, y, start, end, bulge in entity.get_points("xyseb"):
        require(start == end == 0 and d.const_width == 0, "path width changed")
        sweep = math.degrees(4 * math.atan(bulge))
        vertices.append((canonical(x), canonical(y), canonical(sweep)))
    return ("path", entity.closed, tuple(vertices))


def verify_contours(block, symbol, *, supply_review=False):
    """Preserve multiplicity and arc orientation, including the closing polygon edge."""
    expected = Counter(
        expected_shape(o, supply_review=supply_review)
        for o in symbol
        if o.tag not in ("description", "text")
    )
    actual = Counter(observed_shape(e) for e in block if e.dxftype() != "TEXT")
    require(actual == expected, "symbol contour mismatch")
    return actual.total()
