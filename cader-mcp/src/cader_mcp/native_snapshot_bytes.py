"""Byte checks for the bounded AC1032 binary DXFOUT snapshot profile only.

No Drawing construction. Keep floats as little-endian bytes even for signed
zero. The optional comparison collects two explicitly delimited differences
without changing the original bytes or claiming semantic equivalence.
"""

import struct
from hashlib import sha256
from math import isfinite

from . import native_dimstyle as base
from .native_dimstyle import _handle, _require

_MAGIC = b"AutoCAD Binary DXF\r\n\x1a\0"
_TIMERS = {"$TDINDWG", "$TDUSRTIMER"}


def bind(data, expected):
    _require(type(data) is bytes and 0 < len(data) <= base._LIMIT)
    _require(type(expected) is str and sha256(data).hexdigest() == expected)
    _require(data.startswith(_MAGIC))
    interrupted = data.endswith(base.raw._END)
    _require(interrupted or data.endswith(base._EOF))
    return interrupted


def _encoded(row, types):
    out = bytearray()
    for code, value in row:
        out.extend(struct.pack("<H", code))
        if code in types.DOUBLE:
            _require(isfinite(value))
            out.extend(struct.pack("<d", value))
        elif code in types.INT16:
            out.extend(struct.pack("<h", value))
        elif code in types.INT32:
            out.extend(struct.pack("<i", value))
        elif code in types.INT64:
            out.extend(struct.pack("<q", value))
        elif code in types.BYTES:
            _require(value in (0, 1))
            out.append(value)
        elif code in types.BINARY_DATA:
            # A decoder can silently return a short slice after a length byte.
            _require(0 < len(value) <= 127)
            out.append(len(value))
            out.extend(value)
        else:
            _require(
                0 <= code <= 9
                or code in (100, 101, 102, 105)
                or 300 <= code <= 309
                or code in types.POINTER_CODES
                or 410 <= code <= 419
                or 430 <= code <= 439
                or 470 <= code <= 479
                or 1000 <= code <= 1003
            )
            _require(type(value) is str and len(value) <= 4096 and "\0" not in value)
            out.extend(value.encode("utf8"))
            out.append(0)
    return out


def _header(row):
    # Reserve only single-value, explicitly named variables in the header.
    # Other group 40 tags, including identical spellings elsewhere, stay exact.
    mask = list(row)
    timers = {}
    seed = None
    for i, (code, name) in enumerate(row):
        if code == 5:
            _require(row[i - 1] == (9, "$HANDSEED") and seed is None)
            seed = _handle(name)
        if code != 9:
            continue
        _require(name.startswith("$") and i + 1 < len(row) and row[i + 1][0] != 9)
        if name.upper() not in _TIMERS | {"$HANDSEED"}:
            continue
        _require(i + 2 == len(row) or row[i + 2][0] == 9)
        tag, value = row[i + 1]
        if name == "$HANDSEED":
            _require(tag == 5)
        else:
            _require(name in _TIMERS and name not in timers and tag == 40 and value >= 0)
            timers[name] = struct.pack("<d", value)
            mask[i + 1] = (40, 0.0)
    _require(seed and timers.keys() == _TIMERS and all(c != 105 for c, _ in row))
    return mask, timers


class Comparison:
    """Keep a byte-exact comparison outside the two verified classes of changes."""

    def __init__(self):
        self._fixed = bytearray()
        self._timers = {}
        self._links = []

    def add(self, row, encoded, types):
        # This path follows the strict layer profile, which verifies that
        # all BTR 331s are in one named BLKREFS group per record.
        if row[:2] == [(0, "SECTION"), (2, "HEADER")]:
            masked, self._timers = _header(row)
            encoded = _encoded(masked, types)
        elif row[0] == (0, "BLOCK_RECORD"):
            links = [v for k, v in row if k == 331]
            if links:
                self._links.append(links)
                ordered = iter(sorted(links))
                encoded = _encoded([(k, next(ordered) if k == 331 else v) for k, v in row], types)
        self._fixed.extend(encoded)

    def delta(self, other):
        _require(self._fixed == other._fixed)
        blocks = positions = 0
        for left, right in zip(self._links, other._links, strict=True):
            blocks += left != right
            positions += sum(x != y for x, y in zip(left, right, strict=True))
        return {
            "changed_timers": sum(self._timers[k] != other._timers[k] for k in _TIMERS),
            "changed_blocks": blocks,
            "reverse_positions": positions,
        }


def checked_rows(data, comparison):
    """Check every supplied byte in sequence, including wrappers and opaque data."""
    from ezdxf.lldxf import types

    offset = len(_MAGIC)
    for i, row in enumerate(base.raw._rows(data)):
        encoded = _encoded(row, types)
        _require(data.startswith(encoded, offset))
        offset += len(encoded)
        if comparison is not None:
            comparison.add(row, encoded, types)
        elif i == 0:
            _header(row)
        yield row
    _require(offset == len(data))
