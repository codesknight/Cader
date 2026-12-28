"""Validate paired EAGLE cross-reference labels on the P3.78 post-reveal set.

Use separate wire, arrow, glyph and board observations. A matching same-publisher
PDF is not an independent measurement. Never replace schematic text with it.
"""

import argparse
import io
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import eagle_blind as blind
import eagle_published as paper
import walrus_sheet as sheet
from walrus_sheet import require, sha

WIFI = "WiFi-Bee/WiFi-Bee_v10"
LAN = "LAN-Bee/LAN-Bee_v10"
LAN12 = "LAN-Bee/LAN-Bee_v12"
EXAMPLES = {"p380-22": WIFI}
DAMAGE = {
    WIFI: "4a343d5077d9343aea10c47d900558e6ca2d67c1352f601e463fcf3ea98a8ea8",
    LAN: "c35668296a8cbc00359e8cd86ef0c1b56a98e48f3557a9fccdec2b5f1716f5d2",
    LAN12: "e9b13411ffbd9946c09cc0901f1b93889dc616768cd4d86652beee0219548e43",
}
SIZE = 1.27
AXIS = {"R0": (1, 0), "MR0": (-1, 0), "R180": (-1, 0), "R270": (0, -1)}


@dataclass(frozen=True)
class Flag:
    name: str
    tip: tuple[float, float]
    rotation: str

    def at(self, along, across=0):
        x, y = self.tip
        u, v = AXIS[self.rotation]
        return x + u * along - v * across, y + v * along + u * across

    def edges(self, length):
        a, b = self.at(SIZE, SIZE), self.at(SIZE, -SIZE)
        c, d = self.at(length, SIZE), self.at(length, -SIZE)
        return [(self.tip, a), (a, c), (c, d), (d, b), (b, self.tip)]


def flags(page):
    ends = Counter(
        sheet.xy(w, i) for w in page.findall("nets/net/segment/wire") for i in "12"
    )
    marks = {sheet.xy(j) for j in page.findall("nets/net/segment/junction")}
    seen = set()
    rows = []
    pairs = set()
    for net in page.findall("nets/net"):
        name = net.get("name")
        group = []
        for segment in net.findall("segment"):
            labels = segment.findall("label")
            if not labels:
                continue
            require(len(labels) == 1, "ambiguous labels on segment")
            label = labels[0]
            rotation = label.get("rot", "R0")
            tip = sheet.xy(label)
            require(
                rotation in AXIS
                and label.get("xref") == "yes"
                and label.get("size") == "1.27"
                and label.get("layer") == "95"
                and not len(label)
                and set(label.attrib) <= {"x", "y", "rot", "size", "layer", "xref"}
                and re.fullmatch("[A-Z][A-Z_0-9]{1,11}", name or "")
                and ends[tip] == 1
                and tip not in seen
                and tip not in marks,
                "unsupported or ambiguous cross-reference",
            )
            seen.add(tip)
            peers = [
                sheet.xy(w, b)
                for w in segment.findall("wire")
                for a, b in ("12", "21")
                if sheet.xy(w, a) == tip
            ]
            require(len(peers) == 1, "different segment at label")
            dx, dy = (a - b for a, b in zip(peers[0], tip, strict=True))
            u, v = AXIS[rotation]
            require(dx * v == dy * u and dx * u + dy * v < 0, "wrong flag direction")
            group.append(Flag(name, tuple(map(float, tip)), rotation))
        if group:
            require(len(group) == 2 and name not in pairs, "unpaired cross-reference")
            pairs.add(name)
            rows.extend(group)
    require(rows, "no flag pairs")
    return rows


def _arrow(flag, lines, convert, scale, used):
    # The closing edge sets an independent extent. Adjacent rows may share
    # their sides, but never the diagonal arrowheads or the end cap.
    u, v = AXIS[flag.rotation]
    x, y = convert(flag.tip)

    def along(p):
        return (p[0] - x) * u + (p[1] - y) * v

    def across(p):
        return (p[1] - y) * u - (p[0] - x) * v

    caps = [
        (i, (along(a) + along(b)) / 2)
        for i, (a, b) in enumerate(lines)
        if abs(along(a) - along(b)) < 0.12
        and 2 * SIZE * scale < along(a) < 10 * SIZE * scale
        and max(
            abs(q - r)
            for q, r in zip(
                sorted((across(a), across(b))),
                (-SIZE * scale, SIZE * scale),
                strict=True,
            )
        )
        < 0.12
    ]
    require(len(caps) == 1, "ambiguous flag end")
    index, length = caps[0]
    for j, edge in enumerate(flag.edges(length / scale)):
        a, b = map(convert, edge)
        hits = [
            i
            for i, (p, q) in enumerate(lines)
            if min(
                max(math.dist(a, p), math.dist(b, q)),
                max(math.dist(b, p), math.dist(a, q)),
            )
            <= 0.12
        ]
        if j in (1, 3):
            require(hits, "open flag")
        else:
            require(
                len(hits) == 1 and hits[0] not in used and (j != 2 or hits[0] == index),
                "ambiguous arrowhead",
            )
            used.add(hits[0])
    return length


def _glyphs(flag, chars, anchor, scale, length, used):
    x, y = anchor
    vertical = flag.rotation == "R270"
    sign = 1 if flag.rotation == "R0" else -1
    height = SIZE * scale
    spans = []
    for i, c in enumerate(chars):
        if vertical:
            a, b = -c["x1"] - y, -c["x0"] - y
            offset = x - (c["y0"] + c["y1"]) / 2
        else:
            a, b = c["y0"] - x, c["y1"] - x
            offset = -(c["x0"] + c["x1"]) / 2 - y
        if abs(offset) > height or not 0 < (a + b) * sign / 2 < length:
            continue
        p, q, r, s, tx, ty = c["matrix"]
        direction = (
            (p < 0 and s < 0 and q == r == 0)
            if vertical
            else (p == s == 0 and q > 0 > r)
        )
        origin = x - ty if vertical else -tx - y
        require(
            direction
            and i not in used
            and abs(origin + height / 2) < 0.15
            and a < b
            and len(c["text"]) == 1
            and min(a * sign, b * sign) > 0
            and max(a * sign, b * sign) < length,
            "unexpected flag glyph",
        )
        used.add(i)
        spans.append((a, b, c["text"]))
    spans.sort()
    require(
        spans
        and abs((spans[0][0] if sign == 1 else -spans[-1][1]) - height) < 0.15
        and all(abs(a[1] - b[0]) < 0.15 for a, b in pairwise(spans)),
        "displaced or incomplete flag word",
    )
    return "".join(g[2] for g in spans)


def compare(page, view):
    reference, physical = paper._lines(page, view)
    convert, scale, _ = paper._fit(reference, physical)
    lines = [
        [(view.height - y, -x) for x, y in obj["pts"]]
        for obj in view.lines
        if isinstance(obj["stroking_color"], tuple)
        and len(set(obj["stroking_color"])) == 1
    ]
    rows = flags(page)
    used_lines, used_chars = set(), set()
    for flag in rows:
        length = _arrow(flag, lines, convert, scale, used_lines)
        observed = _glyphs(
            flag, view.chars, convert(flag.tip), scale, length, used_chars
        )
        require(observed == flag.name, "published label conflict")
    return {
        "registered_wires": len(reference),
        "label_pairs": len(rows) // 2,
        "matched_flags": len(rows),
        "vertical_labels": sum(f.rotation == "R270" for f in rows),
        "mirrored_inputs": sum(f.rotation == "MR0" for f in rows),
        "matched_glyphs": len(used_chars),
        "review_only": True,
    }


def witness(folder, name):
    import pdfplumber

    page, pdf = paper._inputs(folder, folder, name)
    with pdfplumber.open(io.BytesIO(pdf)) as book:
        return compare(page, book.pages[0])


def replay(folder, key):
    name = EXAMPLES[key]
    witness(folder, name)
    _, source, board = next(
        blind.boards._frozen_inputs(folder, {name: blind.P378[name]})
    )
    trial = blind._lead_trial(source, board)
    require(sha(trial[0]) == DAMAGE[name], "different flag trial")
    return trial


def draw(space, page):
    """Use the schematic text and a centered anchor with clearance for SHX."""
    from ezdxf.enums import TextEntityAlignment

    for flag in flags(page):
        positive = flag.rotation == "R0"
        text = space.add_text(
            flag.name,
            dxfattribs={
                "layer": "NET",
                "width": 0.81,
                "height": SIZE * 0.82,
                "rotation": 90 if flag.rotation == "R270" else 0,
            },
        )
        text.set_placement(
            flag.at(SIZE),
            align=(
                TextEntityAlignment.MIDDLE_LEFT
                if positive
                else TextEntityAlignment.MIDDLE_RIGHT
            ),
        )
        for a, b in flag.edges(2 * SIZE + 0.96 * len(flag.name)):
            space.add_line(a, b, dxfattribs={"layer": "NET"})


def _point(v):
    require(v.z == 0, "unexpected label elevation")
    return round(v.x, 7), round(v.y, 7)


def check_flags(space, page):
    """Verify the reopened placement, including the side of the associated tip."""
    rows = flags(page)
    expected = Counter()
    for flag in rows:
        expected[
            flag.name, flag.at(SIZE), flag.rotation == "R270", flag.rotation != "R0"
        ] += 1
    entities = space.query('*[layer=="NET"]')
    require(
        all(e.dxftype() in ("TEXT", "CIRCLE", "LINE") for e in entities),
        "unexpected flag content",
    )
    texts = list(entities.query("TEXT"))
    require(len(texts) == len(rows), "different flag count")
    for e in texts:
        d = e.dxf
        require(
            d.style.casefold() == "standard"
            and d.hasattr("align_point")
            and d.halign in (0, 2)
            and d.valign == 2
            and d.rotation in (0, 90)
            and d.text_generation_flag == d.oblique == d.thickness == 0
            and abs(d.width - 0.81) < 1e-8
            and abs(d.height - SIZE * 0.82) < 1e-8,
            "altered label style or orientation",
        )
        matches = [
            k
            for k in expected
            if k[0] == d.text
            and math.dist(_point(d.align_point), k[1]) < 1e-7
            and k[2:] == (d.rotation == 90, d.halign == 2)
        ]
        require(
            len(matches) == 1 and expected.pop(matches[0]) == 1,
            "different label anchor",
        )
    outlines = Counter()
    for e in entities.query("LINE"):
        d = e.dxf
        require(
            d.thickness == 0 and d.linetype.casefold() == "bylayer",
            "modified label outline",
        )
        outlines[tuple(sorted((_point(d.start), _point(d.end))))] += 1
    edges = Counter(
        tuple(sorted(tuple(round(c, 7) for c in p) for p in pair))
        for flag in rows
        for pair in flag.edges(2 * SIZE + 0.96 * len(flag.name))
    )
    require(outlines == edges, "different flag outline")


def _check_annotations(rows, annotations, size):
    width, height = size
    require(size == (1191, 842), "unexpected flag plot size")
    scale = min(width / 287, height / 204)
    used = set()
    for flag in rows:
        x, y = flag.at(SIZE)
        x = (x - 131.5) * scale + width / 2
        y = (y - 90) * scale + height / 2
        vertical = flag.rotation == "R270"
        positive = flag.rotation == "R0"
        hits = []
        for i, (word, (a, b, c, d)) in enumerate(annotations):
            lo, hi, mid, thickness = (
                (b - y, d - y, (a + c) / 2 - x, abs(c - a))
                if vertical
                else (a - x, c - x, (b + d) / 2 - y, abs(d - b))
            )
            lo, hi = sorted((lo, hi))
            if abs(mid) > 1.4 or abs(lo if positive else hi) > 4.5:
                continue
            require(
                6 <= thickness <= 14
                and (lo + hi > 0) == positive
                and 5 < hi - lo <= scale * (SIZE + 0.96 * len(flag.name)) + 6,
                "displaced printed flag",
            )
            hits.append((i, word))
        require(
            len(hits) == 1 and hits[0][0] not in used and hits[0][1] == flag.name,
            "missing or competing printed label",
        )
        used.add(hits[0][0])


def check_plot(schematic, proof, file):
    import pdfplumber

    require(proof["window"] == [-12, -12, 275, 192], "unexpected flag window")
    page = sheet.ET.fromstring(schematic).find("drawing/schematic/sheets/sheet")
    with pdfplumber.open(file) as book:
        (view,) = book.pages
        records = [
            (a["contents"], a["data"]["Rect"])
            for a in view.annots
            if "SHX" in (a["title"] or "").upper() and a["contents"]
        ]
        _check_annotations(flags(page), records, (view.width, view.height))
        import eagle_print_paths as paths

        return paths.strokes(view)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps({name: witness(args.folder, name) for name in DAMAGE}, indent=2))
