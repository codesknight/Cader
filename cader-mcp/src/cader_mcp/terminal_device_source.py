"""Check the original DXF records behind read-only device observations.

The layout loader can reparent a misplaced entity, including an ATTDEF, or
replace a SEQEND owner. Check the physical sequence and the anchor geometry
before relying on these loaded objects. Never open a drawing-supplied path.
"""

import hashlib
from collections import defaultdict, deque
from pathlib import Path

from .native_block_index import _one, _rows
from .terminal_geometry import norm

POINTER_APP = "VIA_WD_WNPTR"
DEVICE_FIELDS = frozenset({"TAG1", "TERM01", "TERM02", "X4TERM01", "X1TERM02"})


def _key(handle):
    return handle.upper().lstrip("0")


def _require(condition):
    if not condition:
        raise ValueError("unverified device evidence")


def _targets(doc, links, stems):
    """Map each object to its physical owner, section and enclosing table/block."""
    model = doc.modelspace().block_record_handle
    wanted = {}
    blocks = set()
    fields = defaultdict(set)

    def add(entity, owner, section, container=None):
        h = entity.dxf.handle
        _require(h and doc.entitydb.get(h) is entity)
        _require(entity.dxftype() == "SEQEND" or entity.dxf.owner == owner)
        key = _key(h)
        target = (entity, owner, section, container)
        _require(key and wanted.setdefault(key, target) == target and len(wanted) <= 100_000)

    def layout(record):
        if record.dxf.handle not in blocks:
            blocks.add(record.dxf.handle)
            table = doc.block_records.head.dxf.handle
            add(record, table, "TABLES", table)
            add(record.block, record.dxf.handle, "BLOCKS", record.block.dxf.handle)
            add(record.endblk, record.dxf.handle, "BLOCKS", record.block.dxf.handle)

    def member(h, owner=model):
        if owner == model:
            add(doc.entitydb[h], owner, "ENTITIES")
        else:
            add(doc.entitydb[h], owner, "BLOCKS", doc.entitydb[owner].block.dxf.handle)

    add(doc.block_records.head, "0", "TABLES")
    layout(doc.modelspace().block_record)
    if links:
        head = doc.appids.head
        add(head, "0", "TABLES")
        add(doc.appids.get(POINTER_APP), head.dxf.handle, "TABLES", head.dxf.handle)
    for link in links:
        member(link["line"])
        member(link["insert"])
        member(link["wire_insert"])
        # Both ports and both visible numbers are prerequisites even if only one
        # endpoint has an unambiguous wire reference.
        fields[link["insert"]].update(DEVICE_FIELDS)
        fields[link["wire_insert"]].add("WIRENO")
    for item in stems:
        for path in item["paths"]:
            if not path["device_clues"]:
                continue
            member(item["marker"])
            for h in path["lines"]:
                member(h)
            for clue in path["device_clues"]:
                owner = model
                for h in clue["path"]:
                    member(h, owner)
                    fields.setdefault(h, set())  # Include unlabeled parent placements.
                    owner = doc.entitydb[h].block().block_record_handle
                fields[clue["path"][-1]].add(norm(clue["tag"]))
                if clue["kind"] == "block_line_end":
                    member(clue["entity"], owner)
    definitions = defaultdict(set)
    for h, names in fields.items():
        ref = doc.entitydb[h]
        block = ref.block()
        layout(block.block_record)
        definitions[block.block_record_handle].update(names)
        _, _, section, container = wanted[_key(h)]
        for a in ref.attribs:
            if norm(a.dxf.tag) in names:
                add(a, h, section, container)
        if ref.attribs:
            add(ref.seqend, h, section, container)
    for handle, names in definitions.items():
        for entity in doc.entitydb[handle].entity_space:
            if entity.dxftype() == "ATTDEF" and norm(entity.dxf.tag) in names:
                member(entity.dxf.handle, handle)
    return wanted


def _geometry(row, obj, pointer, *, include_hidden=False):
    """All coordinates that affect a reported anchor must be unique and unchanged."""
    d = obj.dxf
    kind = obj.dxftype()
    codes = {k for k, _ in row}

    def get(code, default):
        return _one(row, code) if code in codes else default

    def point(code, expected, default=None):
        if default and not codes.intersection((code, code + 10, code + 20)):
            _require(tuple(expected) == default)
            return
        raw = float(_one(row, code)), float(_one(row, code + 10)), float(get(code + 20, 0))
        _require(raw == tuple(expected))

    if kind in ("TABLE", "APPID", "BLOCK_RECORD", "BLOCK", "INSERT", "LAYER"):
        _require(_one(row, 2) == d.name)
    if kind == "LAYER":
        _require(int(_one(row, 62)) == d.color > 0)
        _require(int(_one(row, 70)) == d.flags and not d.flags & 1)
        return
    if kind in ("TABLE", "APPID", "BLOCK_RECORD"):
        return
    _require(int(get(67, 0)) == 0 and get(8, "0") == d.layer)
    _require(int(get(60, 0)) == (d.invisible if include_hidden else 0))
    if kind == "BLOCK":
        _require(get(3, d.name) == d.name and int(_one(row, 70)) == d.flags)
        point(10, d.base_point)
        return
    if kind in ("SEQEND", "ENDBLK"):
        return
    point(210, d.extrusion, (0, 0, 1))
    if kind == "INSERT":
        point(10, d.insert)
        _require(int(get(66, 0)) == int(bool(obj.attribs)))
        _require(float(get(50, 0)) == d.rotation)
        _require(int(get(70, 1)) == d.column_count and int(get(71, 1)) == d.row_count)
        for code, scale in ((41, d.xscale), (42, d.yscale), (43, d.zscale)):
            _require(float(get(code, 1)) == scale)
    elif kind in ("ATTRIB", "ATTDEF", "TEXT"):
        _require(_one(row, 1) == d.text)
        if kind == "TEXT":
            _require(float(_one(row, 40)) == d.height and float(get(50, 0)) == d.rotation)
            _require(float(get(39, 0)) == d.thickness)
        else:
            _require(_one(row, 2) == d.tag and int(_one(row, 70)) == d.flags)
        _require(int(get(72, 0)) == d.halign)
        _require(int(get(73 if kind == "TEXT" else 74, 0)) == d.valign)
        point(10, d.insert)
        if d.align_point is not None:
            point(11, d.align_point)
        else:
            _require(not codes.intersection((11, 21, 31)))
    elif kind == "POINT":
        point(10, d.location)
        _require(float(get(39, 0)) == d.thickness)
    elif kind == "CIRCLE":
        point(10, d.center)
        _require(float(_one(row, 40)) == d.radius)
    elif kind == "LINE":
        point(10, d.start)
        point(11, d.end)
        _require(float(get(39, 0)) == d.thickness)
        if pointer:
            (begin,) = [i + 1 for i, t in enumerate(row) if t == (1001, POINTER_APP)]
            _require(row[begin : begin + 3] == [(1002, "{"), (1005, pointer), (1002, "}")])
            _require(len(row) == begin + 3 or row[begin + 3][0] == 1001)
    else:
        raise ValueError("unexpected device evidence")


def _scan(path, wanted, pointers, *, model_owner=None):
    section = container = None
    sequence = deque()
    seen = set()
    for row in _rows(path):
        kind = row[0][1]
        if sequence:
            expected, owner = sequence.popleft()
            _require(kind == expected.dxftype() and _one(row, 5) == expected.dxf.handle)
            _require(_one(row, 330) == owner)
        if kind == "SECTION":
            section = row[1][1]
        elif kind == "ENDSEC":
            _require(container is None)
            section = None
        if section not in ("TABLES", "BLOCKS", "ENTITIES", "OBJECTS"):
            continue
        if model_owner and section == "ENTITIES" and kind == "LINE":
            # Every model LINE must participate in the ambiguity check, even
            # when there is no pointer or the line is invisible.
            paper = int(_one(row, 67)) if any(c == 67 for c, _ in row) else 0
            if paper == 1:
                _require(_one(row, 330) != model_owner)
            else:
                _require(paper == 0 and _key(_one(row, 5)) in wanted)
        if kind == "BLOCK":
            _require(container is None and section == "BLOCKS")
            container = _one(row, 5)
        # Group 5 after the AcDbSortentsTable subclass is a redraw key.
        code = 105 if kind == "DIMSTYLE" else 5
        for tag, value in row:
            if kind == "SORTENTSTABLE" and (tag, value) == (100, "AcDbSortentsTable"):
                break
            if tag != code:
                continue
            key = _key(value)
            if key in wanted:
                obj, owner, expected_section, expected_container = wanted[key]
                _require(key not in seen and _one(row, code) == obj.dxf.handle)
                _require(kind == obj.dxftype() and _one(row, 330) == owner)
                _require(section == expected_section and container == expected_container)
                _geometry(row, obj, pointers.get(obj.dxf.handle), include_hidden=bool(model_owner))
                seen.add(key)
                if kind == "INSERT" and obj.attribs:
                    sequence.extend((a, obj.dxf.handle) for a in obj.attribs)
                    sequence.append((obj.seqend, obj.dxf.handle))
        if kind == "TABLE":
            _require(container is None and section == "TABLES")
            container = _one(row, 5)
        elif kind in ("ENDTAB", "ENDBLK"):
            container = None
    _require(not sequence and seen == wanted.keys())


def _snapshot(doc, source_path, expected):
    path = Path(source_path)
    _require(
        path.name == "drawing.dxf"
        and path.parent.name.startswith("sheet-")
        and doc.filename
        and Path(doc.filename).absolute() == path.absolute()
        and not path.is_symlink()
        and path.stat().st_nlink == 1
        and path.stat().st_size <= 64 << 20
    )
    with path.open("rb") as stream:
        _require(hashlib.file_digest(stream, "sha256").hexdigest() == expected)
    return path


def verify_device_source(doc, links, stems, source_path, expected):
    """Check only the bound work copy, once for wires and placement clues together."""
    if source_path is None:
        # A freshly constructed component fixture has no source to read. Never
        # follow doc.filename implicitly for a drawing loaded from elsewhere.
        return not doc.filename
    try:
        path = _snapshot(doc, source_path, expected)
        wanted = _targets(doc, links, stems)
        _scan(path, wanted, {item["line"]: item["wire_insert"] for item in links})
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError):
        return False
    return True


def verify_contact_source(doc, lines, contacts, source_path, expected):
    """Check the entire competing LINE set separately from the original device links."""
    try:
        path = _snapshot(doc, source_path, expected)
        model = doc.modelspace().block_record_handle
        head = doc.layers.head
        table = head.dxf.handle
        wanted = {_key(table): (head, "0", "TABLES", None)}
        for name in {lines[hit["line"]].dxf.layer for hit in contacts}:
            layer = doc.layers.get(name)
            key = _key(layer.dxf.handle)
            _require(key and key not in wanted and layer.dxf.owner == table)
            wanted[key] = (layer, table, "TABLES", table)
        for h, line in lines.items():
            key = _key(h)
            _require(key and key not in wanted and doc.entitydb.get(h) is line)
            _require(line.dxf.owner == model and not line.dxf.get("paperspace", 0))
            wanted[key] = (line, model, "ENTITIES", None)
        pointers = {hit[side]: hit["wire_insert"] for hit in contacts for side in ("line", "other")}
        _scan(path, wanted, pointers, model_owner=model)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError):
        return False
    return True
