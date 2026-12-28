"""Observe a distinct LINE between matching profiles, without inferring a net."""

from collections import Counter

from .terminal_device_contacts import _near
from .terminal_device_source import POINTER_APP
from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_steps import STEP_APPS, _axis, _touches

_MAX_COMPARISONS = 1_000_000


def _forward(line, anchor, axis, direction):
    a, b = line
    if tuple(b) == tuple(anchor):
        a, b = b, a
    if tuple(a) != tuple(anchor) or _axis(a, b) != axis:
        return
    if (b[axis] - a[axis]) * direction > 0:
        return b


def _transverse(arms, a, b, axis, lines, profiles, original):
    """Two opposing perpendicular ends at exactly one interior coordinate."""
    side = 1 - axis
    ends = []
    for h in arms:
        if profiles.get(h) != original:
            return False
        p, q = lines[h]
        if _axis(p, q) != side:
            return False
        if q[side] == a[side]:
            p, q = q, p
        if p[side] != a[side] or not (
            min(a[axis], b[axis]) + _TOL < p[axis] < max(a[axis], b[axis]) - _TOL
        ):
            return False
        ends.append((p[axis], q[side] - p[side]))
    return ends[0][0] == ends[1][0] and ends[0][1] * ends[1][1] < 0


def _span(step, lines, points, profiles, reserved):
    h = step["line"]
    original = profiles.get(h)
    if not original or original[2].keys() != STEP_APPS:
        return
    near, a = lines[h]
    if step["far_end"]["side"] == "start":
        near, a = a, near
    axis = _axis(near, a)
    if axis is None:
        return
    direction = a[axis] - near[axis]
    hits = [k for k, line in lines.items() if k != h and _near(a, *line)]
    if len(hits) != 1 or hits[0] in reserved:
        return
    middle = hits[0]
    changed = profiles.get(middle)
    if (
        not changed
        or changed[0] != original[0]
        or changed[1] == original[1]
        or len(changed[2]) != 1
        or changed[2].keys() & STEP_APPS
        or next(iter(changed[2])).casefold() == POINTER_APP.casefold()
    ):
        return
    b = _forward(lines[middle], a, axis, direction)
    if b is None or any(_near(p, a, b) for p in points):
        return
    opposite = None
    arms = []
    # Every model LINE competes, including hidden, grouped and off-layer lines.
    # Do not follow the opposite segment to its other junction.
    for k, (p, q) in lines.items():
        if k == h or k == middle:
            continue
        if _near(b, p, q):
            if opposite is not None or k in reserved or profiles.get(k) != original:
                return
            if _forward((p, q), b, axis, direction) is None:
                return
            opposite = k
        elif _touches(a, b, p, q, axis):
            if len(arms) == 2:
                return
            arms.append(k)
    if opposite is None or (
        arms and (len(arms) != 2 or not _transverse(arms, a, b, axis, lines, profiles, original))
    ):
        return
    return dict(
        scope="group_profile_span",
        middle=middle,
        opposite=opposite,
        transverse_arms=len(arms),
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )


def observe_profile_spans(doc, entries, profiles, members):
    """Use only raw-verified LINE profiles, never an integer as a wire identity."""
    steps = [item["continuation"] for item in entries if "continuation" in item]
    stops = [step for step in steps if step.get("far_end", {}).get("kind") == "profile_change"]
    if not stops:
        return
    model = doc.modelspace()
    lines = {e.dxf.handle: (e.dxf.start, e.dxf.end) for e in model.query("LINE")}
    points = [e.dxf.location for e in model.query("POINT")]
    if len(stops) * (2 * len(lines) + len(points)) > _MAX_COMPARISONS:
        return
    reserved = set(members) | {item["line"] for item in entries} | {s["line"] for s in steps}
    reserved.update(
        fill["hatch"] for s in steps if (fill := s.get("far_end", {}).get("round_fill"))
    )
    profiles = {
        h: profile
        for h, profile in profiles.items()
        if h not in members and visible(doc, doc.entitydb[h]) and 1 <= profile[1][1] <= 256
    }
    found = [
        (step, span) for step in stops if (span := _span(step, lines, points, profiles, reserved))
    ]
    uses = Counter(span[k] for _, span in found for k in ("middle", "opposite"))
    for step, span in found:
        if uses[span["middle"]] == uses[span["opposite"]] == 1:
            step["far_end"]["profile_span"] = span
