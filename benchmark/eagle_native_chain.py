"""Raw single-attribute chains on bound EAGLE repair projections only.

An ASCII source, its DWG-derived binary reads and ezdxf's decoded objects
have three different owner conventions. Inspect the first two before the
loader can normalize a wrong 330. No general DWG target resolution or
lossless database claim. The host supplies both bytes and expected digests.
"""

import re
from hashlib import sha256
from io import BytesIO
from math import isfinite

from cader_mcp import native_dimstyle as base
from cader_mcp import native_snapshot_bytes as wire
from cader_mcp.native_dimstyle import _handle, _one, _require

_COMMON = (0, 5, 330, 100, 8)
_INSERT = (*_COMMON, 100, 66, 2, 10, 20, 30)
_ATTR = (*_COMMON, 100, 10, 20, 30, 40, 1, 100)
_SPACES = ("HEADER", "CLASSES", "TABLES", "BLOCKS", "ENTITIES", "OBJECTS")
_CHAIN = {"INSERT", "ATTRIB", "SEQEND"}


def _text_rows(data):
    """Read both lines of every source tag, including everything after EOF."""
    _require(type(data) is bytes and 0 < len(data) <= base._LIMIT)
    _require(data.endswith(b"\n") and b"\0" not in data)
    stream = BytesIO(data)
    row = []
    for i, key in enumerate(stream):
        _require(i < 500000 and re.fullmatch(rb" *[0-9]{1,4}\r?\n", key))
        code = int(key)
        _require(0 <= code <= 1071 and code != 999)
        line = stream.readline()
        _require(line.endswith(b"\n") and len(line) <= 4098)
        value = line[:-1].removesuffix(b"\r").decode("utf8")
        _require("\r" not in value)
        if code == 0 and row:
            yield row
            row = []
        _require(len(row) < 65536)
        row.append((code, value))
    if row:
        yield row


def _header(row, unit):
    _require(row[:4] == [(0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1032")])
    for name, value in (("$ACADVER", (1, "AC1032")), ("$INSUNITS", (70, unit))):
        key = (9, name)
        _require(row.count(key) == 1)
        n = row.index(key) + 1
        _require(row[n] == value and (n + 1 == len(row) or row[n + 1][0] == 9))


def _ascii_sections(data):
    sections = {}
    handles = set()
    current = None
    ended = False
    for i, row in enumerate(_text_rows(data)):
        _require(not ended and i < 50000 and row[0][0] == 0)
        kind = row[0][1]
        if kind == "SECTION":
            _require(current is None and len(sections) < len(_SPACES))
            current = _SPACES[len(sections)]
            _require(row[1] == (2, current))
            if current == "HEADER":
                _header(row, "4")
            else:
                _require(len(row) == 2)
            sections[current] = []
        elif kind == "ENDSEC":
            _require(current and len(row) == 1)
            current = None
        elif kind == "EOF":
            _require(not current and len(row) == 1)
            ended = True
        else:
            _require(current and current != "HEADER" and kind.strip() == kind)
            _require((kind == "CLASS") == (current == "CLASSES"))
            _require(
                (current == "TABLES")
                == (kind in base.raw._TABLES | {"TABLE", "ENDTAB"})
            )
            if kind not in ("ENDTAB", "CLASS"):
                code = 105 if kind == "DIMSTYLE" else 5
                handle = _handle(_one(row, code))
                _require(handle not in handles)
                handles.add(handle)
            else:
                _require(not any(k in (5, 105) for k, _ in row))
            sections[current].append(row)
    _require(ended and tuple(sections) == _SPACES)
    return sections


def _binary_sections(data, digest):
    _require(not wire.bind(data, digest))
    count = 0
    for i, row in enumerate(wire.checked_rows(data, None)):
        count += len(row)
        _require(i < 50000 and count <= 500000)
        if i == 0:
            _header(row, 4)
        if row[0][1] in ("CLASS", "ENDTAB"):
            _require(not any(k in (5, 105) for k, _ in row))
    sections, _ = base._sections(data, False)
    _require(tuple(sections) == (*_SPACES, "ACDSDATA"))
    return sections


def _index(sections, native):
    # The local ASCII writer counts both layouts. DXFOUT excludes them.
    if native:
        tables = base._tables(sections["TABLES"])
    else:
        tables = {}
        active = None
        for row in sections["TABLES"]:
            kind = row[0][1]
            if kind == "TABLE":
                name = _one(row, 2)
                _require(not active and name in base.raw._TABLES and name not in tables)
                active = name
                tables[name] = [row]
            elif kind == "ENDTAB":
                _require(active and len(row) == 1)
                active = None
            else:
                _require(active and kind == active)
                tables[active].append(row)
        block = tables["BLOCK_RECORD"]
        _require(not active and _one(block[0], 70) == str(len(block) - 1))
    records, layouts, links = base._records(tables)
    _require(native or not links)
    (model,) = (h for h, (_, role) in records.items() if role == "model_space")
    found = {}
    for section, rows in sections.items():
        if section != "ENTITIES":
            _require(not any(row[0][1] in _CHAIN for row in rows))
        for row in rows:
            if row[0][1] == "LAYOUT":
                _require(section == "OBJECTS" and row.count((100, "AcDbLayout")) == 1)
                start = row.index((100, "AcDbLayout")) + 1
                found[_one(row, 5)] = _one(row[start:], 330)
    _require(layouts == found)
    definitions = {}
    active = None
    for row in sections["BLOCKS"]:
        owner = _one(row, 330)
        if row[0][1] == "BLOCK":
            _require(not active and owner not in definitions)
            _require(_one(row, 2) == _one(row, 3) == records[owner][0])
            definitions[owner] = records[owner][0]
            active = owner
        else:
            _require(active == owner)
            if row[0][1] == "ENDBLK":
                active = None
    _require(not active and definitions.keys() == records.keys())
    names = {
        name: h for h, (name, role) in records.items() if role == "block_definition"
    }
    return model, names, links


def _codes(row):
    return tuple(c for c, _ in row)


def _number(v):
    if isinstance(v, str):
        _require(re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?", v))
    x = float(v)
    _require(isfinite(x))
    return x


def _signature(row):
    # Lock the selected payload, including signed zero and the exact group 40.
    # Other stages check non-chain geometry and the registered endpoint edits.
    return tuple(
        (k, _number(v).hex() if k in (10, 20, 30, 40, 41, 50) else v) for k, v in row
    )


def _inventory(sections, native):
    model, names, reverse = _index(sections, native)
    rows = iter(sections["ENTITIES"])
    result = []
    references = {}
    for row in rows:
        kind, parent = row[0][1], _one(row, 5)
        _require(_one(row, 330) == model)
        if kind != "INSERT":
            _require(kind in ("LINE", "CIRCLE", "TEXT"))
            result.append((kind, parent))
            continue
        _require(
            _codes(row) in (_INSERT, (*_INSERT, 41), (*_INSERT, 50), (*_INSERT, 41, 50))
        )
        _require(row[5] == (100, "AcDbBlockReference"))
        _require(row[6] == (66, 1 if native else "1"))
        name = _one(row, 2)
        _require(name and name in names and len(references) < 512)
        references[parent] = names[name]

        # Adjacency establishes the logical parent independently of group 330.
        attr, end = next(rows), next(rows)
        _require(attr[0] == (0, "ATTRIB") and end[0] == (0, "SEQEND"))
        for member in (row, attr, end):
            _require(member[3] == (100, "AcDbEntity") and _one(member, 8))
        _require(_codes(end) == _COMMON and _one(end, 330) == parent)
        _require(_one(attr, 330) == (parent if native else model))
        _require(attr[5] == (100, "AcDbText") and attr[11] == (100, "AcDbAttribute"))
        _require(_number(_one(attr, 40)) > 0 and _one(attr, 1) and _one(attr, 2))
        if native:
            # DXFOUT has two distinct 280 slots. Never deduplicate them or
            # turn absence into a zero. The writer below has neither slot.
            _require(_codes(attr) == (*_ATTR, 280, 2, 70, 280))
            _require(attr[12] == (280, 0) and attr[-2:] == [(70, 1), (280, 0)])
        else:
            _require(_codes(attr) == (*_ATTR, 2, 70, 71, 72))
            _require(attr[-3:] == [(70, "1"), (71, "1"), (72, "0")])
        result.append(
            (
                _signature(row[:6] + row[7:]),
                _one(attr, 5),
                _one(attr, 8),
                _signature(attr[6:12]),
                _one(attr, 2),
                _one(end, 5),
                _one(end, 8),
            )
        )
    _require(references and (not native or reverse == references))
    return model, names, result, len(references)


class ChainReview:
    """Compare two registered projections and ten binary reads in one repair review.

    The caller binds each file to its stage manifest and the original project.
    Only the final count leaves this reader. A failed observation poisons the run.
    """

    def __init__(self):
        self._expected = None
        self._sources = self._exports = 0
        self._failed = False

    def check(self, data: bytes, digest: str, *, native: bool):
        try:
            _require(not self._failed and type(native) is bool)
            if native:
                _require(self._sources == 2 and self._exports < 10)
                sections = _binary_sections(data, digest)
                self._exports += 1
            else:
                _require(
                    self._sources < 2
                    and type(data) is bytes
                    and len(data) <= base._LIMIT
                )
                _require(type(digest) is str and sha256(data).hexdigest() == digest)
                sections = _ascii_sections(data)
                self._sources += 1
            observed = _inventory(sections, native)
            if self._expected is None:
                self._expected = observed
            _require(observed == self._expected)
        except Exception:  # noqa: BLE001 - raw parser errors can contain drawing text
            self._failed = True
            raise ValueError("unverified raw reference chain") from None

    def finish(self) -> int:
        if self._failed or (self._sources, self._exports) != (2, 10):
            self._failed = True
            raise ValueError("incomplete raw reference review")
        return self._expected[3]
