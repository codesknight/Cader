"""Post-reveal Robo-Badge label and upright note checks for offline DXF copies.

The optional writer uses only the schematic for text. It never imports words
from the release, invokes CAD or generates approval plans. The publication
is a second rendering by the same publisher, not independent circuit evidence.
"""

import argparse
import io
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import partial
from itertools import pairwise
from pathlib import Path

import eagle_centered as centered
import eagle_net_flags as flags
import eagle_p370 as display
import eagle_robo as robo
import walrus_sheet as sheet
from eagle_symbols import canonical, flat
from walrus_sheet import require, sha, xy

DC = "70942637abd81b14ddf3a7e878bf481ff8fdd2da76034abf49cb0e22909df03d"
GREY = (0.501960784,) * 3
# Measured on the pinned edition before this trial. The two R180 rows share
# one left edge. The wider second row ends at the original horizontal anchor.
BLOCK_WIDTH = 34.7
FLAG_LENGTH = 4.98  # nominal extent, checked against all 22 printed caps
SIZE = flags.SIZE
TOL = 0.15  # PDF points


def _anchor(label, segment, wires, blocked):
    """An inline text must be strictly interior. A flag needs one free tip."""
    point = xy(label)
    rotation = label.get("rot", "R0")
    require(
        point not in blocked
        and not len(label)
        and not label.text
        and set(label.attrib) <= {"x", "y", "size", "layer", "rot", "xref"}
        and label.get("size") == "1.27"
        and label.get("layer") == "95",
        "ambiguous or unsupported network label",
    )
    hits = [w for w in wires if sheet.contains(wires[w], point)]
    require(len(hits) == 1 and hits[0] in segment, "ambiguous label conductor")
    a, b = wires[hits[0]]
    require(a != b and a[1] == b[1], "expected horizontal label conductor")
    if "xref" not in label.attrib:
        require(rotation == "R0" and point not in (a, b), "not an inline label")
        return None
    require(
        label.get("xref") == "yes"
        and rotation in {"R0", "MR0", "R180"}
        and point in (a, b)
        and len(segment.findall("wire")) == 1,
        "unsupported flag",
    )
    far = b if a == point else a
    require((far[0] - point[0]) * flags.AXIS[rotation][0] < 0, "wrong flag direction")
    return rotation


def _groups(rows, inline):
    """Check membership, including the mixed PB3 leg, before drawing anything."""
    pa = {f"PA{i}" for i in range(8)}
    pb = {f"PB{i}" for i in range(4)}
    groups = defaultdict(list)
    for f in rows:
        groups[f.name].append(f.rotation)
    require(
        set(groups) == pa | {"PB3"}
        and groups["PB3"] == ["R180"]
        and Counter(n for n, _ in inline) == Counter(pb),
        "different mixed-label inventory",
    )
    for name in pa:
        expected = ["R0", "MR0"]
        if name in {"PA0", "PA3", "PA4", "PA5", "PA6"}:
            expected.append("R180")
        require(Counter(groups[name]) == Counter(expected), "different flag peers")


def labels(page):
    wires = {w: (xy(w, "1"), xy(w, "2")) for w in page.findall("nets/net/segment/wire")}
    blocked = {xy(j) for j in page.findall("nets/net/segment/junction")}
    rows, inline = [], []
    for name, net in sheet.index(page.findall("nets/net")).items():
        grouped = bool(net.findall("segment/label"))
        for group in net.findall("segment"):
            elements = group.findall("label")
            if not grouped:
                continue
            require(len(elements) == 1, "missing or multiple labels on segment")
            label = elements[0]
            rotation = _anchor(label, group, wires, blocked)
            blocked.add(xy(label))
            point = tuple(map(float, xy(label)))
            if rotation:
                rows.append(flags.Flag(name, point, rotation))
            else:
                inline.append((name, point))
    _groups(rows, inline)
    return rows, inline


@dataclass(frozen=True)
class Note:
    text: str
    position: tuple
    size: float
    rotation: str
    original: tuple


def _note_lines(obj):
    """Reconstruct upright baselines from the entire group including blank rows."""
    rotation = obj.get("rot", "R0")
    top = obj.get("align") == "top-left"
    require(
        set(obj.attrib) <= {"x", "y", "size", "layer", "rot", "align"}
        and obj.get("layer") in {"95", "97"}
        and obj.get("size") in {"1.27", "1.778"}
        and rotation in {"R0", "MR0", "R180"}
        and (obj.get("align") is None or (top and rotation == "R0"))
        and not len(obj)
        and obj.text,
        "unsupported note",
    )
    x, y = map(float, xy(obj))
    height = float(obj.get("size"))
    lines = obj.text.splitlines()
    require(
        rotation == "R0"
        or (
            obj.get("layer") == "97"
            and (
                (rotation == "MR0" and len(lines) == 1 and height == SIZE)
                or (rotation == "R180" and len(lines) == 2 and height == 1.778)
            )
        ),
        "unsupported rotated note group",
    )
    for ordinal, line in enumerate(lines):
        if not line.strip():
            continue
        down = rotation == "R180" or top
        dy = -(1 + ordinal * 1.5) if down else (len(lines) - 1 - ordinal) * 1.5
        pos = x - (BLOCK_WIDTH if rotation == "R180" else 0), y + dy * height
        # walrus_cad.text has already emitted these original TEXT records
        # when the optional flag callback runs. Identify each before moving it.
        old = height * (ordinal * 1.45 + (0.82 if top else 0))
        original = (x, y + old if rotation == "R180" else y - old)
        yield Note(line.strip(), pos, height, rotation, original)


def notes(page):
    plain = page.findall("plain/text")
    require(
        len(plain) == len(page.find("plain")) == 27
        and Counter(e.get("rot", "R0") for e in plain)
        == {"R0": 17, "MR0": 9, "R180": 1},
        "different note inventory",
    )
    rows = [line for item in plain for line in _note_lines(item)]
    require(
        len({n.position for n in rows}) == len(rows)
        and Counter(n.text for n in rows if n.rotation == "MR0")
        == Counter(["Arduino", *(f"D{i}" for i in range(8))]),
        "ambiguous or missing note",
    )
    return rows


def _columns(rows, inline, entries):
    """Column text belongs to its own horizontal row even when names repeat."""
    for f in rows:
        if f.rotation == "R180":
            continue
        rotation = f.rotation
        contacts = [
            q for q in entries if q.rotation == rotation and q.position[1] == f.tip[1]
        ]
        require(
            len(contacts) == 1
            and contacts[0].text == "D" + f.name[-1]
            and (f.tip[0] - contacts[0].position[0]) * flags.AXIS[rotation][0] > 0,
            "different port row",
        )
    captions = {"PB0": "D10", "PB1": "D9", "PB2": "D8", "PB3": "D11/RST"}
    for name, (x, y) in inline:
        seen = [q.text for q in entries if q.position[1] == y and q.position[0] < x]
        require(seen == [captions[name]], "different inline port row")


def _profile(page):
    flags_, inline = labels(page)
    entries = notes(page)
    _columns(flags_, inline, entries)
    return flags_, inline, entries


def _glyph(c):
    a, b, u, d, _, _ = c["matrix"]
    require(
        a == d == 0
        and b > 0 > u
        and c["y0"] < c["y1"]
        and len(c["text"]) == 1
        and c["fontname"].endswith("+TahomaStandard")
        and c["non_stroking_color"] == GREY,
        "unexpected published glyph",
    )


def _line(chars, point, left, used):
    """Read a contiguous run from its anchor, without an expected word or length."""
    x, y = point
    spans = []
    for i, c in enumerate(chars):
        if abs(c["matrix"][4] + y) > TOL:
            continue
        a, b = c["y0"] - x, c["y1"] - x
        lo, hi = (-b, -a) if left else (a, b)
        if hi <= 0:
            continue
        spans.append((lo, hi, i))
    spans.sort()
    require(spans and abs(spans[0][0]) <= TOL, "different published anchor")
    word = []
    end = 0
    for a, b, i in spans:
        if a - end > 1.0:
            break
        require(i not in used and abs(a - end) <= TOL, "discontinuous or reused glyph")
        _glyph(chars[i])
        word.append(chars[i]["text"])
        used.add(i)
        end = b
    return "".join(reversed(word) if left else word).strip(), end


def _flag_view(rows, view, convert, scale, used):
    lines = [
        [(view.height - y, -x) for x, y in q["pts"]]
        for q in view.lines
        if q["stroking_color"] == GREY and abs(q["linewidth"] - 0.78) < 0.001
    ]
    require(len(lines) == 5 * len(rows), "different arrow count")
    exclusive = set()
    available = set(range(len(lines)))
    lengths = []
    for flag in rows:
        length = flags._arrow(flag, lines, convert, scale, exclusive)
        require(abs(length - FLAG_LENGTH * scale) < 0.12, "different printed extent")
        lengths.append(length / scale)
        require(
            flags._glyphs(flag, view.chars, convert(flag.tip), scale, length, used)
            == flag.name,
            "published flag conflict",
        )
        # A shared side has two paths in this edition. Require both copies.
        for edge in flag.edges(length / scale):
            expected = tuple(map(convert, edge))
            hits = [
                j for j in available if robo.direct._error(expected, lines[j]) <= 0.12
            ]
            require(hits, "missing or reused flag edge")
            available.remove(min(hits))
    for i in used:
        _glyph(view.chars[i])
    require(not available and len(exclusive) == 3 * len(rows), "ambiguous outlines")
    return min(lengths), max(lengths)


def _caption_pair(inst, value):
    """Robo uses instance-space axes, including readable half turns."""
    name = inst.get("part")
    attrs = sheet.index(inst.findall("attribute"))
    rotation = inst.get("rot", "R0")
    require(
        inst.get("smashed") == "yes"
        and rotation in {"R0", "R90", "R180", "R270"}
        and set(attrs) == {"NAME", "VALUE"}
        and name
        and value,
        "unverified instance captions",
    )
    vertical = rotation in {"R90", "R270"}
    x, y = map(float, xy(inst))
    rows = []
    for field, word, side, alignment in (
        ("NAME", name, 1, "bottom-center"),
        ("VALUE", value, -1, "top-center"),
    ):
        item = attrs[field]
        dx, dy = (-side, 0) if vertical else (0, side)
        require(
            item.get("align") == alignment
            and item.get("layer") == ("95" if side == 1 else "96")
            and item.get("size") == "1.778"
            and item.get("rot", "R0") == ("R90" if vertical else "R0")
            and set(item.attrib) <= {"x", "y", "name", "layer", "align", "size", "rot"}
            and not len(item)
            and not item.text
            and _coord(xy(item)) == _coord((x + dx * SIZE, y + dy * SIZE)),
            "changed centered anchor or direction",
        )
        a, b = map(float, xy(item))
        if field == "VALUE":
            a, b = a + dx * 1.778, b + dy * 1.778
        rows.append(centered.Caption(word, a, b, vertical))
    return rows


def captions(scheme):
    parts = sheet.index(scheme.findall("parts/part"))
    rows = []
    for inst in scheme.findall("sheets/sheet/instances/instance"):
        if not any(e.get("align") for e in inst.findall("attribute")):
            continue
        name = inst.get("part")
        require(name in parts, "missing caption owner")
        rows.extend(_caption_pair(inst, parts[name].get("value")))
    require(
        len(rows) == len({(n.x, n.y) for n in rows}) == 24
        and sum(n.vertical for n in rows) == 14
        and {n.name for n in rows[::2]} == {f"R{i}" for i in range(1, 13)},
        "unexpected centered group",
    )
    return rows


def compare(scheme, view):
    page = scheme.find("sheets/sheet")
    rows, inline, entries = _profile(page)
    reference, printed = flags.paper._lines(page, view)
    convert, scale, residual = flags.paper._fit(reference, printed)
    used = set()
    shortest, longest = _flag_view(rows, view, convert, scale, used)
    flag_count = len(used)
    for name, point in inline:
        word, _ = _line(view.chars, convert(point), False, used)
        require(name == word, "different inline glyphs")
    before = len(used)
    ends = []
    for note in entries:
        observed, width = _line(
            view.chars, convert(note.position), note.rotation == "MR0", used
        )
        require(observed == note.text, "different note glyphs")
        if note.rotation == "R180":
            ends.append(width)
    require(
        len(ends) == 2 and abs(max(ends) - BLOCK_WIDTH * scale) <= TOL,
        "wrong group extent",
    )
    text_count = len(used)
    pairs = captions(scheme)
    for row in pairs:
        centered.read_word(row, view.chars, convert((row.x, row.y)), scale, False, used)
    for i in used:
        c = view.chars[i]
        require(c["non_stroking_color"] == GREY, "different publication colour")
    return {
        "registered_wires": len(reference),
        "max_wire_error_pt": round(residual, 6),
        "flag_groups": dict(sorted(Counter(f.name for f in rows).items())),
        "flags": len(rows),
        "flag_edges": 5 * len(rows),
        "flag_extent_mm": [round(v, 4) for v in (shortest, longest)],
        "flag_glyphs": flag_count,
        "inline": len(inline),
        "inline_glyphs": before - flag_count,
        "note_rows": dict(Counter(n.rotation for n in entries)),
        "note_glyphs": text_count - before,
        "centered_names": len(pairs) // 2,
        "centered_values": len(pairs) // 2,
        "vertical_pairs": sum(c.vertical for c in pairs[::2]),
        "centered_glyphs": len(used) - text_count,
        "distinct_glyphs": len(used),
        "same_publisher": True,
    }


def witness(folder):
    scheme = sheet.read(folder / (robo.NAME + ".sch"))
    pdf = sheet.read(folder / (robo.NAME + ".pdf"))
    require(
        (sha(scheme), sha(pdf)) == (robo.PAIR[0], robo.PDF),
        "wrong Robo-Badge publication",
    )
    import pdfplumber

    with pdfplumber.open(io.BytesIO(pdf)) as book:
        require(
            len(book.pages) == 4
            and book.pages[0].rotation == 0
            and (book.pages[0].width, book.pages[0].height) == (595, 842),
            "different publication format",
        )
        return compare(
            sheet.ET.fromstring(scheme).find("drawing/schematic"), book.pages[0]
        )


def _coord(point):
    return tuple(map(canonical, point))


def _record(text, position, height, halign=0, valign=0, rotation=0):
    return text, _coord(position), canonical(height), halign, valign, rotation


def _read_text(item):
    display._visible(item)
    d = item.dxf
    require(
        d.style.casefold() == "standard"
        and canonical(d.width) == 0.81
        and d.text_generation_flag == d.oblique == d.thickness == 0
        and d.halign in {0, 1, 2}
        and d.valign in {0, 2},
        "modified text style",
    )
    # The second point controls aligned TEXT. In the initial DXF the first
    # point must agree too. A native SHX readback needs its own offset check.
    point = flat(d.insert)
    if d.halign or d.valign:
        require(d.hasattr("align_point"), "missing alignment point")
        require(point == flat(d.align_point), "different initial insertion")
    return _record(d.text, point, d.height, d.halign, d.valign, d.rotation)


def _move_notes(space, entries):
    from ezdxf.enums import TextEntityAlignment as Align

    items = list(space.query('*[layer=="NOTES"]'))
    require(
        len(items) == len(entries) and all(t.dxftype() == "TEXT" for t in items),
        "different initial notes",
    )
    observed = {_read_text(t): t for t in items}
    pending = []
    for n in entries:
        expected = _record(
            n.text,
            n.original,
            n.size * 0.82,
            rotation=180 if n.rotation == "R180" else 0,
        )
        require(expected in observed, "missing or ambiguous original note")
        pending.append((observed.pop(expected), n))
    for item, n in pending:
        item.dxf.rotation = 0
        item.set_placement(
            n.position, align=Align.RIGHT if n.rotation == "MR0" else Align.LEFT
        )


def draw(space, page):
    """A walrus_cad.project flag_drawer restricted to this mixed page."""
    from ezdxf.enums import TextEntityAlignment as Align

    rows, inline, entries = _profile(page)
    require(not len(space.query('*[layer=="NET"]')), "reused network layer")
    _move_notes(space, entries)
    attrs = {"layer": "NET", "height": SIZE * 0.82, "width": 0.81}
    for flag in rows:
        item = space.add_text(flag.name, dxfattribs=attrs)
        side = Align.MIDDLE_LEFT if flag.rotation == "R0" else Align.MIDDLE_RIGHT
        item.set_placement(flag.at(SIZE), align=side)
        for a, b in flag.edges(FLAG_LENGTH):
            space.add_line(a, b, dxfattribs={"layer": "NET"})
    for name, point in inline:
        space.add_text(name, dxfattribs=attrs).set_placement(point, align=Align.LEFT)


def _visibility(doc):
    display.check_layers(doc)
    require("NOTES" in doc.layers, "missing note layer")
    layer = doc.layers.get("NOTES")
    require(
        not layer.is_off()
        and not layer.is_frozen()
        and layer.dxf.plot == 1
        and layer.dxf.color == 7
        and not layer.dxf.hasattr("true_color")
        and layer.transparency == 0,
        "hidden note layer",
    )


def _outlines(rows):
    """Compute the five segments in page coordinates independently of draw()."""
    edges = Counter()
    for f in rows:
        x, y = f.tip
        side = 1 if f.rotation == "R0" else -1
        a = x + side * SIZE
        b = x + side * FLAG_LENGTH
        corners = [
            f.tip,
            (a, y + SIZE),
            (b, y + SIZE),
            (b, y - SIZE),
            (a, y - SIZE),
            f.tip,
        ]
        for head, tail in pairwise(corners):
            edges[tuple(sorted((_coord(head), _coord(tail))))] += 1
    return edges


def check_display(doc, page):
    """Compare all NET and NOTES entities on a re-opened copy with source XML."""
    rows, inline, entries = _profile(page)
    _visibility(doc)
    expected = Counter()
    for f in rows:
        x, y = f.tip
        side = 1 if f.rotation == "R0" else -1
        expected[
            _record(f.name, (x + side * SIZE, y), SIZE * 0.82, 0 if side == 1 else 2, 2)
        ] += 1
    expected.update(_record(name, p, SIZE * 0.82) for name, p in inline)
    captions = Counter(
        _record(n.text, n.position, n.size * 0.82, 2 if n.rotation == "MR0" else 0)
        for n in entries
    )
    space = doc.modelspace()
    notes_seen = space.query('*[layer=="NOTES"]')
    require(
        all(t.dxftype() == "TEXT" for t in notes_seen)
        and Counter(map(_read_text, notes_seen)) == captions,
        "different upright notes",
    )
    texts, lines, marks = Counter(), Counter(), Counter()
    for item in space.query('*[layer=="NET"]'):
        d = item.dxf
        kind = item.dxftype()
        require(kind in {"TEXT", "LINE", "CIRCLE"}, "different network content")
        if kind == "TEXT":
            texts[_read_text(item)] += 1
            continue
        require(
            d.thickness == 0 and d.linetype.casefold() == "bylayer",
            "different network style",
        )
        if kind == "LINE":
            lines[tuple(sorted((flat(d.start), flat(d.end))))] += 1
        else:
            require(canonical(d.radius) == 0.4, "different marker radius")
            marks[flat(d.center)] += 1
    require(texts == expected, "different network text or anchor")
    require(lines == _outlines(rows), "different flag outline")
    require(
        marks
        == Counter(_coord(xy(m)) for m in page.findall("nets/net/segment/junction")),
        "different marker multiplicity",
    )
    return {
        "flags": len(rows),
        "outline_lines": lines.total(),
        "inline": len(inline),
        "note_rows": captions.total(),
        "junctions": marks.total(),
    }


def _move_pairs(space, rows):
    """Replace only uniquely identified, pre-existing NAME and VALUE placements."""
    from ezdxf.enums import TextEntityAlignment as Align

    current = defaultdict(list)
    for t in space.query('TEXT[layer=="REF"]'):
        current[_read_text(t)].append(t)
    pending = []
    for i, c in enumerate(rows):
        x, y = c.x, c.y
        if i % 2:
            # Locate the generic top-center approximation only to identify
            # the existing TEXT. Its guessed width never sets the new anchor.
            dx = -len(c.name) * 1.778 * 0.82 * 0.73 / 2
            dy = 1.778 * (1 - 0.82)
            x, y = (x - dy, y + dx) if c.vertical else (x + dx, y + dy)
        key = _record(c.name, (x, y), 1.778 * 0.82, rotation=90 if c.vertical else 0)
        require(len(current[key]) == 1, "missing or ambiguous source caption")
        pending.append((current.pop(key)[0], c))
    for item, c in pending:
        item.set_placement((c.x, c.y), align=Align.CENTER)


def _draw_with_pairs(space, page, *, pairs):
    draw(space, page)
    _move_pairs(space, pairs)


def settings(schematic):
    """Opt-in options for walrus_cad.project. Do not combine with center_names."""
    scheme = sheet.ET.fromstring(schematic).find("drawing/schematic")
    return {
        "supply_review": True,
        "flag_drawer": partial(_draw_with_pairs, pairs=captions(scheme)),
    }


def check_pairs(doc, scheme):
    """Initial DXF only. Native insertion offsets require separate SHX evidence."""
    space = doc.modelspace()
    layer = doc.layers.get("REF")
    require(
        not layer.is_off()
        and not layer.is_frozen()
        and layer.dxf.plot == 1
        and layer.dxf.color == 2
        and layer.transparency == 0
        and not layer.dxf.hasattr("true_color"),
        "hidden REF layer",
    )
    rows = captions(scheme)
    centered.validate(space, rows[::2], native=False)
    matches = [
        item for item in space.query('TEXT[layer=="REF"]') if item.dxf.halign == 1
    ]
    expected = Counter(
        _record(r.name, (r.x, r.y), 1.778 * 0.82, 1, 0, 90 if r.vertical else 0)
        for r in rows
    )
    require(
        Counter(map(_read_text, matches)) == expected,
        "different centered captions",
    )
    return len(matches)


def _trial(folder):
    """Pin the single-marker DC example. Do not select a substitute on refusal."""
    raw, board = (sheet.read(folder / (robo.NAME + e)) for e in (".sch", ".brd"))
    require((sha(raw), sha(board)) == robo.PAIR, "different board or schematic")
    devices, pads, _ = robo.blind.boards._inventory(raw, board)
    contacts = robo.blind.contacts
    snap = sheet.inspect_sheet(raw, devices, pads)
    crosses = list(contacts.crosses.bare_crosses(snap))
    target = [arms for j, arms in crosses if snap[2][j][0] == "DC"]
    require(len(crosses) == 3 and len(target) == 1, "different DC cross")
    options = contacts.multi._shortfalls(raw, devices, pads)
    changes = contacts.multi._injection([{"arms": target[0]}], options)
    require(changes and len(changes) == 4, "unsupported injury")
    damaged = sheet.patch(raw, changes)
    require(sha(damaged) == DC, "different controlled damage")
    evidence = robo.review(damaged, board)
    require(
        evidence["case"] == "two_right_angle_leaves"
        and evidence["baseline"] == "refused"
        and evidence["subsets"]["complete"] == [15]
        and evidence["conditional_sha256"] == sha(raw)
        and evidence["inverse"],
        "different conditional review",
    )
    return damaged, raw, devices, pads


def check_copy(doc, raw, devices, pads, handles):
    scheme = sheet.ET.fromstring(raw).find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    result = check_display(doc, page)
    proof, wires, _, points = sheet.inspect_sheet(raw, devices, pads)
    require(
        not any(xy(m) in points for m in page.findall("nets/net/segment/label")),
        "label coincides with pin",
    )
    conductors = doc.modelspace().query('*[layer=="WIRE"]')
    require(
        len(handles) == len(set(handles)) == len(wires) == len(conductors)
        and {i.dxf.handle for i in conductors} == set(handles),
        "different wire inventory",
    )
    for key, (a, b) in zip(handles, wires, strict=True):
        entity = doc.entitydb[key]
        require(
            entity.dxftype() == "LINE"
            and flat(entity.dxf.start) == _coord(a)
            and flat(entity.dxf.end) == _coord(b),
            "different conductor endpoints",
        )
    return result | {
        "centered_texts": check_pairs(doc, scheme),
        "wires": len(wires),
        "matched_pairs": proof["matched_pairs"],
        "missing_pairs": len(proof["missing"]),
    }


def measure(folder, output, *, copies=False):
    """Compare the frozen publication. Optionally generate two offline DXFs."""
    require(not output.exists(), "output already exists")
    report = {
        "review_only": True,
        "post_reveal": True,
        "source_sha256": robo.PAIR[0],
        "publication_sha256": robo.PDF,
        "publication": witness(folder),
        "write_authorized": False,
        "native_checked": False,
        "full_drawing_verified": False,
    }
    output.mkdir(parents=True, exist_ok=False)
    if copies:
        import ezdxf
        import walrus_cad as cad

        damaged, original, devices, pads = _trial(folder)
        report["damaged_sha256"] = DC
        previous = None
        for stage, raw in (("before", damaged), ("clean", original)):
            path = output / (stage + ".dxf")
            handles = cad.project(
                raw, devices, pads, path, drawing_name="ROBO OFFLINE", **settings(raw)
            )
            require(previous is None or previous == handles, "different wire order")
            previous = handles
            report[stage] = check_copy(
                ezdxf.readfile(path), raw, devices, pads, handles
            )
    (output / "labels.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--copies", action="store_true", help="also project and reread the DC copies"
    )
    args = parser.parse_args()
    print(json.dumps(measure(args.public, args.output, copies=args.copies), indent=2))
