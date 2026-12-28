"""Read-only correspondence and local junction review against supplied observations."""

from collections import Counter, defaultdict
from math import dist, isfinite

from terminal_cores import device_candidates
from terminal_leads import incidence


def _xy(point):
    if len(point) != 2 or not all(map(isfinite, point)):
        raise ValueError("finite XY required")
    return tuple(point)


def locate(doc, *, tags, register=None, tolerance=1e-6):
    """Map device labels to placed symbols, not to shared definition handles.

    The register maps independent IDs to (block name, attribute value, WCS XY)
    for this sheet. XY is the instance insertion point, not the text position.
    """
    if not isfinite(tolerance) or tolerance <= 0:
        raise ValueError("invalid position tolerance")
    candidates = device_candidates(doc, tags=tags)
    claims = candidates["claims"]
    entries = defaultdict(list)
    for identity, (block, value, point) in (register or {}).items():
        if not all(isinstance(k, str) and k.strip() for k in (identity, block, value)):
            raise ValueError("invalid register entry")
        entries[block.upper(), value].append((identity, _xy(point)))
    usage = Counter()
    for c in claims:
        *parents, leaf = c["path"]
        ref = doc.entitydb[leaf]
        p = ref.dxf.insert
        for owner in reversed(parents):
            p = doc.entitydb[owner].matrix44().transform(p)
        if not all(map(isfinite, p)) or p.z:
            raise ValueError("unsupported world placement")
        c.update(block=ref.dxf.name, xy=(p.x, p.y))
        matches = [
            key
            for key, point in entries[c["block"].upper(), c["value"]]
            if dist(point, c["xy"]) <= tolerance
        ]
        c["choices"] = matches
        usage.update(matches)
    for c in claims:
        keys = c["choices"]
        if len(keys) == 1 and usage[keys[0]] == 1:
            c.update(status="correspondence", identity=keys[0])
        elif keys:
            c["status"] = "ambiguous"
        else:
            c["status"] = "unregistered"
    return dict(candidates, unseen=sorted(set(register or {}) - usage.keys()))


def junction(doc, point, *, conductors=None, excluded=(), local=None, tolerance=1e-6):
    """Evaluate declared local contact, never equate a common net with a joint.

    conductors maps each intersecting wire handle to its net name. Explicit
    exclusions identify non-conductive geometry. local=(action, xy, handles) must
    enumerate all involved conductors at this exact point. Only pairwise
    isolation or one common junction is supported, not partial grouping.
    """
    hit = incidence(doc, _xy(point), tolerance=tolerance)
    wires = conductors or {}
    omitted = set(excluded)
    if set(wires) & omitted or any(
        not isinstance(v, str) or not v.strip() for v in wires.values()
    ):
        raise ValueError("ambiguous conductor roles")
    actual = {v["handle"] for v in hit["hits"]} - omitted
    missing = actual - set(wires)
    action = None
    if local is not None:
        action, xy, handles = local
        if action not in {"join", "isolate"} or len(set(handles)) != len(handles):
            raise ValueError("invalid local observation")
    nets = {wires[k] for k in actual if k in wires}
    if local is not None and (
        set(handles) != actual or dist(_xy(xy), point) > tolerance
    ):
        status = "scope_mismatch"
    elif len(actual) < 2:
        status = "insufficient_contact"
    elif missing:
        status = "unclassified"
    elif action == "join":
        status = "joint_consistent" if len(nets) == 1 else "net_conflict"
    elif action == "isolate":
        status = "isolated"
    elif len(nets) == len(actual):
        status = "different_nets"
    else:
        status = "local_evidence_required"
    return dict(
        hit,
        status=status,
        missing=sorted(missing),
        signoff_verified=False,
        engineering_verified=False,
    )
