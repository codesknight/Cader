"""Observe the opposite end of a proven device LINE without tracing a circuit."""

from math import hypot, ulp

from .terminal_device_source import verify_contact_source
from .terminal_device_wires import _TOL, _wire

_MAX_COMPARISONS = 2_000_000
_MAX_LINES = 100_000


def _near(point, a, b):
    # Tolerance only vetoes close competitors. It never creates a contact.
    if not (
        min(a.x, b.x) - _TOL <= point.x <= max(a.x, b.x) + _TOL
        and min(a.y, b.y) - _TOL <= point.y <= max(a.y, b.y) + _TOL
    ):
        return False
    dx, dy = b.x - a.x, b.y - a.y
    return abs(dx * (point.y - a.y) - dy * (point.x - a.x)) <= _TOL * hypot(dx, dy)


def _overlap(a, b, c, d, axis):
    """Check both full supporting spans, not just the contact coordinate."""
    other = 1 - axis
    if max(abs(c[other] - a[other]), abs(d[other] - a[other])) > _TOL:
        return False
    lo = max(min(a[axis], b[axis]), min(c[axis], d[axis]))
    hi = min(max(a[axis], b[axis]), max(c[axis], d[axis]))
    return lo < hi


def _contact(doc, link, lines, sources):
    h = link["line"]
    source = lines[h].dxf
    a, b = source.start, source.end
    if a.y != b.y or abs(a.x - b.x) <= _TOL:
        return
    far_side = "end" if link["side"] == "start" else "start"
    point = b if far_side == "end" else a
    other = None
    for k, obj in lines.items():
        if k == h:
            continue
        c, d = obj.dxf.start, obj.dxf.end
        if _overlap(a, b, c, d, 0):
            return
        if _near(point, c, d):
            if other is not None:
                return
            other = k
    if other is None or other in sources:
        return
    peer = lines[other].dxf
    c, d = peer.start, peer.end
    if (
        c.x != d.x
        or point.x != c.x
        or c.z
        or d.z
        or abs(c.y - d.y) <= _TOL
        or source.layer != peer.layer
        or _wire(doc, other) != link["wire_insert"]
    ):
        return
    if point.y == c.y:
        side = "start"
    elif point.y == d.y:
        side = "end"
    elif min(c.y, d.y) + _TOL < point.y < max(c.y, d.y) - _TOL:
        side = "interior"
    else:
        return
    if any(_overlap(c, d, obj.dxf.start, obj.dxf.end, 1) for k, obj in lines.items() if k != other):
        return
    return dict(
        scope="same_pointer_line_geometry",
        line=h,
        far_side=far_side,
        other=other,
        other_side=side,
        wire_insert=link["wire_insert"],
        device_identity_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )


def wire_contacts(doc, links, source_path, dxf_sha256):
    """Require a bound source and exactly one peer among *all* model LINEs."""
    if not links or source_path is None:
        return []
    lines = {}
    for obj in doc.modelspace().query("LINE"):
        h = obj.dxf.handle
        if not h or h in lines or len(lines) >= _MAX_LINES:
            return []
        # Reject non-finite data or a coordinate grid coarser than our veto.
        if not all(ulp(v) <= _TOL for p in (obj.dxf.start, obj.dxf.end) for v in p):
            return []
        lines[h] = obj
    if 2 * len(lines) * len(links) > _MAX_COMPARISONS:
        return []
    sources = {item["line"] for item in links}
    if len(sources) != len(links) or not sources.issubset(lines):
        return []
    observations = [
        hit for item in links if (hit := _contact(doc, item, lines, sources)) is not None
    ]
    if observations and verify_contact_source(doc, lines, observations, source_path, dxf_sha256):
        return observations
    return []
