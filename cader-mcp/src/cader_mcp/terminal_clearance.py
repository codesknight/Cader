"""Bounded planar obstacles for simulated terminal lead changes."""

from math import hypot, isfinite

from ezdxf.math import BoundingBox, Matrix44, Vec3

MAX_EXPANSION = 100_000
MAX_DEPTH = 8


def _planar(p):
    if p.z or not all(map(isfinite, p)):
        raise ValueError("nonplanar or invalid terminal obstacle")
    return p


def _curve_box(entity, matrix):
    """Enclose the full conic, including partial arcs, after an affine transform."""
    dxf = entity.dxf
    center = _planar(matrix.transform(dxf.center))
    if entity.dxftype() == "ELLIPSE":
        u, v = dxf.major_axis, entity.minor_axis
    else:
        u, v = Vec3(dxf.radius, 0), Vec3(0, dxf.radius)
    u, v = (_planar(matrix.transform_direction(axis)) for axis in (u, v))
    size = Vec3(hypot(u.x, v.x), hypot(u.y, v.y))
    if not size.x or not size.y:
        raise ValueError("degenerate terminal curve")
    return BoundingBox([_planar(center - size), _planar(center + size)])


def _spline_box(entity, matrix):
    """A positive-weight B-spline stays inside its control hull."""
    controls = entity.control_points
    if not len(controls):
        if not 2 <= len(entity.fit_points) <= 256:
            raise ValueError("uncertain fitted spline")
        controls = entity.construction_tool().control_points
    weights = entity.weights
    if len(weights) and (
        len(weights) != len(controls) or any(not isfinite(w) or w <= 0 for w in weights)
    ):
        raise ValueError("uncertain rational spline")
    return BoundingBox(_planar(matrix.transform(pt)) for pt in controls)


def clearance_shapes(doc):
    """Keep top-level identities only. Never infer a horizontal bus from a block."""
    lines, curves = [], []
    remaining = MAX_EXPANSION

    def charge(n):
        nonlocal remaining
        remaining -= n
        if remaining < 0:
            raise ValueError("terminal obstacle expansion limit")

    def walk(entities, matrix, stack, *, direct=False):
        for entity in entities:
            charge(1)
            kind, dxf = entity.dxftype(), entity.dxf
            if kind not in {
                "INSERT",
                "LINE",
                "LWPOLYLINE",
                "POLYLINE",
                "ARC",
                "CIRCLE",
                "ELLIPSE",
                "SPLINE",
            }:
                if stack and kind not in {"TEXT", "MTEXT", "ATTDEF", "ATTRIB", "POINT"}:
                    raise ValueError("unknown geometry in terminal block")
                continue
            if tuple(dxf.extrusion) != (0, 0, 1) or (
                dxf.is_supported("thickness") and dxf.thickness
            ):
                raise ValueError("nonplanar terminal obstacle")
            if kind == "INSERT":
                name = dxf.name.casefold()
                block = entity.block()
                if (
                    block is None
                    or block.block.dxf.flags & 12
                    or name in stack
                    or len(stack) >= MAX_DEPTH
                    or dxf.row_count < 1
                    or dxf.column_count < 1
                ):
                    raise ValueError("unresolved or recursive terminal block")
                _planar(dxf.insert)
                _planar(block.block.dxf.base_point)
                count = dxf.row_count * dxf.column_count
                # ezdxf copies the attached attributes along with each array instance.
                charge(count * (1 + len(entity.attribs)))
                for item in entity.multi_insert() if count > 1 else (entity,):
                    transform = item.matrix44() @ matrix
                    determinant = transform.determinant()
                    if (
                        not all(map(isfinite, transform))
                        or not isfinite(determinant)
                        or not determinant
                    ):
                        raise ValueError("invalid terminal block transform")
                    walk(block, transform, (*stack, name))
            elif kind in ("LWPOLYLINE", "POLYLINE"):
                if kind == "POLYLINE" and not entity.is_2d_polyline:
                    raise ValueError("uncertain terminal polyline")
                if len(entity) > remaining:
                    raise ValueError("terminal polyline expansion limit")
                walk(entity.virtual_entities(), matrix, stack)
            elif kind == "LINE":
                c, d = (_planar(matrix.transform(p)) for p in (dxf.start, dxf.end))
                lines.append((entity if direct else None, c, d))
            elif kind == "SPLINE":
                charge(len(entity.control_points) + len(entity.fit_points))
                curves.append((None, _spline_box(entity, matrix)))
            else:
                marker = dxf.handle if direct and kind == "CIRCLE" else None
                curves.append((marker, _curve_box(entity, matrix)))

    walk(doc.modelspace(), Matrix44(), (), direct=True)
    return lines, curves
