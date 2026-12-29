"""Local, single-export geometry for the registered EAGLE AC1032 profile.

The caller verifies the independent digest and stage. No reference drawing,
target or edit plan is accepted. Endpoints and circles are geometric controls
only. The returned coordinates must stay inside the local analysis.
"""

from math import isfinite, radians

import eagle_native_chain as chain
import eagle_sheet_support as support
from cader_mcp.native_dimstyle import _one, _require

_PREFIX = (*chain._COMMON, 100)
_POINT = (10, 20, 30)
_LINE = (*_PREFIX, *_POINT, 11, 21, 31)
_CIRCLE = (*_PREFIX, *_POINT, 40)
_OTHER = {
    "POINT": "AcDbPoint",
    "SOLID": "AcDbTrace",
    "LWPOLYLINE": "AcDbPolyline",
    "TEXT": "AcDbText",
}
_MAX_ENDS = 100_000


def _support(sections, model, names):
    # Bind the layer records before accepting their names as a classification.
    for row in sections["OBJECTS"]:
        _require(row[0][1] not in ("LINE", "CIRCLE", *_OTHER))
    objects, _, layouts, materials, normal = support._objects(sections["OBJECTS"], True)
    rows = sections["TABLES"]
    keys = support._tables(rows, objects, True)
    support._styles(rows, keys, materials["Global"], normal, True)
    for row in support._items(rows, "BLOCK_RECORD"):
        key = support._symbol(row, keys["BLOCK_RECORD"], "Block")
        name = _one(row, 2)
        if name in names:
            _require(name and not name.startswith("*") and name.isprintable())
            _require(key == names[name] and _one(row, 340) == "0")
        else:
            _require((key == model) == (name == "*Model_Space"))
            _require(_one(row, 340) == layouts[support._SPACES[name]])
        _require(row[-3:] == [(70, 0), (280, 1), (281, 0)])


def _point(row, offset=0):
    x, y, z = (_one(row, k + offset) for k in _POINT)
    _require(z == 0 and isfinite(x) and isfinite(y))
    return x, y


def _line(row):
    _require(chain._codes(row) == _LINE and row[5] == (100, "AcDbLine"))
    a, b = _point(row), _point(row, 1)
    _require(a != b)
    return a, b


def _circle(row):
    _require(chain._codes(row) == _CIRCLE and row[5] == (100, "AcDbCircle"))
    _require(_one(row, 40) > 0)
    return _point(row)


def _member(row):
    _require(chain._codes(row)[:6] == _PREFIX and row[3] == (100, "AcDbEntity"))
    _require(all(k not in (67, 410) for k, _ in row))
    kind = row[0][1]
    if kind in _OTHER:
        _require(row[5] == (100, _OTHER[kind]))
    return kind, _one(row, 8)


def _blocks(rows, names):
    # chain._inventory already checked adjacent boundaries, physical owners,
    # table names and reverse links. Require a zero base and no layout members.
    lines = {key: [] for key in names.values()}
    for row in rows:
        owner = _one(row, 330)
        if row[0] == (0, "BLOCK"):
            name = _one(row, 2)
            marker = [(67, 1)] if name == "*Paper_Space" else []
            common = [(100, "AcDbEntity"), *marker, (8, "0")]
            expected = [
                *common,
                (100, "AcDbBlockBegin"),
                (2, name),
                (70, 0),
                (10, 0.0),
                (20, 0.0),
                (30, 0.0),
                (3, name),
                (1, ""),
            ]
            support._exact(row[3:], expected)
        elif row[0] == (0, "ENDBLK"):
            support._exact(row[3:], [*common, (100, "AcDbBlockEnd")])
        else:
            _require(owner in lines)
            kind, layer = _member(row)
            if kind == "TEXT":
                _require(layer in ("PINS", "NOTES"))
                continue
            _require(layer == "0")
            if kind == "LINE":
                lines[owner].append(_line(row))
            elif kind == "CIRCLE":
                _circle(row)
            else:
                _require(kind in _OTHER)
    return lines


def _device(row, lines, ends):
    from ezdxf.math import Matrix44

    # The chain reader excludes arrays, extrusion and other scale fields.
    # Match the native coordinate convention without rounding rotated tips.
    _require(len(ends) + 2 * len(lines) <= _MAX_ENDS)
    tags = dict(row)
    scale, angle = tags.get(41, 1.0), tags.get(50, 0.0)
    _require(scale in (-1, 1) and angle in (0, 90, 180, 270))
    matrix = Matrix44.scale(scale, 1, 1)
    if angle:
        matrix *= Matrix44.z_rotate(radians(angle))
    matrix.set_row(3, (*_point(row), 0.0))
    for segment in lines:
        a, b = matrix.transform_vertices(segment)
        _require(a != b and a.z == b.z == 0)
        for point in (a, b):
            _require(isfinite(point.x) and isfinite(point.y))
            ends.append((point.x, point.y))


def _contacts(sections):
    model, names, _, _ = chain._inventory(sections, True)
    _support(sections, model, names)
    lines = _blocks(sections["BLOCKS"], names)
    wires, ends, centers = [], [], []
    for row in sections["ENTITIES"]:
        if row[0] in ((0, "ATTRIB"), (0, "SEQEND")):
            _require(_one(row, 8) == ("REF" if row[0][1] == "ATTRIB" else "DEVICE"))
            continue
        kind, layer = _member(row)
        if kind == "INSERT":
            _require(layer == "DEVICE")
            _device(row, lines[names[_one(row, 2)]], ends)
        elif kind == "LINE":
            # NET flag outlines and NOTES frames are direct annotation lines.
            _require(layer in ("WIRE", "NET", "NOTES"))
            segment = _line(row)
            if layer == "WIRE":
                wires.append(segment)
        elif kind == "CIRCLE":
            _require(layer == "NET" and _one(row, 40) == 0.4)
            centers.append(_circle(row))
        else:
            _require(kind == "TEXT" and layer in ("REF", "NOTES", "NET"))
    return tuple(wires), tuple(ends), tuple(centers)


def extract(native: bytes, *, native_sha256: str) -> tuple:
    """Return ordered WIRE segments, expanded device LINE tips and NET centers."""
    try:
        return _contacts(chain._binary_sections(native, native_sha256))
    except Exception:  # noqa: BLE001 - keep all raw DXF data and identifiers local
        raise ValueError("unverified native contact geometry") from None
