"""Endpoint-only model simulations for strictly observed same-strip contacts."""

import copy
from collections import Counter
from math import dist

from terminal_copy import signature
from terminal_jumper import EPS, pair
from terminal_mixed import _assign
from terminal_observation import links
from terminal_revision import _shape, _tips
from terminal_strip import analyze, primitives


def _declarations(ports, declared):
    valid = Counter(
        (p["strip"], p["terminal"])
        for p in ports
        if "marker" in p and not set(p["issues"]) - {"unlabelled"}
    )
    if not isinstance(declared, list) or not declared:
        raise ValueError("expected a complete list of contact pairs")
    result = set()
    for edge in declared:
        if (
            not isinstance(edge, (tuple, list))
            or len(edge) != 2
            or any(
                not isinstance(v, (tuple, list))
                or len(v) != 2
                or not all(isinstance(s, str) and s.strip() for s in v)
                or valid[tuple(v)] != 1
                for v in edge
            )
        ):
            raise ValueError("invalid or unresolved terminal")
        key = pair(*edge)
        if key[0] == key[1] or key in result:
            raise ValueError("reflexive or duplicate pair")
        result.add(key)
    return result, valid


def _changed(lines, delta):
    if any(n != 1 for n in delta.values()):
        raise ValueError("ambiguous geometry")
    changed = {v[4]: v for v in lines if _shape(v) in delta}
    if len(changed) != len(delta) or len({v[4] for v in lines}) != len(lines):
        raise ValueError("ambiguous geometry or repeated handle")
    return changed


def _fault(original, observed, before, after):
    """Only a shortened line or a moved end landing on another known rim."""
    a, b = _tips(before), _tips(after)
    anchors = [i for i in range(2) if dist(a[i], b[i]) <= EPS]
    if len(anchors) != 1:
        return None
    fixed = anchors[0]
    tip = 1 - fixed
    if original["markers"][fixed] != observed["markers"][fixed]:
        return None
    if original["pair"] == observed["pair"]:
        if (
            observed["review"] != "rim_mismatch"
            or observed["gaps"][tip] <= EPS
            or abs(observed["gaps"][fixed]) > EPS
            or not a[0][0] < b[tip][0] < a[1][0]
        ):
            return None
        kind = "open"
    elif (
        observed["review"] in {None, "intermediate_marker"}
        and max(map(abs, observed["gaps"])) <= EPS
        and len(set(original["pair"]) & set(observed["pair"])) == 1
    ):
        kind = "wrong_terminal"
    else:
        return None
    return tip, kind


def contact_edits(ports, baseline, current, declared):
    """Require a bijection between changed LINEs and missing declared contacts.

    Handles address a drawing locally. Only coordinates, marker evidence and
    terminal pairs establish correspondence. No added or removed entities.
    """
    required, valid = _declarations(ports, declared)
    original = links(ports, baseline)
    strict = {h["line"]: h for h in original if not h["review"]}
    if {h["pair"] for h in strict.values()} != required:
        raise ValueError("contact declarations differ from baseline")
    old = Counter(map(_shape, baseline))
    now = Counter(map(_shape, current))
    before = _changed(baseline, old - now)
    after = _changed(current, now - old)
    if not 0 < len(before) == len(after) <= 8 or not before.keys() <= strict.keys():
        raise ValueError("outside strict contact scope")
    observed = {h["line"]: h for h in links(ports, current) if h["line"] in after}
    if observed.keys() != after.keys() or any(
        valid[v] != 1 for hit in observed.values() for v in hit["pair"]
    ):
        raise ValueError("unresolved changed contacts")
    options = {k: set() for k in before}
    faults = {}
    for k, line in before.items():
        for h, other in after.items():
            fault = _fault(strict[k], observed[h], line, other)
            if fault:
                options[k].add(h)
                faults[k, h] = fault
    ways = _assign(before, options)
    if len(ways) != 1:
        raise ValueError("no unique assignment")
    edits = []
    matches = []
    for k, h in ways[0]:
        line = after[h]
        tip, kind = faults[k, h]
        if before[k][5] != line[5] or _tips(before[k])[1 - tip] != _tips(line)[1 - tip]:
            raise ValueError("layer or fixed anchor changed")
        start = (line[0] < line[2]) == (tip == 0)
        edits.append(
            dict(
                handle=h,
                expected=[[*line[:2], 0], [*line[2:4], 0]],
                endpoint={"start" if start else "end": [*_tips(before[k])[tip], 0]},
            )
        )
        matches.append(
            dict(original=strict[k]["pair"], prior_line=k, current=h, fault=kind)
        )
    return edits, matches


def _evidence(report, lines):
    return Counter(
        (hit["pair"], tuple(hit["markers"]), hit["review"], tuple(hit["gaps"]))
        for hit in links(report["ports"], lines)
    )


def editable_line(doc, handle):
    ent = doc.entitydb[handle]
    return not (
        ent.dxftype() != "LINE"
        or doc.layers.get(ent.dxf.layer).is_locked()
        or ent.xdata
        or ent.has_extension_dict
        or ent.has_reactors()
        or ent.dxf.thickness
    )


def plan_contact_repair(reference, damaged, declared):
    """Check a private copy in memory. Neither sign-off nor write authority."""
    before = analyze(reference)
    after = analyze(damaged)
    if before["ports"] != after["ports"] or before["edges"] != after["edges"]:
        raise ValueError("terminal inventory changed")
    baseline = primitives(reference)[1]
    edits, matches = contact_edits(
        before["ports"], baseline, primitives(damaged)[1], declared
    )
    simulated = copy.deepcopy(damaged)
    for cmd, match in zip(edits, matches, strict=True):
        ent = simulated.entitydb[cmd["handle"]]
        if (
            not editable_line(reference, match["prior_line"])
            or not editable_line(simulated, cmd["handle"])
            or [list(ent.dxf.start), list(ent.dxf.end)] != cmd["expected"]
        ):
            raise ValueError("stale or protected target")
        attr, point = next(iter(cmd["endpoint"].items()))
        setattr(ent.dxf, attr, point)
    result = analyze(simulated)
    if (
        any(before[k] != result[k] for k in ("ports", "edges", "nets"))
        or _evidence(before, baseline) != _evidence(result, primitives(simulated)[1])
        or signature(reference) != signature(simulated)
    ):
        raise ValueError("simulation differs from original model")
    return dict(
        status="simulated",
        edits=edits,
        matches=matches,
        remove=[],
        write_authorized=False,
        signoff_verified=False,
    )
