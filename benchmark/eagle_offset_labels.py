"""Check offset labels at RedFly-Shield ports after the P3.78 reveal.

The matcher sees no net, device or signal identities. Verify its choices separately
against the schematic hierarchy, published page and physical pad assignments.
A published schematic is a design reference, never a field measurement.
"""

import argparse
import io
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import eagle_blind as blind
import eagle_lands as lands
import eagle_published as paper
import walrus_sheet as sheet
from walrus_sheet import require, sha

NAME = "RedFly-Shield/RedFly-Shield_v14"
EXAMPLES = {"p382-25": NAME}
TITLE = "P3.82"
DAMAGE = {NAME: "a61a4f13651ec543234b00e3711267122ed6233a19b594fef3c33b8d1faf8d49"}
SIZE = 1.778


@dataclass(frozen=True)
class Caption:
    position: tuple
    left: bool
    name: str

    def center(self):
        x, y = map(float, self.position)
        return x, y + (-SIZE / 2 if self.left else SIZE / 2)


def _labels(page):
    rows = {}
    for net in page.findall("nets/net"):
        name = net.get("name")
        for seg in net.findall("segment"):
            labels = seg.findall("label")
            if not labels:
                continue
            require(len(labels) == 1, "multiple segment captions")
            label = labels[0]
            rot = label.get("rot", "R0")
            require(
                set(label.attrib) <= {"x", "y", "size", "layer", "rot"}
                and rot in ("R0", "R180")
                and label.get("layer") == "95"
                and label.get("size") == "1.778"
                and not len(label)
                and re.fullmatch("[A-Z0-9_]{1,10}", name or ""),
                "unsupported offset label",
            )
            rows[seg] = Caption(sheet.xy(label), rot == "R180", name)
    require(
        rows and len({a.position for a in rows.values()}) == len(rows),
        "ambiguous label anchors",
    )
    return rows


def _distance_sq(p, a, b):
    x, y = p
    x0, y0 = a
    x1, y1 = b
    require((x0 == x1) != (y0 == y1), "expected orthogonal wires")
    return (
        max(min(x0, x1) - x, x - max(x0, x1), 0) ** 2
        + max(min(y0, y1) - y, y - max(y0, y1), 0) ** 2
    )


def locate(anchor, left, wires):
    """Select a horizontal terminal using the signed grid offsets of this edition."""
    require(0 < len(wires) <= 500, "unexpected wire count")
    distances = [_distance_sq(anchor, a, b) for a, b in wires]
    closest = min(distances)
    sign = -1 if left else 1
    found = []
    for i, (a, b) in enumerate(wires):
        for end, peer in ((a, b), (b, a)):
            if (
                (anchor[0] - end[0]) * sign == Decimal("1.27")
                and (end[1] - anchor[1]) * sign in (Decimal("0.635"), Decimal("1.27"))
                and end[1] == peer[1]
                and (end[0] - peer[0]) * sign > 0
            ):
                found.append((i, end))
    require(
        len(found) == 1 and distances[found[0][0]] == closest,
        "no unique directional match",
    )
    index, tip = found[0]
    require(
        sum(_distance_sq(tip, a, b) == 0 for a, b in wires) == 1, "shared label tip"
    )
    return index, tip, distances.count(closest) > 1


def _read_word(chars, xy, left, height):
    # Publisher page rotated 90 degrees. R180 remains readable and moves the
    # baseline down one nominal text height relative to the source point.
    x, y = xy
    baseline = -y + (height if left else 0)
    hits = []
    for i, c in enumerate(chars):
        a, b, u, d, origin, _ = c["matrix"]
        lo, hi = c["y0"], c["y1"]
        near, far = (x - hi, x - lo) if left else (lo - x, hi - x)
        if abs(origin - baseline) > 0.18 or far < 0 or near > height * 10:
            continue
        require(
            a == d == 0
            and b > 0 > u
            and near >= -0.15
            and far > near
            and c["fontname"].endswith("+ArialStandard")
            and re.fullmatch("[A-Z0-9_]", c["text"]),
            "invalid label glyph",
        )
        hits.append((near, far, c["text"], i))
    hits.sort()
    require(hits and abs(hits[0][0]) < 0.15, "unanchored label")
    # Stop only at a clear space. Do not use the expected text or its length.
    end = 1
    for a, b in pairwise(hits):
        gap = b[0] - a[1]
        if gap > height:
            break
        # The rotated Arial subset places W and I 0.2905 pt apart on this page.
        # Keep the ordinary bound for every other transition.
        pair = (b[2] + a[2]) if left else (a[2] + b[2])
        require(
            abs(gap) < 0.15 or (pair == "WI" and abs(gap - 0.2905) < 0.001),
            "ambiguous label gap",
        )
        end += 1
    word = hits[:end]
    if left:
        word.reverse()
    return "".join(t[2] for t in word), {t[3] for t in word}


def _decode_printed(geometry, view, anchors):
    # No names, segment groups or board memberships in this step. The original
    # coordinates register the sheet and locate the text windows.
    convert, sy, _ = paper._fit(*geometry)
    tx, ty = convert((0, 0))
    sx = convert((1, 0))[0] - tx

    def lattice(point):
        x, y = point
        p = round((x - tx) / sx / 0.635), round((y - ty) / sy / 0.635)
        q = tuple(Decimal("0.635") * n for n in p)
        require(
            math.dist(convert(tuple(map(float, q))), point) < 0.12,
            "off-grid publication",
        )
        return q

    wires = [(lattice(a), lattice(b)) for a, b in geometry[1]]
    used = set()
    labels = []
    for position, left in anchors:
        word, hits = _read_word(
            view.chars, convert(tuple(map(float, position))), left, SIZE * sy
        )
        require(not hits & used, "shared signal glyph")
        used.update(hits)
        labels.append(Caption(position, left, word))
    return labels, wires, len(used)


def recover(rows, wires, points, physical):
    """Trace without the XML segment groups, pinrefs or board signal names."""
    require(
        0 < len(rows) <= 64 and 0 < len(points) <= 1000 and 0 < len(wires) <= 500,
        "offset inventory",
    )
    incident = defaultdict(set)
    for i, (a, b) in enumerate(wires):
        incident[a].add(i)
        incident[b].add(i)
    groups = defaultdict(set)
    visited = set()
    local_pins = {}
    ties = coincident = local_pairs = 0
    for row in rows:
        _, tip, tied = locate(row.position, row.left, wires)
        ties += int(tied)
        todo = [tip]
        vertices = set()
        edges = set()
        while todo:
            point = todo.pop()
            if point in vertices:
                continue
            vertices.add(point)
            for i in incident[point]:
                edges.add(i)
                todo.extend(wires[i])
        require(
            len(vertices) == len(edges) + 1 and not visited & edges,
            "cyclic or multiply labelled component",
        )
        visited.update(edges)
        # An unmodelled tee could touch from either side. A pass-through
        # crossing without an endpoint is not made into a graph edge.
        for i, (a, b) in enumerate(wires):
            probes = set(incident) | set(points.values()) if i in edges else vertices
            require(
                not any(
                    p != a and p != b and _distance_sq(p, a, b) == 0 for p in probes
                ),
                "interior endpoint or pin",
            )
        keys = {k for k, v in points.items() if v in vertices}
        require(keys and all(physical.get(k) for k in keys), "unmapped label component")
        require(row.position not in local_pins, "duplicate caption")
        local_pins[row.position] = keys
        coincident += len(keys) - len({points[k] for k in keys})
        addresses = [(k[0], pad) for k in keys for pad in physical[k]]
        require(
            len(set(addresses)) == len(addresses)
            and not any(group.intersection(addresses) for group in groups.values()),
            "reused contact",
        )
        groups[row.name].update(addresses)
        local_pairs += math.comb(len(addresses), 2)
    pairs = sum(math.comb(len(group), 2) for group in groups.values())
    return (
        local_pins,
        {addr: name for name, group in groups.items() for addr in group},
        {
            "nearest_ties": ties,
            "coincident_pins": coincident,
            "traced_wires": len(visited),
            "label_pairs": pairs,
            "remote_pairs": pairs - local_pairs,
        },
    )


def _audit(scheme, page, rows, devices, pads, observed=None):
    points, physical, _ = sheet.ports(scheme, page, devices)
    if observed is None:
        captions = list(rows.values())
        geometry = [
            (sheet.xy(w, "1"), sheet.xy(w, "2"))
            for w in page.findall("nets/net/segment/wire")
        ]
    else:
        captions, geometry = observed
    local, contacts, stats = recover(captions, geometry, points, physical)
    # Reveal segment and board identities only after the assignment is frozen.
    for seg, label in rows.items():
        refs = [
            tuple(p.attrib[k] for k in ("part", "gate", "pin"))
            for p in seg.findall("pinref")
        ]
        require(
            len(refs) == len(set(refs)) and local.get(label.position) == set(refs),
            "wrong local terminal set",
        )
    groups = Counter(c.name for c in rows.values())
    require(
        set(groups.values()) <= {2, 3}
        and contacts == {k: v for k, v in pads.items() if v in groups},
        "incomplete label coverage",
    )
    return {
        **stats,
        "offset_labels": len(rows),
        "left_labels": sum(c.left for c in rows.values()),
        "signals": len(groups),
        "three_way_signals": sum(v == 3 for v in groups.values()),
        "contact_pads": len(contacts),
    }


def witness(folder):
    import pdfplumber

    _, pdf = paper._inputs(folder, folder, NAME)
    _, source, board = next(
        blind.boards._frozen_inputs(folder, {NAME: blind.P378[NAME]})
    )
    summary = lands.audit(source, board)
    devices, pads, _ = blind.boards._inventory(source, board)
    require(
        summary["connected_pads"] == len(pads)
        and not any(
            blind.boards.compare_prediction(
                blind.boards.predict(source), devices, pads
            ).values()
        ),
        "inconsistent board",
    )
    scheme = sheet.ET.fromstring(source).find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    rows = _labels(page)
    anchors = sorted((row.position, row.left) for row in rows.values())
    with pdfplumber.open(io.BytesIO(pdf)) as book:
        view = book.pages[0]
        labels, wires, glyphs = _decode_printed(paper._lines(page, view), view, anchors)
    observation = _audit(scheme, page, rows, devices, pads, (labels, wires))
    require(
        Counter(labels) == Counter(rows.values())
        and observation == _audit(scheme, page, rows, devices, pads),
        "unconfirmed printed signals",
    )
    return {
        **observation,
        "registered_wires": len(wires),
        "matched_glyphs": glyphs,
        "review_only": True,
    }


def replay(folder):
    witness(folder)
    _, source, board = next(
        blind.boards._frozen_inputs(folder, {NAME: blind.P378[NAME]})
    )
    trial = blind._lead_trial(source, board)
    require(
        sha(trial[0]) == DAMAGE[NAME] and trial[1] == source, "different offset trial"
    )
    return trial


def draw(space, page):
    from ezdxf.enums import TextEntityAlignment

    for row in _labels(page).values():
        text = space.add_text(
            row.name, dxfattribs={"layer": "NET", "height": SIZE * 0.82, "width": 0.81}
        )
        text.set_placement(
            row.center(),
            align=TextEntityAlignment.MIDDLE_RIGHT
            if row.left
            else TextEntityAlignment.MIDDLE_LEFT,
        )


def check_display(space, scheme, page, devices, pads):
    rows = _labels(page)
    expected = list(rows.values())
    captions = []

    def coordinate(p):
        return tuple(Decimal(str(round(v, 7))) for v in p[:2])

    items = space.query('*[layer=="NET"]')
    require(
        all(e.dxftype() in ("TEXT", "CIRCLE") for e in items),
        "unexpected network entity",
    )
    for text in items.query("TEXT"):
        d = text.dxf
        require(
            d.style.casefold() == "standard"
            and d.hasattr("align_point")
            and d.halign in (0, 2)
            and d.valign == 2
            and d.text_generation_flag == d.oblique == d.thickness == d.rotation == 0
            and tuple(d.extrusion) == (0, 0, 1)
            and abs(d.width - 0.81) < 1e-8
            and abs(d.height - SIZE * 0.82) < 1e-8,
            "different offset label style",
        )
        matches = [
            r
            for r in expected
            if d.text == r.name
            and (d.halign == 2) == r.left
            and math.dist(tuple(d.align_point), (*r.center(), 0)) < 1e-7
        ]
        require(len(matches) == 1, "different offset label position")
        expected.remove(matches[0])
        x, y, _ = d.align_point
        left = d.halign == 2
        captions.append(
            Caption(
                coordinate((x, y + (SIZE / 2 if left else -SIZE / 2))), left, d.text
            )
        )
    require(not expected, "missing offset label")
    geometry = [
        (coordinate(tuple(e.dxf.start)), coordinate(tuple(e.dxf.end)))
        for e in space.query('LINE[layer=="WIRE"]')
    ]
    _audit(scheme, page, rows, devices, pads, (captions, geometry))


def _check_notes(rows, annotations):
    from eagle_print_paths import SCALE

    used = set()
    for row in rows:
        x, y = row.center()
        x = (x - 131.5) * SCALE + 1191 / 2
        y = (y - 90) * SCALE + 842 / 2
        hits = []
        for i, (word, (a, b, c, d)) in enumerate(annotations):
            lo, hi = sorted((a, c))
            dx = (hi if row.left else lo) - x
            if abs((b + d) / 2 - y) > 1.8 or abs(dx) > 4.5:
                continue
            require(
                11 <= d - b <= 14
                and 1.5 <= dx * (1 if row.left else -1) <= 4.5
                and 6 <= hi - lo <= 6 * len(row.name) + 6,
                "changed annotation extent",
            )
            hits.append((i, word))
        require(
            len(hits) == 1 and hits[0][1] == row.name and hits[0][0] not in used,
            "different or ambiguous offset annotation",
        )
        used.add(hits[0][0])


def check_plot(schematic, proof, file):
    import eagle_print_paths as paths
    import pdfplumber

    require(proof["window"] == [-12, -12, 275, 192], "different plot window")
    page = sheet.ET.fromstring(schematic).find("drawing/schematic/sheets/sheet")
    with pdfplumber.open(file) as book:
        (view,) = book.pages
        records = [
            (a["contents"], a["data"]["Rect"])
            for a in view.annots
            if "SHX" in (a["title"] or "").upper() and a["contents"]
        ]
        _check_notes(_labels(page).values(), records)
        return paths.strokes(view)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(witness(parser.parse_args().folder), indent=2))
