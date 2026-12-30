"""Review one intact seven-tree board profile and its schematic declarations.

The caller checks the original registration. Each pad key keeps its identity
and every graph node includes a layer. Coincident pad projections, internal
package connections, drills and polygons never create new graph edges.
No inference about electrical continuity, artwork or fabrication.
"""

from collections import Counter, defaultdict
from itertools import combinations

import eagle_five_tree as tree
import eagle_four_arm as four
import eagle_ground_board as ground
import eagle_holdout as boards
import eagle_routes as routes
import eagle_supply_cross as supply
import walrus_sheet as sheet
from walrus_sheet import D, require

__all__ = ["inspect"]


def _bundles(segment, wires, locations, physical):
    # Four logical contacts at distinct positions on one supply branch.
    _, ids, keys, entries, marks = segment
    degree = Counter(p for i in ids for p in wires[i])
    require(
        len(ids) == 4
        and len(sheet.components(wires, ids)) == 1
        and len(entries) == len(entries.supplies) == 1
        and not entries.label_count
        and degree[next(iter(entries))] == 1
        and sorted(degree.values()) == [1, 1, 2, 2, 2]
        and len(marks) == 3
        and marks == {p for p, n in degree.items() if n == 2}
        and set(keys.values()) == degree.keys() - entries,
        "different schematic branch",
    )
    pins = defaultdict(list)
    for pin, point in locations.items():
        pins[point].append(pin)
    groups = []
    for point in set(keys.values()):
        (pin,) = pins[point]
        members = {(pin[0], p) for p in physical[pin]}
        require(
            len(members) == len(physical[pin]) == 3
            and members == {k for k, p in keys.items() if p == point},
            "ambiguous logical contact",
        )
        groups.append(members)
    require(len(groups) == len({k[0] for k in keys}) == 4, "different pin grouping")
    return groups


def _source(raw):
    doc, page, _ = supply._schematic(raw)
    devices, pads = boards.predict(raw)
    require(len(devices) == 52 and len(pads) == 142, "different source inventory")
    snapshot = sheet.inspect_sheet(raw, devices, pads)
    proof, wires, segments, _ = snapshot
    require(
        not any(proof[k] for k in ("faults", "missing", "unexpected"))
        and proof["matched_pairs"] == 985
        and len(wires) == 101,
        "expected intact schematic",
    )
    # Two networks have the same twelve-key segment. Only one also has
    # a bare four-arm junction on a separate three-terminal supply segment.
    matches = [
        seg for seg in segments if len(seg[2]) == 12 and len(set(seg[2].values())) == 4
    ]
    names = {s[0] for s in matches}
    require(len(matches) == len(names) == 2, "different control branches")
    (target,) = [
        segments[i][0]
        for i, _ in four.bare_crosses(snapshot)
        if segments[i][0] in names
        and len(segments[i][2]) == 3
        and len(segments[i][3].supplies) == 1
    ]
    (seg,) = [v for v in matches if v[0] == target]
    locations, physical, _ = sheet.ports(doc, page, devices)
    groups = _bundles(seg, wires, locations, physical)
    counts = Counter(
        (owner, pad) for (owner, _, _), values in physical.items() for pad in values
    )
    keys = {key for key, n in pads.items() if n == target}
    require(
        len(keys) == 24
        and all(counts[k] == 1 for k in keys)
        and all(n.attrib.keys() == {"gate", "pin", "pad"} for n in doc.iter("connect")),
        "multiple pin assignments",
    )
    return target, groups, pads


def _footprint(parts):
    # A single declared pin fans out to a drilled pad and two matching
    # surface pads. The projected centers lie inside the drill disk.
    (hole,) = [v for tag, v in parts if tag == "pad"]
    faces = [v for tag, v in parts if tag == "smd"]
    require(
        len(parts) == 3
        and len({v["name"].casefold() for _, v in parts}) == 3
        and len(faces) == 2
        and {v["layer"] for v in faces} == routes.LAYERS
        and hole.keys() == {"name", "x", "y", "drill", "diameter"}
        and D(hole["x"]) == D(hole["y"]) == 0
        and all(
            v.keys() == {"name", "x", "y", "layer", "roundness", "cream", "dx", "dy"}
            and v["roundness"] == "60"
            and v["cream"] == "no"
            and D(v["y"]) == 0
            for v in faces
        )
        and all(faces[0][k] == faces[1][k] for k in ("x", "y", "dx", "dy")),
        "unexpected triple",
    )
    r, outer = D(hole["drill"]) / 2, D(hole["diameter"]) / 2
    x = abs(D(faces[0]["x"]))
    require(
        0 < x < r < outer
        and x + outer < D(faces[0]["dx"]) / 2
        and outer < D(faces[0]["dy"]) / 2,
        "different drill or projection",
    )
    return r


def _drills(sch, pcb, devices, keys, groups):
    left = ground._land_lookup(sch, "parts/part", devices)
    right = ground._land_lookup(pcb, "elements/element", devices)
    require(all(left(k) == right(k) for k in keys), "different source and board lands")
    rest = keys - set().union(*groups)
    require(
        len(rest) == 12
        and tree._lands(sch, "parts/part", devices, rest)
        == tree._lands(pcb, "elements/element", devices, rest),
        "other pad mismatch",
    )
    elements = sheet.index(pcb.findall("elements/element"))
    result = {}
    for members in groups:
        (owner,) = {k[0] for k in members}
        point = sheet.xy(elements[owner])
        require(point not in result, "coincident packages")
        result[point] = _footprint([right(k)[-2:] for k in members])
    return result


def _hits(item, pad, nodes):
    # The non-orthogonal package rotations are deliberately not rounded.
    # Rigid rotation preserves squared radius. Exclude a face only when
    # *no* endpoint can have the required radius, otherwise refuse.
    turn = item.get("rot", "R0")
    local = sheet.xy(pad)
    if pad.tag == "pad":
        sides = routes.LAYERS
    else:
        layer = pad.attrib["layer"]
        require(layer in routes.LAYERS, "bad pad layer")
        sides = routes.LAYERS - {layer} if turn.startswith("M") else {layer}
    if turn in ("R47", "R67", "R113", "R133"):
        origin = sheet.xy(item)
        if local != (0, 0):
            squared = sum(t * t for t in local)
            require(
                pad.tag == "smd"
                and all(
                    sum((u - v) ** 2 for u, v in zip(pt, origin, strict=True))
                    != squared
                    for side, pt in nodes
                    if side in sides
                ),
                "unresolved rotated pad",
            )
            return set()
        point = origin
    else:
        point = sheet.transform(item, local)
    return {(layer, point) for layer in sides} & nodes


def _placed(pcb, pads, groups, nodes):
    libs = sheet.library_index(pcb)
    active = {}
    turns = Counter()
    bundles = {next(iter(group))[0]: group for group in groups}
    for name, item in sheet.index(pcb.findall("elements/element")).items():
        lib = sheet.resolve_library(libs, item)
        package = sheet.index(lib.findall("packages/package"))[item.attrib["package"]]
        lands = sheet.index([x for x in package if x.tag in {"pad", "smd"}])
        if name in bundles:
            require({(name, p) for p in lands} == bundles[name], "extra package member")
            turns[item.get("rot", "R0")] += 1
        for token, pad in lands.items():
            key = name, token
            for node in _hits(item, pad, nodes):
                require(key in pads and node not in active, "ambiguous endpoint owner")
                active[node] = key
    require(
        turns == {"R0": 1, "R180": 1, "R67": 1, "R113": 1}, "different placement roles"
    )
    return active


def _paths(edges, hits, keys):
    # The same hole can be present in two components. Keep its two nodes
    # separate and take the union of witnessed unordered pad pairs.
    graph = routes._graph(edges)
    unseen = set(graph)
    covered = set()
    sizes = []
    while unseen:
        cluster = routes.component(graph, min(unseen))
        unseen -= cluster
        members = [hits[p] for p in cluster & hits.keys()]
        require(
            members
            and len(set(members)) == len(members)
            and set(members) <= keys
            and sum(e[0] in cluster for e in edges) + 1 == len(cluster),
            "unverified tree",
        )
        sizes.append(len(members))
        covered.update(combinations(sorted(members), 2))
    return covered, sorted(sizes)


def _within(groups, hits, pairs, edges):
    # Only a drilled center-to-face edge can corroborate a pair within
    # one triple. Treat the two faces of each drilled land separately.
    graph = routes._graph(edges)
    places = defaultdict(set)
    for node, key in hits.items():
        places[key].add(node)
    expected = set()
    for members in groups:
        (hole,) = [k for k in members if len(places[k]) == 2]
        others = members - {hole}
        if not any(places[k] for k in others):
            continue
        for k in others:
            (tip,) = places[k]
            require(
                any(tip[0] == p[0] and tip in graph[p] for p in places[hole]),
                "indirect face attachment",
            )
            expected.add(tuple(sorted((hole, k))))
    intra = {p for group in groups for p in combinations(sorted(group), 2)}
    require(pairs & intra == expected and len(expected) == 4, "different co-pin pairs")
    return len(intra), len(expected)


def _inside(edges, drills, hits):
    # Bound the entire centered trace stroke, including round end caps.
    # This is a geometric warning about the declared drill projection.
    graph = routes._graph(edges)
    for (p, r), (q, s) in combinations(drills.items(), 2):
        require(
            not routes.close((p, p), (q, q), r + s), "overlapping drill projections"
        )
    contained = tails = 0
    for point, r in drills.items():
        offsets = defaultdict(set)
        continuations = []
        for (side, a), (_, b), item, _, width in edges:
            if item.tag != "wire" or width >= r:
                continue
            if all(
                sum((x - y) ** 2 for x, y in zip(p, point, strict=True))
                < (r - width) ** 2
                for p in (a, b)
            ):
                if point not in (a, b):
                    continuations.append((side, a, b))
                    continue
                offsets[side].add(b if a == point else a)
                contained += 1
        (common,) = offsets["1"] & offsets["16"]
        require(
            len(offsets["1"]) == 1
            and all(
                p == common
                or all(a + b == 2 * c for a, b, c in zip(p, common, point, strict=True))
                for p in offsets["16"]
            ),
            "different intra-drill strokes",
        )
        # An extra top stroke continues beyond the common tip on the
        # same ray. It does not start or end at the center of the drill.
        if continuations:
            ((side, a, b),) = continuations
            tip = b if a == common else a
            (opposite,) = offsets["16"] - {common}
            require(
                side == "1"
                and common in (a, b)
                and (side, common) in hits
                and ("16", common) in hits
                and (side, tip) not in hits
                and ("16", opposite) not in hits
                and graph["16", opposite] == {("16", point)}
                and sheet.contains((point, tip), common)
                and graph[side, tip] == {(side, common)}
                and graph[side, common] == {(side, point), (side, tip)},
                "different drill continuation",
            )
            tails += 1
    return contained, tails


def _review(source, board):
    target, groups, prediction = _source(source)
    sch, pcb, audit, devices, pads = tree._inputs(source, board)
    require(
        pads == prediction
        and audit["connected_pins"] == 98
        and audit["signals"] == len({n.casefold() for n in pads.values()}) == 27
        and len({n.casefold() for n in devices}) == len(devices),
        "different contact evidence",
    )
    (setup,) = pcb.findall("designrules/param[@name='layerSetup']")
    layers = sheet.index(
        sheet.ET.fromstring(board).findall("drawing/layers/layer"), "number"
    )
    require(
        setup.get("value") == "(1*16)"
        and all(
            layers[k].get("name") == v and layers[k].get("active") == "yes"
            for k, v in (("1", "Top"), ("16", "Bottom"))
        ),
        "different layer stack",
    )
    keys = {k for k, n in pads.items() if n == target}
    signal = sheet.index(pcb.findall("signals/signal"))[target]
    require(
        signal.attrib.keys() == {"name"}
        and all(
            c.attrib.keys() == {"element", "pad"} for c in signal.findall("contactref")
        )
        and Counter(x.tag for x in signal) == {"contactref": 24, "wire": 52, "via": 4},
        "different signal",
    )
    drills = _drills(sch, pcb, devices, keys, groups)
    edges, skipped = routes._routes(pcb)
    require(
        not skipped
        and len(edges) == 306
        and all("curve" not in e.attrib for _, _, e, _, _ in edges),
        "unsupported traces",
    )
    own = [e for e in edges if e[3] is signal]
    nodes = set(routes._graph(own))
    require(
        len(nodes) == 63
        and all(e[3] is signal or not nodes.intersection(e[:2]) for e in edges)
        and Counter(e[2].get("layer") for e in own) == {"1": 38, "16": 14, None: 4},
        "shared or missing endpoint",
    )
    active = _placed(pcb, pads, groups, set(routes._graph(edges)))
    require(
        all((p in nodes) == (k in keys) for p, k in active.items()),
        "foreign connection",
    )
    hits = {p: k for p, k in active.items() if p in nodes}
    pairs, sizes = _paths(own, hits, keys)
    inside, tails = _inside(own, drills, hits)
    total, within = _within(groups, hits, pairs, own)
    touches = Counter(hits.values())
    require(
        sizes == [1, 1, 2, 2, 3, 7, 10]
        and len(pairs) == 71
        and inside == 9
        and tails == 1
        and Counter(touches.values()) == {1: 14, 2: 6},
        "different witness profile",
    )
    return {
        "target_terminals": len(keys),
        "target_pairs": len(keys) * (len(keys) - 1) // 2,
        "matched_terminals": len(touches),
        "explicit_pairs": len(pairs),
        "multi_pin_groups": len(groups),
        "within_pin_pairs": total,
        "explicit_within_pin_pairs": within,
        "both_faces": sum(n == 2 for n in touches.values()),
        "components": len(sizes),
        "hole_tracks": inside,
        "other_hole_tracks": tails,
        "review_only": True,
        "write_authorized": False,
        "physical_continuity_verified": False,
        "engineering_verified": False,
    }


def inspect(source: bytes, board: bytes) -> dict:
    """Return aggregate observations only for this post-reveal profile."""
    try:
        with tree._validation():
            return _review(source, board)
    except ValueError:
        raise ValueError("unverified multiple-land review") from None
