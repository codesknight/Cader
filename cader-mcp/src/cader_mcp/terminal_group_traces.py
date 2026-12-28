"""Exact model LINE sequences at a withheld address. Stop before a near miss."""

from collections import Counter

from .terminal_device_contacts import _near
from .terminal_device_source import POINTER_APP
from .terminal_device_wires import _TOL
from .terminal_geometry import visible
from .terminal_group_spans import _forward
from .terminal_group_steps import STEP_APPS, _axis, _touches

_MAX_SPANS = 8
_MAX_COMPARISONS = 2_000_000


def trace_line_layout(record):
    """Do not trust coordinates recovered from the wrong DXF subclass."""
    # The bound profile has already checked names, values and XDATA. Verify
    # where the two coordinate triples were actually stored as well.
    codes = [c for c, _ in record]
    if codes[:4] != [0, 5, 330, 100] or codes.count(100) != 2 or 1001 not in codes:
        return False
    marker = codes.index(100, 4)
    header = codes[4:marker]
    if 8 not in header or not set(header) <= {8, 6, 48, 62, 370, 60, 67}:
        return False
    coords = codes[marker + 1 : codes.index(1001)]
    return coords in ([10, 20, 30, 11, 21, 31], [10, 20, 11, 21])


def _next(previous, current, a, b, axis, lines, points):
    """Require an otherwise clear segment and a single next candidate."""
    if any(_near(point, a, b) for point in points):
        return
    peer = None
    for h, (u, v) in lines.items():
        if h in (previous, current):
            continue
        if _near(b, u, v):
            if peer is not None:
                return
            peer = h
        elif _touches(a, b, u, v, axis):
            return
    return peer


def _gap(current, peer, stop, axis, lines, points):
    # Nonzero clearance along the other LINE axis, never a projection onto
    # its interior or a diagonal near miss. Do not advance to the other LINE.
    a, b = lines[peer]
    if _axis(a, b) != 1 - axis or a[axis] != stop[axis]:
        return False
    if b.distance(stop) < a.distance(stop):
        a, b = b, a
    side = 1 - axis
    if not 0 < abs(stop[side] - a[side]) <= _TOL:
        return False
    if (a[side] - stop[side]) * (b[side] - a[side]) <= 0:
        return False
    return not any(_near(p, stop, a) for p in points) and not any(
        _near(a, u, v) for h, (u, v) in lines.items() if h not in (peer, current)
    )


def _trace(item, lines, points, profiles, reserved):
    step = item["continuation"]
    if step["far_end"]["kind"] != "profile_change":
        return
    previous, current = item["line"], step["line"]
    original = profiles.get(current)
    if (
        not original
        or original[2].keys() != STEP_APPS
        or profiles.get(previous) != original
        or current in reserved
    ):
        return
    a, b = lines[current]
    if step["side"] == "end":
        a, b = b, a
    axis = _axis(a, b)
    direction = b[axis] - a[axis]
    changed = None
    spans = []
    used = {current}
    pending = {}
    while True:
        peer = _next(previous, current, a, b, axis, lines, points)
        if peer is None or peer in reserved or peer in used or peer not in profiles:
            return
        profile = profiles[peer]
        if changed is None:
            if (
                profile[0] != original[0]
                or profile[1] == original[1]
                or len(profile[2]) != 1
                or profile[2].keys() & STEP_APPS
                or next(iter(profile[2])).casefold() == POINTER_APP.casefold()
            ):
                return
            changed = profile
        if (
            spans
            and not pending
            and profile == changed
            and _gap(current, peer, b, axis, lines, points)
        ):
            return dict(
                scope="group_conflict_trace",
                point=item["point"],
                step_line=step["line"],
                spans=spans,
                near_line=peer,
                stop="near_perpendicular",
                wire_number_verified=False,
                electrical_verified=False,
                write_authorized=False,
            )
        if len(spans) >= _MAX_SPANS:
            return
        stop = _forward(lines[peer], b, axis, direction)
        if stop is None:
            return
        if spans and not pending:
            if profile != original:
                return
            pending["bridge"] = peer
        elif "middle" not in pending:
            if profile != changed:
                return
            pending["middle"] = peer
        else:
            if profile != original:
                return
            spans.append(dict(pending, opposite=peer))
            pending = {}
        used.add(peer)
        previous, current = current, peer
        a, b = b, stop


def _handles(trace):
    yield trace["step_line"]
    yield trace["near_line"]
    for span in trace["spans"]:
        yield from span.values()


def observe_conflict_traces(doc, rows, claims, profiles, lines, used):
    """Never use a trace to accept an address or to change earlier counts."""
    if not rows:
        return
    points = [p.dxf.location for p in doc.modelspace().query("POINT")]
    if len(rows) * (3 * _MAX_SPANS + 1) * (len(lines) + len(points)) > _MAX_COMPARISONS:
        return
    reserved = used | {item["line"] for item in claims} | {row["step_line"] for row in rows}
    by_point = {item["point"]: item for item in claims}
    profiles = {
        h: v for h, v in profiles.items() if visible(doc, doc.entitydb[h]) and 1 <= v[1][1] <= 256
    }
    found = []
    for row in rows:
        (other,) = (p["point"] for p in row["positions"] if p["point"] != row["near_point"])
        if trace := _trace(by_point[other], lines, points, profiles, reserved):
            found.append((row, trace))
    counts = Counter(h for _, trace in found for h in _handles(trace))
    for row, trace in found:
        if all(counts[h] == 1 for h in _handles(trace)):
            row["other_trace"] = trace
