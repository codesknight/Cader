"""Read two local side marks on a simple symbol. Do not interpret a circuit."""

from collections import Counter
from math import ulp

from .terminal_device_contacts import _near
from .terminal_device_source import _require, _snapshot
from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_fills import _circles, _distance
from .terminal_group_obstacles import secondary_obstacles
from .terminal_group_source import _HANDLE, SYMBOL_SIDE, group_records
from .terminal_group_steps import STEP_APPS, _axis, _touches
from .terminal_group_symbol_source import verify_symbols

_MAX_PAIRS = 4096
_MAX_MODEL = 100_000
_MAX_COMPARISONS = 2_000_000
_SIDES = ("Left", "Right")


def _handles(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from _handles(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _handles(item)
    elif isinstance(value, str) and _HANDLE.fullmatch(value):
        yield value.upper()


def _placement(doc, group, fields):
    if len(group) != 3 or not group.dxf.selectable:
        return
    refs = [e for e in group if e.dxftype() == "INSERT"]
    points = [e for e in group if e.dxftype() == "POINT"]
    if len(refs) != 1 or len(points) != 2:
        return
    ref = refs[0]
    d = ref.dxf
    if not (
        d.xscale == d.yscale == d.zscale > 0
        and d.rotation in (0, 270)
        and not ref.xdata
        and not ref.attribs
        and not d.insert.z
        and all(visible(doc, e) and 1 <= e.dxf.color <= 256 for e in group)
    ):
        return
    by_side = {}
    for point in points:
        p = point.dxf
        if (
            not point.xdata
            or point.xdata.data.keys() != {SYMBOL_SIDE}
            or p.thickness
            or p.location.z
        ):
            return
        by_side[fields[p.handle].get(SYMBOL_SIDE)] = point
    if by_side.keys() != set(_SIDES):
        return
    a, b = (by_side[key] for key in _SIDES)
    origin = a.dxf.location
    target = b.dxf.location
    axis = int(d.rotation == 270)
    if (
        tuple(d.insert) != tuple(origin)
        or _axis(origin, target) != axis
        or (target[axis] - origin[axis]) * (1 - 2 * axis) <= 0
        or a.dxf.layer != b.dxf.layer
        or a.dxf.layer == d.layer
    ):
        return
    return ref, (a, b), axis


def _inside(doc, ref, points, axis, reserved):
    block = ref.block()
    if (
        not block
        or block.block.dxf.flags
        or tuple(block.block.dxf.base_point) != (0, 0, 0)
        or not _HANDLE.fullmatch(block.block_record_handle)
    ):
        return
    found = [[], []]
    transform = ref.matrix44()
    for part in block:
        d = part.dxf
        if (
            part.dxftype() not in ("LINE", "ARC")
            or not visible(doc, part)
            or part.xdata
            or not _HANDLE.fullmatch(d.handle)
            or d.handle.upper() in reserved
            or d.linetype.casefold() not in ("byblock", "bylayer", "continuous")
        ):
            return
        if part.dxftype() != "LINE":
            continue
        for side, a, b in (("start", d.start, d.end), ("end", d.end, d.start)):
            if a.y or b.y or _axis(a, b) != 0 or d.layer != "0":
                continue
            # Exact double-precision placement and reader transform must agree.
            # No adjacent-coordinate concession for these marks.
            expected = list(ref.dxf.insert)
            expected[axis] += a.x * ref.dxf.xscale * (1 - 2 * axis)
            p, q = transform.transform(a), transform.transform(b)
            if tuple(p) != tuple(expected) or _axis(p, q) != axis:
                continue
            for i, point in enumerate(points):
                if (
                    tuple(point.dxf.location) == tuple(p)
                    and ((a.x == 0) if i == 0 else (a.x > 0))
                    and (b.x - a.x) * (1 - 2 * i) > 0
                ):
                    found[i].append((d.handle, side))
    if all(len(row) == 1 for row in found) and found[0] != found[1]:
        return found[0][0], found[1][0]


def _outside(point, axis, direction, lines, points, profiles, circles, boxes, excluded):
    p = point.dxf.location
    matches = [k for k, line in lines.items() if _near(p, *line)]
    if len(matches) != 1:
        return
    h = matches[0]
    if h not in profiles:
        return
    a, b = lines[h]
    side = "start"
    if tuple(p) == tuple(b):
        a, b = b, a
        side = "end"
    if tuple(p) != tuple(a) or _axis(a, b) != axis or (b[axis] - a[axis]) * direction <= 0:
        return
    if any(k != point.dxf.handle and _near(q, a, b) for k, q in points.items()):
        return
    if boxes.blocked(a, b, 0, excluded=excluded) or any(
        _distance(q, a, b) <= r + _TOL for q, r in circles.values()
    ):
        return
    # Stop at the far end. Other exact endpoint contacts there are not
    # connectivity evidence. Reject overlaps, interior and offset contacts.
    for other, (u, v) in lines.items():
        if other == h or not _touches(a, b, u, v, axis):
            continue
        if tuple(v) == tuple(b):
            u, v = v, u
        if (
            tuple(u) != tuple(b)
            or v.z
            or _axis(u, v) is None
            or (v[axis] - u[axis]) * direction < 0
        ):
            return
    return h, side


def _observe(doc, path, sha, reserved):
    path = _snapshot(doc, path, sha)
    profiles = {}
    fields, members = group_records(doc, path, sha, profiles=profiles, symbol_only=True)
    options = []
    for _, group in doc.groups:
        if group.dxf.handle.upper() in reserved or any(
            e.dxf.handle.upper() in reserved for e in group
        ):
            continue
        if placement := _placement(doc, group, fields):
            options.append((group.dxf.handle, *placement))
    if not options or len(options) > _MAX_PAIRS:
        return []
    model = doc.modelspace()
    points = {p.dxf.handle: p.dxf.location for p in model.query("POINT")}
    lines = {
        entity.dxf.handle: (entity.dxf.start, entity.dxf.end) for entity in model.query("LINE")
    }
    _require(all(ulp(v) <= _TOL for pair in lines.values() for q in pair for v in q))
    _require(all(ulp(v) <= _TOL for p in points.values() for v in p))
    profiles = {
        h: v
        for h, v in profiles.items()
        if h.upper() not in reserved
        and v[2].keys() == STEP_APPS
        and visible(doc, doc.entitydb[h])
        and 1 <= v[1][1] <= 256
        and v[1][0].casefold() in ("bylayer", "continuous")
    }
    boxes = secondary_obstacles(doc, path, members)
    hatches = {h.dxf.handle: h for h in model.query("HATCH")}
    _require(
        2 * len(options) * (2 * len(lines) + len(points) + len(hatches) + boxes.cost)
        <= _MAX_COMPARISONS
    )
    layers = {x.dxf.layer.casefold() for x in hatches.values()}
    layers.update(v[0].casefold() for v in profiles.values())
    for _, ref, ends, _ in options:
        layers.update(e.dxf.layer.casefold() for e in (ref, *ends, *ref.block()))
    circles = _circles(doc, path, hatches, layers, members)
    rows = []
    used = Counter()
    for g, ref, ends, axis in options:
        inside = _inside(doc, ref, ends, axis, reserved)
        if not inside:
            continue
        ins = ref.dxf.handle
        pair = []
        for i, (p, (inner, block_side)) in enumerate(zip(ends, inside, strict=True)):
            hit = _outside(
                p,
                axis,
                (2 * i - 1) * (1 - 2 * axis),
                lines,
                points,
                profiles,
                circles,
                boxes,
                {(ins, ins), (ins, inner)},
            )
            if not hit:
                break
            line, side = hit
            pair.append(
                dict(
                    point=p.dxf.handle,
                    line=line,
                    side=side,
                    block_line=inner,
                    block_side=block_side,
                )
            )
        if len(pair) != 2 or profiles[pair[0]["line"]] != profiles[pair[1]["line"]]:
            continue
        if profiles[pair[0]["line"]][0] == ref.dxf.layer:
            continue
        used.update(s["line"] for s in pair)
        rows.append(
            dict(
                scope="group_symbol_pair",
                group=g,
                insert=ins,
                ends=pair,
                device_identity_verified=False,
                wire_number_verified=False,
                electrical_verified=False,
                write_authorized=False,
            )
        )
    accepted = [r for r in rows if all(used[s["line"]] == 1 for s in r["ends"])]
    if accepted:
        verify_symbols(doc, path, accepted)
        _snapshot(doc, path, sha)
    return accepted


def group_symbol_pairs(doc, path, sha, earlier):
    """Even without a terminal register, explicit paired marks warrant a read-only review."""
    from ezdxf.lldxf.const import DXFError

    model = doc.modelspace()
    try:
        if not any(
            p.has_xdata(SYMBOL_SIDE) and any(t.value in _SIDES for t in p.get_xdata(SYMBOL_SIDE))
            for p in model.query("POINT")
        ):
            return [], False
        if path is None or len(model) > _MAX_MODEL:
            return [], True
        pairs = _observe(doc, path, sha, set(_handles(earlier)))
    except (
        DXFError,
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        AttributeError,
        OSError,
        ArithmeticError,
    ):
        return [], True
    return pairs, not pairs
