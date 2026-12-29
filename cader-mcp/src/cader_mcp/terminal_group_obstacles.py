"""Conservative vetoes for other marks around secondary model crossings."""

from itertools import pairwise, product
from math import isfinite, ulp

from .native_block_index import _one, _rows
from .terminal_device_source import _geometry, _require
from .terminal_device_wires import _TOL
from .terminal_group_source import _MAX_RECORDS, _owner

_MAX_EXPANDED = 25_000
_EXTRA = {"INSERT", "CIRCLE", "LWPOLYLINE", "ARC"}
_PRIMARY = {"LINE", "POINT", "TEXT", "HATCH"}


class _Boxes:
    def __init__(self):
        self.bounds = []
        self.identity = None

    @property
    def cost(self):
        return len(self.bounds)

    def add(self, transform, p, q, margin=0):
        _require(self.cost < _MAX_EXPANDED and not p[2] and not q[2])
        dims = [
            (min(x, y) - margin, max(x, y) + margin)
            for x, y in zip(tuple(p)[:2], tuple(q)[:2], strict=True)
        ]
        vertices = [transform.transform((x, y, 0)) for x, y in product(*dims)]
        _require(all(not v.z and ulp(v.x) <= _TOL and ulp(v.y) <= _TOL for v in vertices))
        self.bounds.append(
            (
                min(v.x for v in vertices),
                min(v.y for v in vertices),
                max(v.x for v in vertices),
                max(v.y for v in vertices),
                self.identity,
            )
        )

    def overlapping(self, a, b, radius):
        delta = radius + _TOL
        x, y = min(a.x, b.x) - delta, min(a.y, b.y) - delta
        u, v = max(a.x, b.x) + delta, max(a.y, b.y) + delta
        for left, bottom, right, top, key in self.bounds:
            if left <= u and bottom <= v and right >= x and top >= y:
                yield key

    def blocked(self, a, b, radius, *, excluded=()):
        return any(key not in excluded for key in self.overlapping(a, b, radius))


def _polyline(row, obj):
    # Only plain XY vertices, optionally with a constant width. Never
    # approximate a bulge by its chord when excluding a possible competitor.
    d = obj.dxf
    codes = [k for k, _ in row]
    _require(int(_one(row, 90)) == len(obj) and 2 <= len(obj) <= _MAX_EXPANDED)
    _require(int(_one(row, 70)) == d.flags in (0, 1))
    _require((float(_one(row, 43)) if 43 in codes else 0) == d.const_width >= 0)
    _require(not {38, 39, 40, 41, 42, 210, 220, 230} & set(codes))
    _require(codes.count(10) == codes.count(20) == len(obj))
    _require(codes[-2 * len(obj) :] == [10, 20] * len(obj))
    for i, (x, y, *_) in enumerate(obj.get_points()):
        j = 2 * (i - len(obj))
        _require((x, y) == (float(row[j][1]), float(row[j + 1][1])))


def _verify(path, wanted, model, blocks, members):
    section = current = None
    seen = set()
    for i, row in enumerate(_rows(path)):
        _require(i < _MAX_RECORDS)
        kind = row[0][1]
        if kind == "SECTION":
            section = row[1][1]
            continue
        elif kind == "ENDSEC":
            section = None
        if section not in ("BLOCKS", "TABLES", "ENTITIES"):
            continue
        data = dict(row)
        h = data.get(5)
        if section == "BLOCKS" and kind == "BLOCK":
            current = data.get(330)
        if h in wanted:
            obj, owner, container = wanted[h]
            _require(h not in seen and kind == obj.dxftype() and section == container)
            seen.add(h)
            if container == "BLOCKS":
                _require(current == owner)
            if kind == "BLOCK_RECORD":
                _require(_one(row, 330) == owner)
            else:
                _require(_owner(row, obj, owner) == members.get(h))
            if kind == "LWPOLYLINE":
                _polyline(row, obj)
            elif kind == "ARC":
                _require(not data.keys() & {39, 210, 220, 230})
                _require(
                    tuple(obj.dxf.center)
                    == (float(_one(row, 10)), float(_one(row, 20)), float(data.get(30, 0)))
                )
                _require(obj.dxf.radius == float(_one(row, 40)))
            else:
                _geometry(row, obj, None, include_hidden=kind not in ("BLOCK", "ENDBLK"))
                if kind == "CIRCLE":
                    _require(39 not in data or float(_one(row, 39)) == 0)
        elif section == "BLOCKS" and current in blocks:
            raise ValueError("unverified block member")
        elif section == "ENTITIES" and kind not in _PRIMARY | {"ENDSEC"}:
            _require(int(_one(row, 67)) == 1 and data.get(330) != model)
        if kind == "ENDBLK":
            current = None
    _require(seen == wanted.keys())


def secondary_obstacles(doc, path, members):
    """Bounding boxes are rejection tests, never positive symbol matches."""
    from ezdxf.math import Matrix44

    boxes = _Boxes()
    wanted = {}
    blocks = set()
    model = doc.modelspace().block_record_handle
    budget = _MAX_EXPANDED

    def register(e, owner, section):
        h = e.dxf.handle
        _require(h and doc.entitydb.get(h) is e and e.dxf.owner == owner)
        value = (e, owner, section)
        _require(wanted.setdefault(h, value) == value)

    def walk(items, transform, stack, root=None):
        nonlocal budget
        for e in items:
            kind = e.dxftype()
            if not stack and kind in {"LINE", "POINT", "HATCH"}:
                continue
            budget -= 1
            _require(budget >= 0 and kind in (_EXTRA | {"LINE", "TEXT", "POINT"}))
            if stack:
                register(e, stack[-1], "BLOCKS")
            elif kind != "TEXT":
                register(e, model, "ENTITIES")
            d = e.dxf
            # A definition can occur several times. Exclusions apply only
            # to one placement and one member, never to the definition alone.
            boxes.identity = (root or d.handle, d.handle)
            _require(tuple(d.extrusion) == (0, 0, 1))
            if kind == "INSERT":
                _require(not e.attribs and d.row_count == d.column_count == 1 and len(stack) < 8)
                target = e.block()
                _require(target is not None and not target.block.dxf.flags & 12)
                owner = target.block_record_handle
                _require(owner not in stack and not target.block.dxf.base_point.z)
                blocks.add(owner)
                register(target.block_record, doc.block_records.head.dxf.handle, "TABLES")
                for boundary in (target.block, target.endblk):
                    register(boundary, owner, "BLOCKS")
                boxes.add(transform, d.insert, d.insert)
                child = e.matrix44() @ transform
                determinant = child.determinant()
                _require(all(map(isfinite, child)) and isfinite(determinant) and determinant != 0)
                walk(target, child, (*stack, owner), root or d.handle)
            elif kind == "TEXT":
                # Compare both physical anchors. This makes no claim about
                # glyph outlines in fonts that are not part of the drawing.
                _require(d.height > 0)
                for p in (d.insert, d.align_point):
                    if p is not None:
                        boxes.add(transform, p, p, 2 * d.height)
            elif kind == "POINT":
                boxes.add(transform, d.location, d.location)
            elif kind == "LINE":
                _require(not d.thickness)
                boxes.add(transform, d.start, d.end)
            elif kind == "LWPOLYLINE":
                _require(not d.elevation and not d.thickness and len(e) <= budget)
                budget -= len(e)
                vertices = [(x, y, 0) for x, y in e.get_points("xy")]
                if e.closed:
                    vertices.append(vertices[0])
                for p, q in pairwise(vertices):
                    boxes.add(transform, p, q, d.const_width)
            else:
                _require(d.radius > 0 and not d.thickness)
                boxes.add(transform, d.center, d.center, d.radius)

    walk(doc.modelspace(), Matrix44(), ())
    _verify(path, wanted, model, blocks, members)
    return boxes
