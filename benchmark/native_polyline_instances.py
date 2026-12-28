"""Offline, opt-in checks for open, two-vertex LWPOLYLINE block members.

Usage: native_polyline_instances.py engineering-UUID engineering-UUID|alternate-UUID

The old INSERT study deliberately leaves these members unsupported. Reuse
its graph, receipt checks and matrix validation. Add directed centerline
and local half-width samples, never glyphs, joins or rendered geometry.
"""

import json
import logging
import math
import sys
from dataclasses import dataclass

if __package__:
    from . import native_block_instances as blocks
else:
    import native_block_instances as blocks

exports = blocks.exports
require = exports.require
MAX_SEGMENTS = 4096
STATIONS = (0.0, 0.25, 0.5, 0.75, 1.0)


@dataclass(frozen=True)
class Segment:
    start: tuple
    end: tuple
    widths: tuple
    bulge: float
    terminal: tuple


def _segment(row):
    # Exactly one open segment in the +Z plane. Attribute order matters:
    # the second vertex's outgoing fields never belong to the first edge.
    codes = tuple(k for k, _ in row)
    require(codes[:8] == (0, 5, 330, 100, 8, 100, 90, 70))
    require(
        row[0][1] == "LWPOLYLINE"
        and row[3][1] == "AcDbEntity"
        and row[5][1] == "AcDbPolyline"
        # Decimal DXF right-aligns these integer fields with ASCII spaces.
        and str(row[6][1]).lstrip(" ") == "2"
        and str(row[7][1]).lstrip(" ") == "0"
    )
    tail = codes[8:]
    require(
        tail
        in (
            (43, 10, 20, 10, 20),
            (43, 10, 20, 42, 10, 20, 42),
            (10, 20, 40, 41, 10, 20, 40, 41),
        )
    )
    values = [blocks._number(v) for k, v in row[8:]]
    if tail[0] == 43:
        w = values.pop(0)
        widths = (w, w)
        stride = len(values) // 2
        start = tuple(values[:2])
        end = tuple(values[stride : stride + 2])
        bulge = values[2] if stride == 3 else 0.0
        terminal = (0.0, 0.0, values[-1] if stride == 3 else 0.0)
    else:
        start = tuple(values[:2])
        end = tuple(values[4:6])
        widths = tuple(values[2:4])
        bulge = 0.0
        terminal = (*values[6:8], 0.0)
    require(min(*widths, *terminal[:2]) >= 0 and max(widths) > 0)
    require(math.dist(start, end) > 1e-9)
    require(bulge == 0 or 1e-6 <= abs(bulge) <= 1e6)
    return Segment(start, end, widths, bulge, terminal)


def _local(segment):
    x, y = segment.start
    dx, dy = segment.end[0] - x, segment.end[1] - y
    length = math.hypot(dx, dy)
    b = segment.bulge
    if b:
        # Signed sagitta is b times the half-chord. Retain major sweeps.
        k = (1 - b * b) / (4 * b)
        cx, cy = x + dx / 2 - dy * k, y + dy / 2 + dx * k
        radius = length * (1 + b * b) / (4 * abs(b))
        require(max(segment.widths) < 2 * radius)
        scale = -math.copysign(1.0, b) / radius
    for t in STATIONS:
        if b:
            angle = t * 4 * math.atan(b)
            c, s = math.cos(angle), math.sin(angle)
            rx, ry = c * (x - cx) - s * (y - cy), s * (x - cx) + c * (y - cy)
            px, py = cx + rx, cy + ry
            nx, ny = rx * scale, ry * scale
        else:
            px, py = x + dx * t, y + dy * t
            nx, ny = -dy / length, dx / length
        half = ((1 - t) * segment.widths[0] + t * segment.widths[1]) / 2
        yield (px, py, 0.0)
        yield (px + nx * half, py + ny * half, 0.0)
        yield (px - nx * half, py - ny * half, 0.0)


@dataclass(frozen=True)
class Sample:
    segment: Segment
    mirrored: bool
    points: tuple


def _sample(segment, world):
    det = world.xx * world.yy - world.xy * world.yx
    require(math.isfinite(det) and abs(det) > 1e-15)
    points = tuple(world.point(p) for p in _local(segment))
    require(
        blocks._near(
            (points[0], points[-3]),
            tuple(world.point((*p, 0)) for p in (segment.start, segment.end)),
        )
    )
    if segment.bulge:
        # A reflection reverses the directed arc through these stations.
        a, b, c = points[0], points[3], points[6]
        cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        require(math.isfinite(cross) and abs(cross) > blocks.TOL * math.dist(a, c))
        require((cross < 0) == ((det < 0) != (segment.bulge < 0)))
    return Sample(segment, det < 0, points)


class Frame(blocks.Frame):
    def __init__(self, index):
        super().__init__(index)
        self.samples = {}

    def _visit(self, path, owner, active, world):
        super()._visit(path, owner, active, world)
        if self.nodes[path].kind == "LWPOLYLINE":
            require(len(self.samples) < MAX_SEGMENTS)
            self.samples[path] = _sample(_segment(self.rows[path[-1]]), world)

    def counts(self):
        rows = {p[-1]: s.segment for p, s in self.samples.items()}
        arcs = [r for r in rows.values() if r.bulge]
        return {
            "distinct_segments": len(rows),
            "distinct_straights": len(rows) - len(arcs),
            "distinct_tapers": sum(r.widths[0] != r.widths[1] for r in rows.values()),
            "distinct_arcs": len(arcs),
            "distinct_negative_bulges": sum(r.bulge < 0 for r in arcs),
            "distinct_major_arcs": sum(abs(r.bulge) > 1 for r in arcs),
            "distinct_semicircles": sum(abs(r.bulge) == 1 for r in arcs),
            "distinct_minor_arcs": sum(abs(r.bulge) < 1 for r in arcs),
            "distinct_nonzero_terminal_fields": sum(
                any(r.terminal) for r in rows.values()
            ),
            "roots_with_segments": len({p[0] for p in self.samples}),
            "expanded_segments": len(self.samples),
            "expanded_arcs": sum(bool(s.segment.bulge) for s in self.samples.values()),
            "expanded_mirrored_arcs": sum(
                s.mirrored and bool(s.segment.bulge) for s in self.samples.values()
            ),
            "expanded_nested_segments": sum(len(p) > 2 for p in self.samples),
            "remaining_unsupported_paths": self.coverage()["unsupported_leaf_instances"]
            - len(self.samples),
        }


def _decoded(entity, segment):
    # Independent centerline from the library's decomposition. The library
    # emits ARC counterclockwise; recover the original traversal direction.
    require(entity.dxftype() == "LWPOLYLINE" and not entity.closed)
    first, last = entity.get_points("xyseb")
    width = entity.dxf.get("const_width", 0.0)
    widths = (width, width) if width else tuple(first[2:4])
    require(tuple(first[:2]) == segment.start and tuple(last[:2]) == segment.end)
    require(widths == segment.widths and first[4] == segment.bulge)
    require(tuple(last[2:]) == segment.terminal)
    (primitive,) = entity.virtual_entities()
    if first[4]:
        require(primitive.dxftype() == "ARC")
        points = list(primitive.vertices(primitive.angles(5)))
        if first[4] < 0:
            points.reverse()
        inward = 1 if first[4] > 0 else -1
        normals = [(primitive.dxf.center - p).normalize() * inward for p in points]
    else:
        require(primitive.dxftype() == "LINE")
        start, end = primitive.dxf.start, primitive.dxf.end
        points = [start.lerp(end, i / 4) for i in range(5)]
        normals = [(end - start).orthogonal().normalize()] * 5
    # Width is an independent local offset convention, not stroke rendering.
    for i, (point, n) in enumerate(zip(points, normals, strict=True)):
        offset = n * ((widths[0] + i * (widths[1] - widths[0]) / 4) / 2)
        yield point
        yield point + offset
        yield point - offset


def _independent(frame, doc):
    checked = blocks._independent(frame, doc)
    for path, sample in frame.samples.items():
        entity = doc.entitydb[path[-1]]
        matrices = [doc.entitydb[h].matrix44() for h in reversed(path[:-1])]
        observed = []
        for point in _decoded(entity, sample.segment):
            for matrix in matrices:
                point = matrix.transform(point)
            observed.append(tuple(point))
        require(blocks._near(sample.points, observed))
    return checked


def study(left, right, doc):
    require(left.samples and right.samples)
    verified = _independent(left, doc)
    baseline = blocks._compare(left, right)
    shared = left.samples.keys() & right.samples.keys()
    changed = flipped = inexact = above_nano = outside = 0
    for path in shared:
        a, b = left.samples[path], right.samples[path]
        # A tolerance match is not exact equality. Emit only aggregate
        # counts; no object identifiers, coordinates or point distances.
        errors = [math.dist(u, v) for u, v in zip(a.points, b.points, strict=True)]
        require(all(map(math.isfinite, errors)))
        changed += int(max(errors) > blocks.TOL)
        inexact += sum(d != 0 for d in errors)
        above_nano += sum(d > 1e-9 for d in errors)
        outside += sum(d > blocks.TOL for d in errors)
        flipped += int(a.mirrored != b.mirrored)
    lc, rc = left.counts(), right.counts()
    if (
        baseline["status"] == "differences"
        or changed
        or flipped
        or left.samples.keys() != right.samples.keys()
    ):
        status = "differences"
    elif lc["remaining_unsupported_paths"] or rc["remaining_unsupported_paths"]:
        status = "partial"
    elif baseline["reverse_order_only_definitions"]:
        status = "sampled_except_reverse_order"
    else:
        status = "sampled_within_scope"
    return {
        "schema": "cader.polyline-instance-comparison.v1",
        "status": status,
        "base_checks": baseline,
        "reference_base": left.coverage(),
        "comparison_base": right.coverage(),
        "reference_segments": lc,
        "comparison_segments": rc,
        "reference_loader_base_point_sets": verified,
        "reference_loader_segment_point_sets": len(left.samples),
        "shared_segment_paths": len(shared),
        "changed_segment_samples": changed,
        "nonidentical_points": inexact,
        "points_over_1e_9": above_nano,
        "points_outside_tolerance": outside,
        "changed_handedness": flipped,
        "stations_per_segment": len(STATIONS),
        "samples_per_station": 3,
        "local_half_width_offsets": True,
        "stroke_rendering_verified": False,
        "glyph_rendering_verified": False,
        "geometry_verified": False,
        "independent_producer_verified": False,
        "source_btr_state_verified": False,
        "lossless_verified": False,
        "repair_excluded": False,
        "complete_database": False,
        "review_only": True,
        "engineering_verified": False,
        "plot_verified": False,
        "signoff_verified": False,
        "write_authorized": False,
        "ok": False,
        "retry": False,
    }


def compare(primary, alternate):
    require(primary != alternate)
    first, second = exports.Inputs(primary), exports.Inputs(alternate)
    index, role = exports._native(first, False)
    source = first.files[first.folder / "source.dwg"][0]
    other, basis = exports._second(second, source)
    path = "dwg-read/database.dxf"
    raw = first.read(path, exports.LIMIT)
    candidate = second.read(path if basis == role else "result.dxf", exports.LIMIT)
    left = Frame(index).build(raw)
    right = Frame(other).build(candidate)
    for frame, bundle in ((left, first), (right, second)):
        if exports.reverse.RUN.fullmatch(bundle.folder.name):
            survey = exports.dwg._survey(bundle.folder / "dwg-read")
            require(all(survey.get(h) == "INSERT" for h in frame.roots))
    result = study(left, right, exports.dwg._database(first.folder / path))
    result.update(
        reference_basis=role,
        comparison_basis=basis,
        source_bytes_equal=True,
        export_bytes_equal=(raw == candidate),
    )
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
