"""Raw TEXT transfer between two separately registered six-terminal panels.

The caller binds roles to the first ASCII serialization and the two digests
to the matching host run. A role such as NAME cannot be recovered from a
layer alone. Compare the measured local vectors only within exact keys.
This does not measure a font or rule out a common error in both reads.
"""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations
from math import dist

import eagle_native_chain as chain
from cader_mcp.native_dimstyle import _one, _require
from eagle_native_text import _adjacent, _fields, _style

_LEFT = (0, 0)
_TURNS = {(0, 1), (90, 1), (180, 1), (270, 1), (0, -1), (270, -1)}
_ROLES = {
    "REF": {"NAME", "VALUE", "custom"},
    "NET": {"NET"},
    "NOTES": {"NOTES"},
    "PINS": {"pin", "pad"},
}
_TOL = 1e-9


@dataclass(frozen=True, repr=False)
class Panel:
    source: bytes
    native: bytes
    source_sha256: str
    native_sha256: str
    roles: dict[str, str]


@dataclass(frozen=True, repr=False)
class _Key:
    layer: str
    semantic: str
    transform: tuple | None
    align: tuple
    angle: float
    flags: int
    explicit: bool
    height: float
    width: float
    literal: str | None


@dataclass(frozen=True, repr=False)
class _Observation:
    handle: str
    text: str
    local: tuple
    world: tuple
    shift: tuple | None


def _rotate(x, y, degrees):
    return {0: (x, y), 90: (-y, x), 180: (-x, -y), 270: (y, -x)}[degrees % 360]


def _world(point, angle, flags, transform):
    """Check both transformed basis vectors, including both reflection bits."""
    (turn, sign), (x, y) = transform

    def linear(u, v):
        return _rotate(sign * u, v, turn)

    a = linear(*_rotate(-1 if flags & 2 else 1, 0, angle))
    b = linear(*_rotate(0, -1 if flags & 4 else 1, angle))
    _require(a in ((1, 0), (0, 1)) and b == (-a[1], a[0]))
    dx, dy = linear(*point)
    return dx + x, dy + y


def _layers(tables):
    out = {}
    needed = _ROLES.keys() | {"DEVICE", "0"}
    for row in tables:
        if row[0] != (0, "LAYER"):
            continue
        name = _one(row, 2)
        _require(name.upper() not in out)
        if name.upper() in needed:
            base = (0, 5, 330, 100, 100, 2, 70, 62, 6, 370, 390, 347)
            _require(chain._codes(row) in (base, (*base, 348)))
            _require(name == name.upper() and str(_one(row, 70)) == "0")
            _require(int(_one(row, 62)) > 0 and _one(row, 6).upper() == "CONTINUOUS")
        out[name.upper()] = tuple(str(_one(row, k)) for k in (5, 2, 62, 370))
    _require(needed <= out.keys())
    return out


def _controls(sections, native):
    identity = chain._inventory(sections, native)
    model, names, model_rows, n = identity
    _require(n == len(names) == 6 and len(model_rows) == 95)
    transforms = {}
    axes = {}
    boundaries = []
    for row in sections["ENTITIES"]:
        if row[0][1] == "INSERT":
            d = _fields(row)
            owner = names[d[2]]
            _require(owner not in transforms and d[8] == "DEVICE" and d[30] == 0)
            _require(abs(d[10]) <= 1e6 and abs(d[20]) <= 1e6)
            transforms[owner] = (d.get(50, 0), d.get(41, 1)), (d[10], d[20])
        elif row[0][1] == "ATTRIB":
            _require(_one(row, 8) == _one(row, 2) == "REF")
        else:
            _require(row[0][1] in ("TEXT", "SEQEND"))
    _require({item[0] for item in transforms.values()} == _TURNS)
    for row in sections["BLOCKS"]:
        kind = row[0][1]
        owner = _one(row, 330)
        if kind in ("BLOCK", "ENDBLK") and owner in transforms:
            codes = (0, 5, 330, 100, 8, 100)
            if kind == "BLOCK":
                codes += (2, 70, 10, 20, 30, 3, 1)
            _require(chain._codes(row) == codes and _one(row, 8) == "0")
            _require(row[3] == (100, "AcDbEntity"))
            marker = "AcDbBlockBegin" if kind == "BLOCK" else "AcDbBlockEnd"
            _require(row[5] == (100, marker))
            boundaries.append((kind, owner, _one(row, 5)))
        if kind == "BLOCK":
            _require(all(float(_one(row, k)) == 0 for k in (10, 20, 30, 70)))
        elif kind == "LINE":
            _require(owner not in axes and _one(row, 8) == "0")
            _require(
                chain._codes(row) == (0, 5, 330, 100, 8, 100, 10, 20, 30, 11, 21, 31)
            )
            _require(row[3] == (100, "AcDbEntity") and row[5] == (100, "AcDbLine"))
            _require(tuple(float(v) for _, v in row[6:]) == (0, 0, 0, 1, 2, 0))
            axes[owner] = _one(row, 5)
        else:
            _require(kind in ("TEXT", "ENDBLK"))
    _require(axes.keys() == transforms.keys())
    tables = sections["TABLES"]
    controls = identity, _style(tables), _layers(tables), axes, boundaries
    texts = []
    for section, rows in sections.items():
        for row in rows:
            if row[0][1] != "TEXT":
                continue
            owner = _one(row, 330)
            _require(
                (section == "BLOCKS" and owner in transforms)
                or (section == "ENTITIES" and owner == model)
            )
            texts.append(row)
    _require(len(texts) == 119)
    return controls, transforms, texts


def _label(row, native):
    d = _fields(row)
    turn, flags = d.get(50, 0), d.get(71, 0)
    align = h, v = d.get(72, 0), d.get(73, 0)
    _require(align in (_LEFT, (1, 0), (2, 0), (1, 2)))
    _require(turn in (0, 90) and flags in (0, 2, 6))
    _require(d[1] and d[1].isascii() and d[1].isprintable() and d[1] == d[1].strip())
    _require(0 < d[40] <= 1000 and d[41] == 0.81)
    _require(d[30] == d.get(31, 0) == 0)
    _require(all(abs(d.get(k, 0)) <= 1e6 for k in (10, 20, 11, 21)))
    _require([s for k, s in row if k == 100] == ["AcDbEntity", "AcDbText", "AcDbText"])
    second = align != _LEFT or (not native and d[8] in ("REF", "NET"))
    order = [0, 5, 330, 100, 8, 100, 10, 20, 30, 40, 1]
    if turn:
        order.append(50)
    order.append(41)
    if flags:
        order.append(71)
    if h:
        order.append(72)
    if second:
        order.extend((11, 21, 31))
    order.append(100)
    if v:
        order.append(73)
    _require(chain._codes(row) == tuple(order))
    if second and not native:
        _require((d[10], d[20]) == (d[11], d[21]))
    return d


def _measure(first, reopened, roles, transforms):
    a, b = _label(first, False), _label(reopened, True)
    _require(all(a.get(k) == b.get(k) for k in (5, 330, 8, 1, 41, 50, 71, 72, 73)))
    _require(_adjacent(a[40], b[40]))
    layer = a[8]
    semantic = roles[a[5]]
    _require(semantic in _ROLES[layer])
    context = transforms.get(a[330])
    _require(layer == "NOTES" or (layer == "PINS") == (context is not None))
    angle, flags = a.get(50, 0), a.get(71, 0)
    align = a.get(72, 0), a.get(73, 0)
    local = a[10], a[20]
    transform = context or ((0, 1), (0, 0))
    world = _world(local, angle, flags, transform)
    anchor = 10 if align == _LEFT else 11
    actual = b[anchor], b[anchor + 10]
    _require(all(_adjacent(x, y) for x, y in zip(local, actual, strict=True)))
    _require(dist(world, _world(actual, angle, flags, transform)) <= _TOL)
    key = _Key(
        layer,
        semantic,
        context[0] if context else None,
        align,
        angle,
        flags,
        11 in a,
        a[40],
        a[41],
        None if align == _LEFT else a[1],
    )
    shift = None
    if align != _LEFT:
        # Measure rather than predict the horizontal displacement. No glyph
        # width, character-count lookup or offset from a fixture is used.
        dx, dy = _rotate(b[10] - b[11], b[20] - b[21], -angle)
        _require((dx if flags & 2 else -dx) > _TOL)
        if align[1]:
            _require((dy if flags & 4 else -dy) > _TOL)
        else:
            _require(abs(dy) <= _TOL)
        shift = dx, dy
    return key, _Observation(a[5], a[1], local, world, shift)


def _capture(panel):
    _require(
        type(panel) is Panel and type(panel.roles) is dict and len(panel.roles) == 119
    )
    roles = panel.roles.copy()
    _require(all(type(k) is str and type(v) is str for k, v in roles.items()))
    _require(type(panel.source) is bytes and 0 < len(panel.source) <= chain.base._LIMIT)
    _require(
        type(panel.source_sha256) is str
        and sha256(panel.source).hexdigest() == panel.source_sha256
    )
    a, transforms, texts = _controls(chain._ascii_sections(panel.source), False)
    b, converted, result = _controls(
        chain._binary_sections(panel.native, panel.native_sha256), True
    )
    _require(a == b and transforms == converted)
    seen = {}
    for first, reopened in zip(texts, result, strict=True):
        key, entry = _measure(first, reopened, roles, transforms)
        _require(key not in seen)
        seen[key] = entry
    _require({entry.handle for entry in seen.values()} == roles.keys())
    _require(
        all(dist(x.world, y.world) > _TOL for x, y in combinations(seen.values(), 2))
    )
    _require(
        Counter(k.align for k in seen) == {_LEFT: 17, (1, 2): 25, (1, 0): 2, (2, 0): 75}
    )
    _require(sum(k.explicit for k in seen if k.align == _LEFT) == 10)
    return seen


def _summary(observations):
    return {
        "texts": len(observations),
        "left_keys": sum(v.shift is None for v in observations.values()),
        "left_omitted_11": sum(k.explicit for k in observations if k.align == _LEFT),
        "derived_keys": sum(v.shift is not None for v in observations.values()),
        "contexts": len(_TURNS),
        "glyph_width_verified": False,
        "shared_bias_excluded": False,
        "write_authorized": False,
        "engineering_verified": False,
    }


def inspect(
    source: bytes,
    native: bytes,
    *,
    source_sha256: str,
    native_sha256: str,
    roles: dict[str, str],
) -> dict:
    """Observe a single panel without disclosing its literal keys or vectors."""
    try:
        return _summary(
            _capture(Panel(source, native, source_sha256, native_sha256, roles))
        )
    except Exception:  # noqa: BLE001 - suppress parser payloads
        raise ValueError("unverified panel text") from None


def compare(a: Panel, b: Panel) -> dict:
    """Recompute both observations. A and B must use independent text positions."""
    try:
        first, second = _capture(a), _capture(b)
        _require(first.keys() == second.keys())
        _require(
            {v.handle for v in first.values()}.isdisjoint(
                v.handle for v in second.values()
            )
        )
        _require(
            all(
                dist(x.world, y.world) > _TOL
                for x in first.values()
                for y in second.values()
            )
        )
        different = transferred = 0
        for key, left in first.items():
            right = second[key]
            _require(dist(left.local, right.local) > _TOL)
            if left.shift is None:
                different += left.text != right.text
            else:
                _require(dist(left.shift, right.shift) <= _TOL)
                transferred += 1
        _require(different == 14 and transferred == 102)
        return {
            **_summary(first),
            "transferred_keys": transferred,
            "left_alternate_texts": different,
        }
    except Exception:  # noqa: BLE001 - suppress parser payloads
        raise ValueError("unverified panel text") from None
