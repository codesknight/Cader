"""Read-only DIMSTYLE dependencies in a caller-bound native DXFOUT snapshot.

Only declared 341..344 fields and named BLKREFS groups count. A definition
without a reverse link may still be used. The digest binds the supplied
bytes, not their producer. Never load a prefix as a document or resolve
an unreadable INSERT from a style, a layout, or another reference.
"""

from collections import Counter
from hashlib import sha256 as _digest
from math import isfinite

from . import native_truncation as raw
from .native_block_graph import HANDLE
from .native_block_index import _object_id, _one
from .native_dim_arrows import CODES

_LIMIT = 16 << 20
_EOF = b"\0\0EOF\0"
_SECTIONS = (*raw._SECTIONS, "OBJECTS", "ACDSDATA")
_SCOPE = {
    "review_only": True,
    "source_authenticated": False,
    "write_authorized": False,
    "retry": False,
    "source_btr_state_verified": False,
    "target_block_verified": False,
    "complete_database": False,
    "engineering_verified": False,
}


def _require(test):
    if not test:
        raise ValueError("unverified style dependencies")


def _handle(value):
    _require(isinstance(value, str) and HANDLE.fullmatch(value) and not value.startswith("0"))
    return value


def _name(row):
    value = _one(row, 2)
    _require(value == value.strip() and len(value) <= 255)
    return value


def _sections(data, incomplete):
    """Retain only bounded native records. Never synthesize ENDSEC or EOF."""
    sections, identities = {}, {}
    section = None
    ended = False
    size = 0
    for i, row in enumerate(raw._rows(data)):
        size += len(row)
        _require(i < 50000 and size <= 500000 and not ended and row[0][0] == 0)
        kind = row[0][1]
        if kind == "SECTION":
            _require(section is None and row[1] == (2, _SECTIONS[len(sections)]))
            section = row[1][1]
            sections[section] = []
            if section == "HEADER":
                _require(row[2:4] == [(9, "$ACADVER"), (1, "AC1032")])
                _require(row.count((9, "$ACADVER")) == 1)
            elif section == "ACDSDATA":
                _require(row[2:] == [(70, 2), (71, 8)])
            else:
                _require(len(row) == 2)
        elif kind == "ENDSEC":
            _require(section and len(row) == 1)
            section = None
        elif kind == "EOF":
            _require(section is None and len(row) == 1)
            ended = True
        else:
            _require(section and section != "HEADER")
            if section == "CLASSES":
                _require(kind == "CLASS")
                continue
            if section == "ACDSDATA":
                _require(kind in ("ACDSSCHEMA", "ACDSRECORD"))
                continue
            _require(kind != "CLASS")
            _require((section == "TABLES") == (kind in raw._TABLES or kind in ("TABLE", "ENDTAB")))
            if kind in ("BLOCK", "ENDBLK"):
                _require(section == "BLOCKS")
            if kind in ("LAYOUT", "SORTENTSTABLE"):
                _require(section == "OBJECTS")
            if kind == "INSERT":
                _require(section in ("BLOCKS", "ENTITIES"))
            if kind != "ENDTAB":
                code = 105 if kind == "DIMSTYLE" else 5
                key = _object_id(row, code)
                # SORTENTSTABLE has extra group 5 redraw keys after its
                # subclass. _object_id checks their framing separately.
                _require(
                    key not in identities and _handle(key) == next(v for k, v in row if k == code)
                )
                identities[key] = kind
            sections[section].append(row)
    if incomplete:
        _require(not ended and section == "ENTITIES")
    else:
        _require(ended and "OBJECTS" in sections)
    return sections, identities


def _tables(rows):
    tables = {}
    current = None
    for row in rows:
        kind = row[0][1]
        if kind == "TABLE":
            name = _name(row)
            _require(not current and name in raw._TABLES and name not in tables)
            current = name
            tables[name] = [row]
        elif kind == "ENDTAB":
            _require(current and len(row) == 1)
            current = None
        else:
            _require(current and kind == current)
            tables[current].append(row)
    _require(not current)
    for table in ("STYLE", "DIMSTYLE", "BLOCK_RECORD"):
        head, *entries = tables[table]
        _require(
            head[:5]
            == [(0, "TABLE"), (2, table), (5, _one(head, 5)), (330, "0"), (100, "AcDbSymbolTable")]
        )
        # In this native format the count excludes the two initial space records.
        _require(head[5] == (70, len(entries) - (2 if table == "BLOCK_RECORD" else 0)))
        if table == "DIMSTYLE":
            _require(head[6:8] == [(100, "AcDbDimStyleTable"), (71, len(head) - 8)])
            styles = {_one(r, 105) for r in entries}
            links = {v for k, v in head[8:] if k == 340}
            _require(styles and len(links) == len(head) - 8 and links <= styles)
        else:
            _require(len(head) == 6)
    return tables


def _payload(row, owner, cls, group=None):
    """Strip one known pre-owner group and bound opaque XDATA to its suffix."""
    key = 105 if row[0][1] == "DIMSTYLE" else 5
    _require(row[1][0] == key)
    i = 2
    if row[i][0] == 102:
        _require(group and row[i][1] == group)
        end = row.index((102, "}"), i + 1)
        tags = row[i + 1 : end]
        if group == "{ACAD_XDICTIONARY":
            _require(len(tags) == 1 and tags[0][0] == 360 and _handle(tags[0][1]))
        else:
            _require(tags and all(k == 330 and _handle(v) for k, v in tags))
        i = end + 1
    _require(row[i : i + 3] == [(330, owner), (100, "AcDbSymbolTableRecord"), (100, cls)])
    content = row[i + 3 :]
    _require(content[0][0] == 2)
    for j, (code, _) in enumerate(content):
        if code >= 1000:
            _require(code == 1001 and all(k >= 1000 for k, _ in content[j:]))
            return content[:j]
    return content


def _styles(tables):
    text, *fonts = tables["STYLE"]
    font_ids = set()
    for r in fonts:
        _payload(r, _one(text, 5), "AcDbTextStyleTableRecord")
        _require(_name(r))
        font_ids.add(_one(r, 5))
    head, *styles = tables["DIMSTYLE"]
    names, edges = set(), []
    for row in styles:
        name = _name(row).casefold()
        _require(name and name not in names)
        names.add(name)
        body = _payload(row, _one(head, 5), "AcDbDimStyleTableRecord", "{ACAD_REACTORS")
        _require(body[1][0] == 70)
        marker = body.index((340, _one(body, 340)))
        # Keep legacy name-only arrows, extension groups, and duplicate
        # pointer codes out of this interpretation.
        values = [k for k, _ in body[1:marker]]
        _require(len(values) == len(set(values)))
        _require(all(40 <= k < 300 and k not in (100, 102, 105) for k in values))
        _require(body[marker][1] in font_ids)
        tail = body[marker + 1 :]
        _require([k for k, _ in tail] == sorted({k for k, _ in tail if k in CODES}))
        edges.extend((k, _handle(v)) for k, v in tail)
    return len(names), edges


def _records(tables):
    head, *entries = tables["BLOCK_RECORD"]
    records, layouts, links, names = {}, {}, {}, set()
    for r in entries:
        key = _one(r, 5)
        name = _name(r)
        _require(name.casefold() not in names)
        names.add(name.casefold())
        body = _payload(r, _one(head, 5), "AcDbBlockTableRecord", "{ACAD_XDICTIONARY")
        layout = _one(body, 340)
        _require(body[1] == (340, layout))
        kind = raw._owner_kind({2: name, 340: layout})
        records[key] = (name, kind)
        if kind != "block_definition":
            _require(_handle(layout) not in layouts)
            layouts[layout] = key
        elif not name:
            # One empty-name record occurs in historical native exports.
            # Preserve it in the denominator, never invent a searchable name.
            _require(not any(k == 360 for k, _ in r))
        i = 2
        while body[i][0] == 310:
            i += 1
        if body[i] == (102, "{BLKREFS"):
            _require(name and kind == "block_definition")
            stop = body.index((102, "}"), i + 1)
            _require(stop > i + 1)
            for code, ref in body[i + 1 : stop]:
                _require(code == 331 and _handle(ref) not in links)
                links[ref] = key
            i = stop + 1
        _require([k for k, _ in body[i:]] == [70, 280, 281])
    _require(sum(k == "model_space" for _, k in records.values()) == 1 and len(layouts) >= 2)
    return records, layouts, links


def _owner(row):
    # Reactor handles and HATCH boundary pointers are not owners.
    _require(row[1][0] == 5)
    marker = next(i for i, p in enumerate(row) if p[0] == 100)
    _require(row[marker] == (100, "AcDbEntity") and row[marker - 1][0] == 330)
    groups = row[2 : marker - 1]
    if groups:
        _require(groups[0] in ((102, "{ACAD_REACTORS"), (102, "{ACAD_XDICTIONARY")))
        code = 330 if groups[0][1] == "{ACAD_REACTORS" else 360
        _require(len(groups) >= 3 and groups[-1] == (102, "}"))
        _require(all(c == code and _handle(v) for c, v in groups[1:-1]))
    return _handle(row[marker - 1][1])


def _ordinary_member(row):
    # Closed set of direct drawable members. No proxies, child records,
    # recursive INSERTs, or geometry claims for a style target.
    markers = {
        "LINE": "AcDbLine",
        "LWPOLYLINE": "AcDbPolyline",
        "CIRCLE": "AcDbCircle",
        "SOLID": "AcDbTrace",
    }
    kind = row[0][1]
    marker = markers[kind]
    _require([v for k, v in row if k == 100] == ["AcDbEntity", marker])
    body = row[row.index((100, marker)) + 1 :]
    # A bare subclass header or a short vertex list is insufficient even
    # for this local declaration check. No shape or rendering is inferred.
    if kind == "LWPOLYLINE":
        count = _one(body, 90)
        coords = [(k, v) for k, v in body if k in (10, 20)]
        _require(2 <= count <= len(coords) // 2 and [k for k, _ in coords] == [10, 20] * count)
        _require(all(isfinite(v) for _, v in coords))
    else:
        points = {"LINE": 2, "CIRCLE": 1, "SOLID": 4}[kind]
        _require(all(isfinite(_one(body, k + i)) for i in range(points) for k in (10, 20)))
        if kind == "CIRCLE":
            radius = _one(body, 40)
            _require(isfinite(radius) and radius > 0)


def _geometry(sections, records, layouts, links, targets, incomplete):
    begun, members, inserts = set(), Counter(), set()
    spaces = set(layouts.values())
    current = None
    for section in ("BLOCKS", "ENTITIES"):
        rows = sections[section]
        for i, r in enumerate(rows):
            typ = r[0][1]
            owner = _owner(r)
            if typ in ("BLOCK", "ENDBLK", "INSERT") or current in targets:
                start = r.index((100, "AcDbEntity"))
                _require(all(k != 330 for k, _ in r[start:]))
            if typ == "BLOCK":
                _require(not current and owner in records and owner not in begun)
                current = owner
                begun.add(current)
                _require([v for k, v in r if k == 100] == ["AcDbEntity", "AcDbBlockBegin"])
                begin = r.index((100, "AcDbBlockBegin"))
                _require(
                    _name(r) == _one(r, 3) == records[owner][0] and r[begin + 1] == (2, _name(r))
                )
                if owner in targets:
                    _require(
                        _one(r, 70) == 0
                        and _name(r)
                        and not _one(r, 1)
                        and not _name(r).startswith("*")
                    )
            elif typ == "ENDBLK":
                _require(current and owner == current)
                _require([v for k, v in r if k == 100] == ["AcDbEntity", "AcDbBlockEnd"])
                current = None
            else:
                if section == "BLOCKS":
                    _require(current and owner == current)
                    if current in targets:
                        _ordinary_member(r)
                    members[current] += 1
                elif typ not in ("ATTRIB", "SEQEND", "VERTEX"):
                    _require(owner in spaces)
                if typ == "INSERT":
                    _require([v for k, v in r if k == 100] == ["AcDbEntity", "AcDbBlockReference"])
                    key = _one(r, 5)
                    if incomplete and section == "ENTITIES" and i == len(rows) - 1:
                        _require(
                            tuple(k for k, _ in r) == raw._TAIL
                            and records[owner][1] == "model_space"
                        )
                        _require(
                            key not in links
                            and _one(r, 8)
                            in {_name(t) for t in sections["TABLES"] if t[0][1] == "LAYER"}
                        )
                    else:
                        ref = r[r.index((100, "AcDbBlockReference")) + 1 :]
                        _require(_name(r) and _name(r) == _name(ref) == records[links[key]][0])
                        _one(ref, 10)
                        _one(ref, 20)
                        inserts.add(key)
        _require(current is None)
    _require(begun == records.keys() and targets <= members.keys())
    if incomplete:
        _require(sections["ENTITIES"][-1][0] == (0, "INSERT"))
    else:
        _require(inserts == links.keys())
        actual = {}
        for r in sections["OBJECTS"]:
            if r[0][1] == "LAYOUT":
                _require(r.count((100, "AcDbLayout")) == 1)
                start = r.index((100, "AcDbLayout"))
                actual[_one(r, 5)] = _one(r[start:], 330)
        _require(actual == layouts)


def _count(data, incomplete):
    sections, identities = _sections(data, incomplete)
    tables = _tables(sections["TABLES"])
    styles, edges = _styles(tables)
    records, layouts, links = _records(tables)
    definitions = records.keys() - set(layouts.values())
    targets = {v for _, v in edges}
    _require(targets <= definitions)
    _require(layouts.keys().isdisjoint(links))
    _require(all(identities.get(h, "INSERT") == "INSERT" for h in links))
    _require(all(identities.get(h, "LAYOUT") == "LAYOUT" for h in layouts))
    _geometry(sections, records, layouts, links, targets, incomplete)
    zero = definitions - set(links.values())
    counts = Counter(code for code, _ in edges)
    return {
        **_SCOPE,
        "status": "counted",
        "scope": "tables_blocks",
        "incomplete": incomplete,
        "block_records": len(records),
        "nonlayout_records": len(definitions),
        "named_reverse": len(links),
        "dimstyles": styles,
        **{f"dimstyle_{code}": counts[code] for code in CODES},
        "dimstyle_targets": len(targets),
        "zero_reverse_nonlayouts": len(zero),
        "dimstyle_zero_reverse": len(zero & targets),
        "zero_reverse_without_observed_dimstyle": len(zero - targets),
    }


def inspect(dxf: bytes, *, sha256: str) -> dict:
    """Count declared dependencies in bound binary bytes. No file or native operations."""
    try:
        _require(type(dxf) is bytes and 0 < len(dxf) <= _LIMIT)
        _require(type(sha256) is str and _digest(dxf).hexdigest() == sha256)
        _require(dxf.startswith(b"AutoCAD Binary DXF\r\n\x1a\x00"))
        incomplete = dxf.endswith(raw._END)
        _require(incomplete or dxf.endswith(_EOF))
        return _count(dxf, incomplete)
    except Exception:  # noqa: BLE001 - decoder errors may include drawing content.
        return {**_SCOPE, "status": "refused"}
