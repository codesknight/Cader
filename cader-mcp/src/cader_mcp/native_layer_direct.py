"""Additional checks for the complete, direct plot-style dictionary profile.

An X mirror is eligible only on a checked model INSERT with its own single
attribute and terminator. This is an observation about the received stream,
not a declaration of the source block, glyphs, or drawing completeness.
"""

from . import native_snapshot_bytes as wire
from .native_dimstyle import _SECTIONS, _one, _require

_COMMON = (0, 5, 330, 100, 8)
_INSERT = (*_COMMON, 100, 66, 2, 10, 20, 30)
_ATTRIB = (*_COMMON, 100, 10, 20, 30, 40, 1, 100, 280, 2, 70, 280)
_LAYERS = {"0", "Defpoints", "WIRE", "PINS", "DEVICE", "REF", "NET", "NOTES"}
_MODEL_LAYERS = {
    "LINE": ("WIRE", "NET", "NOTES"),
    "TEXT": ("REF", "NET", "NOTES"),
    "CIRCLE": ("NET",),
}
_ID = "AcDbDs::ID"
_FIELDS = (
    ("AcDbDs::TreatedAsObjectDataSchema", "AcDbDs::TreatedAsObjectData", 1),
    ("AcDbDs::LegacySchema", "AcDbDs::Legacy", 1),
    ("AcDbDs::IndexedPropertySchema", "AcDs:Indexable", 1),
    ("AcDbDs::HandleAttributeSchema", "AcDbDs::HandleAttribute", 7),
)


def _thumbnail(data, model_layout):
    # The structural pass intentionally drops this section's payloads. Bind
    # the original typed rows, including opaque chunk framing, before use.
    rows = []
    active = False
    for i, row in enumerate(wire.checked_rows(data, None)):
        if not i:
            _require(row.count((9, "$INSUNITS")) == 1)
            unit = row.index((9, "$INSUNITS")) + 1
            _require(row[unit : unit + 1] == [(70, 4)])
            _require(unit + 1 == len(row) or row[unit + 1][0] == 9)
        if row[:2] == [(0, "SECTION"), (2, "ACDSDATA")]:
            active = True
        elif row[0] == (0, "ENDSEC"):
            active = False
        elif active:
            _require(len(rows) < 6)
            rows.append(row)
    _require(len(rows) == 6)
    schema = [
        (0, "ACDSSCHEMA"),
        (90, 0),
        (1, "AcDb_Thumbnail_Schema"),
        (2, _ID),
        (280, 10),
        (91, 8),
        (2, "Thumbnail_Data"),
        (280, 15),
        (91, 0),
    ]
    for i, (name, field, kind) in enumerate(_FIELDS, 1):
        schema.extend(
            [
                (101, "ACDSRECORD"),
                (95, 0) if i <= 2 else (1, _ID),
                (90, i),
                (2, field),
                (280, kind),
                (282 if i == 4 else 291, 1),
            ]
        )
        description = [
            (0, "ACDSSCHEMA"),
            (90, i),
            (1, name),
            (2, field),
            (280, kind),
            (91, int(i == 4)),
        ]
        if i == 4:
            description.append((284, 1))
        _require(rows[i] == description)
    _require(rows[0] == schema)
    record = rows[5]
    _require(
        record[:7]
        == [
            (0, "ACDSRECORD"),
            (90, 0),
            (2, _ID),
            (280, 10),
            (320, model_layout),
            (2, "Thumbnail_Data"),
            (280, 15),
        ]
    )
    _require(len(record) >= 9 and record[7][0] == 94)
    size = record[7][1]
    _require(0 < size <= 1 << 20 and len(record) == 8 + (size + 126) // 127)
    for i, (code, chunk) in enumerate(record[8:]):
        _require(code == 310 and len(chunk) == min(127, size - i * 127))


def _codes(row):
    return tuple(k for k, _ in row)


def _attachment(rows, parent):
    attr, end = next(rows, None), next(rows, None)
    _require(attr and end and _codes(attr) == _ATTRIB and _codes(end) == _COMMON)
    for row, kind, layer in ((attr, "ATTRIB", "REF"), (end, "SEQEND", "DEVICE")):
        _require(row[0] == (0, kind))
        _require(row[2:5] == [(330, parent), (100, "AcDbEntity"), (8, layer)])
    _require(attr[5] == (100, "AcDbText") and attr[8][1] == 0 and attr[9][1] > 0)
    _require(attr[10][1] and attr[11:13] == [(100, "AcDbAttribute"), (280, 0)])
    tag = attr[13][1]
    _require(0 < len(tag) <= 255 and tag.isprintable() and not any(c.isspace() for c in tag))
    _require(attr[14:] == [(70, 1), (280, 0)])


def mirrors(data, sections, direct, layouts, records, links, names):
    """Only return identities whose complete chain was checked in this stream."""
    _require(tuple(sections) == _SECTIONS and names == _LAYERS)
    _require(layouts.keys() == set(direct.values()))
    model, paper = layouts[direct["Model"]], layouts[direct["Layout1"]]
    _require(records[model] == ("*Model_Space", "model_space"))
    _require(records[paper] == ("*Paper_Space", "paper_space"))
    _thumbnail(data, direct["Model"])
    for row in sections["BLOCKS"]:
        kind = row[0][1]
        owner = _one(row, 330)
        if kind in ("BLOCK", "ENDBLK"):
            marker = [(67, 1)] if owner == paper else []
            _require([p for p in row if p[0] in (67, 410)] == marker)
            if kind == "BLOCK":
                _require(_one(row, 70) == 0 and _one(row, 1) == "")
                _require(all(_one(row, k) == 0 for k in (10, 20, 30)))
        else:
            _require(owner not in (model, paper))
            _require(kind in ("LINE", "LWPOLYLINE", "SOLID", "CIRCLE", "POINT", "TEXT"))
            _require(_one(row, 8) in (("PINS", "NOTES") if kind == "TEXT" else ("0",)))
            _require(not any(k in (67, 410) for k, _ in row))

    rows = iter(sections["ENTITIES"])
    references, result = set(), set()
    for row in rows:
        _require(_one(row, 330) == model and not any(k in (67, 410) for k, _ in row))
        if row[0] != (0, "INSERT"):
            _require(_one(row, 8) in _MODEL_LAYERS.get(row[0][1], ()))
            continue
        _require(_codes(row) in (_INSERT, (*_INSERT, 41), (*_INSERT, 50), (*_INSERT, 41, 50)))
        _require(
            row[3:7] == [(100, "AcDbEntity"), (8, "DEVICE"), (100, "AcDbBlockReference"), (66, 1)]
        )
        key = row[1][1]
        _require(key in links and key not in references and len(references) < 512)
        _require(records[links[key]] == (row[7][1], "block_definition"))
        _require(row[10][1] == 0)
        references.add(key)
        if len(row) > 11 and row[11][0] == 41:
            _require(row[11][1] == -1)
            result.add(key)
        if row[-1][0] == 50:
            _require(row[-1][1] in (0, 90, 180, 270))
        _attachment(rows, key)
    _require(references and references == links.keys())
    return result
