"""Follow a frame lead up to a four-way endpoint, never beyond it."""

from collections import Counter
from itertools import repeat

from .terminal_device_contacts import _near
from .terminal_device_source import POINTER_APP
from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_fills import _distance
from .terminal_group_steps import STEP_APPS, _axis, _touches

_MAX_COMPARISONS = 2_000_000
_MAX_STEPS = 63


class _BudgetExceeded(Exception):
    """Only exhaustion of this optional walk can short-circuit the tier."""


def _arms(lines, previous, current, a, b):
    """Only exact, distinct ends at b. A crossing elsewhere vetoes this step."""
    hits = {}
    for h, (p, q) in lines.items():
        if h == previous or h == current:
            continue
        if tuple(q) == tuple(b):
            p, q, side = q, p, "end"
        elif tuple(p) == tuple(b):
            side = "start"
        else:
            if _touches(a, b, p, q, 1):
                return
            continue
        axis = _axis(b, q)
        if axis == 1 and q.y > b.y:
            direction = "north"
        elif axis == 0:
            direction = "east" if q.x > b.x else "west"
        else:
            return
        if direction in hits:
            return
        hits[direction] = dict(line=h, side=side)
    return hits


def _alternate(base, candidate):
    # A distinct registered integer, on the same layer, with only the
    # explicit colour changing in the style. No inference from lengths.
    layer, style, fields = candidate
    original = base[1]
    return (
        len(fields) == 1
        and not fields.keys() & STEP_APPS
        and next(iter(fields)).casefold() != POINTER_APP.casefold()
        and layer == base[0]
        and style[1] != original[1]
        and style[0] == original[0]
        and style[2:] == original[2:]
    )


def _walk(first, top, lines, points, profiles, circles, boxes, blocked, pairs, allowance):
    previous = top
    current, side = first["line"], first["side"]
    base = profiles.get(current)
    if not base or base[2].keys() != STEP_APPS:
        return
    steps = []
    changed = None
    while True:
        if not next(allowance, False):
            raise _BudgetExceeded
        a, b = lines[current]
        if side == "end":
            a, b = b, a
        # The existing frame check already verified the first stroke and
        # its permitted block geometry. No such exceptions on later steps.
        if steps and (
            boxes.blocked(a, b, 0)
            or any(_near(p, a, b) for p in points.values())
            or any(_distance(c, a, b) <= r + _TOL for c, r in circles.values())
        ):
            return
        arms = _arms(lines, previous, current, a, b)
        if not arms or "north" not in arms:
            return
        north = arms["north"]
        line = north["line"]
        if len(arms) == 3:
            if (
                not steps
                or len(steps) % 3
                or any(profiles.get(v["line"]) != base for v in arms.values())
            ):
                return
            for direction, item in arms.items():
                h = item["line"].upper()
                if h in blocked:
                    old = pairs.get(h)
                    if direction != "north" or not old or old["side"] == item["side"]:
                        return
                    item["symbol_point"] = old["point"]
            # Only the three incident ends are observations. Their far
            # ends, bodies and any other device are deliberately untraced.
            return dict(
                scope="frame_outer_junction",
                steps=steps,
                **arms,
                device_identity_verified=False,
                wire_number_verified=False,
                electrical_verified=False,
                write_authorized=False,
            ), changed
        if len(arms) != 1 or len(steps) >= _MAX_STEPS or line.upper() in blocked:
            return
        candidate = profiles.get(line)
        if not candidate:
            return
        alt = len(steps) % 3 == 1
        if alt:
            if not _alternate(base, candidate) or (changed and changed != candidate):
                return
            changed = candidate
        elif candidate != base:
            return
        steps.append(dict(**north, profile="alternate" if alt else "base"))
        previous, current, side = current, line, north["side"]


def _claims(entries):
    for entry, _ in entries:
        for step in entry["steps"]:
            yield step["line"].upper()
        for key in ("north", "east", "west"):
            yield entry[key]["line"].upper()


def observe_outer(doc, frames, symbols, blocked, lines, points, profiles, circles, boxes):
    """Publish whole frames only. Exhaustion cannot erase earlier evidence."""
    if not frames:
        return
    try:
        pairs = {end["line"].upper(): end for row in symbols for end in row["ends"]}
        usable = {
            h: p
            for h, p in profiles.items()
            if 1 <= p[1][1] <= 255 and visible(doc, doc.entitydb[h])
        }
        cost = 2 * len(lines) + len(points) + len(circles) + boxes.cost
        allowance = repeat(True, _MAX_COMPARISONS // max(1, cost))
        batches = []
        claims = Counter()
        for frame in frames:
            entries = []
            for symbol in frame["symbols"]:
                step = _walk(
                    symbol["ends"][0],
                    frame["edges"][0],
                    lines,
                    points,
                    usable,
                    circles,
                    boxes,
                    blocked,
                    pairs,
                    allowance,
                )
                if not step or (entries and entries[0][1] != step[1]):
                    break
                entries.append(step)
            else:
                claims.update(_claims(entries))
                batches.append((frame["symbols"], entries))
    except _BudgetExceeded:
        return
    for members, entries in batches:
        if all(claims[h] == 1 for h in _claims(entries)):
            for symbol, (observation, _) in zip(members, entries, strict=True):
                symbol["outer_junction"] = observation
