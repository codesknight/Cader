"""Internal assembly-map geometry for the uClouds position check only."""

from cmath import rect
from itertools import pairwise, product
from math import pi, radians, sin

import eagle_power_publication as vector
from eagle_power_contacts import _placed
from eagle_power_pages import _libraries, _named
from walrus_sheet import require

_TOL = vector._TOL
_LOOSE = 0.18  # Negative control only: this would admit the wrong mirror.


def _frame(page, pcb):
    # Both nested outlines are concentric. Only one has the printed aspect ratio.
    longest = sorted(page.lines, key=lambda e: -max(e["width"], e["height"]))[:4]
    edges = [vector._line(page, e) for e in longest]
    xs = {p.real for edge in edges for p in edge}
    ys = {p.imag for edge in edges for p in edge}
    x, u = sorted(xs)
    y, v = sorted(ys)
    require(
        len(set(map(frozenset, edges))) == 4
        and all(e["stroking_color"] == (0, 0, 0) for e in longest)
        and all(a.real == b.real or a.imag == b.imag for a, b in edges),
        "invalid frame",
    )
    mid = complex((x + u) / 2, (y + v) / 2)
    boundary = [
        (vector._xml_point(w, "1"), vector._xml_point(w, "2"))
        for w in pcb.findall("plain/wire")
        if w.get("layer") == "20"
    ]
    require(len(set(boundary)) == len(boundary) == 8, "board frame")
    candidates = []
    for a, b in boundary:
        if (b - a).imag or b.real <= a.real:
            continue
        c = vector._one(q for z, q in boundary if z == b)
        d = complex(a.real, c.imag)
        require(
            c.real == b.real
            and c.imag > a.imag
            and (c, d) in boundary
            and (d, a) in boundary,
            "open board frame",
        )
        scale = (v - y) / (c - a).imag
        if abs(u - x - scale * (b - a).real) <= 2 * _TOL:
            candidates.append((scale, (a + c) / 2, mid))
    return vector._one(candidates)


def _paths(page):
    shapes = {"mcccc": [], "mllllllll": [], "mllll": [], "m" + "l" * 30: []}
    for e in page.curves:
        code = "".join(c[0] for c in e["path"])
        if code in shapes and e["stroke"] and not e["fill"] and e["linewidth"] == 0.9:
            points = [complex(x, page.height - y) for x, y in e["pts"]]
            center = vector._center(e)
            require(
                points[0] == points[-1]
                and len(points) == len(code)
                and e["stroking_color"] == (0, 0, 0)
                and all(
                    abs(max(axis) + min(axis) - 2 * c) < 1e-6
                    for axis, c in (
                        ([z.real for z in points], center.real),
                        ([z.imag for z in points], center.imag),
                    )
                ),
                "invalid map outline",
            )
            if code in ("mcccc", "mllllllll"):
                # Endpoints of four circular arcs or eight octagon edges.
                n = len(points) - 1
                radius = abs(points[0] - center)
                chord = 2 * radius * sin(pi / n)
                require(
                    len(set(points)) == n
                    and all(abs(abs(z - center) - radius) <= _TOL for z in points)
                    and all(
                        abs(abs(a - b) - chord) <= _TOL for a, b in pairwise(points)
                    ),
                    "distorted through-hole mark",
                )
            shapes[code].append((center, points))
    return shapes


def _hit(points, target, tolerance=_TOL):
    hits = [p for p in points if abs(p - target) <= tolerance]
    return vector._one(hits) if hits else None


def _register(page, pcb, shapes):
    """Fit only to non-target through-hole centres. Never train on IC5."""
    scale, base, printed = _frame(page, pcb)
    libs = _libraries(pcb)
    training, devices = [], set()
    for el in pcb.findall("elements/element"):
        if el.attrib["name"] == "IC5":
            continue
        lib = libs[el.attrib["library"], el.get("library_urn")]
        pkg = _named(lib, "packages/package", el.attrib["package"])
        for pad in pkg.findall("pad"):
            kind = {"octagon": "mllllllll", "round": "mcccc"}[pad.get("shape", "round")]
            training.append((complex(*_placed(el, pad)), kind))
            devices.add(el.attrib["name"])
    require(len(training) == 123 and len(devices) == 29, "map controls")

    def match(pose):
        return [_hit((p for p, _ in shapes[kind]), pose(q)) for q, kind in training]

    choices = []
    for d, m in product((1, -1), (False, True)):
        linear = vector._Pose(d, m, scale, 0)
        pose = linear._replace(offset=printed - linear(base))
        hits = match(pose)
        if None not in hits and len(set(hits)) == len(training):
            choices.append((d, m, hits))
    d, m, hits = vector._one(choices)
    fitted = vector._fit(
        d, m, [(q, h) for (q, _), h in zip(training, hits, strict=True)]
    )
    require((d, m) == (-1, True) and match(fitted) == hits, "map registration")
    return fitted, {"map_controls": len(training), "map_control_devices": len(devices)}


def _box(edges, rotation):
    short, second, third, long = sorted(edges, key=abs)
    sign = {"R0": 1, "R90": -1, "R180": 1, "R270": -1}[rotation]
    # The assembly marks are enlarged. Check their shape, never treat them as copper.
    require(
        2.5 < abs(short) <= abs(second) < 2.8
        and 7.55 < abs(third) <= abs(long) < 7.85
        and abs(short + second) < 0.3
        and abs(third + long) < 0.3
        and all(z.real * z.imag * sign > 0 for z in (third, long))
        and all(z.real * z.imag * sign < 0 for z in (short, second))
        and all(abs(abs(z.real) - abs(z.imag)) < 0.2 for z in edges),
        "distorted assembly mark",
    )


def _marker(shapes, dot, scale):
    # Two concentric closed 14-segment paths are a single orientation mark.
    ((center, points),) = shapes["m" + "l" * 30]
    require(dot.attrib["layer"] == "21", "unexpected marker layer")
    for sign, ring in ((1, points[:15]), (-1, points[15:30])):
        radius = scale * (
            float(dot.attrib["radius"]) + sign * float(dot.attrib["width"]) / 2
        )
        chord = 2 * radius * sin(pi / 14)
        require(
            ring[0] == ring[-1]
            and len(set(ring)) == 14
            and all(abs(abs(z - center) - radius) <= _TOL for z in ring)
            and all(abs(abs(a - b) - chord) <= _TOL for a, b in pairwise(ring)),
            "marker outline",
        )
    return center


def _orientation(page, fitted, shapes, chip, package, pads):
    boxes = shapes["mllll"]
    coords = [p for p, _ in boxes]
    circle = vector._one(package.findall("circle"))
    mark = _marker(shapes, circle, fitted.scale)
    dot = vector._xml_point(circle)
    origin = vector._xml_point(chip)

    def place(code, local):
        z = local * rect(1, radians(int(code.split("R")[1])))
        return origin + (-z.conjugate() if code.startswith("M") else z)

    def match(code, include_target, tolerance=_TOL):
        found = {}
        for key, pad in pads.items():
            if include_target or key != "1":
                hit = _hit(
                    coords, fitted(place(code, vector._xml_point(pad))), tolerance
                )
                if hit is not None:
                    found[key] = hit
        require(len(set(found.values())) == len(found), "reused mark")
        return found

    trials = {}
    markers = set()
    for prefix, turn in product(("R", "MR"), range(0, 360, 45)):
        code = prefix + str(turn)
        trials[code] = match(code, False)
        if abs(fitted(place(code, dot)) - mark) <= _TOL:
            markers.add(code)
    winner = vector._one(code for code, found in trials.items() if len(found) == 63)
    require(
        winner == chip.get("rot") == "MR315" and markers == {"R315", "MR315"},
        "map orientation",
    )
    verified = match(winner, True)
    require(
        len(verified) == 64
        and verified["1"].real < mark.real < verified["64"].real
        and abs(verified["1"].imag - verified["64"].imag) <= _TOL,
        "target not confirmed",
    )
    for key, p in verified.items():
        corners = boxes[coords.index(p)][1]
        _box([b - a for a, b in pairwise(corners)], pads[key].get("rot", "R0"))
    frame = {
        i: tuple(place(winner, vector._xml_point(w, end)) for end in ("1", "2"))
        for i, w in enumerate(package.findall("wire"))
    }
    lines = [
        vector._line(page, l)
        for l in page.lines
        if l["linewidth"] == 5 and l["stroking_color"] == (0, 0, 0)
    ]
    require(len(frame) == len(vector._match(fitted, frame, lines)) == 4, "missing body")
    # A looser threshold swaps the end pads. Never use it for the positive result.
    wrong = match("R315", True, _LOOSE)
    swapped = wrong.get("1") == verified["64"] and wrong.get("64") == verified["1"]
    require(len(wrong) == 64 and swapped, "missing mirror counterexample")
    return {
        "map_orientation_hypotheses": len(trials),
        "map_controls_excluding_target": len(trials[winner]),
        "map_pad_centers": len(verified),
        "map_marker_hypotheses": len(markers),
        "map_threshold_mpt": round(1000 * _TOL),
        "loose_threshold_mpt": round(1000 * _LOOSE),
        "wrong_mirror_hits": len(wrong),
        "loose_threshold_swaps_target": swapped,
    }


def measure(page, pcb, chip, package, pads):
    shapes = _paths(page)
    pose, counts = _register(page, pcb, shapes)
    return {**counts, **_orientation(page, pose, shapes, chip, package, pads)}
