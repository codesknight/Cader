"""Post-reveal logical pair counts for a broken four-arm supply junction.

Only one arm has no local physical terminal. Remote one-wire leaves supply
independent witnesses. Other remote segments count towards the named network
only. Neither inventory nor polygon records establish copper continuity.
"""

from collections import Counter
from itertools import combinations, product

import eagle_crossings as crossings
import eagle_five_tree as tree
import eagle_holdout as boards
import eagle_routes as routes
import eagle_supply_cross as cross
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


def _arms(snapshot, selected, owners):
    # Measure the four open intervals without constructing a change set.
    _, wires, segments, pins = snapshot
    _, ids, local, entries, marks = segment = segments[selected]
    (center,) = marks - {p for i in ids for p in wires[i]}
    reserved = pins.union(
        *(e | m for j, (_, _, _, e, m) in enumerate(segments) if j != selected)
    )
    found = list(crossings._approaches(wires, segment, center))
    heads = {i for i, *_ in found}
    require(
        len(marks) == 2
        and center not in reserved | entries
        and len(heads) == 4
        and found == list(sheet.candidates(wires, segment, pins, crossings.LIMIT)),
        "ambiguous center",
    )
    rays = [(wires[i][1 - side], wires[i][side]) for i, side, *_ in found]
    sheet.validate_joint(rays, center, crossings.LIMIT, count=4)
    tips = {tip for _, tip in rays}
    obstacles = [(p, p) for p in reserved | entries | (marks - {center})]
    obstacles.extend(edge for i, edge in enumerate(wires) if i not in heads)
    require(
        not any(
            routes.close((tip, center), edge, crossings.LIMIT)
            for tip in tips
            for edge in obstacles
        ),
        "obstructed gap",
    )
    groups = cross._forest(snapshot, selected, owners, center, tips)
    assignment, shapes = {}, []
    supply = None
    for arm, group in enumerate(groups):
        points = {p for i in group for p in wires[i]}
        require(len(points & tips) == 1, "ambiguous tip")
        bound = {k for k, p in local.items() if p in points}
        shapes.append((len(bound), len(points & entries), len(points & marks)))
        assignment.update(dict.fromkeys(bound, arm))
        if points & entries:
            supply = arm
    require(
        sorted(shapes) == [(0, 1, 0), (1, 0, 0), (1, 0, 0), (2, 0, 1)]
        and assignment.keys() == local.keys()
        and len({p[0].casefold() for p in local}) == 4,
        "mixed arm roles",
    )
    return assignment, supply


def _measure(proof, assignment, supply, remote, leaves):
    # Compare the full identity set, not just the number of missing pairs.
    groups = assignment | dict.fromkeys(remote, supply)
    missing = [
        (a, b) for a, b in combinations(sorted(groups), 2) if groups[a] != groups[b]
    ]
    require(sorted(map(tuple, proof["missing"])) == missing, "inconsistent pairs")

    def gaps(parts, witnesses):
        weights = Counter(assignment.values())
        weights[supply] = len(witnesses)
        return sum(
            weights[a] * weights[b]
            for a, b in combinations(range(4), 2)
            if parts[a] != parts[b]
        )

    masks = [tuple(4 if m & (1 << i) else i for i in range(4)) for m in range(16)]
    # Restricted growth strings also include partitions no single join can encode.
    partitions = [
        (0, *tail)
        for tail in product(range(4), repeat=3)
        if all(v <= 1 + max((0, *tail[:i])) for i, v in enumerate(tail))
    ]
    return {
        "missing_local": gaps(masks[0], ()),
        "missing_network": len(missing),
        "missing_with_leaves": gaps(masks[0], leaves),
        "missing_leaves_if_supply_omitted": gaps(masks[15 ^ (1 << supply)], leaves),
        "subsets": len(masks),
        "local_complete": sum(not gaps(m, ()) for m in masks),
        "with_leaves_complete": sum(not gaps(m, leaves) for m in masks),
        "partitions": len(partitions),
        "local_partition_solutions": sum(not gaps(p, ()) for p in partitions),
        "leaf_partition_solutions": sum(not gaps(p, leaves) for p in partitions),
    }


def _diagnose(data):
    doc, page, _ = cross._schematic(data)
    devices, pads = boards.predict(data)
    require(len(pads) <= 512, "terminal limit")
    snapshot = sheet.inspect_sheet(data, devices, pads)
    proof, wires, segments, _ = snapshot
    require(len(proof["faults"]) == 1 and not proof["unexpected"], "wrong fault")
    selected = proof["faults"][0]["segment"]
    name, _, local, _, _ = segments[selected]
    locations, _, supplies = sheet.ports(doc, page, devices)
    owners = Counter(locations.values())
    refs = {
        k
        for k, v in sheet.supply_names(doc, supplies).items()
        if v.casefold() == name.casefold()
    }
    group = [i for i, g in enumerate(segments) if g[0] == name]
    require(
        2 <= len(group) <= 64
        and len({k.casefold() for k in devices}) == len(devices)
        and len({(k.casefold(), p.casefold()) for k, p in pads}) == len(pads)
        and sum(
            n.get("name").casefold() == name.casefold()
            for n in page.findall("nets/net")
        )
        == 1
        and len(group)
        == len(refs)
        == len({k[0].casefold() for k in refs})
        == len({locations[k] for k in refs})
        and all(k[0] not in devices for k in refs),
        "ambiguous supply",
    )
    assignment, supply = _arms(snapshot, selected, owners)
    remote, leaves, ports = set(), set(), set()
    for i in group:
        _, ids, pins, entries, marks = segments[i]
        require(
            pins
            and entries.chain_clear
            and not entries.label_count
            and len(entries) == len(entries.supplies) == 1
            and len(set(pins.values())) == len(pins),
            "ambiguous terminals",
        )
        ports.update(entries)
        if i == selected:
            continue
        remote.update(pins)
        if len(ids) == 1:
            # Every one-edge segment must be verified, never cherry-pick passing leaves.
            require(len(pins) == 1 and not marks, "unsupported leaf")
            cross._forest(snapshot, i, owners)
            leaves.update(pins)
        else:
            # Other segments can have coincident supply and pin or inline branches.
            # Check membership without asserting they are validated physical trees.
            nodes = {p for j in ids for p in wires[j]}
            anchors = set(pins.values()) | entries | marks
            require(
                (anchors <= nodes if ids else len(anchors) == 1 and not marks)
                and not any(cross._contacts(snapshot, i)),
                "unsupported supply segment",
            )
    terminals = local.keys() | remote
    require(
        leaves
        and ports == {locations[k] for k in refs}
        and terminals == {k for k, v in pads.items() if v == name}
        and not {k[0].casefold() for k in local} & {k[0].casefold() for k in remote},
        "missing independent anchor",
    )
    checked = local.keys() | leaves
    cross._check_lands(doc, devices, checked)
    report = {
        "local_pads": len(local),
        "remote_pads": len(remote),
        "supply_segments": len(group),
        "single_wire_leaves": len(leaves),
        "leaf_devices": len({k[0] for k in leaves}),
        **_measure(proof, assignment, supply, remote, leaves),
    }
    return report, name, terminals, checked


def _board(data, board, name, terminals, checked):
    # This independent input audit also checks the full pin-to-signal mapping.
    doc, pcb, _, devices, _ = tree._inputs(data, board)
    signals = sheet.index(pcb.findall("signals/signal"))
    require(sum(n.casefold() == name.casefold() for n in signals) == 1, "signal alias")
    signal = signals[name]
    refs = signal.findall("contactref")
    vias = signal.findall("via")
    polygons = signal.findall("polygon")
    placed = routes._pads(pcb)
    centers = [point for k in terminals for point in placed[k][0]]
    require(
        len(refs) == len(terminals)
        and len(centers) == len(set(centers))
        and all(x.attrib.keys() == {"element", "pad"} for x in refs)
        and {(x.get("element"), x.get("pad")) for x in refs} == terminals
        and tree._lands(doc, "parts/part", devices, checked)
        == tree._lands(pcb, "elements/element", devices, checked),
        "unmatched contacts",
    )
    require(
        len(signal) == len(refs) + len(vias) + len(polygons)
        and len(vias) == len({sheet.xy(v) for v in vias})
        and all(
            not len(v)
            and v.attrib.keys() == {"x", "y", "extent", "drill"}
            and v.get("extent") == "1-16"
            and sheet.D(v.get("drill")) > 0
            for v in vias
        )
        and sorted(p.get("layer") for p in polygons) == ["1", "16"]
        and all(
            p.attrib.keys() <= {"width", "layer", "rank"}
            and sheet.D(p.get("width")) > 0
            and all(
                v.tag == "vertex" and not len(v) and v.attrib.keys() == {"x", "y"}
                for v in p
            )
            and len({tree.xml._point(v) for v in p}) >= 3
            for p in polygons
        ),
        "expected polygon records without tracks",
    )
    return {
        "matched_lands": len(checked),
        "board_contacts": len(refs),
        "board_tracks": len(signal.findall("wire")),
        "board_vias": len(vias),
        "board_polygons": len(polygons),
    }


def inspect(damaged: bytes, board: bytes) -> dict:
    """Count logical solutions, then cross-check the board. No edits or file access.

    Only the selected signal's direct records are counted. Polygon fill, actual
    connectivity and intent remain unknown. Raise ValueError on unsupported input.
    """
    try:
        with tree._validation():
            report, name, terminals, checked = _diagnose(damaged)
            return {
                **report,
                **_board(damaged, board, name, terminals, checked),
                "physical_continuity_verified": False,
                "pour_verified": False,
                "engineering_verified": False,
                "write_authorized": False,
                "review_only": True,
            }
    except ValueError:
        raise ValueError("unverified ground leaves") from None
