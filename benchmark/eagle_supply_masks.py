"""Offline ambiguity counts for a damaged four-arm supply drawing and its PCB.

Inspect only explicit segment endpoints and declared supply ports. A mask is
a hypothetical subset of the four arms reaching one detached, marked center.
No wire, route or XML is changed. Even a unique subset is not a repair verdict.
"""

from collections import Counter
from itertools import combinations

import eagle_five_tree as tree
import eagle_p377 as four
import eagle_power_contacts as xml
import eagle_routes as routes
import eagle_supply_review as supply
import walrus_sheet as sheet
from walrus_sheet import require

_SCOPE = {
    "review_only": True,
    "write_authorized": False,
    "repair_authorized": False,
    "projection_authorized": False,
    "route_verified": False,
    "engineering_verified": False,
    "electrical_verified": False,
}


def _endpoints(sch, pcb, devices, name, local, terminals):
    # No other signal, polygon, via or airwire supplies a missing trace end.
    require(
        tree._lands(sch, "parts/part", devices, terminals)
        == tree._lands(pcb, "elements/element", devices, terminals),
        "land disagreement",
    )
    signals = sheet.index(pcb.findall("signals/signal"))
    require(sum(n.casefold() == name.casefold() for n in signals) == 1, "signal alias")
    signal = signals[name]
    edges, _ = routes._routes(pcb)
    tracks = [e for e in edges if e[3] is signal and e[2].tag == "wire"]
    placed = routes._pads(pcb)
    occupancy = Counter(node for pads, _ in placed.values() for node in pads)
    require(
        all(occupancy[node] == 1 for k in terminals for node in placed[k][0]),
        "coincident board centers",
    )
    endpoints = routes._graph(tracks).keys()
    seen = {k for k in terminals if placed[k][0] & endpoints}
    return {
        "local_trace_endpoints": len(seen & local),
        "network_trace_endpoints": len(seen),
        "trace_endpoints_insufficient": seen != terminals,
        "signal_traces": len(tracks),
        "signal_polygons": len(signal.findall("polygon")),
        "signal_airwires": len(signal.findall('wire[@layer="19"]')),
    }


def _crossings(snapshot, indices):
    """Only proper, isolated, pre-existing inter-net crossings are countable."""
    _, wires, segments, points = snapshot
    reserved = points.union(*(seg[3] | seg[4] for seg in segments))
    owner = {w: i for i, seg in enumerate(segments) for w in seg[1]}
    counts = Counter()
    for i in indices:
        foreign = set().union(
            *(seg[3] | seg[4] for j, seg in enumerate(segments) if i != j)
        )
        for u in segments[i][1]:
            require(
                not any(sheet.contains(wires[u], p) for p in foreign),
                "foreign port or marker",
            )
            for v, line in enumerate(wires):
                if owner[v] == i or not sheet.intersects(wires[u], line):
                    continue
                require(
                    owner[v] not in indices and counts.total() < 64,
                    "unresolved crossing",
                )
                point = supply._intersection(wires[u], line, points, reserved)
                require(
                    sum(sheet.contains(w, point) for w in wires) == 2, "third conductor"
                )
                counts[i] += 1
    return counts


def _segment(wires, segment, raw, at, tips, center):
    """Check geometry without treating isolated labels as electrical anchors."""
    _, ids, pins, entries, marks = segment
    (port,) = entries.supplies
    physical = set(pins.values())
    require(entries.chain_clear and len(physical) == len(pins) > 0, "ambiguous pin")
    if not ids:
        require(
            center is None and not marks and physical == {port} and at[port] == 2,
            "unverified bare peer",
        )
        return [], 0
    anchors = physical | {port}
    require(all(at[p] == 1 for p in anchors), "shared position")
    groups = sheet.components(wires, ids)
    degree = Counter(p for i in ids for p in wires[i])
    for i in ids:
        a, b = wires[i]
        require((a[0] == b[0]) != (a[1] == b[1]), "non-orthogonal edge")
        require(
            not any(sheet.contains(wires[i], p) for p in at.keys() - anchors),
            "foreign pin",
        )
    repeats = 0
    for i, j in combinations(ids, 2):
        a, b = wires[i], wires[j]
        if not sheet.intersects(a, b):
            continue
        if a == b and center is None:
            # Preserve repeated records as an observation, never a control.
            require(
                raw[i].attrib == raw[j].attrib
                and port in a
                and set(a) & physical & marks,
                "unverified duplicate",
            )
            repeats += 1
            continue
        shared = set(a) & set(b)
        require(
            len(shared) == 1
            and not any(sheet.contains(a, p) for p in set(b) - shared)
            and not any(sheet.contains(b, p) for p in set(a) - shared),
            "interior contact",
        )
    require(
        repeats <= 1
        and len(groups) == (1 if center is None else 4)
        and len(degree) == len(ids) - repeats + len(groups),
        "not a tree",
    )
    roots = anchors | tips
    require(
        degree[port] == 1 + repeats
        and {p for p, n in degree.items() if n == 1} <= roots <= degree.keys(),
        "unanchored edge",
    )
    require(
        {p for p, n in degree.items() if n >= 3 or (n == 2 and p in physical)}
        == marks - {center},
        "unverified mark",
    )
    return groups, repeats


def _network(sch, devices, snapshot, selected, center, tips):
    _, wires, segments, points = snapshot
    name, _, local, _, _ = segments[selected]
    indices = {i for i, seg in enumerate(segments) if seg[0] == name}
    require(
        2 <= len(indices) <= 32
        and sum(len(segments[i][1]) for i in indices) <= 128
        and sum(segments[i][3].label_count for i in indices) <= 64,
        "supply inventory",
    )
    page = sch.find("sheets/sheet")
    require(
        sum(
            n.get("name").casefold() == name.casefold()
            for n in page.findall("nets/net")
        )
        == 1,
        "network alias",
    )
    nodes = page.findall("nets/net/segment")
    require(
        all(
            set(label.attrib) == {"x", "y", "size", "layer"}
            and label.get("layer") == "95"
            and xml._NUMBER.fullmatch(label.get("size"))
            and sheet.D(label.get("size")) > 0
            and not len(label)
            and not label.text
            for i in indices
            for label in nodes[i].findall("label")
        ),
        "unsupported label",
    )
    loc, _, refs = sheet.ports(sch, page, devices)
    ports = [loc[k] for k, n in sheet.supply_names(sch, refs).items() if n == name]
    entries = [segments[i][3] for i in indices]
    require(
        all(len(e.supplies) == 1 for e in entries)
        and len(indices) == len(ports) == len(set(ports))
        and set(ports) == set().union(*(e.supplies for e in entries)),
        "supply identity",
    )
    labels = set()
    for e in entries:
        detached = e - e.supplies
        require(
            not e.xrefs and len(detached) == e.label_count and not labels & detached,
            "ambiguous label",
        )
        labels.update(detached)
    for p in labels:
        require(
            p not in points
            and not any(sheet.contains(w, p) for w in wires)
            and not any(p in seg[4] for seg in segments),
            "label on conductor",
        )
    crosses = _crossings(snapshot, indices)
    raw = page.findall("nets/net/segment/wire")
    remote = set()
    controls = set()
    repeated = bare = 0
    at = Counter(loc.values())
    for i in indices:
        seg = segments[i]
        _, ids, pins, ent, marks = seg
        selected_here = i == selected
        groups, duplicates = _segment(
            wires,
            seg,
            raw,
            at,
            tips if selected_here else set(),
            center if selected_here else None,
        )
        if selected_here:
            arms = [{p for k in g for p in wires[k]} for g in groups]
            continue
        remote.update(pins)
        repeated += duplicates
        bare += int(not ids)
        if (
            not duplicates
            and not crosses[i]
            and not marks
            and not ent.label_count
            and len(pins) == 1
            and 1 <= len(ids) <= 2
        ):
            controls.update(pins)
    require(not {p[0] for p in remote} & {p[0] for p in local}, "shared remote device")
    require(controls and len(remote) <= 64, "missing simple supply reference")
    return (
        arms,
        remote,
        controls,
        {
            "supply_segments": len(indices),
            "simple_peer_controls": len(controls),
            "coincident_peer_segments": bare,
            "duplicate_peer_wires": repeated,
            "isolated_labels": len(labels),
            "local_labels": segments[selected][3].label_count,
            "local_crossings": crosses[selected],
            "network_crossings": crosses.total(),
        },
    )


def _measure(arms, local, supplies, remote, controls, missing):
    """Disjoint arm components can join one another only at the common center."""
    (port,) = supplies
    (supply_arm,) = [i for i, points in enumerate(arms) if port in points]
    anchor = {
        p: i
        for i, points in enumerate(arms)
        for p, point in local.items()
        if point in points
    }
    require(
        anchor.keys() == local.keys()
        and set(anchor.values()) | {supply_arm} == set(range(4)),
        "unresolved arm",
    )
    # One explicit supply on each intact peer. Every remote terminal is
    # logically attached to the supply arm, independently of any label.
    groups = {**anchor, **dict.fromkeys(remote, supply_arm)}
    absent = {
        (a, b) for a, b in combinations(sorted(groups), 2) if groups[a] != groups[b]
    }
    require(absent == set(missing), "initial pair mismatch")
    inside = {pair for pair in absent if set(pair) <= local.keys()}

    def complete(pairs, mask):
        return all(
            mask & (1 << groups[a]) and mask & (1 << groups[b]) for a, b in pairs
        )

    references = [inside | {p for p in absent if peer in p} for peer in controls]
    local_count = network_count = 0
    for mask in range(16):
        local_count += complete(inside, mask)
        full = complete(absent, mask)
        require(
            all(complete(pairs, mask) == full for pairs in references),
            "peer disagreement",
        )
        network_count += full
    require(network_count == 1 and local_count >= network_count, "inconsistent counts")
    return {
        "subsets": 16,
        "local_complete": local_count,
        "with_remote_complete": network_count,
        "requires_remote": local_count > network_count,
        "local_missing_pairs": len(inside),
        "cross_segment_missing_pairs": len(absent - inside),
    }


def _inspect(damaged, board):
    sch, pcb, _, devices, pads = tree._inputs(damaged, board)
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    proof, wires, segments, _ = snapshot
    require(
        len(proof["faults"]) == 1 and proof["missing"] and not proof["unexpected"],
        "wrong fault",
    )
    selected = proof["faults"][0]["segment"]
    name, ids, pins, entries, marks = segments[selected]
    require(
        len(pins) == 4 and entries.distinct_pins and len(marks) == 2,
        "wrong local inventory",
    )
    center, tips, _ = four._approaches(snapshot, selected)
    arms, remote, controls, network = _network(
        sch, devices, snapshot, selected, center, tips
    )
    terminals = pins.keys() | remote
    require(terminals == {p for p, n in pads.items() if n == name}, "incomplete signal")
    counts = _measure(arms, pins, entries.supplies, remote, controls, proof["missing"])
    (second,) = marks - {center}
    return {
        "status": "counted",
        **network,
        **counts,
        "local_devices": len({p[0] for p in pins}),
        "local_terminals": len(pins),
        "network_terminals": len(terminals),
        "secondary_degree": sum(second in wires[i] for i in ids),
        "secondary_at_device": second in pins.values(),
        **_endpoints(sch, pcb, devices, name, set(pins), terminals),
    }


def inspect(damaged: bytes, board: bytes) -> dict:
    """Return only bounded aggregate observations, never drawing content or edits.

    Scope: one bare four-way gap, one additional mark and four local terminals.
    Every segment needs an explicit supply port. At least one remote peer must
    have an independent single-pad path with no labels, crossings or duplicates.
    local_complete ignores remote terminals and any residual drawing fault.
    requires_remote says whether supply references reduce that logical count.
    Trace counts are distinct terminals at layer-matched signal wire ends.
    Complete endpoint coverage alone cannot establish board continuity.
    """
    try:
        with tree._validation():
            return {**_SCOPE, **_inspect(damaged, board)}
    except ValueError:
        return {**_SCOPE, "status": "refused"}
