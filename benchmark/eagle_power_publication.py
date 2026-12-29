"""Local vector observations on the CC BY-SA TOS100 Shield v16 publication.

Use the PDF beside the P383 XML pair in watterott/TOS100-Shield at revision
84bd2d763405ca38a9785621f13cdd1a7c1f0a02. The PDF is a second representation
of this design. It cannot establish continuity or resolve the board mismatch.
"""

import io
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from decimal import Context, localcontext
from itertools import pairwise, permutations, product
from math import sqrt
from typing import NamedTuple

import eagle_power_contacts as power
from eagle_p383 import P383
from walrus_sheet import require, sha

SOURCE_SHA256, BOARD_SHA256 = P383["TOS100-Shield/TOS100-Shield_v16"]
PDF_SHA256 = "14c51fee7d65cccf97a7a70a80dc67ab565b2a3941819b5c4bd72cc75f2176c7"
_GREEN = (0.0, 0.501960784, 0.0)
_RED = (0.501960784, 0.0, 0.0)
_WHITE = (1.0, 1.0, 1.0)
_TOL = 0.12  # PDF points, both ends, as in eagle_published
_GROUND = ("GND", "GND1", "GND2")
_ARD = "ARD"


def _one(items):
    (item,) = items
    return item


def _connector(scheme, pcb):
    element = _one(e for e in pcb.findall("elements/element") if e.get("name") == _ARD)
    lib = power.lands._libraries(pcb)[
        element.attrib["library"], element.get("library_urn")
    ]
    package = _one(
        p
        for p in lib.findall("packages/package")
        if p.get("name") == element.get("package")
    )
    holes = [
        complex(*power._placed(element, v))
        for v in package.findall("hole")
        if v.get("drill") == "3.2"
    ]
    pins, pads = {}, {}
    for pad in package.findall("pad"):
        require(
            (pad.get("drill"), pad.get("diameter"), pad.get("shape"))
            == ("1", "1.6764", "octagon"),
            "footprint",
        )
        key, terminal, anchor, center = power._site(
            scheme, pcb, _ARD, pad.attrib["name"]
        )
        name = key[2]
        require(terminal.get("length") == "middle" and name not in pins, "pin type")
        sign = {"R90": 1, "R270": -1}[terminal.attrib["rot"]]
        start = complex(*anchor)
        pins[name] = start, start + sign * 5.08j
        pads[name] = complex(*center)
        if name in _GROUND:
            require(
                terminal.get("direction") == "pwr" and pad.get("name") == name,
                "ground pin",
            )
    contacts = [
        ref.get("pad")
        for net in pcb.findall("signals/signal")
        if net.get("name") == "GND"
        for ref in net.findall("contactref")
        if ref.get("element") == _ARD
    ]
    require(Counter(contacts) == Counter(_GROUND), "different ground contacts")
    require(
        len(pins) == len(set(pads.values())) == 28
        and len(set(holes)) == len(holes) == 3,
        "connector",
    )
    return pins, pads, holes


class _Pose(NamedTuple):
    direction: complex
    mirror: bool
    scale: float
    offset: complex

    def __call__(self, point):
        return (
            self.direction * self.scale * (point.conjugate() if self.mirror else point)
            + self.offset
        )


def _fit(direction, mirror, pairs):
    """Fit translation and a single scale with this signed permutation of axes."""
    mapped = [((p.conjugate() if mirror else p) * direction, q) for p, q in pairs]
    a = sum(x for x, _ in mapped) / len(mapped)
    b = sum(y for _, y in mapped) / len(mapped)
    scale = sum(((x - a).conjugate() * (y - b)).real for x, y in mapped) / sum(
        abs(x - a) ** 2 for x, _ in mapped
    )
    return _Pose(direction, mirror, scale, b - a * scale)


def _error(fit, pairs):
    return max(abs(fit(a) - b) for a, b in pairs)


def _length(edge):
    return abs(edge[0] - edge[1])


def _distance(p, edge):
    a, b = edge
    fraction = min(1, max(0, ((p - a) / (b - a)).real))
    return abs(p - a - fraction * (b - a))


def _pair(fit, edge, drawn):
    options = [tuple(zip(edge, order, strict=True)) for order in (drawn, drawn[::-1])]
    return min(options, key=lambda pairs: _error(fit, pairs))


def _match(fit, source, printed):
    used, matches = set(), {}
    for key, edge in source.items():
        midpoint = fit(sum(edge) / 2)
        hits = []
        for i, candidate in enumerate(printed):
            if abs(midpoint - sum(candidate) / 2) <= _TOL:
                pairs = _pair(fit, edge, candidate)
                if _error(fit, pairs) <= _TOL:
                    hits.append((i, pairs))
        if hits:
            index, pairs = _one(hits)
            require(index not in used, "reused stroke")
            used.add(index)
            matches[key] = index, pairs
    return matches


def _register(training, printed):
    # Exclude the entire ground net and every connector segment before selecting
    # the three longest wires. Test all eight axis orientations and both ends.
    seed = sorted(training.values(), key=_length, reverse=True)[:3]
    require(
        sum(_length(line) >= _length(seed[-1]) - 0.01 for line in training.values())
        == 3,
        "seed tie",
    )
    pool = [
        v
        for v in printed
        if 2.5 * _length(seed[-1]) - _TOL <= _length(v) <= 3.5 * _length(seed[0]) + _TOL
    ]
    require(3 <= len(pool) <= 8, "ambiguous anchors")
    choices = []
    for direction, mirror, anchors in product(
        (1, -1, 1j, -1j), (False, True), permutations(pool, 3)
    ):
        pairs = list(zip(seed, anchors, strict=True))
        fit = _fit(direction, mirror, [(sum(x) / 2, sum(y) / 2) for x, y in pairs])
        if 2.5 < fit.scale < 3.5 and all(
            _error(fit, _pair(fit, x, y)) <= _TOL for x, y in pairs
        ):
            choices.append(fit)
    initial = _one(choices)
    links = _match(initial, training, printed)
    require(
        initial.direction == 1j and not initial.mirror and len(links) == 90,
        "schematic alignment",
    )
    fit = _fit(
        initial.direction,
        initial.mirror,
        [p for _, pairs in links.values() for p in pairs],
    )
    require(_match(fit, training, printed) == links, "registration changed")
    return fit, links


def _center(obj):
    return complex((obj["x0"] + obj["x1"]) / 2, (obj["y0"] + obj["y1"]) / 2)


def _circle(page, item):
    center = _center(item)
    radius = item["width"] / 2
    points = [complex(x, page.height - y) for x, y in item["pts"]]
    require(
        "".join(op[0] for op in item["path"]) == "mcccch"
        and len(points) == 6
        and points[0] == points[-1] == points[-2]
        and abs(item["width"] - item["height"]) < 0.01
        and all(
            min(abs(center + d * radius - p) for p in points) < 0.01
            for d in (1, -1, 1j, -1j)
        ),
        "circular mark",
    )
    return center


def _line(page, item):
    require(item["stroke"] and not item["fill"] and len(item["pts"]) == 2, "line style")
    points = tuple(complex(x, page.height - y) for x, y in item["pts"])
    require(_length(points) > 0, "degenerate wire")
    return points


def _xml_point(node, suffix=""):
    return complex(float(node.attrib["x" + suffix]), float(node.attrib["y" + suffix]))


def _wires(sheet):
    rows, groups = [], []
    for net in sheet.findall("nets/net"):
        ground = net.get("name") == "GND"
        for segment in net.findall("segment"):
            refs = [
                e.get("pin") for e in segment.findall("pinref") if e.get("part") == _ARD
            ]
            if set(refs).intersection(_GROUND):
                require(
                    ground and Counter(refs) == Counter(_GROUND[1:]),
                    "explicit controls",
                )
                groups.append(segment)
            for w in segment.findall("wire"):
                require(
                    w.get("layer") == "91" and "curve" not in w.attrib, "wire shape"
                )
                rows.append(
                    (
                        (_xml_point(w, "1"), _xml_point(w, "2")),
                        bool(refs),
                        ground,
                        segment,
                    )
                )
    return rows, _one(groups)


def _contacts(stems, printed, group):
    positives = set()
    for name in _GROUND[1:]:
        tip = stems[name][1][0][1]
        i = _one(i for i, e in enumerate(printed) if _distance(tip, e) <= _TOL)
        require(
            i in group and min(abs(tip - p) for p in printed[i]) <= _TOL,
            "wrong control wire",
        )
        positives.add(i)
    require(len(positives) == 2, "distinct control wires")
    tip = stems[_GROUND[0]][1][0][1]
    nearest = round(1000 * min(_distance(tip, line) for line in printed))
    ends = sum(abs(tip - p) <= _TOL for line in printed for p in line)
    require(nearest == 7740 and ends == 0, "different unreferenced pin geometry")
    return {
        "positive_controls": len(positives),
        "board_only_wire_ends": ends,
        "nearest_wire_millipt": nearest,
    }


def _sheet(page, sheet, pins):
    rows, group = _wires(sheet)
    train = {
        i: e
        for i, (e, connector, ground, _) in enumerate(rows)
        if not connector and not ground
    }
    green = [e for e in page.lines if e["stroking_color"] == _GREEN]
    require(
        len(green) == len(rows) == 204
        and len(train) == 119
        and all(e["linewidth"] == 0.48 for e in green),
        "wire inventory",
    )
    printed = [_line(page, w) for w in green]
    fit, registration = _register(train, printed)
    found = _match(fit, {i: e for i, (e, *_) in enumerate(rows)}, printed)
    missing = [row for i, row in enumerate(rows) if i not in found]
    connector = sum(ard for _, ard, _, _ in rows)
    unmatched_ground = sum(ground for _, _, ground, _ in missing)
    require(
        len(missing) == len({row[3] for row in missing}) == 33
        and unmatched_ground == 4
        and connector == 29
        and not any(row[1] for row in missing),
        "changed mismatch inventory",
    )
    local = {found[i][0] for i, row in enumerate(rows) if row[3] is group}
    require(len(local) == 4, "ground branch")
    red = [
        _line(page, w)
        for w in page.lines
        if w["stroking_color"] == _RED and w["linewidth"] == 0.48
    ]
    stems = _match(fit, pins, red)
    require(len(stems) == 28, "connector pin stems")
    dots = [
        _circle(page, z)
        for z in page.curves
        if z["stroking_color"] == z["non_stroking_color"] == _GREEN and z["fill"]
    ]
    marks = [_xml_point(j) for j in sheet.findall("nets/net/segment/junction")]
    paired = [_one(dot for dot in dots if abs(fit(p) - dot) <= _TOL) for p in marks]
    require(len(dots) == len(marks) == len(set(paired)) == 37, "junctions")
    return {
        "schematic_wires": len(rows),
        "registration_wires": len(registration),
        "matched_wires": len(found),
        "unmatched_source_wires": len(missing),
        "unmatched_printed_wires": len(printed) - len(found),
        "unmatched_ground_wires": unmatched_ground,
        "connector_wires": connector,
        "pin_stems": len(stems),
        "junctions": len(dots),
        **_contacts(stems, printed, local),
    }


def _board_fit(circles, holes):
    largest = max(z["width"] for z in circles)
    centers = {_center(z) for z in circles if abs(z["width"] - largest) < 0.01}
    require(len(centers) == 3, "mounting holes")
    choices = []
    for direction, mirror, order in product(
        (1, -1, 1j, -1j), (False, True), permutations(centers)
    ):
        pairs = list(zip(holes, order, strict=True))
        fit = _fit(direction, mirror, pairs)
        if abs(3.2 * fit.scale - largest) <= _TOL and _error(fit, pairs) <= _TOL:
            choices.append(fit)
    fit = _one(choices)
    require(fit.direction == 1 and not fit.mirror, "board orientation")
    return fit


def _octagon(height, paths, center, size):
    # The two coincident draws at each pad are one observed location.
    first, second = paths
    require(
        first["path"] == second["path"]
        and first["pts"] == second["pts"]
        and "".join(op[0] for op in first["path"]) == "mllllllllh",
        "inconsistent overprint",
    )
    vertices = [complex(x, height - y) for x, y in first["pts"]]
    radius = size / 2
    other = radius * (sqrt(2) - 1)
    ideal = [
        center + complex(x * u, y * v)
        for x, y in product((-1, 1), repeat=2)
        for u, v in ((radius, other), (other, radius))
    ]
    require(
        vertices[0] == vertices[-1]
        and len(set(vertices)) == 8
        and all(abs(abs(a - b) - 2 * other) <= _TOL for a, b in pairwise(vertices))
        and all(min(abs(p - q) for q in vertices) <= _TOL for p in ideal),
        "pad geometry",
    )


def _board(page, pads, holes):
    circles = [
        z for z in page.curves if z["fill"] and z["non_stroking_color"] == _WHITE
    ]
    for circle in circles:
        _circle(page, circle)
    fit = _board_fit(circles, holes)
    size = fit.scale * 1.6764
    shapes = defaultdict(list)
    for z in page.curves:
        if (
            z["stroking_color"] == z["non_stroking_color"] == _GREEN
            and z["fill"]
            and len(z["pts"]) == 9
            and abs(z["width"] - size) <= _TOL
            and abs(z["height"] - size) <= _TOL
        ):
            shapes[_center(z)].append(z)
    require(len(shapes) == len(pads) == 28, "pad count")
    centers = {}
    for name, xy in pads.items():
        center = _one(p for p in shapes if abs(p - fit(xy)) <= _TOL)
        _octagon(page.height, shapes[center], center, size)
        drills = [z for z in circles if abs(_center(z) - center) < 1e-6]
        require(
            len(drills) == 2
            and all(abs(z["width"] - fit.scale) <= _TOL for z in drills),
            "drill",
        )
        centers[name] = center
    require(
        len(set(centers.values())) == 28 and set(_GROUND) <= centers.keys(),
        "reused pad",
    )
    return {
        "mounting_holes": len(holes),
        "pad_centers": len(centers),
        "ground_pads": len(set(_GROUND) & centers.keys()),
        "octagon_draws": sum(map(len, shapes.values())),
    }


def _measure(source, board, pdf):
    import pdfplumber

    report = power.inspect(source, board)
    require(
        report["status"] == "power_discrepancy"
        and report["mapping"]
        == {"status": "refused", "reason": "pin-to-signal mismatch"}
        and report["counts"]["shared_signal"] == 1
        and report["counts"]["single_reference"] == 1,
        "original discrepancy",
    )
    scheme = ET.fromstring(source).find("drawing/schematic")
    pcb = ET.fromstring(board).find("drawing/board")
    with localcontext(Context(prec=40)):
        pins, pads, holes = _connector(scheme, pcb)
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        first, second = document.pages
        require(
            all(
                (p.width, p.height, p.rotation) == (595, 842, 0) for p in document.pages
            ),
            "pages",
        )
        return {
            **_sheet(first, _one(scheme.findall("sheets/sheet")), pins),
            **_board(second, pads, holes),
        }


def inspect(source: bytes, board: bytes, pdf: bytes) -> dict:
    """Return only revision-bound observations, with no identity or authority."""
    try:
        for raw, pin, size in (
            (source, SOURCE_SHA256, 911129),
            (board, BOARD_SHA256, 468298),
            (pdf, PDF_SHA256, 145762),
        ):
            require(
                type(raw) is bytes and len(raw) == size and sha(raw) == pin,
                "unregistered file",
            )
        return {
            **_measure(source, board, pdf),
            "whole_sheet_verified": False,
            "physical_continuity_verified": False,
            "pour_verified": False,
            "write_authorized": False,
            "review_only": True,
        }
    except Exception:  # noqa: BLE001 - redact all backend and parser exceptions
        raise ValueError("unverified power publication") from None
