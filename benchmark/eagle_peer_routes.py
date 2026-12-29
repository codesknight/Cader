"""Explicit board endpoints for the registered remote crossing.

Only exact (layer, position) endpoints and explicit vias form graph edges.
The board's rounded outline, pad envelopes and names never add edges.
These controls report differences, not electrical continuity or a DRC.
"""

from collections import Counter
from copy import copy
from itertools import pairwise

import eagle_five_tree as tree
import eagle_power_contacts as copper
import eagle_routes as routes
import walrus_sheet as sheet
from walrus_sheet import require


def _edges(pcb, protected):
    """Account for one redundant point record outside both signals.

    Do not change the caller's XML or relax the general route reader. The
    point must already be represented by two opposite, same-width ends.
    """
    signals = pcb.findall("signals/signal")
    flat = []
    for signal in signals:
        for wire in signal.findall("wire"):
            require(wire.get("curve") is None, "unexpected curved trace")
            if copper._point(wire, "1") == copper._point(wire, "2"):
                flat.append((signal, wire))
    require(len(flat) == 1, "wrong point inventory")
    owner, dot = flat[0]
    require(
        owner not in protected
        and not len(dot)
        and set(dot.attrib) == {"x1", "y1", "x2", "y2", "layer", "width"},
        "unsupported point trace",
    )
    view = sheet.ET.Element("board")
    container = sheet.ET.SubElement(view, "signals")
    for item in signals:
        if item is owner:
            item = copy(owner)
            item.remove(dot)
        container.append(item)
    edges, skipped = routes._routes(view)
    require(not skipped, "airwire present")
    pt = copper._point(dot, "1")
    ends = []
    for a, b, wire, signal, _ in edges:
        if pt not in (a[1], b[1]):
            require(
                dot.get("layer") not in (a[0], b[0])
                or not sheet.contains((a[1], b[1]), pt),
                "point trace inside another route",
            )
            continue
        require(
            wire.tag == "wire"
            and a[0] == dot.get("layer")
            and signal.get("name") == owner.get("name")
            and wire.get("width") == dot.get("width"),
            "unbound point trace",
        )
        ends.append(b[1] if a[1] == pt else a[1])
    require(
        len(ends) == 2 and ends[0] != ends[1] and copper._on(pt, *ends),
        "not a through route",
    )
    return edges


def _pieces(edges, placed, signal, keys):
    """Find every terminal component first, then check ownership and completeness."""
    graph = routes._graph(edges)
    active = {key: placed[key][0] & graph.keys() for key in keys}
    require(all(len(hits) <= 1 for hits in active.values()), "multiple layer hits")
    nodes = set().union(*active.values())
    require(len(nodes) == sum(map(len, active.values())), "coincident terminals")
    pieces = []
    seen = set()
    for point in sorted(nodes):
        if point in seen:
            continue
        part = routes.component(graph, point)
        seen.update(part)
        pieces.append(part)
    routed = [edge for edge in edges if edge[0] in seen]
    require(
        {e for _, _, e, _, _ in routed}
        == {e for e in signal if e.tag in ("via", "wire")}
        and len(seen) == len(routed) + len(pieces)
        and all(s is signal for _, _, _, s, _ in routed)
        and {k for k, (p, _) in placed.items() if p & seen}
        == {k for k, v in active.items() if v}
        and len(signal.findall("contactref")) == len(keys)
        and {(a.get("element"), a.get("pad")) for a in signal.findall("contactref")}
        == keys,
        "foreign terminal, cycle or island",
    )
    return nodes, pieces, routed


def _supply(edges, placed, signal, keys):
    nodes, pieces, routed = _pieces(edges, placed, signal, keys)
    require(
        len(nodes) == len(keys) == 6
        and len(pieces) == 1
        and not signal.findall("polygon")
        and len(routed) <= 64,
        "incomplete supply tree",
    )
    routes._screen(routed, edges, placed, keys, crossings=0)
    for i in range(len(routed)):
        cut = routes._graph(routed[:i] + routed[i + 1 :])
        require(not nodes <= routes.component(cut, min(nodes)), "nonessential edge")
    vias = sum(item.tag == "via" for _, _, item, _, _ in routed)
    return {
        "supply_endpoints": len(nodes),
        "supply_tracks": len(routed) - vias,
        "supply_vias": vias,
        "supply_cut_refusals": len(routed),
    }


def _shared(edges, placed, signal, keys):
    nodes, pieces, routed = _pieces(edges, placed, signal, keys)
    barrels = {frozenset((a, b)) for a, b, e, _, _ in routed if e.tag == "via"}
    require(
        all(
            len(sites) == 1 and sites <= nodes or len(sites) == 2 and not sites & nodes
            for sites in (placed[k][0] for k in keys)
        )
        and all(sum(v <= p for v in barrels) == 1 for p in pieces),
        "different shared return paths",
    )
    sizes = Counter(len(p & nodes) for p in pieces)
    require(set(sizes) == {1, 2}, "different shared tree roles")
    return {
        "shared_tracks": len(routed) - len(barrels),
        "shared_vias": len(barrels),
        "shared_endpoints": len(nodes),
        "shared_no_endpoint": len(keys) - len(nodes),
        "single_pad_trees": sizes[1],
        "two_pad_trees": sizes[2],
    }


def _outline(polygon, sites):
    """Compare projections against the vertex chords only, never a filled area."""
    require(len(polygon) == 12, "different polygon size")
    points = [copper._point(x) for x in polygon]
    ring = list(pairwise([*points, points[0]]))
    require(
        polygon.get("layer") == "16"
        and len(set(points)) == len(points) == 12
        and all(x.tag == "vertex" and not len(x) for x in polygon)
        and Counter(x.get("curve") for x in polygon) == {None: 8, "-90": 4}
        and all(copper._side(a, b, p) <= 0 for a, b in ring for p in points),
        "different chord control",
    )
    return sum(all(copper._side(a, b, p) < 0 for a, b in ring) for p in sites)


def _unassigned(sch, pcb, placed, pads, connected):
    """Find contacts between placed envelopes and pads lacking any signal."""
    pairs = []
    for key in connected:
        sites, size = placed[key]
        for other in placed.keys() - pads.keys():
            points, half = placed[other]
            for layer, p in sites:
                for l, q in points:
                    if l != layer:
                        continue
                    gaps = [
                        abs(a - b) - c - d
                        for a, b, c, d in zip(p, q, size, half, strict=True)
                    ]
                    if max(gaps) <= 0:
                        require(
                            max(gaps) == 0 and min(gaps) < 0 and key[0] == other[0],
                            "unexpected pad overlap",
                        )
                        pairs.append((key, other))
    require(len(pairs) == 1, "different unassigned contact count")
    ((key, other),) = pairs
    name = key[0]
    part = sheet.index(sch.findall("parts/part"))[name]
    lib = sheet.resolve_library(sheet.library_index(sch), part)
    family = sheet.index(lib.findall("devicesets/deviceset"))[part.get("deviceset")]
    (model,) = [
        d
        for d in family.findall("devices/device")
        if d.get("name") == part.get("device")
    ]
    assigned = {
        pad
        for ref in model.findall("connects/connect")
        for pad in ref.attrib["pad"].split()
    }
    element = sheet.index(pcb.findall("elements/element"))[name]
    package = copper._terminals(
        sheet.resolve_library(sheet.library_index(pcb), element), element.get("package")
    )
    original = copper._terminals(lib, model.get("package"))
    require(
        key[1] in assigned
        and other[1] not in assigned
        and all(
            package[x].tag == original[x].tag == "smd"
            and package[x].attrib == original[x].attrib
            and set(package[x].attrib) <= {"name", "x", "y", "dx", "dy", "layer", "rot"}
            for x in ((key[1],), (other[1],))
        ),
        "expected one unassigned rectangular pad",
    )
    return len(pairs)


def compare(sch, pcb, devices, pads, first, second):
    """Bound to a previously checked edition, footprint audit and two schematic sites."""
    require(
        first[0] == second[0] and first != second and pads[first] != pads[second],
        "different device roles",
    )
    signals = sheet.index(pcb.findall("signals/signal"))
    target, shared = signals[pads[first]], signals[pads[second]]
    keys = {k for k, n in pads.items() if n == pads[first]}
    peers = {k for k, n in pads.items() if n == pads[second]}
    require(
        tree._lands(sch, "parts/part", devices, keys | peers)
        == tree._lands(pcb, "elements/element", devices, keys | peers),
        "land disagreement",
    )
    edges = _edges(pcb, (target, shared))
    placed = routes._pads(pcb)
    graph = routes._graph(edges)
    require(
        len(placed[first][0]) == len(placed[second][0]) == 2
        and len(placed[first][0] & graph.keys()) == 1
        and not placed[second][0] & graph.keys(),
        "crossed terminal roles",
    )
    for k in (first, second):
        point = copper._site(sch, pcb, *k)[3]
        require(
            all(p == point for _, p in placed[k][0])
            and not any(
                sheet.contains((a[1], b[1]), point)
                and (k == second or point not in (a[1], b[1]))
                for a, b, *_ in edges
            ),
            "ambiguous remote center",
        )
    (poly,) = pcb.findall("signals/signal/polygon")
    require(poly in shared, "wrong reference polygon")

    def inside(group):
        return _outline(poly, [min(placed[k][0])[1] for k in group])

    return {
        **_supply(edges, placed, target, keys),
        **_shared(edges, placed, shared, peers),
        "unassigned_envelope_touches": _unassigned(sch, pcb, placed, pads, peers),
        "foreign_zero_traces": 1,
        "supply_inside_chords": inside(keys),
        "shared_inside_chords": inside(peers),
        "opposite_endpoint": False,
        "supply_endpoint": True,
        "physical_continuity_verified": False,
        "pour_verified": False,
        "review_only": True,
        "write_authorized": False,
    }
