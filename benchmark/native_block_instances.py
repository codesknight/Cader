"""Offline comparison of model INSERTs and nested definition members.

Usage: native_block_instances.py engineering-UUID engineering-UUID|alternate-UUID

Both exports must have complete section boundaries. The first must also have
a replayable native read receipt. Use the same private input layout as
native_alternate_read.py. This study never imports a partial drawing, emits
a handle, repairs a file, or infers an unobserved block reference.
"""

import json
import logging
import math
import sys
from collections import Counter
from dataclasses import dataclass, field

if __package__:
    from . import native_alternate_read as exports
else:
    import native_alternate_read as exports

MAX_DEPTH = 16
MAX_NODES = 50000
MAX_TAGS = 500000
MAX_EXPANDED_TAGS = 2000000
TOL = 1e-7
BASIS = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
SUPPORTED = {"INSERT", "LINE", "CIRCLE", "ARC", "POINT", "TEXT"}
_one = exports._one
require = exports.require


def _number(value):
    require(value is not None)
    number = float(value)
    require(math.isfinite(number))
    return number


def _point(row, key=10):
    return (
        _number(_one(row, key)),
        _number(_one(row, key + 10)),
        _number(_one(row, key + 20, 0)),
    )


def _positive_z(row):
    require(sum(k in (210, 220, 230) for k, _ in row) in (0, 3))
    return tuple(
        _number(_one(row, k, v))
        for k, v in zip((210, 220, 230), (0, 0, 1), strict=True)
    ) == (0.0, 0.0, 1.0)


def _fields(row):
    # Preserve order, including repeated tags, reactor data and XDATA.
    # Numeric formatting differences are handled only on numeric codes.
    tags = []
    for key, value in row:
        if (
            10 <= key <= 59
            or 110 <= key <= 149
            or 210 <= key <= 239
            or 460 <= key <= 469
            or 1010 <= key <= 1059
        ):
            value = _number(value)
        elif (
            60 <= key <= 99
            or 160 <= key <= 179
            or 270 <= key <= 299
            or 370 <= key <= 389
            or 420 <= key <= 429
            or 440 <= key <= 459
            or 1060 <= key <= 1071
        ):
            value = int(value)
        tags.append((key, value))
    return tuple(tags)


def _agree(left, right):
    if len(left) != len(right):
        return False
    for (k, a), (j, b) in zip(left, right, strict=True):
        if k != j:
            return False
        if isinstance(a, float):
            # Account for the decimal spelling of binary floating-point tags.
            if abs(a - b) > min(TOL, max(1e-11, 8 * math.ulp(a), 8 * math.ulp(b))):
                return False
        elif a != b:
            return False
    return True


@dataclass(frozen=True)
class Transform:
    xx: float = 1.0
    xy: float = 0.0
    yx: float = 0.0
    yy: float = 1.0
    zz: float = 1.0
    tx: float = 0.0
    ty: float = 0.0
    tz: float = 0.0

    def point(self, p):
        x, y, z = p
        result = (
            self.xx * x + self.xy * y + self.tx,
            self.yx * x + self.yy * y + self.ty,
            self.zz * z + self.tz,
        )
        require(all(map(math.isfinite, result)))
        return result

    def nested(self, row, base):
        # +Z OCS only. Translate the definition's base to the origin,
        # then apply signed scale, rotation, insertion and the parent map.
        sx, sy, sz = (_number(_one(row, k, 1)) for k in (41, 42, 43))
        require(all(1e-12 < abs(v) < 1e9 for v in (sx, sy, sz)))
        angle = math.radians(_number(_one(row, 50, 0)))
        c, s = math.cos(angle), math.sin(angle)
        ax, bx, ay, by = sx * c, -sy * s, sx * s, sy * c
        x, y, z = _point(row)
        u, v, w = base
        return Transform(
            self.xx * ax + self.xy * ay,
            self.xx * bx + self.xy * by,
            self.yx * ax + self.yy * ay,
            self.yx * bx + self.yy * by,
            self.zz * sz,
            *self.point((x - ax * u - bx * v, y - ay * u - by * v, z - sz * w)),
        )


def _shape(row):
    kind = row[0][1]
    if (
        kind not in SUPPORTED
        or not _positive_z(row)
        or _number(_one(row, 39, 0)) != 0.0
    ):
        return ()
    p = _point(row)
    if kind == "LINE":
        return p, _point(row, 11)
    if kind == "POINT":
        return (p,)
    if kind == "TEXT":
        # Check stored anchors and raw fields only, never rendered glyphs.
        if not any(k in (11, 21, 31) for k, v in row):
            return (p,)
        return p, _point(row, 11)
    require(kind in ("CIRCLE", "ARC"))
    x, y, z = p
    r = _number(_one(row, 40))
    require(r > 0)
    points = [p, (x + r, y, z), (x, y + r, z)]
    if kind == "ARC":
        for key in (50, 51):
            angle = math.radians(_number(_one(row, key)))
            points.append((x + r * math.cos(angle), y + r * math.sin(angle), z))
    return tuple(points)


@dataclass
class Node:
    kind: str
    owner: str
    target: str | None
    points: tuple


@dataclass
class Frame:
    index: exports.Index
    rows: dict = field(default_factory=dict)
    blocks: dict = field(default_factory=dict)
    records: dict = field(default_factory=dict)
    layouts: set = field(default_factory=set)
    roots: list = field(default_factory=list)
    reached: set = field(default_factory=set)
    nodes: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    transforms: Counter = field(default_factory=Counter)
    expanded_tags: int = 0

    def _load(self, data):
        rows = (
            exports.truncation._rows(data)
            if data.startswith(exports.BINARY)
            else exports._ascii(data)
        )
        section = None
        tags = 0
        for row in rows:
            kind = row[0][1]
            if kind == "SECTION":
                section = row[1][1]
                continue
            if kind == "ENDSEC":
                section = None
                continue
            if section == "TABLES" and kind == "BLOCK_RECORD":
                key = _one(row, 5)
                self.records[key] = row
                if _one(row, 340, "0") != "0":
                    self.layouts.add(key)
            elif section == "BLOCKS" and kind == "BLOCK":
                self.blocks[exports._owner(row)] = row
            elif section == "BLOCKS" and kind != "ENDBLK":
                self.rows[_one(row, 5)] = row
            elif section == "ENTITIES" and kind == "INSERT":
                key = _one(row, 5)
                if key not in self.index.model_items:
                    continue
                self.rows[key] = row
                self.roots.append(key)
            else:
                continue
            tags += len(row)
            require(tags <= MAX_TAGS)
        require(self.roots and self.index.model in self.layouts)
        require(self.records.keys() == self.blocks.keys() == self.index.records.keys())

    def _visit(self, path, owner, active, world):
        require(
            len(path) <= MAX_DEPTH
            and len(self.nodes) < MAX_NODES
            and path not in self.nodes
        )
        h = path[-1]
        row = self.rows[h]
        self.expanded_tags += len(row)
        require(self.expanded_tags <= MAX_EXPANDED_TAGS)
        kind = row[0][1]
        require(exports._owner(row) == owner)
        if kind in SUPPORTED:
            # Exclude a late extra pointer pretending to be an owner.
            parts = [i for i, (key, value) in enumerate(row) if key == 100]
            require(parts and not any(key == 330 for key, value in row[parts[0] :]))
        if h not in self.metadata:
            self.metadata[h] = _fields(row)
        if kind != "INSERT":
            points = tuple(world.point(p) for p in _shape(row))
            self.nodes[path] = Node(kind, owner, None, points)
            return
        require(_positive_z(row) and _number(_one(row, 39, 0)) == 0.0)
        require(
            int(_one(row, 66, 0)) == 0
            and all(int(_one(row, k, 1)) == 1 for k in (70, 71))
        )
        name = _one(row, 2)
        target = self.index.reverse.get(h)
        require(target and target not in self.layouts and target not in active)
        require(
            self.index.records[target] == name
            and self.index.definitions[target] in (0, 1, 2, 3)
        )
        self.expanded_tags += len(self.blocks[target])
        require(self.expanded_tags <= MAX_EXPANDED_TAGS)
        base = _point(self.blocks[target])
        frame = world.nested(row, base)
        self.nodes[path] = Node(
            "INSERT", owner, target, tuple(frame.point(p) for p in BASIS)
        )
        self.reached.add(target)
        self.transforms["rotated"] += int(_number(_one(row, 50, 0)) % 360 != 0)
        scale = [_number(_one(row, k, 1)) for k in (41, 42, 43)]
        self.transforms["scaled"] += int(any(a != 1.0 for a in scale))
        self.transforms["mirrored_xy"] += int(scale[0] * scale[1] < 0.0)
        self.transforms["nonuniform_xy"] += int(abs(scale[0]) != abs(scale[1]))
        self.transforms["offset_base"] += int(any(base))
        for member, child in self.index.members[target]:
            require(self.index.kinds[child] == member)
            self._visit((*path, child), target, active | {target}, frame)

    def build(self, data):
        self._load(data)
        for key in self.roots:
            self._visit((key,), self.index.model, set(), Transform())
        for h, target in self.index.reverse.items():
            if target in self.reached:
                require(
                    h in self.index.inserts
                    and self.index.inserts[h][0] == self.index.records[target]
                )
        return self

    def coverage(self):
        leaves = [node for node in self.nodes.values() if node.kind != "INSERT"]
        checked = Counter(n.kind for n in leaves if n.points)
        members = {p[-1] for p in self.nodes if len(p) > 1}
        supported = {p[-1] for p, n in self.nodes.items() if len(p) > 1 and n.points}
        definitions = self.index.records.keys() - self.layouts
        return {
            "model_entities": len(self.index.model_items),
            "model_insert_roots": len(self.roots),
            "model_entities_outside_scope": len(self.index.model_items)
            - len(self.roots),
            "all_block_records": len(self.records),
            "layout_records": len(self.layouts),
            "definition_records": len(definitions),
            "reached_definitions": len(self.reached),
            "reached_anonymous_definitions": sum(
                bool(self.index.definitions[k] & 1) for k in self.reached
            ),
            "unreached_definitions": len(definitions - self.reached),
            "all_definition_members": sum(
                len(self.index.members[h]) for h in definitions
            ),
            "distinct_reached_members": len(members),
            "distinct_checked_members": len(supported),
            "distinct_unsupported_members": len(members - supported),
            "max_insert_depth": max(
                len(p) for p, n in self.nodes.items() if n.kind == "INSERT"
            ),
            "distinct_nested_inserts": sum(
                self.index.kinds[h] == "INSERT" for h in members
            ),
            "expanded_insert_instances": len(self.nodes) - len(leaves),
            "expanded_leaf_instances": len(leaves),
            "checked_leaf_instances": sum(checked.values()),
            "unsupported_leaf_instances": len(leaves) - sum(checked.values()),
            "checked_by_type": dict(sorted(checked.items())),
            "insert_transforms": dict(self.transforms),
        }


def _decoded_points(entity, kind):
    d = entity.dxf
    if kind == "INSERT":
        return BASIS
    if kind == "LINE":
        return d.start, d.end
    if kind == "POINT":
        return (d.location,)
    if kind == "TEXT":
        return (d.insert, d.align_point) if d.hasattr("align_point") else (d.insert,)
    require(kind in ("ARC", "CIRCLE"))
    points = [d.center, d.center + (d.radius, 0, 0), d.center + (0, d.radius, 0)]
    if kind == "ARC":
        points.extend((entity.start_point, entity.end_point))
    return points


def _near(left, right):
    return len(left) == len(right) and all(
        math.dist(a, b) <= TOL for a, b in zip(left, right, strict=True)
    )


def _independent(frame, doc):
    # Second implementation on the verified native export. Apply library
    # matrices successively, innermost first, without our composed matrix.
    matrices = {}
    verified = 0
    for path, node in frame.nodes.items():
        entity = doc.entitydb[path[-1]]
        require(entity.dxftype() == node.kind and entity.dxf.owner == node.owner)
        if node.kind == "INSERT":
            block = entity.block()
            require(block is not None and block.block_record_handle == node.target)
            matrices[path[-1]] = entity.matrix44()
        if not node.points:
            continue
        chain = path if node.target else path[:-1]
        observed = []
        for point in _decoded_points(entity, node.kind):
            for handle in reversed(chain):
                point = matrices[handle].transform(point)
            observed.append(tuple(point))
        require(_near(node.points, observed))
        verified += 1
    return verified


def _definition_checks(left, right):
    # Serialize no object identifiers. A permutation of established reverse
    # links is observable, but does not by itself change their membership.
    changed = fields = order = permutations = positions = 0
    for h in left.reached & right.reached:
        a, b = _fields(left.records[h]), _fields(right.records[h])
        before, after = (tuple(v for k, v in row if k == 331) for row in (a, b))
        headers_same = _agree(_fields(left.blocks[h]), _fields(right.blocks[h]))
        members_same = left.index.members[h] == right.index.members[h]
        table_same = _agree(a, b)
        if headers_same and members_same and table_same:
            continue
        changed += 1
        order += int(not members_same)
        if (
            headers_same
            and members_same
            and before != after
            and sorted(before) == sorted(after)
            and _agree(
                *(tuple((k, None if k == 331 else v) for k, v in row) for row in (a, b))
            )
        ):
            permutations += 1
            positions += sum(x != y for x, y in zip(before, after, strict=True))
        else:
            fields += int(not headers_same or not table_same)
    return {
        "changed_definition_metadata_or_order": changed,
        "changed_definition_fields_except_pure_reverse_order": fields,
        "changed_member_sequence_or_set": order,
        "reverse_order_only_definitions": permutations,
        "reverse_order_changed_positions": positions,
    }


def _compare(left, right):
    shared = left.nodes.keys() & right.nodes.keys()
    changed = checked = anchors = unsupported = 0
    for path in shared:
        a, b = left.nodes[path], right.nodes[path]
        if (a.kind, a.owner, a.target) != (b.kind, b.owner, b.target):
            changed += 1
        elif not (a.points and b.points):
            unsupported += 1
        else:
            checked += 1
            anchors += int(not _near(a.points, b.points))
    fields = sum(
        not _agree(left.metadata[h], right.metadata[h])
        for h in left.metadata.keys() & right.metadata.keys()
    )
    definitions = _definition_checks(left, right)
    permutations = definitions["reverse_order_only_definitions"]
    missing = len(left.nodes) - len(shared)
    extra = len(right.nodes) - len(shared)
    different = bool(
        missing
        or extra
        or changed
        or anchors
        or fields
        or definitions["changed_definition_metadata_or_order"] != permutations
        or left.reached != right.reached
    )
    return {
        "status": "differences"
        if different
        else "partial"
        if unsupported
        else "consistent_except_reverse_order"
        if permutations
        else "consistent_within_scope",
        "missing_instance_paths": missing,
        "additional_instance_paths": extra,
        "changed_owner_type_or_target": changed,
        "shared_instance_paths": len(shared),
        "compared_point_sets": checked,
        "changed_point_sets": anchors,
        "unsupported_common_paths": unsupported,
        "changed_member_or_insert_fields": fields,
        **definitions,
        "absolute_point_tolerance": TOL,
    }


def compare(primary, alternate):
    require(primary != alternate)
    first = exports.Inputs(primary)
    second = exports.Inputs(alternate)
    index, role = exports._native(first, False)
    source = first.files[first.folder / "source.dwg"][0]
    other, basis = exports._second(second, source)
    path = "dwg-read/database.dxf"
    left = Frame(index).build(first.read(path, exports.LIMIT))
    right = Frame(other).build(
        second.read(path if basis == role else "result.dxf", exports.LIMIT)
    )
    for frame, bundle in ((left, first), (right, second)):
        if exports.reverse.RUN.fullmatch(bundle.folder.name):
            survey = exports.dwg._survey(bundle.folder / "dwg-read")
            require(all(survey.get(h) == "INSERT" for h in frame.roots))
    # Do not give a supplied export to a high-level document loader.
    doc = exports.dwg._database(first.folder / path)
    verified = _independent(left, doc)
    result = {
        "schema": "cader.block-instance-comparison.v1",
        "scope": "reachable_model_insert_members_positive_z",
        "reference_basis": role,
        "comparison_basis": basis,
        "source_bytes_equal": True,
        "reference": left.coverage(),
        "comparison": right.coverage(),
        "reference_surveyed_roots": len(left.roots),
        "comparison_surveyed_roots": len(right.roots) if basis == role else None,
        "reference_loader_point_sets": verified,
        "instance_checks": _compare(left, right),
        "text_anchors_only": True,
        "glyph_rendering_verified": False,
        "independent_producer_verified": False,
        "repair_excluded": False,
        "source_btr_state_verified": False,
        "lossless_verified": False,
        "geometry_verified": False,
        "complete_database": False,
        "engineering_verified": False,
        "signoff_verified": False,
        "plot_verified": False,
        "review_only": True,
        "write_authorized": False,
        "ok": False,
        "retry": False,
    }
    first.check()
    second.check()
    return result


def main(argv):
    disabled = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        require(len(argv) == 2)
        result = compare(*argv)
    except Exception:  # noqa: BLE001
        print('{"status":"unverified"}')
        return 1
    finally:
        logging.disable(disabled)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
