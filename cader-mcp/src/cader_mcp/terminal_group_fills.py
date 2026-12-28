"""Local SOLID HATCH geometry at a grouped lead stop, never a junction claim."""

from collections import Counter
from math import dist, hypot, isfinite, ulp

from .native_block_index import _one, _rows
from .terminal_device_source import _require, _snapshot
from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_source import _HANDLE, _MAX_RECORDS

_MAX_COMPARISONS = 1_000_000


def _boundary(row, obj):
    """Read physical tags in order. Elevation, arc and seed all use 10/20."""
    i = 0

    def take(code, cast=str):
        nonlocal i
        tag, value = row[i]
        _require(tag == code)
        i += 1
        return cast(value)

    d = obj.dxf
    _require(take(0) == "HATCH" and take(5) == d.handle and take(330) == d.owner)
    _require(take(100) == "AcDbEntity" and take(8) == d.layer)
    color = take(62, int) if row[i][0] == 62 else 256
    _require(1 <= color == d.color <= 256 and take(100) == "AcDbHatch")
    elevation = tuple(take(c, float) for c in (10, 20, 30))
    normal = tuple(take(c, float) for c in (210, 220, 230))
    _require(elevation == tuple(d.elevation) == (0, 0, 0))
    _require(normal == tuple(d.extrusion) == (0, 0, 1))
    _require(take(2) == d.pattern_name == "SOLID" and take(70, int) == d.solid_fill == 1)
    _require(take(71, int) == d.associative == 0 and take(91, int) == len(obj.paths) == 1)
    boundary = obj.paths[0]
    _require(boundary.type == 2 and take(92, int) == boundary.path_type_flags in (0, 1))
    _require(take(93, int) == len(boundary.edges) == 1)
    arc = boundary.edges[0]
    _require(take(72, int) == arc.type == 2)
    center = (take(10, float), take(20, float))
    radius = take(40, float)
    _require(center == tuple(arc.center) and radius == arc.radius > _TOL)
    _require(all(ulp(v) <= _TOL for v in (*center, radius)))
    _require(take(50, float) == arc.start_angle == 0 and take(51, float) == arc.end_angle == 360)
    _require(take(73, int) == int(arc.ccw) == 1)
    _require(take(97, int) == 0 and not boundary.source_boundary_objects)
    _require(take(75, int) == d.hatch_style == 0 and take(76, int) == d.pattern_type == 1)
    _require(take(98, int) == len(obj.seeds) in (0, 1))
    if obj.seeds:
        seed = (take(10, float), take(20, float))
        _require(seed == tuple(obj.seeds[0]) and all(map(isfinite, seed)))
    # Some exports append an explicit *disabled* gradient record to SOLID.
    if i < len(row):
        _require(take(450, int) == take(451, int) == 0)
        _require(take(460, float) == take(461, float) == take(452, int) == take(462, float) == 0)
        _require(take(453, int) == 0 and take(470) == "")
        _require(obj.gradient.kind == obj.gradient.number_of_colors == 0)
    else:
        _require(obj.gradient is None)
    _require(i == len(row) and not obj.pattern and not obj.xdata)
    return center, radius


def _layer(doc, row):
    name = _one(row, 2)
    obj = doc.layers.get(name)
    d = obj.dxf
    _require(_one(row, 5) == d.handle and doc.entitydb[d.handle] is obj)
    _require(_one(row, 330) == d.owner == doc.layers.head.dxf.handle)
    _require(name == d.name and int(_one(row, 70)) == d.flags and not d.flags & 1)
    _require(1 <= int(_one(row, 62)) == d.color <= 255)
    _require(_one(row, 6) == d.linetype and d.linetype.casefold() == "continuous")
    codes = {code for code, _ in row}
    _require(not codes.intersection({420, 440, 1001}))
    _require((int(_one(row, 290)) if 290 in codes else 1) == d.plot == 1)


def _circles(doc, path, hatches, layers, members):
    """An unsupported model HATCH might cover a candidate, so withhold this hint."""
    owner = doc.modelspace().block_record_handle
    section = table = None
    found = {}
    names = set()
    fillmode = []
    for index, row in enumerate(_rows(path)):
        _require(index < _MAX_RECORDS)
        kind = row[0][1]
        if kind == "SECTION":
            section = row[1][1]
            if section == "HEADER":
                for i, pair in enumerate(row):
                    if pair == (9, "$FILLMODE"):
                        _require(row[i + 1][0] == 70)
                        fillmode.append(int(row[i + 1][1]))
        elif kind == "ENDSEC":
            section = None
        elif section == "TABLES":
            if kind == "TABLE":
                table = _one(row, 5)
            elif kind == "ENDTAB":
                table = None
            elif kind == "LAYER":
                name = _one(row, 2).casefold()
                if name in layers:
                    _require(table == doc.layers.head.dxf.handle and name not in names)
                    _layer(doc, row)
                    names.add(name)
        elif kind == "HATCH":
            if section != "ENTITIES":
                _require(section == "BLOCKS" and _one(row, 330) != owner)
                continue
            h = _one(row, 5)
            if h not in hatches:
                _require(int(_one(row, 67)) == 1 and _one(row, 330) != owner)
                continue
            obj = hatches[h]
            _require(_HANDLE.fullmatch(h) and h not in members and h not in found)
            _require(doc.entitydb[h] is obj and obj.dxf.owner == owner)
            _require(
                not obj.dxf.paperspace and not obj.has_reactors() and not obj.has_extension_dict
            )
            _require(visible(doc, obj))
            found[h] = _boundary(row, obj)
    _require(names == layers and found.keys() == hatches.keys())
    _require(fillmode == [1] and doc.header["$FILLMODE"] == 1)
    return found


def _distance(point, a, b):
    """Distance in the drawing plane, including off-plane and hidden competitors."""
    x, y = point
    dx, dy = b.x - a.x, b.y - a.y
    length = hypot(dx, dy)
    if not length:
        return hypot(x - a.x, y - a.y)
    ux, uy = dx / length, dy / length
    t = max(0, min(length, (x - a.x) * ux + (y - a.y) * uy))
    return hypot((x - a.x) - t * ux, (y - a.y) - t * uy)


def _arms(doc, layer, center, radius, lines, profiles, members):
    # Check the whole disk. A segment cutting through it is not another arm.
    directions = []
    for line in lines:
        d = line.dxf
        a, b = d.start, d.end
        if _distance(center, a, b) > radius + _TOL:
            continue
        if tuple(b) == (*center, 0):
            a, b = b, a
        if (
            tuple(a) != (*center, 0)
            or b.z
            or d.layer != layer
            or d.handle in members
            or d.handle not in profiles
            or not visible(doc, line)
            or d.linetype.casefold() not in ("bylayer", "continuous")
            or not 1 <= d.color <= 256
            or a.distance(b) <= radius + _TOL
        ):
            return
        direction = ((b.x - a.x) / a.distance(b), (b.y - a.y) / a.distance(b))
        if any(dist(direction, u) * radius <= 2 * _TOL for u in directions):
            return
        directions.append(direction)
        if len(directions) > 4:
            return
    return len(directions)


def _observations(doc, stops, profiles, members, source_path, expected):
    model = doc.modelspace()
    hatches = {e.dxf.handle: e for e in model.query("HATCH")}
    if not hatches:
        return
    lines = list(model.query("LINE"))
    points = list(model.query("POINT"))
    if len(stops) * (len(lines) + len(points) + 2 * len(hatches)) > _MAX_COMPARISONS:
        return
    layers = {e.dxf.layer.casefold() for e in hatches.values()}
    layers.update(doc.entitydb[s["line"]].dxf.layer.casefold() for s in stops)
    path = _snapshot(doc, source_path, expected)
    circles = _circles(doc, path, hatches, layers, members)
    for step in stops:
        end = step["far_end"]
        d = doc.entitydb[step["line"]].dxf
        point = d.start if end["side"] == "start" else d.end
        center = (point.x, point.y)
        matches = [h for h, (p, _) in circles.items() if p == center]
        if len(matches) != 1:
            continue
        h = matches[0]
        if hatches[h].dxf.layer.casefold() == d.layer.casefold():
            continue
        radius = circles[h][1]
        if any(k != h and dist(center, p) <= radius + r + _TOL for k, (p, r) in circles.items()):
            continue
        if any(dist(center, tuple(p.dxf.location)[:2]) <= radius + _TOL for p in points):
            continue
        arms = _arms(doc, d.layer, center, radius, lines, profiles, members)
        if arms == end["line_count"] + 1:
            yield (
                end,
                dict(
                    scope="solid_hatch_center",
                    hatch=h,
                    arms=arms,
                    other_layer=True,
                    grouped=False,
                    wire_number_verified=False,
                    electrical_verified=False,
                    write_authorized=False,
                ),
            )


def observe_group_fills(doc, entries, profiles, members, source_path, expected):
    """Do not erase prior steps or emit partial results if a fill is unverified."""
    stops = []
    for item in entries:
        step = item.get("continuation", {})
        end = step.get("far_end", {})
        if end.get("kind") == "multiple" and end["line_count"] in (2, 3):
            stops.append(step)
    if not stops:
        return
    try:
        hits = list(_observations(doc, stops, profiles, members, source_path, expected))
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError):
        return
    usage = Counter(hit["hatch"] for _, hit in hits)
    for end, hit in hits:
        if usage[hit["hatch"]] == 1:
            end["round_fill"] = hit
