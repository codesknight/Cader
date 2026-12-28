"""One optional model-space LINE continuation, never a net or a wire number."""

from collections import Counter
from math import isfinite, nextafter

from .native_block_index import _one
from .terminal_device_contacts import _near
from .terminal_device_source import POINTER_APP
from .terminal_device_wires import _TOL
from .terminal_geometry import visible

STEP_APPS = frozenset({"回路间距", "元件距离", "等分段数"})
FAR_KINDS = ("no_line", "multiple", "near", "group", "profile_change", "other")
_MAX_COMPARISONS = 2_000_000
_MAX_FAR_COMPARISONS = 1_000_000
_LINE_CODES = {0, 5, 330, 100, 8, 6, 48, 62, 370, 60, 67} | {
    10,
    20,
    30,
    11,
    21,
    31,
    39,
    210,
    220,
    230,
}


def _adjacent_coordinate(point, end):
    """One representable step on one axis, indistinguishable at 16 significant digits."""
    changed = [(a, b) for a, b in zip(point, end, strict=True) if a != b]
    if len(changed) != 1:
        return False
    a, b = changed[0]
    return (
        (a < 0 and b < 0 or a > 0 and b > 0)
        and abs(a - b) <= 1e-11
        and nextafter(a, b) == b
        and format(a, ".16g") == format(b, ".16g")
    )


def step_profile(row, obj):
    """Verify the three lead settings or one different integer field at a stop."""
    if not obj.xdata:
        return
    keys = obj.xdata.data.keys()
    if keys != STEP_APPS and (len(keys) != 1 or keys & STEP_APPS or POINTER_APP in keys):
        return
    count = 2 * len(keys)
    if len(row) < count or any(code not in _LINE_CODES for code, _ in row[:-count]):
        return
    if [v for c, v in row if c == 100] != ["AcDbEntity", "AcDbLine"]:
        return
    raw = {}
    try:
        for i in range(-count, 0, 2):
            marker, key = row[i]
            code, value = row[i + 1]
            if marker != 1001 or key not in keys or key in raw or code != 1070:
                return
            digits = str(value).strip()
            if not digits.isascii() or not digits.isdecimal() or len(digits) > 5:
                return
            n = int(digits)
            if not 0 < n <= 32767 or list(obj.get_xdata(key)) != [(1070, n)]:
                return
            raw[key] = n
        data = dict(row)
        d = obj.dxf
        style = (
            _one(row, 6) if 6 in data else "BYLAYER",
            int(_one(row, 62)) if 62 in data else 256,
            int(_one(row, 370)) if 370 in data else -1,
            float(_one(row, 48)) if 48 in data else 1,
        )
        if style != (d.linetype, d.color, d.lineweight, d.ltscale):
            return
        if not isfinite(d.ltscale) or d.ltscale <= 0 or d.thickness or d.start.z or d.end.z:
            return
    except (TypeError, ValueError, OverflowError):
        return
    return d.layer, style, raw


def _axis(a, b):
    for i in (0, 1):
        if a[1 - i] == b[1 - i] and abs(a[i] - b[i]) > _TOL:
            return i


def _touches(a, b, c, d, axis):
    """A competing endpoint, a parallel overlap or a crossing through a span."""
    side = 1 - axis
    if _near(a, c, d) or _near(b, c, d) or _near(c, a, b) or _near(d, a, b):
        return True
    if not min(c[side], d[side]) < a[side] < max(c[side], d[side]):
        return False
    fraction = (a[side] - c[side]) / (d[side] - c[side])
    x = c[axis] + fraction * (d[axis] - c[axis])
    return min(a[axis], b[axis]) - _TOL <= x <= max(a[axis], b[axis]) + _TOL


def _step(item, lines, points, profiles, starts):
    h = item["line"]
    if h not in profiles or profiles[h][2].keys() != STEP_APPS:
        return
    a, b = lines[h]
    if item["side"] == "end":
        a, b = b, a
    axis = _axis(a, b)
    if axis is None:
        return
    peer = None
    for k, (c, d) in lines.items():
        if k == h or k == item["stroke"]:
            continue
        if _near(b, c, d):
            if peer is not None:
                return
            peer = k
        elif _touches(a, b, c, d, axis):
            return
    if peer is None or peer in starts or profiles.get(peer) != profiles[h]:
        return
    c, d = lines[peer]
    side = "start"
    if b.distance(d) < b.distance(c):
        side = "end"
        c, d = d, c
    other_axis = _axis(c, d)
    if other_axis is None:
        return
    adjacent = tuple(b) != tuple(c)
    if axis == other_axis:
        if (
            b[1 - axis] != c[1 - axis]
            or (b[axis] - a[axis]) * (d[axis] - c[axis]) <= 0
            or (c[axis] - b[axis]) * (b[axis] - a[axis]) < 0
            or (adjacent and not _adjacent_coordinate(b, c))
        ):
            return
        turn = "straight"
    elif adjacent:
        return
    else:
        turn = "elbow"
    for key, point in points.items():
        if (key != item["point"] and _near(point, a, b)) or _near(point, c, d):
            return
    # Check both directions at the joint. The far end of the second LINE is
    # beyond this observation: a touch exclusively there is not a third step.
    for key, (u, v) in lines.items():
        if key in (h, peer):
            continue
        if d[other_axis] > c[other_axis]:
            beyond = min(u[other_axis], v[other_axis]) >= d[other_axis]
        else:
            beyond = max(u[other_axis], v[other_axis]) <= d[other_axis]
        if not beyond and _touches(c, d, u, v, other_axis):
            return
    return dict(
        scope="group_line_step",
        line=peer,
        side=side,
        turn=turn,
        **({"adjacent_coordinate": True} if adjacent else {}),
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )


def _single_stop(doc, item, line, a, b, peer, lines, profiles, members):
    """Describe a competing model LINE, never extend the path past the first step."""
    obj = doc.entitydb[peer]
    c, d = lines[peer]
    if not visible(doc, obj) or c.z or d.z or obj.dxf.thickness or c.distance(d) <= _TOL:
        return "other"
    if tuple(d) == tuple(b):
        c, d = d, c
    elif tuple(c) != tuple(b):
        return "near" if min(b.distance(c), b.distance(d)) <= _TOL else "other"
    if peer in members:
        group = members[peer]
        if group != item["group"] and doc.entitydb[group].dxf.selectable:
            return "group"
        return "other"
    axis = _axis(a, b)
    if (
        peer in profiles
        and profiles[peer][0] == profiles[line][0]
        and profiles[peer][2] != profiles[line][2]
        and _axis(c, d) == axis
        and (b[axis] - a[axis]) * (d[axis] - c[axis]) > 0
    ):
        return "profile_change"
    return "other"


def _far_ends(doc, entries, lines, profiles, members):
    """All steps or none. Absence of another model LINE is not an open circuit."""
    steps = [(item, item["continuation"]) for item in entries if "continuation" in item]
    if len(steps) * len(lines) > _MAX_FAR_COMPARISONS:
        return
    for item, step in steps:
        line = step["line"]
        a, b = lines[line]
        if step["side"] == "end":
            a, b = b, a
        # Include hidden and off-layer competitors. A solitary hidden or
        # non-planar hit cannot support a more specific classification.
        peers = [k for k, (c, d) in lines.items() if k != line and _near(b, c, d)]
        if len(peers) == 1:
            kind = _single_stop(doc, item, line, a, b, peers[0], lines, profiles, members)
        else:
            kind = "multiple" if peers else "no_line"
        step["far_end"] = dict(
            scope="model_line_context",
            side="start" if step["side"] == "end" else "end",
            kind=kind,
            line_count=len(peers),
            wire_number_verified=False,
            electrical_verified=False,
            write_authorized=False,
        )


def observe_group_steps(doc, entries, profiles, members):
    """Retain the original GROUP evidence independently of this optional step."""
    if not entries or not profiles:
        return
    lines = {e.dxf.handle: (e.dxf.start, e.dxf.end) for e in doc.modelspace().query("LINE")}
    points = {e.dxf.handle: e.dxf.location for e in doc.modelspace().query("POINT")}
    if 2 * len(entries) * (len(lines) + len(points)) > _MAX_COMPARISONS:
        return
    profiles = {h: v for h, v in profiles.items() if visible(doc, doc.entitydb[h])}
    starts = {entry["line"] for entry in entries}
    found = [
        (item, step) for item in entries if (step := _step(item, lines, points, profiles, starts))
    ]
    usage = Counter(step["line"] for _, step in found)
    for item, step in found:
        if usage[step["line"]] == 1:
            item["continuation"] = step
    _far_ends(doc, entries, lines, profiles, members)
