"""Read-only coverage of received AC1032 DXFOUT bytes, including interrupted exports.

Counts describe the bytes supplied by the caller. An explicit pointer with
a matching identity need not have the correct role. Records can be missing
despite zero unresolved pointers. No CAD, file I/O, document load, or repair.
"""

from collections import Counter

from . import native_layer_roles as layers
from . import native_snapshot_bytes as wire
from .native_block_index import _object_id
from .native_dimstyle import _SCOPE, _handle, _require

_BOUNDARY = {**_SCOPE, "database_completeness": "unknown"}
_CLASS_CODES = (0, 1, 2, 3, 90, 91, 280, 281)
# Fixed vocabulary: never echo a type, name or handle from input.
_KINDS = {
    "TABLES": set("TABLE VPORT LTYPE LAYER STYLE APPID DIMSTYLE BLOCK_RECORD".split()),
    "BLOCKS": set(
        "ARC ATTDEF BLOCK CIRCLE DIMENSION ENDBLK HATCH INSERT LINE LWPOLYLINE "
        "MTEXT POINT SOLID TEXT TRACE".split()
    ),
    "ENTITIES": set(
        "ARC ATTDEF ATTRIB CIRCLE ELLIPSE HATCH INSERT LINE LWPOLYLINE MTEXT "
        "SEQEND SPLINE TEXT TRACE VIEWPORT".split()
    ),
    "OBJECTS": set(
        "ACAD_EVALUATION_GRAPH ACAD_PROXY_OBJECT ACDBDETAILVIEWSTYLE ACDBDICTIONARYWDFLT "
        "ACDBPLACEHOLDER ACDBSECTIONVIEWSTYLE ACDB_DYNAMICBLOCKPURGEPREVENTER_VERSION "
        "CELLSTYLEMAP DICTIONARY DICTIONARYVAR GROUP LAYOUT MATERIAL MLEADERSTYLE "
        "MLINESTYLE SCALE SORTENTSTABLE TABLESTYLE VISUALSTYLE XRECORD".split()
    ),
}


def _thumbnail(row, position, layouts):
    # Only the observed five-schema thumbnail framing. Treat payload as opaque.
    if position < 5:
        _require(row[0] == (0, "ACDSSCHEMA") and row[1] == (90, position))
        _require(all(k in (0, 1, 2, 90, 91, 95, 101, 280, 282, 284, 291) for k, _ in row))
        _require(row[2][0] == 1 and row[3][0] == 2)
        return
    _require(position == 5 and row[0] == (0, "ACDSRECORD"))
    _require(row[1:4] == [(90, 0), (2, "AcDbDs::ID"), (280, 10)])
    _require(row[4][0] == 320 and row[4][1] in layouts)
    _require(row[5:7] == [(2, "Thumbnail_Data"), (280, 15)] and row[7][0] == 94)
    size = row[7][1]
    _require(0 < size <= 1 << 20 and len(row) - 8 == (size + 126) // 127)
    for i, (k, v) in enumerate(row[8:]):
        _require(k == 310 and len(v) == min(127, size - 127 * i))


def _entry(row, section, ids, layouts):
    kind = row[0][1]
    _require(kind in _KINDS[section])
    code = 105 if kind == "DIMSTYLE" else 5
    key = _object_id(row, code)
    _require(row[2 if kind == "TABLE" else 1] == (code, key))
    _require(key not in ids and all(k != (5 if code == 105 else 105) for k, _ in row))
    ids.add(key)
    if kind == "LAYOUT":
        layouts.add(key)


def _summarize(data, incomplete, comparison=None):
    # Reuse bounded table, layout, ownership and named reverse-link checks.
    # Then include the header, class and auxiliary rows in the byte accounting.
    layers._count(data, incomplete)
    section = None
    ids, layouts = set(), set()
    by_section = Counter()
    reverse, other = set(), set()
    rows = tags = nonzero = aux = 0
    for row in wire.checked_rows(data, comparison):
        rows += 1
        tags += len(row)
        kind = row[0][1]
        if kind == "SECTION":
            section = row[1][1]
        elif kind == "ENDSEC":
            if section == "ACDSDATA":
                _require(aux == 6)
            section = None
        elif kind in ("ENDTAB", "EOF"):
            _require(len(row) == 1)
        elif section == "CLASSES":
            _require(tuple(c for c, _ in row) == _CLASS_CODES)
        elif section == "ACDSDATA":
            _thumbnail(row, aux, layouts)
            aux += 1
        else:
            _entry(row, section, ids, layouts)
            by_section[section] += 1

        for code, value in row:
            if 320 <= code <= 369 or 390 <= code <= 399 or code in (480, 481, 1005):
                if value == "0":
                    continue
                nonzero += 1
                bucket = reverse if kind == "BLOCK_RECORD" and code == 331 else other
                bucket.add(_handle(value))

    missing = reverse - ids
    _require(missing.isdisjoint(other))
    unresolved = other - ids
    _require(incomplete or not (missing or unresolved))
    targets = reverse | other
    return {
        **_BOUNDARY,
        "status": "counted",
        "scope": "snapshot_coverage",
        "incomplete": incomplete,
        "received_bytes_verified": True,
        "octets": len(data),
        "tags": tags,
        "rows": rows,
        "identities": len(ids),
        "identities_by_section": dict(by_section),
        "nonzero_pointers": nonzero,
        "distinct_destinations": len(targets),
        "unresolved": len(missing) + len(unresolved),
        "unresolved_reverse": len(missing),
        "unresolved_other": len(unresolved),
        "no_incoming_explicit_pointer": len(ids - targets),
    }


def inspect(dxf: bytes, *, sha256: str) -> dict:
    """Check a caller-bound snapshot using the native layer profile. No source claim."""
    try:
        return _summarize(dxf, wire.bind(dxf, sha256))
    except Exception:  # noqa: BLE001 - parser errors can contain drawing text.
        return {**_BOUNDARY, "status": "refused"}


def compare(left: bytes, right: bytes, *, left_sha256: str, right_sha256: str) -> dict:
    """Count timer and named reverse-order changes only. Refuse other differences.

    The caller must establish source provenance separately. Even byte-identical
    snapshots can be incomplete or have been produced by a lossy exporter.
    """
    try:
        incomplete = wire.bind(left, left_sha256)
        _require(wire.bind(right, right_sha256) == incomplete)
        a, b = wire.Comparison(), wire.Comparison()
        _require(_summarize(left, incomplete, a) == _summarize(right, incomplete, b))
        changes = a.delta(b)
        _require((left == right) == (not any(changes.values())))
        return {
            **_BOUNDARY,
            "status": "compared",
            "scope": "snapshot_difference",
            "incomplete": incomplete,
            "received_bytes_verified": True,
            "byte_identical": left == right,
            **changes,
        }
    except Exception:  # noqa: BLE001 - do not reveal values or mismatch locations.
        return {**_BOUNDARY, "status": "refused"}
