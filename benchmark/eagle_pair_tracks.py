"""Whole-board rejection and two independent single-layer endpoint observations."""

from collections import Counter, defaultdict
from itertools import combinations

import eagle_branch_trial as trial
import eagle_contact_capacity as capacity
import eagle_routes as routes
import walrus_sheet as sheet
from cader_mcp.native_dimstyle import _require
from eagle_sheet_archive import _canonical


def _check_airwire(wire):
    _require(
        set(wire.attrib) == {"x1", "y1", "x2", "y2", "width", "layer", "extent"}
        and wire.get("layer") == "19"
        and wire.get("extent") in {"1-1", "1-16", "16-1", "16-16"}
        and wire.get("width") == "0"
        and not len(wire)
        and not wire.text
    )
    a, b = sheet.xy(wire, "1"), sheet.xy(wire, "2")
    _require(all(z.is_finite() for z in (*a, *b)) and a != b)


def _check_outline(poly):
    # Only the two straight convex quadrilaterals in this registered study.
    # Even a valid contour cannot serve as proof of a conductive pour.
    _require(
        set(poly.attrib) == {"width", "isolate", "layer"}
        and poly.get("layer") in {"1", "16"}
        and not (poly.text or "").strip()
        and len(poly) == 4
        and all(not (v.tail or "").strip() for v in poly)
        and all(
            v.tag == "vertex"
            and set(v.attrib) == {"x", "y"}
            and not len(v)
            and not v.text
            for v in poly
        )
    )
    routes._length(poly, "width")
    routes._length(poly, "isolate")
    points = [sheet.xy(v) for v in poly]
    _require(all(z.is_finite() for p in points for z in p) and len(set(points)) == 4)
    turns = []
    for i, (x, y) in enumerate(points):
        a, b = points[i - 1]
        c, d = points[(i + 1) % 4]
        turns.append((x - a) * (d - y) - (y - b) * (c - x))
    _require(min(turns) > 0 or max(turns) < 0)


def _route_limit(pcb):
    # Keep the existing whole-board rejection. Never retry with a filtered
    # inventory, changed attributes, a replacement via or an implicit edge.
    try:
        routes._routes(pcb)
    except ValueError as exc:
        _require(str(exc) == "unsupported via extent or attribute")
    else:
        raise ValueError("different routing profile")
    kinds = Counter(n.tag for n in pcb.findall("signals/signal/*"))
    _require(kinds == {"contactref": 116, "wire": 241, "polygon": 2, "via": 15})
    centres = set()
    for via in pcb.findall("signals/signal/via"):
        _require(
            via.get("shape") == "octagon"
            and via.get("extent") == "1-16"
            and set(via.attrib) - {"diameter"} == {"x", "y", "extent", "drill", "shape"}
            and not len(via)
            and not via.text
        )
        centre = sheet.xy(via)
        _require(all(z.is_finite() for z in centre) and centre not in centres)
        centres.add(centre)
        drill = routes._length(via, "drill")
        _require(
            "diameter" not in via.attrib or routes._length(via, "diameter") > drill
        )
    layers = Counter(w.get("layer") for w in pcb.findall("signals/signal/wire"))
    _require(layers == {"1": 38, "16": 202, "19": 1})
    _check_airwire(pcb.find("signals/signal/wire[@layer='19']"))
    outlines = pcb.findall("signals/signal/polygon")
    _require({p.get("layer") for p in outlines} == {"1", "16"})
    for outline in outlines:
        _check_outline(outline)
    return {
        "strict_routes_rejected": True,
        "unsupported_vias": kinds["via"],
        "airwires": layers["19"],
        "polygons": kinds["polygon"],
    }


def _walk(start, goal, adj):
    seen, queue = {start}, [(start, ())]
    while queue:
        node, path = queue.pop()
        if node == goal:
            return path
        for neighbor, index in adj[node].items():
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append((neighbor, path + (index,)))
    raise ValueError("unmatched endpoint")


def _paths(edges, centres):
    adj = defaultdict(dict)
    for i, (a, b, *_) in enumerate(edges):
        _require(a != b and a not in adj[b])
        adj[a][b] = adj[b][a] = i
    ends = set(centres.values())
    _require(
        len(ends) == len(centres) == 4
        and ends <= adj.keys()
        and len(adj) == len(edges) + 1
        and Counter(map(len, adj.values())) == {1: 2, 2: len(edges) - 1}
        and {v for v, row in adj.items() if len(row) == 1} <= ends
    )
    paths = {
        (x, y): _walk(centres[x], centres[y], adj)
        for x, y in combinations(sorted(centres), 2)
    }
    _require(set().union(*map(set, paths.values())) == set(range(len(edges))))
    return paths


def _trace(signal, placed, keys, count):
    # A local signal name selects records, never connects their geometry.
    terminals = set(keys)
    _require(len(keys) == len(terminals) == 4)
    _require(Counter(n.tag for n in signal) == {"contactref": 4, "wire": count})
    refs = signal.findall("contactref")
    _require(
        all(
            set(r.attrib) == {"element", "pad"} and not len(r) and not r.text
            for r in refs
        )
        and {(r.get("element"), r.get("pad")) for r in refs} == terminals
    )
    centres = {}
    for key in keys:
        (position,) = placed[key][0]
        _require(position[0] == "16")
        centres[key] = position
    edges = []
    for wire in signal.findall("wire"):
        _require(
            set(wire.attrib) == {"x1", "x2", "y1", "y2", "width", "layer"}
            and not len(wire)
            and not wire.text
            and wire.get("layer") == "16"
        )
        a, b = sheet.xy(wire, "1"), sheet.xy(wire, "2")
        _require(a != b and all(z.is_finite() for z in (*a, *b)))
        edges.append(
            (("16", a), ("16", b), wire, signal, routes._length(wire, "width") / 2)
        )
    # Check every placed pad envelope and all local spans. No other signal's
    # path, via, pour or potential connectivity is asserted by this check.
    routes._screen(edges, edges, placed, terminals, crossings=0)
    return _paths(edges, centres)


def observe(source, board, mapping, cases):
    pcb = trial.tree._document(board, "board")
    _require(
        len(pcb.findall("elements/element")) == 49
        and len(pcb.findall("signals/signal")) == 18
    )
    limits = _route_limit(pcb)
    devices, pads, ignored = trial.boards._inventory(source, board)
    _require(not ignored and len(devices) == 49 and len(pads) == 116)
    _require(not any(trial.boards.compare_prediction(mapping, devices, pads).values()))
    audit = trial.lands.audit(source, board)
    _require(
        _canonical(audit)
        == _canonical(
            {
                "status": "matched",
                "connected_devices": 48,
                "connected_pins": 114,
                "multi_pad_pins": 2,
                "connected_pads": 116,
                "signals": 18,
            }
        )
    )
    placed = routes._pads(pcb)
    _require(len(placed) == 118 and pads.keys() <= placed.keys())
    signals = sheet.index(pcb.findall("signals/signal"))
    views = []
    for (keys, net, states), count in zip(cases, (14, 8), strict=True):
        paths = _trace(signals[net], placed, keys, count)
        _require(set(paths) == states[0])
        views.append(capacity.inspect(states, paths))
    return limits, views
