"""Check non-empty group labels and reciprocal orthogonal placements locally."""

from collections import Counter
from decimal import Decimal
from fractions import Fraction
from math import isfinite

from .native_block_index import _one, _rows
from .terminal_device_source import _require
from .terminal_group_conflicts import _strings
from .terminal_group_fills import _layer
from .terminal_group_source import _MAX_RECORDS, DEVICE, SYMBOL_SIDE, TITLE, _registered_steps
from .terminal_group_symbol_source import _entity
from .terminal_group_text import _verify_display


def _reciprocal(a, b, s, x):
    """Round once per operation in each input representation. No distance tolerance."""
    if not (a > b and x > 0 and s > 0 and a - s * x == b):
        return False
    for convert in (Fraction, lambda v: Fraction(str(v))):
        top, bottom, scale, local = map(convert, (a, b, s, x))
        if not (
            float(top - scale * local) == b
            and float((top - bottom) / scale) == x
            and float((top - bottom) / local) == s
            and float(bottom + scale * local) == a
        ):
            return False
    return True


def _placement(ref, left, right, line):
    d = ref.dxf
    p, q = left.dxf.location, right.dxf.location
    v = line.dxf.start
    if not (
        d.xscale == d.yscale == d.zscale > 0
        and d.rotation == 270
        and tuple(d.extrusion) == (0, 0, 1)
        and not d.insert.z
        and tuple(p) == tuple(d.insert)
        and p.x == q.x
        and not q.z
        and tuple(line.dxf.end) == (0, 0, 0)
        and not v.y
        and not v.z
        and _reciprocal(p.y, q.y, d.xscale, v.x)
    ):
        return False
    actual = ref.matrix44()
    return tuple(actual.transform(v)) == tuple(q) and tuple(
        actual.transform(line.dxf.end)
    ) == tuple(p)


def common_axis(doc, ref, points, pairs):
    """Require an already observed definition with the same oriented, shared line."""
    record = ref.block().block_record_handle
    if Counter(e.dxftype() for e in ref.block()) != {"LINE": 3, "ARC": 2}:
        return
    if any(e.dxf.layer != "0" for e in ref.block()):
        return
    shared = None
    for row in pairs:
        prior = doc.entitydb[row["insert"]]
        if prior.block().block_record_handle != record:
            continue
        a, b = row["ends"]
        h = a["block_line"]
        if (
            b["block_line"] != h
            or (shared and shared != h)
            or (a["block_side"], b["block_side"]) != ("end", "start")
            or prior.dxf.xscale != ref.dxf.xscale
            or not _placement(
                prior, doc.entitydb[a["point"]], doc.entitydb[b["point"]], doc.entitydb[h]
            )
        ):
            return
        shared = h
    if shared and _placement(ref, *points, doc.entitydb[shared]):
        return shared


def _canonical(row):
    # Do not silently accept an altered ASCII value that rounds to the same float.
    for code, value in row:
        if code in {10, 20, 30, 11, 21, 31, 41, 42, 43, 50, 210, 220, 230}:
            _require(isfinite(float(value)) and Decimal(str(value)) == Decimal(str(float(value))))


def verify_labels(doc, path, entries, pairs):
    """The model/group scan already checked owners and geometry. Bind all literals here."""
    wanted = {}
    coordinates = set()
    groups = {item["group"] for _, item in entries}
    titles = {item["title"]: doc.entitydb[item["title"]] for _, item in entries}
    _verify_display(doc, path, titles, grouped=True)
    names = set()
    blocks = set()
    for north, item in entries:
        text = titles[item["title"]].dxf.text
        folded = text.casefold()
        _require(folded not in names)
        names.add(folded)
        wanted[item["insert"]] = {DEVICE: text}
        wanted[item["title"]] = {DEVICE: text, TITLE: text}
        for end, side in ((item["upper"], "Left"), (item["lower"], "Right")):
            wanted[end["point"]] = {DEVICE: text, SYMBOL_SIDE: side}
        coordinates.update((item["upper"]["line"], north["line"], item["block_line"]))
        blocks.add(item["block_line"])
    for prior in pairs:
        if prior["ends"][0]["block_line"] in blocks:
            coordinates.add(prior["insert"])
            coordinates.update(end["point"] for end in prior["ends"])
    seen = set()
    layers = {doc.entitydb[h].dxf.layer.casefold() for h in wanted}
    checked = set()
    occurrences = Counter()
    registered = Counter()
    section = None
    for index, row in enumerate(_rows(path)):
        _require(index < _MAX_RECORDS)
        kind = row[0][1]
        if kind == "SECTION":
            section = row[1][1]
        elif kind == "ENDSEC":
            section = None
        elif section == "TABLES" and kind == "APPID":
            registered[_one(row, 2).casefold()] += 1
        elif (
            section == "TABLES" and kind == "LAYER" and (name := _one(row, 2).casefold()) in layers
        ):
            _require(name not in checked)
            _layer(doc, row)
            checked.add(name)
        elif section == "OBJECTS" and kind == "GROUP" and (h := _one(row, 5)) in groups:
            _require(_one(row, 100) == "AcDbGroup" and not any(c >= 1000 for c, v in row))
            seen.add(h)
        elif section in ("ENTITIES", "BLOCKS"):
            h = dict(row).get(5)
            if h in coordinates or h in wanted:
                _canonical(row)
                seen.add(h)
            if section != "ENTITIES":
                continue
            if kind == "TEXT":
                occurrences["text", _one(row, 1).casefold()] += 1
            for i, (code, name) in enumerate(row):
                if code == 1001 and name in (DEVICE, TITLE):
                    _require(row[i + 1][0] == 1000)
                    occurrences[name, row[i + 1][1].casefold()] += 1
            if h in wanted:
                entity = doc.entitydb[h]
                _require(_strings(row, entity) == wanted[h])
                if kind in ("INSERT", "POINT"):
                    _entity(row, entity, labelled=True)
    _require(checked == layers and seen == coordinates | groups | wanted.keys())
    _require(_registered_steps(doc, registered, path, {DEVICE, TITLE, SYMBOL_SIDE}))
    for name in names:
        _require(
            occurrences[DEVICE, name] == 4
            and occurrences[TITLE, name] == occurrences["text", name] == 1
        )
