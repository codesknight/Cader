"""Verify drawing records for paired local symbol marks, never terminal numbers."""

from collections import Counter, defaultdict

from .native_block_index import _one, _rows
from .terminal_device_source import _require
from .terminal_group_source import _MAX_RECORDS, SYMBOL_SIDE

_COMMON = {0, 5, 330, 100, 8, 6, 62, 370, 60, 67}
_COORDS = {10, 20, 30, 210, 220, 230}
_ALLOWED = {
    "POINT": _COMMON | _COORDS | {102, 39, 1001, 1000},
    "INSERT": _COMMON | _COORDS | {102, 2, 41, 42, 43, 50},
    "LINE": _COMMON | _COORDS | {11, 21, 31, 39},
    "ARC": _COMMON | _COORDS | {40, 50, 51},
    "CIRCLE": _COMMON | _COORDS | {40},
}
_BLOCK_CLASSES = {
    "BLOCK_RECORD": ["AcDbSymbolTableRecord", "AcDbBlockTableRecord"],
    "BLOCK": ["AcDbEntity", "AcDbBlockBegin"],
    "ENDBLK": ["AcDbEntity", "AcDbBlockEnd"],
}


def _entity(row, obj, *, labelled=False):
    """Additional checks beyond the model/group and obstacle scans."""
    d = obj.dxf
    kind = obj.dxftype()
    if labelled:
        # The labelled group verifier has already compared the entire
        # extension tail, including the point's literal side and device.
        _require(kind in ("POINT", "INSERT"))
        row = row[: next(i for i, (code, _) in enumerate(row) if code == 1001)]
    data = dict(row)
    _require(data.keys() <= _ALLOWED[kind])
    _require(int(_one(row, 62) if 62 in data else 256) == d.color)
    _require((_one(row, 6) if 6 in data else "BYLAYER") == d.linetype)
    _require(int(_one(row, 370) if 370 in data else -1) == d.lineweight)
    _require((_one(row, 8) if 8 in data else "0") == d.layer)
    _require(int(_one(row, 60) if 60 in data else 0) == 0)
    _require(int(_one(row, 67) if 67 in data else 0) == 0)
    classes = [value for code, value in row if code == 100]
    if kind == "POINT":
        _require(classes == ["AcDbEntity", "AcDbPoint"])
        if not labelled:
            _require(_one(row, 1001) == SYMBOL_SIDE and _one(row, 1000) in ("Left", "Right"))
            _require(row[-2:] == [(1001, SYMBOL_SIDE), (1000, _one(row, 1000))])
    elif kind == "INSERT":
        _require(classes == ["AcDbEntity", "AcDbBlockReference"])
    elif kind == "LINE":
        _require(classes == ["AcDbEntity", "AcDbLine"])
    elif kind == "CIRCLE":
        _require(classes == ["AcDbEntity", "AcDbCircle"])
        _require(float(_one(row, 40)) == d.radius)
    else:
        _require(classes == ["AcDbEntity", "AcDbCircle", "AcDbArc"])
        _require(float(_one(row, 50)) == d.start_angle and float(_one(row, 51)) == d.end_angle)


def verify_symbols(doc, path, observations):
    """Record and placement IDs are distinct. Verify optional reverse references as a set."""
    wanted = {}
    definitions = {}
    names = {}
    groups = {row["group"] for row in observations}
    for row in observations:
        ref = doc.entitydb[row["insert"]]
        wanted[row["insert"]] = ref
        for end in row["ends"]:
            wanted[end["point"]] = doc.entitydb[end["point"]]
        block = ref.block()
        record = block.block_record_handle
        if record not in definitions:
            definitions[record] = [
                block.block.dxf.handle,
                *(e.dxf.handle for e in block),
                block.endblk.dxf.handle,
            ]
            names[block.name.casefold()] = record
            wanted.update((e.dxf.handle, e) for e in block)
    _require(len(names) == len(definitions))
    seen = set()
    inserts = defaultdict(Counter)
    declared = {}
    order = defaultdict(list)
    current = section = table = None
    ended = False
    sections = set()
    for i, tags in enumerate(_rows(path)):
        _require(i < _MAX_RECORDS and not ended and tags[0][0] == 0)
        kind = tags[0][1]
        if kind == "SECTION":
            _require(section is None and tags[1][0] == 2 and tags[1][1] not in sections)
            section = tags[1][1]
            sections.add(section)
        elif kind == "ENDSEC":
            _require(current is None and table is None and section is not None and len(tags) == 1)
            section = None
        elif kind == "EOF":
            _require(section is None and len(tags) == 1)
            ended = True
        else:
            _require(section is not None)
        if section == "OBJECTS" and kind == "GROUP" and _one(tags, 5) in groups:
            _require(_one(tags, 100) == "AcDbGroup")
        if section not in ("TABLES", "BLOCKS", "ENTITIES"):
            continue
        values = dict(tags)
        h = values.get(5)
        if kind == "TABLE":
            _require(table is None and section == "TABLES")
            table = _one(tags, 5)
        elif kind == "ENDTAB":
            table = None
        if kind == "BLOCK":
            _require(current is None and section == "BLOCKS")
            current = _one(tags, 330)
        if current in definitions:
            order[current].append(h)
        if kind in _BLOCK_CLASSES and (h in definitions or current in definitions):
            _require([v for c, v in tags if c == 100] == _BLOCK_CLASSES[kind])
        if kind == "ENDBLK":
            current = None
        if kind in ("INSERT", "BLOCK_RECORD", "BLOCK"):
            name = _one(tags, 2)
            rec = names.get(name.casefold())
            if rec:
                _require(name == doc.entitydb[rec].dxf.name)
                if kind == "INSERT":
                    inserts[rec][_one(tags, 5)] += 1
                elif kind == "BLOCK":
                    _require(h == definitions[rec][0])
                else:
                    _require(h == rec and h not in declared)
                    _require(table == doc.block_records.head.dxf.handle)
                    _require((_one(tags, 340) if 340 in values else "0") == "0")
                    refs = [v for c, v in tags if c == 331]
                    meta = [v for c, v in tags if c == 102]
                    if refs or meta:
                        _require(meta == ["{BLKREFS", "}"] and refs)
                        start = tags.index((102, "{BLKREFS"))
                        _require(
                            tags[start + 1 : start + 1 + len(refs)] == [(331, v) for v in refs]
                        )
                        _require(tags[start + 1 + len(refs)] == (102, "}"))
                    declared[h] = Counter(refs)
        if h in wanted:
            _require(h not in seen)
            _entity(tags, wanted[h])
            seen.add(h)
    _require(ended)
    _require(
        seen == wanted.keys() and order == definitions and declared.keys() == definitions.keys()
    )
    for rec, refs in declared.items():
        # Writers may omit BLKREFS. A present list must account for each reference.
        _require(not refs or refs == inserts[rec])
