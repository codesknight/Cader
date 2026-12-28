"""Planar bank-lead evidence and bounded recovery against a known reference.

Physical coincidence is not an electrical junction. No drawing is modified.
"""

from collections import Counter, defaultdict
from math import atan2, dist, hypot, isfinite, tau

from terminal_banks import inspect_banks, visible
from terminal_contact_repair import editable_line
from terminal_copy import entity_tags, signature
from terminal_mixed import _assign
from terminal_revision import _shape
from terminal_strip import norm, primitives


def _touch(entity, p, tol):
    """World XY, ARC span follows its extrusion. Endpoints precede interiors."""
    kind = entity.dxftype()
    if kind == "LINE":
        a, b = entity.dxf.start, entity.dxf.end
    else:
        normal = tuple(entity.dxf.extrusion)
        if normal not in ((0, 0, 1), (0, 0, -1)):
            raise ValueError("nonplanar curve")
        center = entity.ocs().to_wcs(entity.dxf.center)
        radius = entity.dxf.radius
        if abs(center.z) > tol or not isfinite(radius) or radius <= tol:
            raise ValueError("unsupported circle")
        if abs(hypot(p[0] - center.x, p[1] - center.y) - radius) > tol:
            return None
        if kind == "CIRCLE":
            return "rim"
        a, b = entity.start_point, entity.end_point
    if max(abs(a.z), abs(b.z)) > tol or (a.x == b.x and a.y == b.y):
        raise ValueError("degenerate or nonplanar segment")
    if min(dist(p, (v.x, v.y)) for v in (a, b)) <= tol:
        return "end"
    if kind == "LINE":
        dx, dy = b.x - a.x, b.y - a.y
        u = ((p[0] - a.x) * dx + (p[1] - a.y) * dy) / (dx * dx + dy * dy)
        if 0 < u < 1 and hypot(p[0] - a.x - u * dx, p[1] - a.y - u * dy) <= tol:
            return "interior"
    else:

        def angle(x, y):
            return normal[2] * atan2(y - center.y, x - center.x)

        start = angle(a.x, a.y)
        if (angle(*p) - start) % tau < (angle(b.x, b.y) - start) % tau:
            return "arc"
    return None


def incidence(doc, point, *, tolerance=1e-6, ignore=()):
    """XY centreline review with a separate +/- tolerance zero-elevation band.

    Widths and line weights are not conductive areas. Excludes INSERT and SPLINE.
    """
    if (
        len(point) != 2
        or not all(map(isfinite, point))
        or not isfinite(tolerance)
        or tolerance <= 0
    ):
        raise ValueError("expected finite XY and positive tolerance")
    hits = []
    unsupported = []
    for e in doc.modelspace().query("LINE ARC CIRCLE LWPOLYLINE POLYLINE"):
        key = e.dxf.handle
        if key in ignore or e.dxf.invisible:
            continue
        if e.dxf.layer not in doc.layers:
            unsupported.append(key)
            continue
        layer = doc.layers.get(e.dxf.layer)
        if layer.is_off() or layer.is_frozen():
            continue
        try:
            if e.dxf.thickness or (
                e.dxftype() == "POLYLINE" and (not e.is_2d_polyline or e.dxf.flags & 6)
            ):
                raise ValueError("unsupported shape")
            parts = (
                list(e.virtual_entities()) if e.dxftype().endswith("POLYLINE") else [e]
            )
            if not parts:
                raise ValueError("empty polyline")
            matches = [(i, _touch(s, point, tolerance)) for i, s in enumerate(parts)]
        except (ValueError, ArithmeticError, NotImplementedError):
            unsupported.append(key)
            continue
        for part, kind in matches:
            if kind:
                hits.append(dict(handle=key, part=part, kind=kind))
    return dict(
        hits=hits,
        unsupported=unsupported,
        write_authorized=False,
        electrical_verified=False,
    )


def _leads(doc, lines, circles):
    banks = inspect_banks(doc, lines, circles, norm)
    marks = {h: (x, y, r) for x, y, r, h in circles}
    lookup = {line[4]: line for line in lines}
    choices = defaultdict(list)
    for row in banks["rows"]:
        for contact in row["contacts"]:
            for m, stems in zip(contact["circles"], contact["stems"], strict=True):
                if len(stems) != 1:
                    continue
                h = stems[0]
                x, y, r = marks[m]
                line = lookup[h]
                near, far = sorted([line[:2], line[2:4]], key=lambda v: dist((x, y), v))
                if (near[1] - y) * (far[1] - y) < 0 and dist(near, (x, y)) > 0.05 * r:
                    continue
                choices[h].append((near, far, m, r))
    return {h: v[0] for h, v in choices.items() if len(v) == 1}


def _delta(left, right):
    a, b = Counter(map(_shape, left)), Counter(map(_shape, right))
    diff = a - b
    if any(a[k] != 1 for k in diff):
        raise ValueError("duplicate lead geometry")
    return {v[4]: v for v in left if _shape(v) in diff}


def _candidate(first, other, lead, circles):
    near, far, mark, r = lead
    if first[5] != other[5] or far not in (other[:2], other[2:4]):
        return None
    endpoint = "end" if other[:2] == far else "start"
    target = other[2:4] if endpoint == "end" else other[:2]
    if target == near:
        return None
    length = dist(near, far)
    dx, dy = far[0] - near[0], far[1] - near[1]
    tx, ty = target[0] - near[0], target[1] - near[1]
    if (
        abs(tx * dy - ty * dx) <= 1e-8 * r * length
        and 0 < tx * dx + ty * dy < length * length
        and min(dist(target, near), dist(target, far)) > 1e-6 * r
    ):
        fault = "shortened"
    else:
        # Displaced to another visible centre or rim; do not infer a net.
        hits = [
            h
            for x, y, radius, h in circles
            if min(dist((x, y), target), abs(dist((x, y), target) - radius))
            <= 1e-6 * radius
        ]
        if len(hits) != 1 or mark in hits:
            return None
        fault = "displaced"
    return fault, dict(
        handle=other[4],
        expected=[[*other[:2], 0], [*other[2:4], 0]],
        endpoint={endpoint: [*near, 0]},
    )


def plan_lead_repair(reference, damaged):
    """Only restore a unique set of up to eight bank leads in a trusted copy.

    The reference supplies geometry, not a signed terminal or cable register.
    A model-space tag comparison ignores entity IDs and space owners. This
    does not compare definitions, layouts, or authorize native writes.
    """
    _, baseline, circles = primitives(reference)
    _, current, _ = primitives(damaged)
    before = _delta(baseline, current)
    after = _delta(current, baseline)
    if not 0 < len(before) == len(after) <= 8:
        raise ValueError("outside lead repair scope")
    candidates = _leads(reference, baseline, circles)
    if not before.keys() <= candidates.keys():
        raise ValueError("not a unique bank lead")
    for doc, handles in ((reference, before), (damaged, after)):
        if any(
            not editable_line(doc, h) or not visible(doc, doc.entitydb[h])
            for h in handles
        ):
            raise ValueError("protected lead")
    options = {h: set() for h in before}
    edits = {}
    for h, line in before.items():
        for k, observed in after.items():
            match = _candidate(line, observed, candidates[h], circles)
            if match:
                options[h].add(k)
                edits[h, k] = match
    ways = _assign(set(before), options)
    if len(ways) != 1:
        raise ValueError("no unique lead assignment")
    simulated = signature(damaged)
    changes = []
    evidence = []
    for edge, h in sorted(ways[0]):
        fault, cmd = edits[edge, h]
        entity = damaged.entitydb[h]
        replacement = entity.copy()
        for attr, value in cmd["endpoint"].items():
            setattr(replacement.dxf, attr, value)
        simulated[entity_tags(damaged, entity)] -= 1
        simulated[entity_tags(damaged, replacement)] += 1
        changes.append(cmd)
        evidence.append(
            dict(fault=fault, original=edge, current=h, marker=candidates[edge][2])
        )
    if simulated != signature(reference):
        raise ValueError("other model changes or nonidentical restoration")
    return dict(
        status="simulated",
        edits=changes,
        matches=evidence,
        remove=[],
        signoff_verified=False,
        write_authorized=False,
        engineering_verified=False,
    )
