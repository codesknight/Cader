"""Plan an extension from explicit port connectivity on a throwaway DXF."""

import math

from .native_connections import verify_connections
from .native_revision import apply, targets_for
from .native_spans import DeviceSpans
from .native_tees import TeeIndex


def _detached(before, candidate):
    """Both components must own labelled ports. Only their missing pairs can change."""
    components = {h: net for net in before["networks"] for h in net["wires"]}
    branch = components[candidate["edit"]["handle"]]
    host = components[candidate["target"]]
    return (
        branch is not host
        and candidate["anchor"] in branch["ports"]
        and len(branch["ports"]) * len(host["ports"]) == before["missed_pair_count"]
    )


def repair_inputs(material, params, max_gap):
    import ezdxf

    if (
        type(max_gap) not in (int, float)
        or not math.isfinite(max_gap)
        or max_gap <= 0
        or not params.get("reference_attribute")
        or not isinstance(params.get("wire_layers"), list)
        or len(params["wire_layers"]) != 1
    ):
        raise ValueError("expected a positive gap limit, named ports and one conductor layer")
    doc = ezdxf.readfile(material)
    before = verify_connections(doc, **params)
    if before["false_pair_count"] or before["tolerance"] > 1e-5:
        raise ValueError("false connections or excessive tolerance")
    return doc, before


def plan_branch(material, params, *, max_gap):
    """Return an edit only after resolving every net, with no other open ends."""
    doc, before = repair_inputs(material, params, max_gap)
    issues = before["issues"]
    tolerance = before["tolerance"]
    if len(issues) != 1 or issues[0]["code"] != "open_wire_end" or not before["missed_pair_count"]:
        raise ValueError("expected one open end and only missing connections")
    opts = dict(wire_layers=params["wire_layers"], tolerance=tolerance)
    view = DeviceSpans(doc, **opts)
    index = TeeIndex(view, explicit_ports=before["ports"])
    candidates = index.proposals(max_gap=max_gap)
    if len(candidates) != 1:
        raise ValueError("no unique perpendicular branch")
    candidate = candidates[0]
    edit = candidate["edit"]
    side = int("end" in edit["endpoint"])
    if edit["expected"][side] != issues[0]["point"] or not _detached(before, candidate):
        raise ValueError("extension does not account for missing pairs")
    edits = [edit]
    targets, _ = targets_for(doc, edits)
    apply(targets, edits)
    after = verify_connections(doc, **params)
    fixed = TeeIndex(DeviceSpans(doc, **opts), explicit_ports=after["ports"])
    contact = fixed.branches().get((edit["handle"], side))
    if (
        not after["passed"]
        or after["ports"] != before["ports"]
        or contact != (candidate["anchor"], candidate["target"])
        or len(after["networks"]) != len(before["networks"]) - 1
    ):
        raise ValueError("simulated repair failed")
    return dict(
        edits=edits,
        anchor=candidate["anchor"],
        host=candidate["target"],
        gap=candidate["gap"],
        max_gap=max_gap,
        missed_pairs=before["missed_pair_count"],
        before=before,
        simulated=after,
    )
