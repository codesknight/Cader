"""Read a single unreferenced, unnamed block omitted by the DXF layout loader.

Use the source's original objects and physical order only in the in-memory
index. Never name a block, change a reference or serialize this projection.
"""

import re
from collections import Counter
from pathlib import Path

_ALLOWED = {"LINE", "CIRCLE", "ARC", "TEXT", "INSERT", "DIMENSION", "HATCH", "LWPOLYLINE"}
_HANDLE = re.compile("[0-9A-Fa-f]{1,16}")


def _require(condition):
    if not condition:
        raise ValueError("unverified unnamed block")


def _handle(value):
    _require(isinstance(value, str) and _HANDLE.fullmatch(value) and int(value, 16))
    return value


def _one(tags, code):
    values = [v for c, v in tags if c == code]
    _require(len(values) == 1)
    return values[0]


def _object_id(tags, code):
    if tags[0][1] == "SORTENTSTABLE":
        # Group 5 after AcDbSortentsTable is a redraw sort key, not a
        # definition. It can repeat, and zero sorts an entity last.
        markers = [i for i, pair in enumerate(tags) if pair == (100, "AcDbSortentsTable")]
        _require(len(markers) == 1)
        marker = markers[0]
        table = tags[marker + 1 :]
        _require(table and table[0][0] == 330 and len(table) % 2 == 1)
        for i in range(1, len(table), 2):
            _require(table[i][0] == 331 and table[i + 1][0] == 5)
            _handle(table[i][1])
            _require(_HANDLE.fullmatch(table[i + 1][1]))
        tags = tags[:marker]
    return _handle(_one(tags, code)).upper()


def _tags(path):
    from ezdxf.lldxf.tagger import ascii_tags_loader, binary_tags_loader

    _require(path.stat().st_size <= 64 << 20)
    with path.open("rb") as stream:
        if stream.read(22) == b"AutoCAD Binary DXF\r\n\x1a\x00":
            stream.seek(0)
            yield from binary_tags_loader(stream.read())
            return
    # Only ASCII structural markers and identifiers are compared.
    with path.open(encoding="utf-8-sig", errors="surrogateescape") as stream:
        yield from ascii_tags_loader(stream)
        _require(not stream.read().strip())


def _rows(path):
    row = []
    for code, value in _tags(path):
        if code == 0 and row:
            yield row
            row = []
        _require(len(row) < 65536)
        row.append((code, value))
    if row:
        yield row


def _scan(path):
    """Find the original record, both boundaries and every member, in order."""
    section = table = current = owner = None
    ended = False
    sections, ids, selected = set(), set(), []
    for row in _rows(path):
        _require(not ended and row[0][0] == 0)
        kind = row[0][1]
        data = dict(row)
        if kind == "SECTION":
            _require(section is None and len(row) >= 2 and row[1][0] == 2)
            section = row[1][1]
            _require(section not in sections)
            sections.add(section)
            continue
        if kind == "EOF":
            _require(section is None and len(row) == 1)
            ended = True
            continue
        _require(section is not None)
        if kind == "ENDSEC":
            _require(current is None and table is None and len(row) == 1)
            section = None
            continue
        if section in ("TABLES", "BLOCKS", "ENTITIES", "OBJECTS"):
            code = 105 if kind == "DIMSTYLE" else 5
            if code in data:
                key = _object_id(row, code)
                _require(key not in ids)
                ids.add(key)
        if kind == "TABLE":
            _require(section == "TABLES" and table is None)
            table = _one(row, 2)
        elif kind == "ENDTAB":
            _require(table is not None)
            table = None
        elif kind == "BLOCK_RECORD":
            _require(table == "BLOCK_RECORD")
            if not _one(row, 2).strip():
                _require(owner is None and data[2] == "" and _one(row, 340) == "0")
                owner = _handle(_one(row, 5))
                selected.append(row)
        elif kind == "BLOCK":
            _require(section == "BLOCKS" and current is None)
            current = _handle(_one(row, 330))
            if not _one(row, 2).strip():
                _require(len(selected) == 1 and current == owner and data[2] == "")
                _require(_one(row, 3) == "" and int(_one(row, 70)) == 0 and not data.get(1))
            else:
                _require(current != owner)
        elif kind == "ENDBLK":
            _require(current is not None and _one(row, 330) == current)
        elif section == "BLOCKS":
            _require(current is not None)
        if kind in ("INSERT", "DIMENSION"):
            _require(_one(row, 2).strip())
        if current is not None and current == owner:
            _require(len(selected) < 10003 and _one(row, 330) == owner)
            _require(kind in _ALLOWED | {"BLOCK", "ENDBLK"})
            _require(not int(data.get(67, 0)) and not int(data.get(66, 0)))
            selected.append(row)
        if kind == "ENDBLK":
            current = None
    _require(ended and {"TABLES", "BLOCKS", "ENTITIES"} <= sections)
    _require(len(selected) >= 4 and selected[-1][0][1] == "ENDBLK")
    return selected


def _blank_blocks(doc):
    return [b for b in doc.blocks if not b.name.strip()]


def _hidden_blank(doc):
    return any(e.dxftype() == "BLOCK" and not e.dxf.name.strip() for e in doc.entitydb.values())


def require_writable(doc):
    if _blank_blocks(doc) or _hidden_blank(doc):
        raise ValueError("unnamed block is index-only")


def summary(doc):
    blocks = _blank_blocks(doc)
    if not blocks:
        return None
    _require(len(blocks) == 1 and len(blocks[0]) > 0)
    return dict(
        scope="unnamed_definition",
        members=len(blocks[0]),
        types=dict(sorted(Counter(e.dxftype() for e in blocks[0]).items())),
        review_only=True,
        write_authorized=False,
        complete_database=False,
    )


def include_members(doc, path):
    """Retain the raw export. Reconnect only a uniquely proven empty layout."""
    blanks = _blank_blocks(doc)
    if not blanks:
        # A missing table row can hide the definition even from doc.blocks.
        _require(not _hidden_blank(doc))
        return False
    _require(len(blanks) == 1)
    block = blanks[0]
    _require(block.name == "" and not block.is_any_layout and not len(block))
    rows = _scan(Path(path))
    objects = []
    for row in rows:
        key = _handle(_one(row, 5))
        obj = doc.entitydb.get(key)
        _require(obj is not None and obj.is_alive and obj.dxf.handle == key)
        _require(obj.dxftype() == row[0][1] and obj.dxf.owner == _one(row, 330))
        objects.append(obj)
    record, start, *members, end = objects
    _require(record is block.block_record and record.dxf.owner == doc.block_records.head.dxf.handle)
    _require(start.dxf.name == "" and not start.is_xref and not start.is_xref_overlay)
    _require(start is not block.block and end is not block.endblk)
    # Synthetic boundaries and empty INSERT terminators are created by the
    # loader. No other unattached owner members may be silently discarded.
    expected = {obj.dxf.handle for obj in objects[1:]}
    ignored = {block.block.dxf.handle, block.endblk.dxf.handle}
    for obj in members:
        if obj.dxftype() == "DIMENSION":
            _require(obj.dxf.geometry in doc.blocks)
        if obj.dxftype() == "INSERT":
            _require(not obj.attribs and obj.dxf.name in doc.blocks)
            if obj.seqend is not None:
                ignored.add(obj.seqend.dxf.handle)
    actual = {
        obj.dxf.handle for obj in doc.entitydb.values() if obj.dxf.get("owner") == record.dxf.handle
    }
    _require(not expected & ignored and actual - ignored == expected)
    _require(not any(e.dxf.handle in expected for b in doc.blocks for e in b))
    record.set_block(start, end)
    for obj in members:
        record.entity_space.add(obj)
    _require(list(block) == members)
    return True
