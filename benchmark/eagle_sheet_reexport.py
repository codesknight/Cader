"""Compare registered AC1032 DXFOUT streams in the observed EAGLE workflow.

The host checks the stage manifests, DWG ancestry, ordered survey and per-file
SHA-256 values. These checks concern the raw exports only. They do not read DWG,
authenticate their producer, infer an authorized change or establish continuity.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from fractions import Fraction

from cader_mcp import native_snapshot_bytes as wire
from cader_mcp.native_dimstyle import _handle, _one, _require

# Offsets are zero based and count the two SECTION tags in the raw HEADER.
_FIELDS = {
    "$TDUPDATE": (250, 40),
    "$TDUUPDATE": (252, 40),
    "$TDINDWG": (254, 40),
    "$TDUSRTIMER": (256, 40),
    "$HANDSEED": (276, 5),
    "$FINGERPRINTGUID": (466, 2),
    "$VERSIONGUID": (468, 2),
}
_GUID = re.compile(
    r"\{[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[89AB][0-9A-F]{3}-[0-9A-F]{12}\}"
)
# (OBJECTS record, tag) -> (code, distance below HANDSEED). The three definitions
# have five incoming links. One target occurs twice in the same CELLSTYLEMAP.
_TAIL = {
    (0, 34): (350, 1),
    (16, 1): (5, 1),
    (47, 3): (360, 3),
    (79, 1): (5, 3),
    (79, 7): (360, 2),
    (80, 1): (5, 2),
    (80, 3): (330, 3),
    (80, 5): (330, 3),
}
_GRID = (95, 302, 1, 90, 91, 62, 92, 340, 93, 40, 309)
_CELL = (
    300,
    1,
    90,
    170,
    91,
    92,
    62,
    93,
    300,
    1,
    90,
    91,
    92,
    93,
    300,
    40,
    140,
    94,
    62,
    340,
    144,
    309,
)
_CELL += (171, 301, 1) + (40,) * 6 + (309, 94) + _GRID * 6 + (309, 1, 90, 91, 300, 309)
_STYLE = (7, 140, 170, 62, 63, 283, 90, 91, 1) + tuple(
    k for i in range(6) for k in (274 + i, 284 + i, 64 + i)
)
_LINE = (0, 5, 330, 100, 8, 100, 10, 20, 30, 11, 21, 31)


@dataclass(frozen=True, repr=False)
class _Meta:
    seed: int
    fingerprint: str
    version: str
    updated: int
    timer: int
    markers: tuple


def _codes(row):
    return tuple(k for k, _ in row)


def _seconds(value):
    seconds = round(value * 86400)
    _require((seconds / 86400).hex() == value.hex() and seconds >= 0)
    return seconds


def _header(row):
    _require(
        len(row) == 560
        and row[:4] == [(0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1032")]
    )
    keys = [name for k, name in row if k == 9]
    _require(len(keys) == len({k.strip().upper() for k in keys}))
    values = {}
    for key, (i, code) in _FIELDS.items():
        _require(row[i] == (9, key) and row[i + 1][0] == code and row[i + 2][0] == 9)
        values[key] = row[i + 1][1]
        row[i + 1] = (code, None)
    fp, version = values["$FINGERPRINTGUID"], values["$VERSIONGUID"]
    _require(
        _GUID.fullmatch(fp)
        and _GUID.fullmatch(version)
        and fp[15] == "4"
        and fp != version
    )
    utc = _seconds(values["$TDUUPDATE"])
    _require(_seconds(values["$TDUPDATE"]) == utc + 28800)
    timer = _seconds(values["$TDINDWG"])
    _require(_seconds(values["$TDUSRTIMER"]) == timer)
    return int(_handle(values["$HANDSEED"]), 16), fp, version, utc, timer


def _markers(objects, root):
    meta = objects[18]
    created, written = objects[77:79]
    owner = _one(meta, 5)
    _require(
        meta
        == [
            (0, "DICTIONARY"),
            (5, owner),
            (330, root),
            (100, "AcDbDictionary"),
            (280, 1),
            (281, 1),
            (3, "CREATED_BY_EZDXF"),
            (360, _one(created, 5)),
            (3, "WRITTEN_BY_EZDXF"),
            (360, _one(written, 5)),
        ]
    )
    times = []
    for row in (created, written):
        _require(
            row[:5]
            == [
                (0, "DICTIONARYVAR"),
                (5, _one(row, 5)),
                (330, owner),
                (100, "DictionaryVariables"),
                (280, 0),
            ]
        )
        _require(len(row) == 6 and row[5][0] == 1)
        value = row[5][1]
        stamp = datetime.fromisoformat(value[8:])
        _require(
            stamp.tzinfo == UTC
            and value == "1.4.4 @ " + stamp.isoformat(timespec="microseconds")
        )
        row[5] = (1, None)
        times.append(stamp)
    _require(times[0] <= times[1])
    return tuple(times)


def _objects(rows, style):
    _require(len(rows) == 81)
    root, table, rec, meta, standard, ext, cells = (
        rows[i] for i in (0, 14, 16, 18, 47, 79, 80)
    )
    rid, tid, sid = _one(root, 5), _one(table, 5), _one(standard, 5)
    _require(
        root[:5]
        == [(0, "DICTIONARY"), (5, rid), (330, "0"), (100, "AcDbDictionary"), (281, 1)]
    )
    _require(_codes(root[5:]) == (3, 350) * 17)
    _require(
        len({v.upper() for k, v in root if k == 3})
        == len({v for k, v in root if k == 350})
        == 17
    )
    _require(root[29:31] == [(3, "ACAD_TABLESTYLE"), (350, tid)])
    _require(root[33:35] == [(3, "ACDB_RECOMPOSE_DATA"), (350, _one(rec, 5))])
    _require(root[37:] == [(3, "EZDXF_META"), (350, _one(meta, 5))])
    _require(
        table
        == [
            (0, "DICTIONARY"),
            (5, tid),
            (330, rid),
            (100, "AcDbDictionary"),
            (281, 1),
            (3, "Standard"),
            (350, sid),
        ]
    )
    _require(
        rec
        == [
            (0, "XRECORD"),
            (5, _one(rec, 5)),
            (102, "{ACAD_REACTORS"),
            (330, rid),
            (102, "}"),
            (330, rid),
            (100, "AcDbXrecord"),
            (280, 1),
            (90, 1),
            (330, sid),
        ]
    )
    owner = _one(ext, 5)
    _require(
        standard[:12]
        == [
            (0, "TABLESTYLE"),
            (5, sid),
            (102, "{ACAD_XDICTIONARY"),
            (360, owner),
            (102, "}"),
            (102, "{ACAD_REACTORS"),
            (330, tid),
            (102, "}"),
            (330, tid),
            (100, "AcDbTableStyle"),
            (280, 0),
            (3, "Standard"),
        ]
    )
    _require(_codes(standard[12:]) == (70, 71, 40, 41, 280, 281) + _STYLE * 3)
    _require(
        ext
        == [
            (0, "DICTIONARY"),
            (5, owner),
            (330, sid),
            (100, "AcDbDictionary"),
            (280, 1),
            (281, 1),
            (3, "ACAD_ROUNDTRIP_2008_TABLESTYLE_CELLSTYLEMAP"),
            (360, _one(cells, 5)),
        ]
    )
    _require(
        cells[:8]
        == [
            (0, "CELLSTYLEMAP"),
            (5, _one(cells, 5)),
            (102, "{ACAD_REACTORS"),
            (330, owner),
            (102, "}"),
            (330, owner),
            (100, "AcDbCellStyleMap"),
            (90, 3),
        ]
    )
    _require(_codes(cells[8:]) == _CELL * 3)
    for i, name in enumerate(("_TITLE", "_HEADER", "_DATA")):
        part = cells[8 + i * 105 : 8 + (i + 1) * 105]
        _require(
            part[0] == (300, "CELLSTYLE")
            and part[-2:] == [(300, name), (309, "CELLSTYLE_END")]
        )
        _require([v for k, v in part if k == 340] == [style] + ["0"] * 6)
    return _markers(rows, rid)


def _pointer(code):
    return code in (5, 105, 1005, 480, 481) or 320 <= code < 370 or 390 <= code < 400


def _read(data, digest, *, lineage):
    from ezdxf.lldxf import types

    _require(not wire.bind(data, digest))
    sections, ids = wire.base._sections(data, False)
    _require(tuple(sections) == wire.base._SECTIONS)
    (style,) = [r for r in sections["TABLES"] if r[0] == (0, "STYLE")]
    _require(_one(style, 2) == "Standard")
    rows = list(wire.checked_rows(data, None))
    seed, fp, version, utc, timer = _header(rows[0])
    _require(all(int(h, 16) < seed for h in ids))
    start = rows.index([(0, "SECTION"), (2, "OBJECTS")]) + 1
    markers = _objects(rows[start : start + len(sections["OBJECTS"])], _one(style, 5))
    _require(markers[1].timestamp() < utc - 2440588 * 86400 + 1)
    tail = {f"{seed - i:X}": i for i in (1, 2, 3)}
    observed = {}
    stable = bytearray()
    entities = rows.index([(0, "SECTION"), (2, "ENTITIES")]) + 1
    wires = []
    if lineage:
        (model,) = [
            _one(r, 5)
            for r in sections["TABLES"]
            if r[0] == (0, "BLOCK_RECORD") and (2, "*Model_Space") in r
        ]
    for pos, row in enumerate(rows):
        for index, (code, v) in enumerate(row):
            if _pointer(code) and v is not None:
                _require(v == "0" or v in ids)
                if v in tail:
                    observed[pos - start, index] = (code, tail[v])
                    row[index] = (code, None)
        if (
            lineage
            and entities <= pos < entities + len(sections["ENTITIES"])
            and row[0] == (0, "LINE")
            and (8, "WIRE") in row
        ):
            _require(_codes(row) == _LINE and row[5] == (100, "AcDbLine"))
            _require(row[2:4] == [(330, model), (100, "AcDbEntity")])
            coords = tuple(v for _, v in row[6:])
            _require(coords[2].hex() == coords[5].hex() == (0.0).hex())
            wires.append(coords)
            row[6:] = [(k, None) for k, _ in row[6:]]
        # All other tags are still compared, including subclass markers,
        # signed zero, timing fields elsewhere, CLASSES and ACDSDATA.
        payload = [
            (k, v if v is not None else (0.0 if k in types.DOUBLE else ""))
            for k, v in row
        ]
        stable.extend(wire._encoded(payload, types))
    _require(observed == _TAIL)
    return _Meta(seed, fp, version, utc, timer, markers), stable, wires


def _arms(old, new):
    _require(len(old) == len(new) == 325)
    tips = set()
    changes = set()
    directions = set()
    count = 0
    for a, b in zip(old, new, strict=True):
        diff = [
            i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x.hex() != y.hex()
        ]
        if not diff:
            continue
        (i,) = diff
        side, axis = divmod(i, 3)
        _require(axis < 2 and b[2] == b[5] == 0)
        start = a[i]
        end = b[i]
        _require((start - b[(i + 3) % 6]) * (end - start) > 0)
        _require(b[1 - axis].hex() == b[4 - axis].hex())
        # Exact decimal export distances. No float tolerance for a changed tip.
        distance = abs(Fraction(str(end)) - Fraction(str(start)))
        _require(distance == Fraction(("0.4", "0.254")[axis]))
        tips.add(tuple(v.hex() for v in b[side * 3 : side * 3 + 3]))
        changes.add((side, axis))
        directions.add((axis, end > start))
        count += 1
    _require(len(tips) == 1 and len(changes) == len(directions) == count == 4)


def _compare(reference, actual, raw_hash, read_hash, mode):
    shift = {"repeat": 0, "fixed": 11, "undo": 22, "lineage": 11}[mode]
    lineage = mode == "lineage"
    a, left, old = _read(reference, raw_hash, lineage=lineage)
    b, right, new = _read(actual, read_hash, lineage=lineage)
    _require(left == right and b.seed - a.seed == shift)
    _require((a.updated != b.updated) == (shift != 0))
    _require((a.version != b.version) == (shift != 0))
    _require(a.version != b.fingerprint and b.version != a.fingerprint)
    _require((a.fingerprint != b.fingerprint) == (mode == "fixed"))
    for x, y in zip(a.markers, b.markers, strict=True):
        _require((x != y) == (mode == "fixed"))
    if mode in ("undo", "lineage"):
        _require(a.updated < b.updated)
    if lineage:
        _arms(old, new)
    return {
        "mode": mode,
        "changed_timers": 2 * int(a.timer != b.timer),
        "seed_shift": shift,
        "changed_identities": 3 if shift else 0,
        "changed_pointers": 5 if shift else 0,
        "changed_guids": int(a.fingerprint != b.fingerprint)
        + int(a.version != b.version),
        "changed_variables": 2 if a.markers != b.markers else 0,
        "changed_timestamps": 2 if shift else 0,
        "review_only": True,
        "complete_database": False,
        "engineering_verified": False,
        "write_authorized": False,
    }


def inspect(
    reference: bytes,
    actual: bytes,
    *,
    reference_sha256: str,
    actual_sha256: str,
    mode: str,
) -> dict:
    """repeat: first -> second. fixed: clean -> fixed. undo: damaged -> undo."""
    try:
        _require(type(mode) is str and mode in ("repeat", "fixed", "undo"))
        return _compare(reference, actual, reference_sha256, actual_sha256, mode)
    except Exception:  # noqa: BLE001 - decoder errors may contain drawing data
        raise ValueError("unverified sheet re-export") from None


def check_lineage(
    damaged: bytes, fixed: bytes, *, damaged_sha256: str, fixed_sha256: str
) -> dict:
    """Require the P399 four-arm change and inherited creation metadata.

    The caller separately checks the complete registered plan and exact goals.
    """
    try:
        result = _compare(damaged, fixed, damaged_sha256, fixed_sha256, "lineage")
        return {**result, "changed_endpoints": 4}
    except Exception:  # noqa: BLE001 - decoder errors may contain drawing data
        raise ValueError("unverified sheet lineage") from None
