"""Post-reveal, read-only layer audit of the registered two-layer pair.

A through-hole pad keeps two separate observation sites. Only explicit vias
add cross-layer edges, including ones outside all wire components. Projected
crossings and outline containment never prove continuity or an open circuit.
"""

from collections import Counter
from itertools import combinations
from math import comb

import eagle_five_tree as tree
import eagle_island_review as island
import eagle_power_contacts as copper
import eagle_routes as routes
import eagle_supply_pair as pair
import walrus_sheet as sheet
from eagle_island_review import BOARD_SHA256, SOURCE_SHA256
from walrus_sheet import require

__all__ = ["inspect"]

_TOP, _BOTTOM = "1", "16"
_FACES = (_TOP, _BOTTOM)


def _load(source, board):
    _, connector = pair._probe(source)
    sch, pcb, audit, devices, pads = tree._inputs(source, board)
    placed = routes._pads(pcb)
    shapes = tree._lands(sch, "parts/part", devices, set(pads))
    require(
        not audit["multi_pad_pins"]
        and len(devices) == len(pcb.findall("elements/element"))
        and placed.keys() == pads.keys()
        and shapes == tree._lands(pcb, "elements/element", devices, set(pads))
        and all(
            ("diameter" in attrs and "shape" not in attrs)
            if tag == "pad"
            else attrs["layer"] == _TOP and "roundness" not in attrs
            for tag, attrs in shapes.values()
        ),
        "unverified footprint",
    )

    layers = sheet.index(
        sheet.ET.fromstring(board).findall("drawing/layers/layer"), "number"
    )
    (setup,) = pcb.findall("designrules/param[@name='layerSetup']")
    signals = sheet.index(pcb.findall("signals/signal"))
    require(
        setup.get("value") == "(1*16)"
        and layers[_TOP].get("name") == "Top"
        and layers[_BOTTOM].get("name") == "Bottom"
        and all(
            layers[str(i)].get("active") == ("yes" if str(i) in _FACES else "no")
            for i in range(1, 17)
        )
        and set(pads.values()) == signals.keys()
        and all(
            s.attrib.keys() == {"name"} and not (s.text or "").strip()
            for s in signals.values()
        )
        and all(r.attrib.keys() == {"element", "pad"} for r in pcb.iter("contactref")),
        "unverified copper layers or signal references",
    )
    edges, skipped = routes._routes(pcb)
    objects = {e for _, _, e, _, _ in edges} | set(
        pcb.findall("signals/signal/polygon")
    )
    require(
        not skipped
        and len(edges) == 126
        and not pcb.findall("signals/signal/wire[@curve]")
        and all(
            e.tag != "via" or e.attrib.keys() == {"extent", "x", "y", "drill"}
            for e in objects
        )
        and all(
            e in objects or e.tag == "smd"
            for e in pcb.iter()
            if e.get("layer") in copper._COPPER or e.tag == "via"
        ),
        "unexpected routing object",
    )
    shared = pads[connector[1]]
    island._boundaries(pcb, signals[shared], placed, edges)
    return sch, connector, placed, pads, signals, edges


def _sites(placed):
    sites = {p: k for k, (points, _) in placed.items() for p in points}
    require(
        len(sites) == sum(len(points) for points, _ in placed.values())
        and len({p for _, p in sites}) == len(placed)
        and all(
            {layer for layer, _ in points} in ({_TOP}, routes.LAYERS)
            and len({point for _, point in points}) == 1
            for points, _ in placed.values()
        ),
        "overlapping or misplaced pad sites",
    )
    return sites


def _drills(wires, vias, placed):
    """Check drill envelopes, even for vias without a single wire endpoint."""
    for (a, _, _, _, r), (b, _, _, _, s) in combinations(vias, 2):
        require(not routes._near((a[1], a[1]), b[1], r + s), "overlapping drills")
    for first, second, _, signal, radius in vias:
        center = first[1]
        require(
            (first[0], second[0]) == _FACES
            and center == second[1]
            and all(
                not routes._touches((center, center), p, size, radius)
                for points, size in placed.values()
                for _, p in points
            ),
            "unverified drill location",
        )
        for a, b, _, owner, half in wires:
            span = a[1], b[1]
            if owner is signal:
                require(
                    center in span or not sheet.contains(span, center),
                    "unmarked via on track",
                )
            else:
                require(
                    not routes._near(span, center, radius + half),
                    "foreign drill contact",
                )


def _hits(wires):
    return Counter(p for a, b, *_ in wires for p in (a, b))


def _profile(counts, points):
    return Counter(tuple(counts[p] for p in sorted(group)) for group in points)


def _faces(wires, vias, placed):
    counts = _hits(wires)
    pad = _profile(counts, (points for points, _ in placed.values()))
    drill = _profile(counts, ((a, b) for a, b, *_ in vias))
    require(
        pad == {(0,): 4, (1,): 28, (2,): 16, (1, 0): 3, (0, 1): 5, (1, 1): 1, (0, 0): 1}
        and drill == {(1, 1): 6, (1, 2): 1, (1, 0): 1, (0, 0): 3},
        "different layer endpoints",
    )
    (split,) = [
        key for key, (sites, _) in placed.items() if len(sites & counts.keys()) == 2
    ]
    same_xy = {
        point for layer, point in counts if layer == _TOP and (_BOTTOM, point) in counts
    }
    require(
        same_xy
        == {a[1] for a, b, *_ in vias if counts[a] and counts[b]}
        | {xy for _, xy in placed[split][0]},
        "unsupported layer coincidence",
    )
    return split, {
        "split_pads": pad[1, 1],
        "top_only_through_pads": pad[1, 0],
        "bottom_only_through_pads": pad[0, 1],
        "through_without_endpoint": pad[0, 0],
        "surface_without_endpoint": pad[0,],
        "two_face_vias": drill[1, 1] + drill[1, 2],
        "one_face_vias": drill[1, 0],
        "via_only_trees": drill[0, 0],
        "coincident_sites": len(same_xy),
    }


def _unclaimed(graph, sites):
    return {
        v for v, neighbors in graph.items() if len(neighbors) == 1 and v not in sites
    }


def _wire_trees(wires, vias, sites, pads):
    """Trace each face separately before allowing any explicit via edges."""
    graph = routes._graph(wires)
    attribution = {site: pads[key] for site, key in sites.items()}
    for a, b, _, owner, _ in vias:
        for point in (a, b):
            require(point not in attribution, "duplicate via face")
            attribution[point] = owner.attrib["name"]
    pending = set(graph)
    counts = Counter()
    while pending:
        nodes = routes.component(graph, next(iter(pending)))
        pending -= nodes
        (layer,) = {p[0] for p in nodes}
        ends = {p for p in nodes if len(graph[p]) == 1}
        labels = {attribution[p] for p in nodes if p in attribution}
        require(
            len(ends) == 2
            and ends <= attribution.keys()
            and len(labels) == 1
            and all(len(graph[p]) <= 2 for p in nodes)
            and any(p in sites for p in nodes),
            "unaccounted layer path",
        )
        counts[layer] += 1
    require(
        counts == {_TOP: 20, _BOTTOM: 6} and len(graph) == len(wires) + counts.total(),
        "different layer partition",
    )
    return counts.total()


def _split(graph, placed, keys, pin):
    """Check the exact incidence of the two faces without bridging them."""
    top, bottom = (routes.component(graph, x) for x in sorted(placed[pin][0]))
    a, b = ({k for k in keys if placed[k][0] & nodes} for nodes in (top, bottom))
    require(
        not top & bottom
        and a & b == {pin}
        and a | b == keys
        and (len(top), len(bottom), len(a), len(b)) == (4, 13, 2, 3)
        and all(layer == _TOP for layer, _ in top),
        "unverified split terminal",
    )
    return {"split_top_tree_pads": len(a), "split_bottom_tree_pads": len(b)}


def _ownership(signals, edges, pads, placed, sites, shared, split):
    graph = routes._graph(edges)
    counts = Counter()
    for name, signal in signals.items():
        keys = {k for k, v in pads.items() if v == name}
        # Reuse the prior whole-board clearance and component checks on *every*
        # signal. This also visits the components with no terminal at all.
        positions, groups = island._forest(edges, placed, signal, keys)
        counts[name] = len(groups)
        profile = Counter((len(h), w, v) for h, w, v in groups)
        if name == pads[shared]:
            require(
                not positions[shared]
                and len(keys) == 9
                and profile == {(3, 2, 0): 1, (1, 1, 1): 1, (0, 0, 1): 3}
                and sum(bool(h) for h in positions.values()) == 4,
                "different shared-signal components",
            )
            continue
        require(all(positions.values()), "uncovered non-plane terminal")
        if name == pads[split]:
            require(
                profile == {(2, 3, 0): 1, (3, 10, 2): 1},
                "different dual-face components",
            )
        else:
            require(len(groups) == 1 and groups[0][0] == keys, "incomplete signal")
    loose = _unclaimed(graph, sites)
    require(
        loose
        == {
            p
            for a, b, item, s, _ in edges
            if item.tag == "via" and s is signals[pads[shared]]
            for p in (a, b)
            if len(graph[p]) == 1
        }
        and len(loose) == 7
        and counts.total() == len(graph) - len(edges),
        "unexpected unattached leaf or component",
    )
    return {
        "signals": len(counts),
        "trees": counts.total(),
        "vertices": len(graph),
        "single_tree_signals": sum(v == 1 for v in counts.values()),
        "shared_trees": counts[pads[shared]],
        **_split(
            graph, placed, {k for k, v in pads.items() if v == pads[split]}, split
        ),
    }


def _variants(wires, vias, sites):
    """Exhaust one signal's layer assignments, preserving its track counts."""
    bottom = tuple(i for i, (a, *_) in enumerate(wires) if a[0] == _BOTTOM)
    require(
        len(wires) <= 13 and comb(len(wires), len(bottom)) <= 1716, "layer trial limit"
    )
    counts = _hits(wires)
    via_sites = {p for a, b, *_ in vias for p in (a, b)}
    trials = Counter()
    for indices in combinations(range(len(wires)), len(bottom)):
        if indices == bottom:
            continue
        # Only the layers change. Each via remains an explicit edge, and each
        # through-hole pad still has two observation sites.
        proposal = []
        for i, (a, b, *_) in enumerate(wires):
            layer = _BOTTOM if i in indices else _TOP
            proposal.append(((layer, a[1]), (layer, b[1])))
        hits = _hits(proposal)
        trials["layer_variants"] += 1
        if any(hits[p] != counts[p] for p in sites):
            continue
        trials["same_pad_variants"] += 1
        if any(hits[p] != counts[p] for p in via_sites):
            continue
        trials["same_pad_via_variants"] += 1
        if _unclaimed(routes._graph(proposal + vias), sites):
            trials["dangling_variants"] += 1
    return trials


def _witness(signals, wires, vias, sites):
    trials = Counter()
    profiles = Counter()
    for signal in signals.values():
        paths = [e for e in wires if e[3] is signal]
        layers = Counter(a[0] for a, *_ in paths)
        if len(layers) != 2:
            continue
        local = [e for e in vias if e[3] is signal]
        results = _variants(paths, local, sites)
        trials.update(results)
        profiles[
            layers[_TOP],
            layers[_BOTTOM],
            len(local),
            results["same_pad_variants"],
            results["same_pad_via_variants"],
        ] += 1
    # The two repeated profiles are independent signals. Check their
    # multiplicity before pooling, so equal totals cannot substitute for them.
    require(
        profiles
        == {
            (11, 2, 1, 4, 1): 1,
            (7, 2, 1, 4, 1): 2,
            (7, 3, 1, 5, 3): 1,
            (8, 3, 1, 9, 5): 1,
            (7, 6, 2, 111, 35): 1,
        }
        and trials
        == {
            "layer_variants": 2145,
            "same_pad_variants": 137,
            "same_pad_via_variants": 46,
            "dangling_variants": 46,
        },
        "layer ambiguity controls failed",
    )
    return dict(trials)


def _audit(source, board):
    sch, (supply, shared), placed, pads, signals, edges = _load(source, board)
    wires = [e for e in edges if e[2].tag == "wire"]
    vias = [e for e in edges if e[2].tag == "via"]
    sites = _sites(placed)
    _drills(wires, vias, placed)
    split, faces = _faces(wires, vias, placed)
    net = sheet.index(sch.findall("sheets/sheet/nets/net"))[pads[split]]
    segments = net.findall("segment")
    layers = Counter(a[0] for a, *_ in wires)
    require(
        len(signals) == 17
        and layers == {_TOP: 97, _BOTTOM: 18}
        and split[0] == shared[0] == supply[0]
        and len({pads[supply], pads[shared], pads[split]}) == 3
        and len(segments) == 4
        and all(
            len(s.findall("label")) == len(s.findall("pinref")) == 1 for s in segments
        ),
        "unverified signal roles",
    )
    ownership = _ownership(signals, edges, pads, placed, sites, shared, split)
    hits = _hits(wires).keys() & sites.keys()
    return {
        "status": "layer_audit_only",
        "pads": len(pads),
        "pad_sites": len(sites),
        "active_pads": len({sites[h] for h in hits}),
        "active_sites": len(hits),
        "top_tracks": layers[_TOP],
        "bottom_tracks": layers[_BOTTOM],
        "vias": len(vias),
        "wire_trees": _wire_trees(wires, vias, sites, pads),
        **faces,
        **ownership,
        **_witness(signals, wires, vias, sites),
        "review_only": True,
        "write_authorized": False,
        "physical_continuity_verified": False,
        "plating_verified": False,
        "pour_verified": False,
        "drc_verified": False,
        "engineering_verified": False,
    }


def inspect(source: bytes, board: bytes) -> dict:
    """Only the bound originals are eligible. Return anonymous counts."""
    try:
        with tree._validation():
            require(
                all(
                    type(data) is bytes and 0 < len(data) < 2**21
                    for data in (source, board)
                )
                and (sheet.sha(source), sheet.sha(board))
                == (SOURCE_SHA256, BOARD_SHA256),
                "edition mismatch",
            )
            return _audit(source, board)
    except ValueError:
        raise ValueError("unverified layer audit") from None
