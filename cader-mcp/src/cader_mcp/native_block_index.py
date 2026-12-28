"""Read a single unreferenced, unnamed block omitted by the DXF layout loader.

Use the source's original objects and physical order only in the in-memory
index. Keep the loader's SEQEND ownership normalization visible to reviewers.
Never name a block, change a reference or serialize this projection.
"""

import math
import re
from collections import Counter
from pathlib import Path

_ALLOWED = {"LINE", "CIRCLE", "ARC", "TEXT", "INSERT", "DIMENSION", "HATCH", "LWPOLYLINE", "POINT"}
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


def _flag(tags, code):
    values = [str(v).strip() for c, v in tags if c == code]
    _require(not values or values in (["0"], ["1"]))
    return values == ["1"]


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
            # Bound the full physical stream, including every subordinate row.
            _require(len(selected) < 10003 and not _flag(row, 67))
            _require(not _flag(row, 66) or kind == "INSERT")
            if kind not in {"ATTRIB", "SEQEND"}:
                _require(_one(row, 330) == owner)
            selected.append(row)
        if kind == "ENDBLK":
            current = None
    _require(ended and {"TABLES", "BLOCKS", "ENTITIES"} <= sections)
    _require(len(selected) >= 3 and selected[-1][0][1] == "ENDBLK")
    if len(selected) == 3:
        raise ValueError("unverified unnamed block without members")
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
    counts = [len(e.attribs) for e in blocks[0] if e.dxftype() == "INSERT" and e.attribs]
    result = dict(
        scope="unnamed_definition",
        members=len(blocks[0]),
        types=dict(sorted(Counter(e.dxftype() for e in blocks[0]).items())),
        review_only=True,
        write_authorized=False,
        complete_database=False,
    )
    if counts:
        result["linked"] = dict(
            inserts=len(counts),
            attributes=sum(counts),
            seqends=len(counts),
            seqend_owner="insert_in_source_block_record_on_load",
        )
    return result


def _object(doc, row, *, loaded_owner=None):
    key = _handle(_one(row, 5))
    obj = doc.entitydb.get(key)
    _require(obj is not None and obj.is_alive and obj.dxf.handle == key)
    _require(obj.dxftype() == row[0][1])
    _require(obj.dxf.owner == (loaded_owner or _one(row, 330)))
    return obj


def _point(obj, row):
    # The loader can synthesize default coordinates. Require actual XY tags.
    coords = [float(_one(row, c)) for c in (10, 20)]
    coords.append(float(_one(row, 30)) if 30 in dict(row) else 0.0)
    _require(all(map(math.isfinite, coords)) and tuple(coords) == tuple(obj.dxf.location))


def _linked(doc, rows, insert):
    """Prove one contiguous ATTRIB+ / SEQEND group. Never rewrite its owners."""
    target = insert.block()
    _require(target is not None and not target.block.dxf.flags & 12)
    _require(insert.dxf.row_count == insert.dxf.column_count == 1)
    _require(not insert.has_extension_dict)
    for attr in insert.attribs:
        row = next(rows, None)
        _require(row and row[0][1] == "ATTRIB" and _one(row, 330) == insert.dxf.handle)
        _require(_object(doc, row) is attr and _one(row, 2).strip())
        _require(not attr.has_embedded_mtext_entity and not attr.has_extension_dict)
    row = next(rows, None)
    _require(row and row[0][1] == "SEQEND" and _one(row, 330) == insert.dxf.handle)
    # Only the terminator changes owners on load. It must still be exactly the
    # original object linked to this INSERT, with the record as its loaded owner.
    _require(_object(doc, row, loaded_owner=insert.dxf.owner) is insert.seqend)


def _members(doc, physical):
    rows = iter(physical)
    for row in rows:
        kind = row[0][1]
        _require(kind in _ALLOWED)
        obj = _object(doc, row)
        if kind == "POINT":
            _point(obj, row)
        elif kind == "DIMENSION":
            _require(obj.dxf.geometry in doc.blocks)
        elif kind == "INSERT":
            _require(obj.dxf.name in doc.blocks and bool(obj.attribs) == _flag(row, 66))
            if obj.attribs:
                _linked(doc, rows, obj)
        yield obj


def _check_owners(doc, block, start, members, end):
    record = block.block_record_handle
    expected = {record: {obj.dxf.handle for obj in (start, *members, end)}}
    # Synthetic boundaries and empty INSERT terminators are created by the
    # loader. No other unattached owner members may be silently discarded.
    ignored = {block.block.dxf.handle, block.endblk.dxf.handle}
    for obj in members:
        if obj.dxftype() == "INSERT":
            expected[obj.dxf.handle] = {a.dxf.handle for a in obj.attribs}
            if obj.attribs:
                expected[record].add(obj.seqend.dxf.handle)
            elif obj.seqend is not None:
                ignored.add(obj.seqend.dxf.handle)
    actual = {owner: set() for owner in expected}
    for obj in doc.entitydb.values():
        owner = obj.dxf.get("owner")
        if owner in actual:
            actual[owner].add(obj.dxf.handle)
    actual[record] -= ignored
    _require(actual == expected)
    handles = set().union(*expected.values())
    _require(not handles & ignored)
    _require(not any(e.dxf.handle in handles for b in doc.blocks for e in b))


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
    table, begin, *physical, finish = _scan(Path(path))
    record, start, end = (_object(doc, row) for row in (table, begin, finish))
    _require(record is block.block_record and record.dxf.owner == doc.block_records.head.dxf.handle)
    _require(start.dxf.name == "" and not start.is_xref and not start.is_xref_overlay)
    _require(start is not block.block and end is not block.endblk)
    members = list(_members(doc, physical))
    _check_owners(doc, block, start, members, end)
    record.set_block(start, end)
    for obj in members:
        record.entity_space.add(obj)
    _require(list(block) == members)
    return True
