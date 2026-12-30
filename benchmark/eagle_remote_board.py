"""Endpoint evidence for a registered remote crossing, after discovery.

Bind the full seven-signal family from the damaged XML before reading the
board. Only identical endpoints on one layer and explicit vias supply graph
edges. The caller verifies the registration and the six strict schematic
crossings separately. No implicit through-pad bridges or polygon fill.
"""

from collections import Counter
from itertools import combinations, pairwise

import eagle_five_tree as tree
import eagle_ground_board as ground
import eagle_ground_probe as probe
import eagle_routes as routes
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


def _family(snapshot, target):
    # Only membership is inferred here. An intersection never joins nets.
    segments = snapshot[2]
    names = {s[0] for s in segments}
    require(
        len(names) == len({n.casefold() for n in names}) == 7, "ambiguous net names"
    )
    links = Counter(
        (name, segments[j][0])
        for i, (name, *_) in enumerate(segments)
        for _, _, j in probe.supply._contacts(snapshot, i)
    )
    (peer,) = [n for a, n in links if a == target]
    require(
        peer != target
        and links
        == Counter((x, y) for n in names - {peer} for x, y in ((n, peer), (peer, n))),
        "different crossing family",
    )
    return peer


def _claim(damaged):
    site, edges, owners, rows, doc, page = probe._discover(damaged)
    devices, pads = probe.boards.predict(damaged)
    require(len(pads) == 26 and len(rows) == 39 and len(devices) == 16, "wrong edition")
    snap = sheet.inspect_sheet(damaged, devices, pads)
    proof, wires, segments, _ = snap
    heads = {i for i, _ in site.heads}
    (selected,) = [i for i, s in enumerate(segments) if heads <= set(s[1])]
    (fault,) = proof["faults"]
    require(
        fault["segment"] == selected
        and len(segments) == 17
        and tuple(wires) == edges
        and not proof["unexpected"]
        and proof["matched_pairs"] == 40
        and proof["expected_pairs"] == 52,
        "different defect",
    )
    target = segments[selected][0]
    peer = _family(snap, target)
    widths = [sheet.D(r.attrib["width"]) for r in rows]
    local, _, branches = probe._components(snap, site, selected, owners, widths)
    require(
        len(local) == 3
        and not branches
        and probe._markers(damaged, page, selected, site.center, branches) == 2,
        "different local role",
    )
    members = {
        name: {key for key, n in pads.items() if n == name}
        for name in set(pads.values())
    }
    ground._pairs(local, dict.fromkeys(members[target], "network"), proof["missing"])
    locations, physical, symbols = sheet.ports(doc, page, devices)
    declared = sheet.supply_names(doc, symbols)
    parts = doc.findall("parts/part")
    require(
        Counter(locations.values()) == owners
        and max(owners.values()) == 1
        and len({p.attrib["name"].casefold() for p in parts}) == len(parts)
        and all(len(v) == 1 for v in physical.values())
        and Counter((k[0], v[0]) for k, v in physical.items()) == Counter(pads.keys())
        and Counter(declared.values()) == {target: 4, peer: 4}
        and len({k[0] for k in declared}) == 8
        and not {k[0] for k in declared} & devices.keys(),
        "ambiguous terminal role",
    )
    for name, keys in members.items():
        parts = [s for s in segments if s[0] == name]
        portals = {locations[k] for k, n in declared.items() if n == name}
        require(
            keys == set().union(*(s[2].keys() for s in parts))
            and set().union(*(s[3].supplies for s in parts)) == portals,
            "different membership",
        )
        if portals:
            require(
                len(parts) == 4
                and all(
                    len(s[3].supplies) == 1 and not s[3].label_count for s in parts
                ),
                "different supply branches",
            )
        elif len(parts) == 1:
            require(not parts[0][3], "unexpected label")
        else:
            # One inline label and one at the free endpoint on the other branch.
            degree = []
            for _, ids, _, ports, _ in parts:
                (p,) = ports
                require(
                    ports.label_count == 1
                    and p not in owners
                    and sum(sheet.contains(wires[j], p) for j in ids) == 1,
                    "ambiguous label",
                )
                degree.append(sum(p in wires[j] for j in ids))
            require(sorted(degree) == [0, 1], "unexpected label roles")
    return target, peer, pads


def _layout(sch, pcb, devices, pads):
    placed = routes._pads(pcb)
    require(
        len(placed) == 28
        and sheet.index(pcb.findall("elements/element")).keys() == devices.keys()
        and len({k.casefold() for k in devices}) == len(devices),
        "ambiguous element",
    )
    styles, suppressed = ground._lands(
        sch, pcb, devices, dict.fromkeys(pads, "connected"), placed
    )
    require(
        not suppressed and Counter(styles.values()) == {"rectangle": 20, "round": 6},
        "wrong connected pads",
    )
    # These two round SMDs have no assigned electrical key. Still check
    # both package declarations and retain them as geometric exclusions.
    extras = placed.keys() - pads.keys()
    left = ground._land_lookup(sch, "parts/part", devices)
    right = ground._land_lookup(pcb, "elements/element", devices)
    require(
        len(extras) == len({k[0] for k in extras}) == 2
        and not {k[0] for k in extras} & {k[0] for k in pads},
        "extra pad ownership",
    )
    for key in extras:
        description = left(key)
        kind, attrs = description[-2:]
        sites, (dx, dy) = placed[key]
        require(
            description == right(key)
            and kind == "smd"
            and attrs.keys()
            == {"name", "x", "y", "dx", "dy", "layer", "roundness", "cream"}
            and attrs["cream"] == "no"
            and attrs["roundness"] == "100"
            and dx == dy
            and attrs["layer"] == "1"
            and {l for l, p in sites} == {"1"},
            "unknown unassigned land",
        )
    routes._screen([], [], placed, placed, crossings=0)
    return placed


def _outlines(pcb, target):
    rings = target.findall("polygon")
    require(
        len(rings) == len(pcb.findall("signals/signal/polygon")) == 2
        and {p.get("layer") for p in rings} == routes.LAYERS,
        "unexpected outlines",
    )
    profiles = []
    for ring in rings:
        require(
            ring.attrib.keys() == {"layer", "width", "isolate"}
            and len(ring) == 4
            and all(
                v.tag == "vertex" and v.attrib.keys() == {"x", "y"} and not len(v)
                for v in ring
            ),
            "unknown outline",
        )
        points = tuple(map(tree.xml._point, ring))
        require(
            len(set(points)) == 4
            and all(len({p[i] for p in points}) == 2 for i in (0, 1))
            and all(
                (a[0] == b[0]) ^ (a[1] == b[1])
                for a, b in pairwise((*points, points[0]))
            ),
            "invalid rectangle",
        )
        for field in ("width", "isolate"):
            require(
                tree.xml._NUMBER.fullmatch(ring.attrib[field])
                and sheet.D(ring.attrib[field]) > 0,
                "invalid outline width",
            )
        profiles.append((points, ring.attrib["width"], ring.attrib["isolate"]))
    require(profiles[0] == profiles[1], "different outlines")
    return len(rings)


def _components(edges, placed, pads, target):
    # Resolve global components first, ignoring signal membership. Each
    # placed land must have the exact number of layer hits for its role.
    graph = routes._graph(edges)
    hits = {}
    for key, (positions, size) in placed.items():
        touched = positions & graph.keys()
        require(
            len(touched) == int(key in pads and pads[key] != target),
            "wrong attachment count",
        )
        for layer, point in positions:
            for a, b, item, owner, radius in edges:
                if layer in (a[0], b[0]) and (layer, point) not in (a, b):
                    span = a[1], b[1]
                    require(not sheet.contains(span, point), "interior terminal")
                    # A short first edge can leave the following same-net
                    # wire inside the pad envelope. Never count that as a
                    # second attachment or accept a nonadjacent bypass.
                    if routes._touches(span, point, size, radius):
                        require(
                            item.tag == "wire"
                            and pads.get(key) == owner.attrib["name"]
                            and {a, b} & graph.get((layer, point), set()),
                            "ambiguous route attachment",
                        )
        if touched:
            (point,) = touched
            require(point not in hits, "coincident land")
            hits[point] = key
    unseen = set(graph)
    explicit = set()
    empty = 0
    while unseen:
        group = routes.component(graph, min(unseen))
        unseen -= group
        own = [e for e in edges if e[0] in group]
        (signal,) = {e[3].attrib["name"] for e in own}
        require(len(own) + 1 == len(group), "loop or repeated edge")
        keys = {hits[p] for p in group & hits.keys()}
        if not keys:
            require(
                signal == target and len(own) == 1 and own[0][2].tag == "via",
                "floating component",
            )
            empty += 1
            continue
        require(
            signal != target
            and keys == {k for k, n in pads.items() if n == signal}
            and all(p in hits for p in group if len(graph[p]) == 1),
            "wrong route owner or loose end",
        )
        explicit.update(combinations(sorted(keys), 2))
    return explicit, empty, hits


def _routes(pcb, signals, placed, pads, target, peer):
    edges, skipped = routes._routes(pcb)
    vias = [(a[1], r) for a, _, item, _, r in edges if item.tag == "via"]
    require(
        not skipped
        and len(edges) == 48
        and len(vias) == len(list(pcb.iter("via"))) == 4
        and all(
            not routes.close((p, p), (q, q), r + s)
            for (p, r), (q, s) in combinations(vias, 2)
        )
        and all(
            "curve" not in item.attrib
            and (
                item.tag != "via" or item.attrib.keys() == {"x", "y", "extent", "drill"}
            )
            for _, _, item, _, _ in edges
        ),
        "unexpected route records",
    )
    explicit, empty, hits = _components(edges, placed, pads, target)
    require(empty == 3, "unverified via components")
    signatures = {}
    for name, signal in signals.items():
        keys = {k for k, n in pads.items() if n == name}
        own = [e for e in edges if e[3] is signal]
        routes._screen(own, edges, placed, keys, crossings=0)
        through = {k for k in keys if len(placed[k][0]) == 2}
        bottom = {k for (layer, _), k in hits.items() if layer == "16" and k in keys}
        require(bottom <= through, "wrong face")
        totals = Counter(e.get("layer") for _, _, e, _, _ in own)
        # Per signal: contacts, through pads, top and bottom wires, vias,
        # and terminals touching an explicit endpoint on the bottom.
        signatures[name] = (
            len(keys),
            len(through),
            totals["1"],
            totals["16"],
            totals[None],
            len(bottom),
        )
    require(
        signatures.pop(target) == (6, 1, 0, 0, 3, 0)
        and signatures.pop(peer) == (8, 1, 18, 0, 0, 0)
        and Counter(signatures.values())
        == {
            (2, 0, 3, 0, 0, 0): 1,
            (3, 1, 3, 2, 1, 1): 1,
            (3, 1, 8, 0, 0, 0): 1,
            (2, 1, 5, 0, 0, 0): 2,
        },
        "different layer attachments",
    )
    return explicit, empty, Counter(e.get("layer") for _, _, e, _, _ in edges)


def _review(damaged, board):
    target, peer, prediction = _claim(damaged)
    sch, pcb, summary, devices, pads = tree._inputs(damaged, board)
    signals = sheet.index(pcb.findall("signals/signal"))
    require(
        prediction == pads
        and signals.keys() == set(pads.values())
        and len(signals) == 7
        and summary["connected_pins"] == summary["connected_pads"] == 26
        and not summary["multi_pad_pins"]
        and all(not (x.tail or "").strip() for x in pcb.findall("signals/signal/*"))
        and all(
            s.attrib.keys() == {"name"}
            and all(
                c.attrib.keys() == {"element", "pad"} for c in s.findall("contactref")
            )
            for s in signals.values()
        ),
        "unbound contacts",
    )
    # This profile has a bottom-layer text object outside the signals.
    # It supplies no graph edges. Reject unaccounted copper linework.
    accounted = set(pcb.findall("signals/signal/*"))
    extra = [
        x
        for x in pcb.iter()
        if (x.get("layer") in tree.xml._COPPER or x.get("layer") == "19")
        and x.tag != "smd"
        and x not in accounted
    ]
    require(
        len(extra) == 1
        and extra[0].tag == "text"
        and extra[0].get("layer") == "16"
        and extra[0] in pcb.findall("plain/text"),
        "untracked copper objects",
    )
    (setup,) = pcb.findall("designrules/param[@name='layerSetup']")
    layers = sheet.index(
        sheet.ET.fromstring(board).findall("drawing/layers/layer"), "number"
    )
    require(
        setup.get("value") == "(1*16)"
        and all(
            layers[k].get("name") == v and layers[k].get("active") == "yes"
            for k, v in (("1", "Top"), ("16", "Bottom"), ("19", "Unrouted"))
        ),
        "different layer setup",
    )
    placed = _layout(sch, pcb, devices, pads)
    polygons = _outlines(pcb, signals[target])
    explicit, empty, tracks = _routes(pcb, signals, placed, pads, target, peer)
    declared = sheet.pairs(pads)
    missing = declared - explicit
    focus = {p for p in declared if pads[p[0]] == target}
    other = {p for p in declared if pads[p[0]] == peer}
    rest = declared - focus - other
    require(
        explicit == declared - focus and len(missing) == 15, "different pair identities"
    )
    return {
        "signals": len(signals),
        "matched_lands": len(pads),
        "declared_pairs": len(declared),
        "explicit_pairs": len(explicit),
        "unwitnessed_pairs": len(missing),
        "target_lands": sum(v == target for v in pads.values()),
        "target_pairs": len(focus),
        "target_explicit_pairs": len(focus & explicit),
        "peer_lands": sum(v == peer for v in pads.values()),
        "peer_pairs": len(other),
        "peer_explicit_pairs": len(other & explicit),
        "other_pairs": len(rest),
        "other_explicit_pairs": len(rest & explicit),
        "top_tracks": tracks["1"],
        "bottom_tracks": tracks["16"],
        "vias": tracks[None],
        "polygons": polygons,
        "terminal_free_components": empty,
        "review_only": True,
        "pour_verified": False,
        "physical_continuity_verified": False,
        "engineering_verified": False,
        "write_authorized": False,
    }


def inspect(damaged: bytes, board: bytes) -> dict:
    """Observe the registered pair without exporting paths or terminal identities."""
    try:
        with tree._validation():
            return _review(damaged, board)
    except ValueError:
        raise ValueError("unverified remote board") from None
