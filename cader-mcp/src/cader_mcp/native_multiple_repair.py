"""Resolve shortfalls on one or more nets together, or leave the drawing untouched."""

from itertools import combinations

from .native_branch_repair import repair_inputs
from .native_connections import _contacts, _point, verify_connections
from .native_joint import validate_joint
from .native_revision import apply, targets_for
from .native_spans import DeviceSpans, _crosses
from .native_tees import TeeIndex
from .native_terminal_repair import _check_bodies, _facing_pin, terminal_candidate


def _separate(a, b, c, d, tol):
    if _crosses(a, b, c, d):
        return False
    return not any(_contacts([a, b], {"other": [c, d]}, tol).values()) and not any(
        _contacts([c, d], {"other": [a, b]}, tol).values()
    )


def _extension(edit):
    side, new = next(iter(edit["endpoint"].items()))
    return _point(edit["expected"][int(side == "end")]), _point(new)


def _branches(doc, view, candidates, component, fault):
    """Every detached component must join the same existing backbone, exactly once."""
    partitions = {tuple(g) for g in fault["groups"]}
    if not candidates or len(candidates) != len(partitions) - 1:
        raise ValueError("expected one extension per detached branch")
    trunk = component[candidates[0]["target"]]
    if tuple(trunk["ports"]) not in partitions:
        raise ValueError("unexpected backbone")
    partitions.remove(tuple(trunk["ports"]))
    plans = []
    for candidate in candidates:
        edit = candidate["edit"]
        host = candidate["target"]
        source = component[edit["handle"]]
        if (
            component[host] is not trunk
            or tuple(source["ports"]) not in partitions
            or candidate["anchor"] not in source["ports"]
        ):
            raise ValueError("branches must independently join the same stable backbone")
        partitions.remove(tuple(source["ports"]))
        _check_bodies(doc, *_extension(edit), view.tol)
        detail = dict(kind="branch", anchor=candidate["anchor"], host=host, gap=candidate["gap"])
        plans.append((edit, detail))
    return plans


def _trace_arm(view, handles, port, tips):
    """Walk a simple orthogonal chain from the verified port to one free tip."""
    pending = set(handles)
    if not pending or not pending <= view.lines.keys():
        raise ValueError("expected straight joint segments")
    path = [port]
    trace = []
    while pending:
        at = path[-1]
        choices = [h for h in pending if at in view.wires[h]]
        if len(choices) != 1:
            raise ValueError("broken or branching joint arm")
        handle = choices[0]
        pending.remove(handle)
        wire = view.wires[handle]
        end = wire[1 - wire.index(at)]
        if (
            end.z != at.z
            or (end.x != at.x and end.y != at.y)
            or end.distance(at) <= view.tol
            or (trace and (at - path[-2]).dot(end - at) < 0)
        ):
            raise ValueError("invalid joint segment")
        for a, b in zip(path[:-2], path[1:-1], strict=True):
            if not _separate(a, b, at, end, view.tol):
                raise ValueError("self-contacting joint arm")
        path.append(end)
        trace.append(handle)
    if tips.intersection(path) != {path[-1]}:
        raise ValueError("ambiguous joint tip")
    return trace, path


def _joint(doc, view, before, target, anchors, tips, limit, dest):
    """Two isolated leads to one pin, or three isolated leads to a bare marked tee."""
    ports = {name: _point(pt) for name, pt in before["ports"].items()}
    pins = [pin for pin, pt in view.points.items() if pt.distance(dest) <= view.tol]
    if target is None:
        markers = [
            e
            for e in doc.modelspace().query("CIRCLE")
            if e.ocs().to_wcs(e.dxf.center).distance(dest) <= view.tol
        ]
        if pins or len(markers) != 1:
            raise ValueError("expected one bare marked tee")
        marker = markers[0]
        if (
            tuple(marker.dxf.extrusion) != (0, 0, 1)
            or marker.dxf.center != dest
            or marker.dxf.invisible
            or marker.dxf.layer not in doc.layers
            or doc.layers.get(marker.dxf.layer).is_off()
            or doc.layers.get(marker.dxf.layer).is_frozen()
        ):
            raise ValueError("expected a visible planar tee marker")
        evidence = dict(kind="junction", point=list(dest), marker=marker.dxf.handle)
    elif len(pins) != 1 or pins[0][0] != before["reference_handles"][target.split(":")[0]]:
        raise ValueError("joint without a unique physical pin")
    else:
        evidence = dict(kind="joint", terminal=target)
    names = anchors if target is None else (target, *anchors)
    if len({name.split(":")[0] for name in names}) != 3:
        raise ValueError("expected independent devices")
    plans, arms = [], []
    for anchor in sorted(anchors):
        net = next((n for n in before["networks"] if anchor in n["ports"]), None)
        if not net or net["ports"] != [anchor]:
            raise ValueError("expected one port per joint arm")
        trace, path = _trace_arm(view, net["wires"], ports[anchor], tips)
        handle = trace[-1]
        wire = view.wires[handle]
        tip = path[-1]
        side = wire.index(tip)
        fixed = wire[1 - side]
        gap = tip.distance(dest)
        if (
            gap <= view.tol
            or fixed.z != tip.z
            or tip.z != dest.z
            or not view._clear(handle, tip, dest, pins[0] if pins else None)
            or any(
                _contacts(
                    [pt for name, pt in ports.items() if name != target],
                    {handle: [tip, dest]},
                    view.tol,
                ).values()
            )
        ):
            raise ValueError("obstructed joint arm")
        _facing_pin(doc, view, before, anchor, path[0], (path[1] - path[0]).normalize())
        _check_bodies(doc, tip, dest, view.tol)
        arms.append((fixed, tip))
        edit = dict(
            handle=handle,
            expected=list(map(list, wire)),
            endpoint={("start", "end")[side]: list(dest)},
        )
        detail = dict(**evidence, anchor=anchor, gap=gap)
        if len(trace) > 1:
            detail["arm_handles"] = trace
        plans.append((edit, detail))
    if target is None and not view.tol < marker.dxf.radius < min(
        detail["gap"] for _, detail in plans
    ):
        raise ValueError("invalid tee marker radius")
    validate_joint(arms, dest, limit, count=3 if target is None else 2)
    return plans


def plan_multiple(material, params, *, max_gap):
    """Resolve each split on the original snapshot. No edit may depend on an earlier edit."""
    doc, before = repair_inputs(material, params, max_gap)
    faults = before["fault_groups"]
    issues = before["issues"]
    if any(f["code"] != "split_net" or f["unknown"] for f in faults):
        raise ValueError("expected only known split nets")
    required = sum(len(f["groups"]) - 1 for f in faults)
    if not 2 <= required <= 8:
        raise ValueError("expected two to eight independent extensions")
    if any(i["code"] not in ("open_wire_end", "open_port", "unresolved_junction") for i in issues):
        raise ValueError("unresolved devices or wires")
    loose = {_point(i["point"]) for i in issues if i["code"] == "unresolved_junction"}
    tips = {_point(i["point"]) for i in issues if i["code"] == "open_wire_end"}
    vacant = {i["port"] for i in issues if i["code"] == "open_port"}
    if len(loose) > 8 or not required <= len(tips) <= min(8, required + len(loose)):
        raise ValueError("expected one open wire per extension")

    options = dict(wire_layers=params["wire_layers"], tolerance=before["tolerance"])
    view = DeviceSpans(doc, **options)
    if view.blockers:
        raise ValueError("unsupported drawing content")
    tees = TeeIndex(view, explicit_ports=before["ports"]).proposals(max_gap=max_gap)
    component = {h: n for n in before["networks"] for h in n["wires"]}
    edits, resolutions = [], []
    for fault in faults:
        group = set(params["expected_nets"][fault["net"]])
        dangling = vacant & group
        relevant = [c for c in tees if c["anchor"] in group]
        if len(dangling) == 1 and len(group) == 3 and not relevant:
            target = next(iter(dangling))
            dest = _point(before["ports"][target])
            if dest not in loose:
                raise ValueError("expected an explicit detached junction")
            plans = _joint(doc, view, before, target, group - dangling, tips, max_gap, dest)
            loose.remove(dest)
            vacant.remove(target)
        elif dangling:
            if len(dangling) != 1 or len(group) != 2 or relevant:
                raise ValueError("ambiguous terminal fault")
            target = next(iter(dangling))
            anchor = next(iter(group - dangling))
            net = next((n for n in before["networks"] if anchor in n["ports"]), None)
            if not net or net["ports"] != [anchor] or not net["wires"]:
                raise ValueError("terminal has no isolated conductor")
            route = None
            if len(net["wires"]) > 1:
                route = _trace_arm(view, net["wires"], _point(before["ports"][anchor]), tips)
                tip = route[1][-1]
            else:
                ends = tips.intersection(view.wires.get(net["wires"][0], ()))
                if len(ends) != 1:
                    raise ValueError("no unique wire end for terminal")
                tip = next(iter(ends))
            edit, gap = terminal_candidate(
                doc, view, before, anchor, target, tip, max_gap, route=route
            )
            detail = dict(kind="terminal", anchor=anchor, terminal=target, gap=gap)
            if route:
                detail["arm_handles"] = route[0]
            vacant.remove(target)
            plans = [(edit, detail)]
        elif len(group) == 3 and len(fault["groups"]) == 3 and not relevant and loose:
            matches = []
            for dest in loose:
                try:
                    plans = _joint(doc, view, before, None, group, tips, max_gap, dest)
                except ValueError:
                    continue
                matches.append((dest, plans))
            if len(matches) != 1:
                raise ValueError("no unique three-arm junction")
            dest, plans = matches[0]
            loose.remove(dest)
        else:
            plans = _branches(doc, view, relevant, component, fault)
        for edit, detail in plans:
            tip, _ = _extension(edit)
            if tip not in tips:
                raise ValueError("unexpected or reused endpoint")
            tips.remove(tip)
            edits.append(edit)
            resolutions.append(dict(net=fault["net"], handle=edit["handle"], **detail))
    if tips or vacant or loose or len({e["handle"] for e in edits}) != len(edits):
        raise ValueError("incomplete repair scope")
    for (first, a), (second, b) in combinations(zip(edits, resolutions, strict=True), 2):
        if a["kind"] == b["kind"] and a["kind"] in ("joint", "junction") and a["net"] == b["net"]:
            continue  # Distinct rays meet at one verified point.
        if not _separate(*_extension(first), *_extension(second), view.tol):
            raise ValueError("interacting extensions")

    targets, _ = targets_for(doc, edits)
    apply(targets, edits)
    after = verify_connections(doc, **params)
    if (
        not after["passed"]
        or after["ports"] != before["ports"]
        or after["reference_handles"] != before["reference_handles"]
        or after.get("equipment") != before.get("equipment")
    ):
        raise ValueError("whole drawing simulation failed")
    fixed = TeeIndex(DeviceSpans(doc, **options), explicit_ports=after["ports"]).branches()
    for item, edit in zip(resolutions, edits, strict=True):
        side = int("end" in edit["endpoint"])
        if item["kind"] == "branch" and fixed.get((item["handle"], side)) != (
            item["anchor"],
            item["host"],
        ):
            raise ValueError("unexpected branch host after simulation")
    return dict(
        edits=edits,
        resolutions=resolutions,
        gap=max(r["gap"] for r in resolutions),
        max_gap=max_gap,
        missed_pairs=before["missed_pair_count"],
        before=before,
        simulated=after,
    )
