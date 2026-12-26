"""Resolve shortfalls on one or more nets together, or leave the drawing untouched."""

from itertools import combinations

from .native_branch_repair import repair_inputs
from .native_connections import _contacts, _point, verify_connections
from .native_revision import apply, targets_for
from .native_spans import DeviceSpans, _crosses
from .native_tees import TeeIndex
from .native_terminal_repair import _check_bodies, terminal_candidate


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
    if any(i["code"] not in ("open_wire_end", "open_port") for i in issues):
        raise ValueError("unresolved devices or wires")
    tips = {_point(i["point"]) for i in issues if i["code"] == "open_wire_end"}
    vacant = {i["port"] for i in issues if i["code"] == "open_port"}
    if len(tips) != required:
        raise ValueError("expected one open wire per split net")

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
        if dangling:
            if len(dangling) != 1 or len(group) != 2 or relevant:
                raise ValueError("ambiguous terminal fault")
            target = next(iter(dangling))
            anchor = next(iter(group - dangling))
            net = next((n for n in before["networks"] if anchor in n["ports"]), None)
            if not net or len(net["wires"]) != 1:
                raise ValueError("terminal has no isolated conductor")
            ends = tips.intersection(view.wires.get(net["wires"][0], ()))
            if len(ends) != 1:
                raise ValueError("no unique wire end for terminal")
            edit, gap = terminal_candidate(
                doc, view, before, anchor, target, next(iter(ends)), max_gap
            )
            detail = dict(kind="terminal", anchor=anchor, terminal=target, gap=gap)
            vacant.remove(target)
            plans = [(edit, detail)]
        else:
            plans = _branches(doc, view, relevant, component, fault)
        for edit, detail in plans:
            tip, _ = _extension(edit)
            if tip not in tips:
                raise ValueError("unexpected or reused endpoint")
            tips.remove(tip)
            edits.append(edit)
            resolutions.append(dict(net=fault["net"], handle=edit["handle"], **detail))
    if tips or vacant or len({e["handle"] for e in edits}) != len(edits):
        raise ValueError("incomplete repair scope")
    for first, second in combinations(edits, 2):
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
