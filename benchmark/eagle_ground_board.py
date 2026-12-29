"""Post-reveal board checks for two shared-supply candidates.

Lock geometry and terminal roles from the damaged schematic before reading
the board. Board records corroborate declared identities only. No inference
about polygon fill, manufacturing, continuity, object choice or permission.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations, pairwise
from math import factorial

import eagle_five_tree as tree
import eagle_ground_probe as probe
import eagle_route_gap as gap
import eagle_routes as routes
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


@dataclass(frozen=True, repr=False)
class _Claim:
    name: str
    roles: dict
    missing: dict
    secondary: int
    records: int
    inline: frozenset


def _pairs(arms, roles, missing):
    # Preserve endpoint identities as well as counts. Other members already
    # belong to the supply by declaration, even when there is no explicit route.
    expected = {}
    secondary = 0
    for a, b in combinations(sorted(roles), 2):
        if a in arms and b in arms:
            if arms[a] == arms[b]:
                secondary += 1
            else:
                expected[a, b] = "local"
        elif a in arms or b in arms:
            expected[a, b] = roles[b if a in arms else a]
    require(
        len(missing) == len(expected) and set(map(tuple, missing)) == expected.keys(),
        "different terminal pairs",
    )
    return expected, secondary


def _claim(damaged):
    summary = probe.inspect(damaged)
    site = probe._discover(damaged)[0]
    devices, pads = probe.boards.predict(damaged)
    proof, wires, segments, _ = sheet.inspect_sheet(damaged, devices, pads)
    heads = {i for i, k in site.heads}
    (picked,) = [j for j, s in enumerate(segments) if heads <= set(s[1])]
    name, ids, local, _, _ = segments[picked]
    arms = {}
    roles = {}
    inline = set()
    for group in sheet.components(wires, ids):
        (tip,) = [i for i, k in site.heads if i in group]
        points = {p for j in group for p in wires[j]}
        for key, p in local.items():
            if p in points:
                arms[key] = tip
                roles[key] = "local"
    for j, (net, lines, pins, _, _) in enumerate(segments):
        if j != picked and net == name:
            role = ("direct", "leaf", "other")[min(2, len(lines))]
            roles.update(dict.fromkeys(pins, role))
            if len(pins) == 5:
                degree = Counter(p for i in lines for p in wires[i])
                inline.update(k for k, p in pins.items() if degree[p] == 2)
    require(
        arms.keys() == local.keys()
        and roles.keys() == {k for k, v in pads.items() if v == name},
        "different declared membership",
    )
    expected, secondary = _pairs(arms, roles, proof["missing"])
    return _Claim(
        name, roles, expected, secondary, summary["center_records"], frozenset(inline)
    )


def _permutations(roles):
    # Counterfactual: retain owner and signal only, dropping the pad names.
    owners = defaultdict(Counter)
    for (part, _), role in roles.items():
        owners[part][role] += 1
    swaps = choices = 1
    for counts in owners.values():
        ways = factorial(counts.total())
        swaps *= ways
        for n in counts.values():
            ways //= factorial(n)
        choices *= ways
    return {
        "repeated_owners": sum(c.total() > 1 for c in owners.values()),
        "owner_only_permutations": swaps,
        "owner_only_role_assignments": choices,
    }


def _land_lookup(doc, path, devices):
    refs = sheet.index(doc.findall(path))
    libs = sheet.library_index(doc)

    def lookup(key):
        owner, pin = key
        part = refs[owner]
        lib = sheet.resolve_library(libs, part)
        package = sheet.index(lib.findall("packages/package"))[
            devices[owner]["Package"]
        ]
        pads = sheet.index([x for x in package if x.tag in ("pad", "smd")])
        require(
            sum(k.casefold() == pin.casefold() for k in pads) == 1, "ambiguous pad name"
        )
        land = pads[pin]
        require(not len(land) and not land.text, "nested pad")
        return (
            part.get("library"),
            part.get("library_urn"),
            package.attrib,
            land.tag,
            land.attrib,
        )

    return lookup


def _lands(sch, pcb, devices, roles, placed):
    left = _land_lookup(sch, "parts/part", devices)
    right = _land_lookup(pcb, "elements/element", devices)
    elements = sheet.index(pcb.findall("elements/element"))
    counts = Counter(point for nodes, _ in placed.values() for point in nodes)
    styles = {}
    suppressed = 0
    for key, role in roles.items():
        description = left(key)
        require(description == right(key), "different footprint or pad")
        kind, attrs = description[-2:]
        base = {"name", "x", "y", "rot"}
        fields = attrs.keys() - base
        if kind == "pad":
            require(
                fields - {"shape"} == {"diameter", "drill"}
                and sheet.D(attrs["diameter"]) > sheet.D(attrs["drill"]) > 0,
                "unsupported through pad",
            )
            shape = attrs.get("shape", "round")
            require(shape in ("round", "square"), "unsupported pad outline")
            layers = {"1", "16"}
        else:
            shape = "rectangle"
            layers = {"1"}
            if "stop" in fields or "cream" in fields:
                require(
                    role == "other" and attrs["stop"] == attrs["cream"] == "no",
                    "unknown mask setting",
                )
                fields -= {"stop", "cream"}
                suppressed += 1
            require(
                fields == {"dx", "dy", "layer"} and attrs["layer"] == "1",
                "unsupported SMD",
            )
        center = sheet.transform(
            elements[key[0]], (sheet.D(attrs["x"]), sheet.D(attrs["y"]))
        )
        require(
            placed[key][0] == {(layer, center) for layer in layers}
            and all(counts[layer, center] == 1 for layer in layers),
            "different pad location",
        )
        styles[key] = shape
    return styles, suppressed


def _foreign(edges, signal, roles, styles, placed):
    # A square bounding box can touch a foreign trace while a circular
    # through pad at the same centre does not. Compare the actual diameters.
    corners = 0
    for a, b, item, owner, radius in edges:
        if owner is signal:
            continue
        require("curve" not in item.attrib, "unsupported curved trace")
        for key, role in roles.items():
            nodes, half = placed[key]
            for layer, p in nodes:
                if layer not in (a[0], b[0]) or not routes._touches(
                    (a[1], b[1]), p, half, radius
                ):
                    continue
                require(
                    role == "leaf"
                    and item.tag == "wire"
                    and styles[key] == "round"
                    and half[0] == half[1]
                    and not routes.close((a[1], b[1]), (p, p), half[0] + radius),
                    "unresolved foreign envelope",
                )
                corners += 1
    return corners


def _path(graph, start, end):
    parents = {start: None}
    stack = [start]
    while stack:
        node = stack.pop()
        if node == end:
            result = []
            while node is not None:
                result.append(node)
                node = parents[node]
            return result[::-1]
        for other in graph[node]:
            if other not in parents:
                parents[other] = node
                stack.append(other)
    raise ValueError("disconnected route")


def _paths(graph, centers, missing):
    through_pads = through_vias = 0
    covered = set()
    remote = []
    for (a, b), kind in missing.items():
        seq = _path(graph, centers[a], centers[b])
        count = len(set(seq[1:-1]) & set(centers.values()))
        transitions = sum(x[0] != y[0] for x, y in pairwise(seq))
        covered.update(frozenset((x, y)) for x, y in pairwise(seq))
        through_pads += count > 0
        through_vias += transitions > 0
        if kind == "leaf":
            remote.append((transitions, count))
    require(sorted(remote) == [(1, 0), (1, 1), (1, 2)], "different leaf paths")
    return covered, through_pads, through_vias


def _routed(claim, signal, edges, placed, styles):
    # The separate airwire check has already excluded the detached stub.
    graph = routes._graph(edges)
    centers = {}
    for key, role in claim.roles.items():
        (p,) = placed[key][0] & graph.keys()
        require(p[0] == ("16" if role == "leaf" else "1"), "different attachment face")
        centers[key] = p
    nodes = routes.component(graph, next(iter(centers.values())))
    tree_edges = {frozenset((a, b)) for a, b, *_ in edges if a in nodes}
    require(
        len(set(centers.values())) == len(centers)
        and set(centers.values()) <= nodes
        and len(tree_edges) == len(nodes) - 1 == len(edges) - 1,
        "not the explicit terminal tree",
    )
    covered, through_pads, through_vias = _paths(graph, centers, claim.missing)
    # One additional top-layer spur ends inside the same remote pad as
    # the airwire. Its nonzero segment must not be erased or joined to the stub.
    (pair,) = tree_edges - covered
    (base,) = pair & set(centers.values())
    (free,) = pair - {base}
    (pad,) = [k for k, p in centers.items() if p == base]
    (air,) = signal.findall("wire[@layer='19']")
    require(
        base[0] == free[0] == "1"
        and base[1] in {sheet.xy(air, i) for i in ("1", "2")}
        and styles[pad] == "rectangle"
        and claim.roles[pad] == "other"
        and pad in claim.inline
        and len(graph[base]) == 3
        and graph[free] == {base}
        and all(
            abs(x - y) < r
            for x, y, r in zip(base[1], free[1], placed[pad][1], strict=True)
        ),
        "different terminal-free spur",
    )
    return len(centers), len(claim.missing), through_pads, through_vias, len(covered), 1


def _polygons(signal, edges, placed, keys):
    polygons = signal.findall("polygon")
    require(
        sorted(p.get("layer") for p in polygons) == ["1", "16"]
        and all(
            p.attrib.keys() <= {"width", "layer", "rank"}
            and sheet.D(p.attrib["width"]) > 0
            and all(
                v.tag == "vertex" and v.attrib.keys() == {"x", "y"} and not len(v)
                for v in p
            )
            and len({tree.xml._point(v) for v in p}) >= 3
            for p in polygons
        ),
        "unsupported polygons",
    )
    require(
        len({a[1] for a, b, *_ in edges}) == len(edges)
        and all(
            item.tag == "via"
            and not any(
                routes._touches((a[1], b[1]), point, placed[k][1], radius)
                for k in keys
                for _, point in placed[k][0]
            )
            for a, b, item, _, radius in edges
        ),
        "unverified via attachment",
    )
    return 0, 0, 0, 0, 0, 0


def _observe(damaged, board):
    claim = _claim(damaged)
    sch, pcb, mapping, devices, pads = tree._inputs(damaged, board)
    keys = claim.roles.keys()
    signals = sheet.index(pcb.findall("signals/signal"))
    signal = signals[claim.name]
    refs = signal.findall("contactref")
    require(
        not mapping["multi_pad_pins"]
        and keys == {k for k, v in pads.items() if v == claim.name}
        and sum(n.casefold() == claim.name.casefold() for n in signals) == 1
        and signal.attrib.keys() == {"name"}
        and len(refs) == len(keys)
        and {(r.attrib["element"], r.attrib["pad"]) for r in refs} == keys
        and all(r.attrib.keys() == {"element", "pad"} and not len(r) for r in refs)
        and not (signal.text or "").strip()
        and not any((x.tail or "").strip() for x in signal),
        "wrong contacts",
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
        "different layer stack",
    )
    placed = routes._pads(pcb)
    styles, suppressed = _lands(sch, pcb, devices, claim.roles, placed)
    edges, skipped = routes._routes(pcb)
    require(
        skipped == 1
        and len(edges) <= 1024
        and all(x.tag != "wire" or not x.get("curve") for x in signal),
        "unsupported routes",
    )
    own = [x for x in edges if x[3] is signal]
    require(
        all(
            v.attrib.keys() == {"x", "y", "extent", "drill"}
            for v in signal.findall("via")
        ),
        "unknown via size",
    )
    air = gap.observe(sch, pcb, devices, pads, edges, placed, target=None)
    counts = Counter(claim.roles.values())
    drilled = Counter(role for k, role in claim.roles.items() if len(placed[k][0]) == 2)
    through = drilled.total()
    named = Counter(claim.missing.values())
    guide = signal.findall("wire[@layer='19']")
    if guide:
        require(
            (counts, claim.records, through, suppressed)
            == ({"local": 3, "leaf": 1, "other": 12}, 2, 3, 0)
            and drilled == {"local": 1, "leaf": 1, "other": 1}
            and Counter(w.get("layer") for w in signal.findall("wire"))
            == {"1": 38, "16": 13, "19": 1}
            and len(own) == 54
            and len(signal.findall("via")) == 3,
            "different routed supply",
        )
        paths = _routed(claim, signal, own, placed, styles)
    else:
        require(
            (counts, claim.records, through, suppressed)
            == ({"local": 4, "direct": 4, "leaf": 18, "other": 24}, 1, 10, 1)
            and drilled == {"direct": 2, "leaf": 6, "other": 2}
            and len(own) == 32
            and claim.secondary == 1,
            "different polygon supply",
        )
        paths = _polygons(signal, own, placed, keys)
    attached, matched, interior, transitions, covered, spur = paths
    return {
        "matched_lands": len(keys),
        "surface_lands": len(keys) - through,
        "through_lands": through,
        "local_lands": counts["local"],
        "leaf_lands": counts["leaf"],
        "direct_lands": counts["direct"],
        "mask_exceptions": suppressed,
        "secondary_pairs": claim.secondary,
        "missing_pairs": len(claim.missing),
        "missing_local": named["local"],
        "missing_leaf": named["leaf"],
        "missing_direct": named["direct"],
        "missing_other": named["other"],
        **_permutations(claim.roles),
        "foreign_box_only": _foreign(edges, signal, claim.roles, styles, placed),
        "explicit_centers": attached,
        "explicit_pairs": matched,
        "pairs_via_other_lands": interior,
        "pairs_using_vias": transitions,
        "pair_edges": covered,
        "terminal_free_spurs": spur,
        "signal_vias": len(signal.findall("via")),
        "signal_polygons": len(signal.findall("polygon")),
        "signal_unrouted": len(guide),
        "board_unrouted": air["unrouted"],
        "center_records": claim.records,
        "candidate_only": True,
        "board_complete": False,
        "pour_verified": False,
        "physical_continuity_verified": False,
        "engineering_verified": False,
        "review_only": True,
        "write_authorized": False,
    }


def inspect(damaged: bytes, board: bytes) -> dict:
    """A paired observation on the two registered profiles. The caller verifies versions."""
    try:
        with tree._validation():
            return _observe(damaged, board)
    except ValueError:
        raise ValueError("unverified supply board") from None
