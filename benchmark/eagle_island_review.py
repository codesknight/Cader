"""Review explicit route components on a registered two-layer board.

Keep via-only components, absent endpoints and a through pad represented on
two different trees distinct. No implicit plated holes, fills or write plan.
"""

from collections import Counter
from itertools import combinations, pairwise

import eagle_five_tree as tree
import eagle_peer_routes as peer
import eagle_power_contacts as copper
import eagle_routes as routes
import eagle_supply_pair as pair
import walrus_sheet as sheet
from walrus_sheet import require

NAME = "Gyro_Breakout-LPY503AL/SparkFun_Gyro_Breakout-LPY503AL"
SOURCE_SHA256 = "cd91f7c73091537c021224ae7881ab877059897201d2a442b594361c2159b148"
BOARD_SHA256 = "092791a556fce67c5b92dbf981b82b2ae9cc7737012d89fcd86856bc9c0ee65b"


def _rectangle(poly):
    require(
        len(poly) == 4
        and set(poly.attrib) == {"layer", "width", "isolate"}
        and all(
            v.tag == "vertex"
            and set(v.attrib) == {"x", "y"}
            and not len(v)
            and not (v.text or "").strip()
            and not (v.tail or "").strip()
            for v in poly
        )
        and all(
            copper._NUMBER.fullmatch(poly.get(k)) and sheet.D(poly.get(k)) > 0
            for k in ("width", "isolate")
        ),
        "unsupported outline",
    )
    points = [copper._point(v) for v in poly]
    xs, ys = map(set, zip(*points, strict=True))
    require(
        len(xs) == len(ys) == 2
        and len(set(points)) == 4
        and all(
            (x == u) ^ (y == v) for (x, y), (u, v) in pairwise([*points, points[0]])
        ),
        "expected a rectangle",
    )
    return (min(xs), max(xs), min(ys), max(ys)), poly.get("width"), poly.get("isolate")


def _boundaries(pcb, signal, placed, edges):
    outlines = signal.findall("polygon")
    require(
        len(outlines) == 2
        and pcb.findall("signals/signal/polygon") == outlines
        and {o.get("layer") for o in outlines} == routes.LAYERS,
        "expected both outer layers only",
    )
    a, b = map(_rectangle, outlines)
    require(a == b, "different outer contours")
    (left, right, bottom, top), _, _ = a

    def inside(p):
        return left < p[0] < right and bottom < p[1] < top

    require(
        all(inside(p) for sites, _ in placed.values() for _, p in sites)
        and all(inside(u[1]) and inside(v[1]) for u, v, *_ in edges),
        "outside outline",
    )
    return len(placed)


def _disjoint_via(item, edges, placed):
    """Exclude observed drill/centreline and drill/pad conflicts, even on the same net."""
    center = copper._point(item)
    radius = routes._length(item, "drill") / 2
    require(
        set(item.attrib) == {"extent", "x", "y", "drill"}
        and all(
            not routes._touches((center, center), p, size, radius)
            for sites, size in placed.values()
            for _, p in sites
        )
        and all(
            not routes._near((a[1], b[1]), center, radius + w)
            for a, b, e, _, w in edges
            if e is not item
        ),
        "via location ambiguous",
    )


def _forest(edges, placed, signal, keys):
    """Start at every edge, including components unreachable from a terminal."""
    local = [e for e in edges if e[3] is signal]
    references = signal.findall("contactref")
    require(
        keys
        and len(references) == len(keys)
        and keys <= placed.keys()
        and {(v.get("element"), v.get("pad")) for v in references} == keys
        and len(local) == len(signal.findall("wire")) + len(signal.findall("via"))
        and {x for _, _, x, _, _ in local}
        == {x for x in signal if x.tag in {"wire", "via"}},
        "missing route or pad",
    )
    routes._screen(local, edges, placed, keys, crossings=0)
    graph = routes._graph(edges)
    positions = {k: placed[k][0] & graph.keys() for k in keys}
    expected = set().union(*positions.values())
    require(
        len(expected) == sum(map(len, positions.values()))
        and all(
            not sheet.contains((a[1], b[1]), p) or p in (a[1], b[1])
            for k in keys
            for layer, p in placed[k][0]
            for a, b, *_ in edges
            if layer in (a[0], b[0])
        ),
        "ambiguous pad centre",
    )
    groups = []
    seen = set()
    for start, *_ in local:
        if start in seen:
            continue
        part = routes.component(graph, start)
        seen.update(part)
        rows = [e for e in edges if e[0] in part]
        hits = {k for k, (sites, _) in placed.items() if sites & part}
        require(
            len(rows) + 1 == len(part)
            and all(s is signal for _, _, _, s, _ in rows)
            and hits <= keys
            and len(hits) == len(part & expected),
            "foreign graph, cycle or duplicated pad",
        )
        vias = [e for _, _, e, _, _ in rows if e.tag == "via"]
        if not hits:
            require(len(rows) == len(vias) == 1, "unsupported orphan route")
            _disjoint_via(vias[0], edges, placed)
        groups.append((hits, len(rows) - len(vias), len(vias)))
    require(expected <= seen, "unclaimed pad endpoint")
    return positions, groups


def _shared(edges, placed, signal, keys, pin):
    positions, groups = _forest(edges, placed, signal, keys)
    profile = Counter((len(h), w, v) for h, w, v in groups)
    require(
        profile == {(3, 2, 0): 1, (1, 1, 1): 1, (0, 0, 1): 3}
        and len(keys) == 9
        and not positions[pin]
        and all(len(placed[k][0]) == 1 for k in keys - {pin})
        and all(len(positions[k]) <= 1 for k in keys)
        and all(a[0] == "1" for a, _, _, owner, _ in edges if owner is signal),
        "different shared network",
    )
    try:
        peer._pieces(edges, placed, signal, keys)
    except ValueError:
        pass
    else:
        raise ValueError("missing unanchored component control")
    active = sum(bool(v) for v in positions.values())
    return {
        "components": len(groups),
        "via_only": profile[0, 0, 1],
        "tracks": sum(w for _, w, _ in groups),
        "vias": sum(v for _, _, v in groups),
        "endpoints": active,
        "without_endpoint": len(keys) - active,
        "routed_pairs": sum(len(h) * (len(h) - 1) // 2 for h, _, _ in groups),
        "one_pad_trees": profile[1, 1, 1],
        "three_pad_trees": profile[3, 2, 0],
        "terminal_only_refused": True,
    }


def _auxiliary(edges, placed, signal, keys, pin):
    positions, groups = _forest(edges, placed, signal, keys)
    require(
        all(positions.values())
        and not signal.findall("polygon")
        and all(len(positions[k]) == 1 for k in keys - {pin})
        and len(groups) == len(positions[pin])
        and all(pin in h and len(h) > 1 for h, _, _ in groups),
        "unresolved secondary endpoint",
    )
    pairs = {p for h, _, _ in groups for p in combinations(sorted(h), 2)}
    return len(groups), len(pairs), len(keys) * (len(keys) - 1) // 2


def _layout(pcb, placed, pads, first, second):
    host = {k for k in pads if k[0] == first[0]}
    signals = sheet.index(pcb.findall("signals/signal"))
    layers = pcb.findall("designrules/param[@name='layerSetup']")
    require(
        len(layers) == 1
        and layers[0].get("value") == "(1*16)"
        and placed.keys() == pads.keys()
        and {first, second} <= host
        and len({pads[k] for k in host}) == len(host) == 5
        and all(len(placed[k][0]) == 2 for k in host)
        and all(
            set(n.attrib) == {"name"} and not (n.text or "").strip()
            for n in signals.values()
        )
        and all(
            set(v.attrib) == {"element", "pad"} and not len(v)
            for v in pcb.findall("signals/signal/contactref")
        )
        and not pcb.findall("signals/signal/wire[@curve]"),
        "different layers or connector",
    )
    edges, skipped = routes._routes(pcb)
    require(not skipped, "unrouted signal")

    def select(k):
        return signals[pads[k]], {x for x, n in pads.items() if n == pads[k]}

    supply, active = select(first)
    shared, returning = select(second)
    inside = _boundaries(pcb, shared, placed, edges)
    supply_report = peer._supply(edges, placed, supply, active)
    require(
        len(placed[first][0] & routes._graph(edges).keys()) == 1
        and supply_report["supply_tracks"] == 13
        and supply_report["supply_vias"] == 1,
        "different branched tree",
    )
    shared_report = _shared(edges, placed, shared, returning, second)
    extra = [
        _auxiliary(edges, placed, *select(k), k) for k in sorted(host - {first, second})
    ]
    require(
        sorted(extra) == [(1, 1, 1), (1, 1, 1), (2, 4, 6)], "different extra pin groups"
    )
    return {
        "centres_inside_both": inside,
        "supply": supply_report,
        "shared": shared_report,
        "additional": {
            "single_layer_pins": sum(n == 1 for n, _, _ in extra),
            "split_layer_pins": sum(n == 2 for n, _, _ in extra),
            "routed_pairs": sum(r for _, r, _ in extra),
            "declared_pairs": sum(d for _, _, d in extra),
            "plating_verified": False,
        },
    }


def _compare(source, board):
    schematic, (first, second) = pair._probe(source)
    sch, pcb, mapping, devices, pads = tree._inputs(source, board)
    placed = routes._pads(pcb)
    require(
        mapping["multi_pad_pins"] == 0
        and len(devices) == len(pcb.findall("elements/element"))
        and tree._lands(sch, "parts/part", devices, set(pads))
        == tree._lands(pcb, "elements/element", devices, set(pads)),
        "ambiguous package mapping",
    )
    return {
        "schematic": schematic,
        "inventory": mapping,
        "board": _layout(pcb, placed, pads, first, second),
        "review_only": True,
        "write_authorized": False,
        "physical_continuity_verified": False,
        "pour_verified": False,
        "engineering_verified": False,
    }


def inspect(source: bytes, board: bytes) -> dict:
    """Check the exact edition before parsing. Return counts without identifiers."""
    try:
        with tree._validation():
            require(
                type(source) is bytes
                and type(board) is bytes
                and 0 < len(source) < 2**21
                and 0 < len(board) < 2**21
                and sheet.sha(source) == SOURCE_SHA256
                and sheet.sha(board) == BOARD_SHA256,
                "edition mismatch",
            )
            return _compare(source, board)
    except ValueError:
        raise ValueError("unverified island review") from None
