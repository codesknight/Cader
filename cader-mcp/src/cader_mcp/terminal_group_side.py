"""Observe three sides between two frame junctions. No conductor is inferred."""

from collections import Counter
from decimal import Decimal
from fractions import Fraction

from .native_block_index import _rows
from .terminal_device_contacts import _near
from .terminal_device_source import _require
from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_fills import _distance
from .terminal_group_north_source import _canonical
from .terminal_group_source import _MAX_RECORDS
from .terminal_group_steps import _axis, _touches

_MAX_COMPARISONS = 2_000_000
_LEGS = (
    ("east", "north", "west"),
    ("south", "north", "east"),
    ("west", "east", "south"),
)


def _incident(p, lines):
    """Distinct axial endpoints only. Near misses and crossings are vetoed per span."""
    arms = {}
    for h, (a, b) in lines.items():
        if tuple(b) == tuple(p):
            a, b, side = b, a, "end"
        elif tuple(a) == tuple(p):
            side = "start"
        else:
            continue
        axis = _axis(a, b)
        if axis is None or a.z or b.z:
            return
        if axis == 0:
            direction = "east" if b.x > a.x else "west"
        else:
            direction = "north" if b.y > a.y else "south"
        if direction in arms:
            return
        arms[direction] = (dict(line=h, side=side), b)
    return arms


def _clear(h, a, b, lines, points, circles, boxes):
    if (
        boxes.blocked(a, b, 0)
        or any(_near(p, a, b) for p in points.values())
        or any(_distance(c, a, b) <= r + _TOL for c, r in circles.values())
    ):
        return False
    # Exact endpoints are counted by _incident at both ends. A third
    # line may not touch the span anywhere else, including oblique crossings.
    axis = _axis(a, b)
    endpoints = (tuple(a), tuple(b))
    return not any(
        k != h
        and tuple(u) not in endpoints
        and tuple(v) not in endpoints
        and _touches(a, b, u, v, axis)
        for k, (u, v) in lines.items()
    )


def _path(outer, lines, profiles, points, circles, boxes):
    upper = outer["north"]["label_group"]["upper"]
    previous = upper["line"]
    p = lines[previous][int(upper["side"] == "start")]
    base, alternate = (profiles.get(e["line"]) for e in outer["steps"][:2])
    if not base or not alternate or profiles.get(previous) != base:
        return
    legs = []
    lengths = None
    for direction, left, right in _LEGS:
        leg = dict(direction=direction, steps=[])
        sizes = []
        for i, expected in enumerate((base, alternate, base)):
            arms = _incident(p, lines)
            if not arms or direction not in arms:
                return
            if i == 0:
                # Record only the incident ends of the two extra arms.
                # Their opposite ends are deliberately outside this observation.
                if len(arms) != 4:
                    return
                for name in (left, right):
                    arm = arms[name][0]
                    if profiles.get(arm["line"]) != base:
                        return
                    leg[name] = arm
            elif len(arms) != 2:
                return
            node, q = arms[direction]
            h = node["line"]
            if profiles.get(h) != expected or not _clear(h, p, q, lines, points, circles, boxes):
                return
            axis = _axis(p, q)
            sizes.append(abs(Fraction(str(p[axis])) - Fraction(str(q[axis]))))
            leg["steps"].append(dict(**node, profile="alternate" if i == 1 else "base"))
            previous, p = h, q
        if lengths is not None and lengths != sizes:
            return
        lengths = sizes
        legs.append(leg)
    # The last westward step is exactly the original east arm, traversed
    # from the other side. Require all four pre-existing endpoints again.
    east = outer["east"]
    arms = _incident(p, lines)
    if (
        not arms
        or len(arms) != 4
        or previous != east["line"]
        or legs[-1]["steps"][-1]["side"] == east["side"]
        or any(
            arms[d][0] != dict(line=outer[d]["line"], side=outer[d]["side"])
            for d in ("north", "east", "west")
        )
        or arms["south"][0]["line"] != outer["steps"][-1]["line"]
    ):
        return
    return dict(
        scope="frame_side_path",
        legs=legs,
        device_identity_verified=False,
        electrical_verified=False,
        wire_number_verified=False,
        write_authorized=False,
    )


def _new_lines(path):
    for leg, (_, left, right) in zip(path["legs"], _LEGS, strict=True):
        for name in (left, right):
            yield leg[name]["line"]
        steps = leg["steps"][:-1] if leg["direction"] == "west" else leg["steps"]
        yield from (step["line"] for step in steps)


def _verify(path, wanted):
    # group_records has already bound owners, XDATA, layer and geometry.
    # Reject ASCII changes hidden by rounding to the same reader double.
    seen = set()
    for index, row in enumerate(_rows(path)):
        _require(index < _MAX_RECORDS)
        if row[0][1] == "LINE" and (h := dict(row).get(5)) in wanted:
            _require(h not in seen)
            _canonical(row)
            for code, value in row:
                if code in (39, 48):  # thickness and linetype scale
                    _require(Decimal(str(value)) == Decimal(str(float(value))))
            seen.add(h)
    _require(seen == wanted)


def observe_sides(doc, path, frames, blocked, lines, profiles, points, circles, boxes):
    """Stage independent observations without withdrawing earlier evidence."""
    from ezdxf.lldxf.const import DXFError

    outer = [
        s["outer_junction"]
        for f in frames
        for s in f["symbols"]
        if "label_group" in s.get("outer_junction", {}).get("north", {})
    ]
    cost = 20 * len(lines) + 9 * (len(points) + len(circles) + boxes.cost)
    if not outer or cost * len(outer) > _MAX_COMPARISONS:
        return
    reserved = blocked | {o["north"]["label_group"]["upper"]["line"].upper() for o in outer}
    usable = {
        h: profile
        for h, profile in profiles.items()
        if 1 <= profile[1][1] <= 255 and visible(doc, doc.entitydb[h])
    }
    staged = []
    claims = Counter()
    wanted = set()
    try:
        for o in outer:
            found = _path(o, lines, usable, points, circles, boxes)
            if found:
                ids = list(_new_lines(found))
                claims.update(h.upper() for h in ids)
                wanted.update(ids)
                wanted.update(step["line"] for step in o["steps"][:2])
                wanted.add(o["north"]["label_group"]["upper"]["line"])
                wanted.add(o["east"]["line"])
                staged.append((o, found, ids))
        if not staged:
            return
        _verify(path, wanted)
    except (
        DXFError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OSError,
        ArithmeticError,
    ):
        return
    for o, found, ids in staged:
        if all(h.upper() not in reserved and claims[h.upper()] == 1 for h in ids):
            o["north"]["label_group"]["upper"]["side_path"] = found
