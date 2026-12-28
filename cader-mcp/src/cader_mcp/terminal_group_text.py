"""Nearby model TEXT at grouped lead stops. No assignment of text to any wire."""

from collections import Counter, defaultdict
from math import hypot, ulp

from .native_block_index import _one, _rows
from .terminal_device_source import _require, _snapshot
from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_fills import _layer
from .terminal_group_source import _MAX_RECORDS

_MAX_COMPARISONS = 1_000_000
_PLACEMENT = {1, 7, 10, 20, 30, 11, 21, 31, 39, 40, 41, 50, 51, 71, 72, 210, 220, 230}
_TEXT_CODES = _PLACEMENT | {0, 5, 330, 100, 8, 62, 67, 60, 73}


def _anchor(text):
    # group_records already matched the original 10, optional 11, height,
    # rotation, horizontal/vertical justification, owner and literal value.
    d = text.dxf
    _require(d.halign in (0, 1, 2) and d.valign in (0, 1, 2, 3))
    point = d.align_point if d.halign or d.valign else d.insert
    _require(point is not None and tuple(point) == tuple(text.get_placement()[1]))
    _require(tuple(d.extrusion) == (0, 0, 1) and not point.z and d.height > _TOL)
    _require(all(ulp(v) <= _TOL for v in (*point, d.height)))
    return point


def _text_parts(row):
    # Loading can recover a value from the wrong subclass. DXF separates
    # insertion, rotation and horizontal alignment from vertical alignment.
    markers = [i for i, (c, _) in enumerate(row) if c == 100]
    _require([row[i][1] for i in markers] == ["AcDbEntity", "AcDbText", "AcDbText"])
    _, start, end = markers
    _require(not any(c in _PLACEMENT or c == 73 for c, _ in row[:start]))
    _require(all(c in _PLACEMENT for c, _ in row[start + 1 : end]))
    _require(all(c == 73 or c >= 1000 for c, _ in row[end + 1 :]))


def _text_record(row, text, *, grouped=False):
    """Check rendering flags omitted from the earlier terminal tag proof."""
    d = text.dxf
    codes = {c for c, _ in row}
    # A grouped terminal label carries a verified reactor and XDATA. Its
    # explicit width may be condensed. Never relax unmarked free TEXT.
    _require(codes <= (_TEXT_CODES | {102, 1001, 1000} if grouped else _TEXT_CODES))
    _require((_one(row, 7) if 7 in codes else "Standard") == d.style)
    _require((int(_one(row, 62)) if 62 in codes else 256) == d.color)
    _require((int(_one(row, 71)) if 71 in codes else 0) == d.text_generation_flag == 0)
    _require((float(_one(row, 41)) if 41 in codes else 1) == d.width)
    _require(0 < d.width <= 1 if grouped else d.width == 1)
    _require((float(_one(row, 51)) if 51 in codes else 0) == d.oblique == 0)


def _style(doc, row):
    name = _one(row, 2)
    obj = doc.styles.get(name)
    d = obj.dxf
    _require(_one(row, 5) == d.handle and doc.entitydb[d.handle] is obj)
    _require(_one(row, 330) == d.owner == doc.styles.head.dxf.handle)
    _require(
        [v for c, v in row if c == 100] == ["AcDbSymbolTableRecord", "AcDbTextStyleTableRecord"]
    )
    _require(name == d.name and int(_one(row, 70)) == d.flags == 0)
    _require(int(_one(row, 71)) == d.generation_flags == 0)
    _require(float(_one(row, 50)) == d.oblique == 0 and float(_one(row, 41)) == d.width == 1)
    _require(float(_one(row, 40)) == d.height >= 0 and ulp(d.height) <= _TOL)


def _verify_display(doc, path, selected, *, grouped=False):
    layers = {text.dxf.layer.casefold() for text in selected.values()}
    styles = {text.dxf.style.casefold() for text in selected.values()}
    seen_styles, seen_layers, seen_text = set(), set(), set()
    section = table = None
    quick = []
    for index, row in enumerate(_rows(path)):
        _require(index < _MAX_RECORDS)
        kind = row[0][1]
        if kind == "SECTION":
            section = row[1][1]
            if section == "HEADER":
                for i, pair in enumerate(row):
                    if pair == (9, "$QTEXTMODE"):
                        _require(row[i + 1][0] == 70)
                        _require(i + 2 == len(row) or row[i + 2][0] == 9)
                        quick.append(int(row[i + 1][1]))
        elif kind == "ENDSEC":
            section = None
        elif section == "TABLES":
            if kind == "TABLE":
                table = _one(row, 5)
                if table == doc.styles.head.dxf.handle:
                    _require(_one(row, 2) == "STYLE" and _one(row, 330) == "0")
            elif kind == "ENDTAB":
                table = None
            elif kind == "STYLE" and (name := _one(row, 2).casefold()) in styles:
                _require(table == doc.styles.head.dxf.handle and name not in seen_styles)
                _style(doc, row)
                seen_styles.add(name)
            elif kind == "LAYER" and (name := _one(row, 2).casefold()) in layers:
                _require(table == doc.layers.head.dxf.handle and name not in seen_layers)
                _layer(doc, row)
                seen_layers.add(name)
        elif section == "ENTITIES" and kind == "TEXT":
            h = _one(row, 5)
            if doc.entitydb[h].dxf.owner == doc.modelspace().block_record_handle:
                _text_parts(row)
            if h in selected:
                _require(h not in seen_text)
                _text_record(row, selected[h], grouped=grouped)
                seen_text.add(h)
    _require(quick == [0] and doc.header["$QTEXTMODE"] == 0)
    _require(seen_styles == styles and seen_layers == layers and seen_text == selected.keys())


def _direction(line, side, point, rotation):
    start, stop = line.dxf.start, line.dxf.end
    if side == "start":
        start, stop = stop, start
    if start.x == stop.x and rotation in (0, 180):
        if stop.y < start.y and point.y < stop.y - _TOL:
            return "down"
        if stop.y > start.y and point.y > stop.y + _TOL:
            return "up"
    if start.y == stop.y and rotation in (90, 270):
        if stop.x < start.x and point.x < stop.x - _TOL:
            return "left"
        if stop.x > start.x and point.x > stop.x + _TOL:
            return "right"


def _candidate(doc, step, anchors, members):
    line = doc.entitydb[step["line"]]
    side = step["far_end"]["side"]
    end = line.dxf.start if side == "start" else line.dxf.end
    # All TEXTs compete, including hidden or grouped records. A near tie can
    # veto a hit but tolerance cannot bring an anchor into the radius.
    nearby = [(t, p) for t, p in anchors if p.distance(end) <= 2 * t.dxf.height + _TOL]
    if len(nearby) != 1:
        return
    text, point = nearby[0]
    if point.distance(end) > 2 * text.dxf.height:
        return
    direction = _direction(line, side, point, text.dxf.rotation)
    return _plain(doc, line, text, members, direction)


def _plain(doc, line, text, members, direction):
    if (
        direction
        and text.dxf.layer.casefold() != line.dxf.layer.casefold()
        and _unmarked(doc, text, members)
    ):
        return text.dxf.handle, direction


def _unmarked(doc, text, members):
    d = text.dxf
    return not (
        d.handle in members
        or text.get_reactors()
        or text.has_extension_dict
        or text.xdata
        or not visible(doc, text)
        or not 1 <= d.color <= 256
        or d.thickness
        or d.insert.z
        or not 0 < len(d.text) <= 128
        or not d.text.isprintable()
        or d.text.strip() != d.text
        or text.plain_text() != d.text
        or any(k in d.text for k in ("\\", "%%", "%<"))
    )


def _observations(doc, stops, members, source_path, expected):
    model = doc.modelspace()
    texts = list(model.query("TEXT"))
    lines = list(model.query("LINE"))
    if len(stops) * (len(texts) + 2 * len(lines)) > _MAX_COMPARISONS:
        return
    anchors = [(text, _anchor(text)) for text in texts]
    occurrences = Counter(text.dxf.text for text in texts)
    claims = defaultdict(list)
    for step in stops:
        hit = _candidate(doc, step, anchors, members)
        if hit:
            h, direction = hit
            claims[h].append((step, direction))
    selected = {}
    for text, point in anchors:
        h = text.dxf.handle
        if h not in claims:
            continue
        # Keep shared anchors as shared. A hidden, unsupported, or unrelated
        # endpoint in the same disk prevents publishing a partial set.
        ends = {
            (line.dxf.handle, side)
            for line in lines
            for side, p in (("start", line.dxf.start), ("end", line.dxf.end))
            if hypot(point.x - p.x, point.y - p.y) <= 2 * text.dxf.height + _TOL
        }
        if ends == {(s["line"], s["far_end"]["side"]) for s, _ in claims[h]}:
            selected[h] = text
    if not selected:
        return
    _verify_display(doc, _snapshot(doc, source_path, expected), selected)
    for h, text in selected.items():
        d = text.dxf
        for step, direction in claims[h]:
            yield (
                step["far_end"],
                dict(
                    scope="group_text_anchor",
                    text=h,
                    anchor="align" if d.halign or d.valign else "insert",
                    line_direction=direction,
                    rotation=int(d.rotation),
                    literal_occurrences=occurrences[d.text],
                    wire_number_verified=False,
                    electrical_verified=False,
                    write_authorized=False,
                ),
            )


def observe_group_text(doc, entries, members, source_path, expected):
    """Withhold optional hints as a batch on missing raw or display evidence."""
    steps = [item["continuation"] for item in entries if "continuation" in item]
    stops = [s for s in steps if s.get("far_end", {}).get("kind") == "no_line"]
    if not stops:
        return
    try:
        hits = list(_observations(doc, stops, members, source_path, expected))
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
        return
    for end, hit in hits:
        end["nearby_text"] = hit
