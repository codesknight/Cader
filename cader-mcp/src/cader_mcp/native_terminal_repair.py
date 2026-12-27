"""Repair a single shortfall on an isolated wire between two named, facing pins."""

from .native_branch_repair import repair_inputs
from .native_connections import _contacts, _point, verify_connections
from .native_dxf_view import wire_endpoints
from .native_revision import apply, targets_for
from .native_spans import DeviceSpans


def _facing_pin(doc, view, before, name, at, outward):
    """Require the labelled terminal to coincide with a unique drawn pin, not a block centre."""
    ref = before["reference_handles"][name.split(":", 1)[0]]
    pins = [key for key, p in view.points.items() if p.distance(at) <= view.tol]
    if len(pins) != 1 or pins[0][0] != ref:
        raise ValueError("missing or ambiguous physical pin")
    insert = doc.entitydb[ref]
    transform = insert.matrix44()
    facing = False
    for e in insert.block():
        if e.dxftype() not in ("LINE", "LWPOLYLINE") or not wire_endpoints(e):
            continue
        # A polyline can turn inside the component. Only the adjacent segment
        # defines its end direction. Reject internal revisits and zero-length tips.
        local = [e.dxf.start, e.dxf.end] if e.dxftype() == "LINE" else e.vertices_in_wcs()
        points = [transform.transform(p) for p in local]
        if any(p.distance(at) <= view.tol for p in points[1:-1]):
            raise ValueError("ambiguous internal vertex at terminal")
        for a, b in ((points[1], points[0]), (points[-2], points[-1])):
            if b.distance(at) > view.tol or a.distance(b) <= view.tol:
                continue
            ray = (b - a).normalize()
            if ray.dot(outward) > 0 and ray.cross(outward).magnitude <= 1e-7:
                facing = True
    if facing:
        return pins[0]
    raise ValueError("pin must face the conductor")


def _check_bodies(doc, start, end, tol):
    """Reject an extension traversing any device envelope, including the back of the target."""
    from ezdxf import bbox

    for ref in doc.modelspace().query("INSERT"):
        members = []
        for e in ref.block():
            if e.dxftype() in ("TEXT", "MTEXT", "ATTDEF", "POINT"):
                continue
            if e.dxftype() not in ("LINE", "ARC", "CIRCLE", "LWPOLYLINE", "SOLID"):
                raise ValueError("unsupported device envelope")
            members.append(e)
        bounds = bbox.extents(members)
        if not bounds.has_data:
            raise ValueError("empty device envelope")
        # Test in the block's own coordinates so a rotated pin still has a tight boundary.
        inverse = ref.matrix44()
        inverse.inverse()
        a, b = inverse.transform(start), inverse.transform(end)
        delta = b - a
        low, high = 0.0, 1.0 - tol / start.distance(end)
        for i in (0, 1):
            if abs(delta[i]) < 1e-12:
                if not bounds.extmin[i] <= a[i] <= bounds.extmax[i]:
                    break
            else:
                u, v = sorted((p[i] - a[i]) / delta[i] for p in (bounds.extmin, bounds.extmax))
                low, high = max(low, u), min(high, v)
        else:
            if low <= high:
                raise ValueError("device in extension path")


def plan_terminal(material, params, *, max_gap):
    """The reference must specify exactly one missing pair and its unoccupied terminal."""
    doc, before = repair_inputs(material, params, max_gap)
    issues = before["issues"]
    if (
        sorted(i["code"] for i in issues) != ["open_port", "open_wire_end"]
        or before["missed_pair_count"] != 1
    ):
        raise ValueError("expected one open wire end and one open terminal")
    target = next(i["port"] for i in issues if i["code"] == "open_port")
    tip = _point(next(i["point"] for i in issues if i["code"] == "open_wire_end"))
    missing = before["missed_pairs"][0]
    if target not in missing:
        raise ValueError("missing pair does not name the open port")
    anchor = next(k for k in missing if k != target)
    view = DeviceSpans(doc, wire_layers=params["wire_layers"], tolerance=before["tolerance"])
    edit, gap = terminal_candidate(doc, view, before, anchor, target, tip, max_gap)
    edits = [edit]
    targets, _ = targets_for(doc, edits)
    apply(targets, edits)
    after = verify_connections(doc, **params)
    if not after["passed"] or after["ports"] != before["ports"]:
        raise ValueError("simulated terminal repair failed")
    return dict(
        edits=edits,
        anchor=anchor,
        terminal=target,
        gap=gap,
        max_gap=max_gap,
        missed_pairs=1,
        before=before,
        simulated=after,
    )


def terminal_candidate(doc, view, before, anchor, target, tip, max_gap, *, route=None):
    """Validate one isolated pin-to-pin extension against the entire untouched drawing."""
    if anchor.split(":", 1)[0] == target.split(":", 1)[0]:
        raise ValueError("expected distinct devices")
    component = next(n for n in before["networks"] if anchor in n["ports"])
    if component["ports"] != [anchor] or (route is None and len(component["wires"]) != 1):
        raise ValueError("expected a single isolated conductor")
    tol = before["tolerance"]
    handle = route[0][-1] if route else component["wires"][0]
    if view.blockers or handle not in view.lines or tip not in view.wires[handle]:
        raise ValueError("expected a single straight wire")
    wire = view.wires[handle]
    side = wire.index(tip)
    fixed = wire[1 - side]
    ports = {name: _point(p) for name, p in before["ports"].items()}
    dest = ports[target]
    direction = (tip - fixed).normalize()
    origin, outward = fixed, direction
    if route:
        handles, path = route
        if (
            len(handles) != len(component["wires"])
            or set(handles) != set(component["wires"])
            or path[-2:] != [fixed, tip]
        ):
            raise ValueError("wrong terminal path")
        origin, outward = path[0], (path[1] - path[0]).normalize()
    extension = dest - tip
    if (
        ports[anchor].distance(origin) > tol
        or fixed.z != tip.z
        or tip.z != dest.z
        or not tol < extension.magnitude <= min(max_gap, fixed.distance(tip) / 4)
        or direction.dot(extension) <= 0
        or direction.cross(extension).magnitude > tol
    ):
        raise ValueError("terminal outside straight extension limit")
    _facing_pin(doc, view, before, anchor, origin, outward)
    pin = _facing_pin(doc, view, before, target, dest, -direction)
    if not view._clear(handle, tip, dest, pin) or any(
        _contacts(
            [p for name, p in ports.items() if name != target], {handle: [tip, dest]}, tol
        ).values()
    ):
        raise ValueError("obstructed extension")
    _check_bodies(doc, tip, dest, tol)
    edit = dict(
        handle=handle,
        expected=list(map(list, wire)),
        endpoint={("start", "end")[side]: list(dest)},
    )
    return edit, extension.magnitude
