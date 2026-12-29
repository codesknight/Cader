"""Compare TEXT in a caller-bound EAGLE projection and its first DXFOUT.

Only cases 9–32 calibrate this narrow observation. Read raw groups before
defaults/placement helpers can hide a missing point. The host must bind both
files to one registered case and stage. Neither glyph metrics nor printed
appearance can be established from these streams.
"""

from collections import Counter
from hashlib import sha256
from math import isfinite, nextafter

import eagle_native_chain as chain
from cader_mcp.native_dimstyle import _one, _require

_LEFT, _CENTER = (0, 0), (1, 0)
# Actual combinations in the paired receipts, keyed by 72/73. Tuples within
# a row are (model space, layer, turns in degrees, generation flags).
_ROLES = {
    _LEFT: (
        (True, "REF", (0, 90), (0,)),
        (True, "NET", (0, 90), (0,)),
        (True, "NOTES", (0, 90, 180), (0,)),
        (False, "NOTES", (0, 90), (0,)),
        (False, "PINS", (0, 90), (0,)),
    ),
    _CENTER: ((True, "REF", (0, 90), (0,)),),
    (2, 0): (
        (True, "REF", (0,), (0,)),
        (True, "NOTES", (0,), (0,)),
        (False, "PINS", (0, 90), (0,)),
    ),
    (0, 2): ((True, "NET", (0,), (0,)), (True, "NOTES", (0,), (0,))),
    (1, 2): ((False, "PINS", (0, 90), (2, 4, 6)), (False, "NOTES", (0, 180), (6,))),
    (2, 2): ((True, "NET", (0, 90), (0,)), (True, "NOTES", (0,), (0,))),
}
# Observed integer shifts by character count. No extrapolation to another
# length, alignment, width factor or font. A length may admit several shifts.
_CENTER_STEPS = {
    0: {1: (3,), 2: (8, 10), 3: (12, 13, 14), 5: (28,), 7: (42,)},
    90: {2: (8, 10), 3: (12, 13, 14), 12: (68,)},
}
_OTHER_STEPS = {
    (2, 0): {2: (8, 9, 10), 3: (14, 16, 18), 4: (24,), 7: (36, 38)},
    (0, 2): {i: (0,) for i in (1, 2, 3, 4, 6, 7, 8, 9)},
    (1, 2): {1: (2, 4), 2: (6, 7, 8, 10), 3: (14, 16, 18), 4: (24,), 47: (278,)},
    (2, 2): {
        1: (3,),
        2: (10, 12),
        3: (13, 14, 15, 16, 18),
        4: (20, 24),
        5: (28,),
        6: (34,),
        7: (38,),
        8: (42, 44, 46),
        9: (46,),
    },
}


def _fields(row):
    """Convert only after checking multiplicity; subclass markers repeat."""
    fields = {}
    for code, raw in row:
        if code == 100:
            continue
        _require(code not in fields)
        value = raw
        if code in (10, 20, 30, 11, 21, 31, 40, 41, 42, 50):
            value = float(raw)
            _require(isfinite(value) and str(value) == str(raw))
        elif code in (70, 71, 72, 73):
            value = int(raw)
            _require(str(value) == str(raw))
        fields[code] = value
    return fields


def _style(tables):
    (header,) = [r for r in tables if r[:2] == [(0, "TABLE"), (2, "STYLE")]]
    (row,) = [r for r in tables if r[0][1] == "STYLE"]
    _require(
        chain._codes(row) == (0, 5, 330, 100, 100, 2, 70, 40, 41, 50, 71, 42, 3, 4)
    )
    _require(
        row[3:5] == [(100, "AcDbSymbolTableRecord"), (100, "AcDbTextStyleTableRecord")]
    )
    d = _fields(row)
    _require(d[330] == _one(header, 5) and str(_one(header, 70)) == "1")
    _require((d[2], d[3], d[4]) == ("Standard", "txt", ""))
    _require((d[70], d[40], d[41], d[50], d[71], d[42]) == (0, 0, 1, 0, 0, 2.5))
    return d


def _text(row, model):
    d = _fields(row)
    turn, flags = d.get(50, 0), d.get(71, 0)
    h, v = d.get(72, 0), d.get(73, 0)
    codes = [0, 5, 330, 100, 8, 100, 10, 20, 30, 40, 1]
    if turn:
        codes.append(50)
    codes.append(41)
    if flags:
        codes.append(71)
    if h:
        codes.append(72)
    if 11 in d:
        codes.extend((11, 21, 31))
    codes.append(100)
    if v:
        codes.append(73)
    _require(chain._codes(row) == tuple(codes))
    _require([s for k, s in row if k == 100] == ["AcDbEntity", "AcDbText", "AcDbText"])
    _require(d[1] and d[1] == d[1].strip() and d[1].isprintable())
    _require(d[30] == d.get(31, 0) == 0 and 0 < d[40] <= 1000 and d[41] == 0.81)
    _require(
        any(
            model == space and d[8] == layer and turn in angles and flags in allowed
            for space, layer, angles, allowed in _ROLES[h, v]
        )
    )
    if (h, v) == _LEFT and 11 in d:
        _require(model and d[8] in ("NET", "NOTES") and turn == 0)
    return d


def _inventory(sections, native):
    model, names, _ = chain._index(sections, native)
    owners = set(names.values())
    tables = sections["TABLES"]
    style = _style(tables)
    layers = {}
    for row in tables:
        if row[0][1] != "LAYER":
            continue
        name = _one(row, 2)
        key = name.upper()
        _require(key not in layers)
        if key in {"REF", "NOTES", "PINS", "NET"}:
            _require(key == name and str(_one(row, 70)) == "0")
            _require(_one(row, 6).upper() == "CONTINUOUS" and int(_one(row, 62)) > 0)
            _require(all(k != 290 for k, _ in row))
        layers[key] = _one(row, 5), name, str(_one(row, 62))
    texts = []
    for section, rows in sections.items():
        for row in rows:
            if row[0][1] != "TEXT":
                continue
            _require(section in ("BLOCKS", "ENTITIES"))
            owner = _one(row, 330)
            _require(owner == model if section == "ENTITIES" else owner in owners)
            item = _text(row, owner == model)
            _require(item[8] in layers)
            texts.append(item)
    _require(texts)
    return (model, names, style, layers), texts


def _adjacent(a, b):
    # A single representable step covers the measured conversion of 10/11
    # and 40. Do not extend this tolerance to width, turn or identity.
    return a == b or (abs(a - b) <= 1e-7 and nextafter(a, b) == b)


def _shift(d, alignment, repeated):
    """Test the observed grid in the unrotated, unreflected text frame."""
    h, v = alignment
    angle, flags = d.get(50, 0), d.get(71, 0)
    x, y = d[10] - d[11], d[20] - d[21]
    dx, dy = {0: (x, y), 90: (y, -x), 180: (-x, -y)}[angle]
    dx = dx / d[40] * (-1 if flags & 2 else 1)
    dy = dy / d[40] * (-1 if flags & 4 else 1)
    steps = _CENTER_STEPS[angle] if alignment == _CENTER else _OTHER_STEPS[alignment]
    _require(d[1].isascii() and abs(dy + v / 4) <= 1e-12)
    widths = steps[len(d[1])]
    (step,) = (n for n in widths if abs(dx + h * d[41] * n / 12) <= 1e-12)
    if h:
        # Same declared font and literal must agree within a single pair.
        # Agreement does not establish that the common value is correct.
        _require(repeated.setdefault(d[1], step) == step)
    return len(widths) > 1


def _compare(old, new, repeated):
    # Source 11 is either absent or an exact redundant copy of 10. Its
    # presence, and the required native convention, depend on alignment.
    h, v = old.get(72, 0), old.get(73, 0)
    left = (h, v) == _LEFT
    _require(11 in old or left)
    _require((11 in new) == (not left))
    if 11 in old:
        _require((old[10], old[20]) == (old[11], old[21]))
    dynamic = {10, 20, 30, 11, 21, 31, 40}
    _require(
        {k: x for k, x in old.items() if k not in dynamic}
        == {k: x for k, x in new.items() if k not in dynamic}
    )
    _require(_adjacent(old[40], new[40]))
    anchor = 10 if left else 11
    _require(all(_adjacent(old[k], new[k]) for k in (anchor, anchor + 10)))
    if left:
        return ("left_omitted_11" if 11 in old else "left_without_11"), False
    key = "center_recomputed_10" if (h, v) == _CENTER else "other_alignments"
    return key, _shift(new, (h, v), repeated)


def inspect(source: bytes, native: bytes) -> dict:
    """Return aggregate observations only. Any gap or unsupported case rejects."""
    try:
        _require(type(native) is bytes and 0 < len(native) <= chain.base._LIMIT)
        a, before = _inventory(chain._ascii_sections(source), False)
        b, after = _inventory(
            chain._binary_sections(native, sha256(native).hexdigest()), True
        )
        _require(a == b)
        repeated = {}
        counts = Counter()
        for old, new in zip(before, after, strict=True):
            key, ambiguous = _compare(old, new, repeated)
            counts[key] += 1
            counts["multiple_steps"] += ambiguous
        return {
            "text_records": len(before),
            "left_without_11": counts["left_without_11"],
            "left_omitted_11": counts["left_omitted_11"],
            "center_recomputed_10": counts["center_recomputed_10"],
            "other_alignments": counts["other_alignments"],
            "effective_anchors": len(before),
            "multiple_steps": counts["multiple_steps"],
            "glyph_width_verified": False,
            "write_authorized": False,
            "engineering_verified": False,
        }
    except Exception:  # noqa: BLE001 - decoder errors may include drawing data.
        raise ValueError("unverified native TEXT anchors") from None
