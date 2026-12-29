"""Read-only observation of one schematic supply path with a repeated XML mark.

Infer the shared coordinate from four free ends on the damaged sheet. Keep
the two occurrences separate when counting hypothetical object assignments.
The board is an independent check. No spelling of the supply or device is
privileged. The caller is responsible for the registered edition and trial.
"""

from collections import Counter
from itertools import combinations, product

import eagle_branches as branches
import eagle_crossings as crossings
import eagle_duplicates as duplicates
import eagle_five_tree as tree
import eagle_holdout as boards
import eagle_route_gap as gap
import eagle_routes as routes
import eagle_supply_cross as supply
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


def _records(raw, page, selected, center):
    """Identify XML occurrences by ordered byte spans, never by value alone."""
    marks = page.findall("nets/net/segment/junction")
    tokens = list(duplicates.JUNCTION.finditer(raw))
    target = page.findall("nets/net/segment")[selected]
    sites = Counter(map(sheet.xy, marks))
    require(
        len(tokens) == len(marks)
        and Counter(sites.values()) == {1: 83, 2: 1}
        and sites[center] == 2
        and all(
            sheet.ET.fromstring(t[0]).attrib == x.attrib
            for t, x in zip(tokens, marks, strict=True)
        )
        and target.findall("junction") == [x for x in marks if sheet.xy(x) == center],
        "unknown junction inventory",
    )
    a, b = (
        token
        for token, mark in zip(tokens, marks, strict=True)
        if sheet.xy(mark) == center
    )
    require(
        a[0] == b[0] and not raw[a.end() : b.start()].strip(),
        "different or separated centre records",
    )
    return (a.span(), b.span()), len(sites) - 1


def _rays(snapshot, selected, owners):
    """Recover four axial approaches without querying a marker for its position."""
    _, wires, segments, points = snapshot
    _, ids, pins, entries, marks = segment = segments[selected]
    degree = Counter(p for i in ids for p in wires[i])
    anchors = set(pins.values()) | entries
    tips = {p for p, d in degree.items() if d == 1} - anchors
    require(
        entries.verified
        and entries.distinct_pins
        and not entries.chain_clear
        and len(ids) == 5
        and len(pins) == len({k[0] for k in pins}) == 3
        and sorted(degree.values()) == [1] * 8 + [2]
        and len(tips) == len(anchors) == 4
        and all(owners[p] == 1 for p in anchors)
        and not tips & points
        and not any(supply._contacts(snapshot, selected)),
        "ambiguous leads",
    )
    rays = []
    axes = [set(), set()]
    for i in ids:
        a, b = wires[i]
        require(
            (a[0] == b[0]) != (a[1] == b[1])
            and not any(sheet.contains((a, b), p) for p in points - anchors),
            "unsupported branch",
        )
        axis = int(a[0] == b[0])
        for end, p in enumerate((a, b)):
            if p in tips:
                axes[1 - axis].add(p[1 - axis])
                rays.append((i, end, axis))
    require(
        len(rays) == len({i for i, _, _ in rays}) == 4
        and all(len(a) == 1 for a in axes),
        "ambiguous centre",
    )
    center = tuple(next(iter(v)) for v in axes)
    sheet.validate_joint(
        [(wires[i][1 - k], wires[i][k]) for i, k, _ in rays],
        center,
        crossings.LIMIT,
        count=4,
    )
    found = [(*r, center) for r in rays]
    require(
        marks == {center}
        and center not in points | entries
        and found == list(crossings._approaches(wires, segment, center))
        and found == list(sheet.candidates(wires, segment, points, crossings.LIMIT)),
        "competing centre or lead",
    )
    # Apply the extension clearance test to spans only. No XML patch or edit plan.
    reserved = points.union(
        *(q[3] | q[4] for j, q in enumerate(segments) if j != selected)
    )
    heads = [i for i, _, _ in rays]
    for i, k, _ in rays:
        span = wires[i][k], center
        require(
            not any(routes.close(span, (p, p), crossings.LIMIT) for p in reserved)
            and not any(
                sheet.intersects(span, line)
                if j in heads
                else routes.close(span, line, crossings.LIMIT)
                for j, line in enumerate(wires)
                if j != i
            ),
            "obstructed lead",
        )
    for i, j in combinations(ids, 2):
        x, y = wires[i], wires[j]
        if sheet.intersects(x, y):
            require(
                len(set(x) & set(y)) == 1
                and (x[0][0] == x[1][0]) != (y[0][0] == y[1][0]),
                "branch overlap",
            )
    return center, heads


def _arms(snapshot, selected, heads, remote):
    _, wires, segments, _ = snapshot
    _, indices, pins, entries, _ = segments[selected]
    pieces = sheet.components(wires, indices)
    require(sorted(map(len, pieces)) == [1, 1, 1, 2], "dependent leads")
    roles = {}
    for group in pieces:
        (arm,) = [i for i, key in enumerate(heads) if key in group]
        nodes = {p for i in group for p in wires[i]}
        bound = {k for k, p in pins.items() if p in nodes}
        portal = nodes & entries
        require(len(bound) + len(portal) == 1, "mixed terminal paths")
        for k in remote if portal else bound:
            roles[k] = arm
    require(
        Counter(Counter(roles.values()).values()) == {1: 3, 13: 1},
        "wrong arm assignment",
    )
    return roles


def _peers(snapshot, selected, locations, portals):
    """Check the whole declared supply. Only a strict one-wire leaf is a witness."""
    _, wires, segments, _ = snapshot
    name, _, local, _, _ = segments[selected]
    members = [i for i, s in enumerate(segments) if s[0] == name]
    owners = Counter(locations.values())
    heads = set()
    profile = []
    remote = set()
    leaf = set()
    air_candidates = set()
    for i in members:
        _, ids, pins, entries, dots = segment = segments[i]
        require(
            len(entries) == len(entries.supplies) == 1 and not entries.label_count,
            "ambiguous supply entry",
        )
        heads.update(entries)
        if i == selected:
            continue
        degree, groups = branches._forest(wires, segment, owners)
        require(
            len(groups) == 1 and not any(supply._contacts(snapshot, i)),
            "ambiguous remote path",
        )
        remote.update(pins)
        (symbol,) = entries
        through = {k for k, p in pins.items() if degree[p] == 2}
        profile.append((len(ids), len(pins), len(dots), degree[symbol], len(through)))
        if len(ids) == len(pins) == 1:
            supply._forest(snapshot, i, owners)
            leaf.update(pins)
        if len(pins) == 5:
            air_candidates.update(through)
    require(
        sorted(profile)
        == [(1, 1, 0, 1, 0), (4, 4, 3, 1, 3), (5, 3, 2, 1, 0), (7, 5, 4, 2, 3)]
        and len(heads) == 5
        and heads == portals
        and len(remote) == 13
        and len(leaf) == 1
        and len({k[0].casefold() for k in local.keys() | leaf}) == 4,
        "incomplete remote evidence",
    )
    return remote, leaf, air_candidates


def _hypotheses(roles, local, leaf, records, missing):
    """Count terminal partitions and labelled XML-object choices separately."""
    masks = [tuple(4 if mask & (1 << i) else i for i in range(4)) for mask in range(16)]
    partitions = [
        (0, *tail)
        for tail in product(range(4), repeat=3)
        if all(k <= 1 + max((0, *tail[:i])) for i, k in enumerate(tail))
    ]
    choices = list(product(records, repeat=4))
    pairs = list(combinations(sorted(roles), 2))

    def gaps(group):
        return {(a, b) for a, b in pairs if group[roles[a]] != group[roles[b]]}

    (peer,) = leaf
    local_only = 15 ^ (1 << roles[peer])
    absent = list(map(gaps, masks))
    require(
        sorted(absent[0]) == sorted(map(tuple, missing))
        and len(absent[0]) == 42
        and len(absent[local_only]) == 39,
        "unexpected missing pairs",
    )
    result = {
        "subsets": len(masks),
        "partitions": len(partitions),
        "object_assignments": len(choices),
        "missing_pairs": len(absent[0]),
        "three_arm_missing": len(absent[local_only]),
    }
    for label, domain in (
        ("local", local),
        ("leaf", local | leaf),
        ("signal", roles.keys()),
    ):

        def remaining(g, domain=domain):
            return sum(a in domain and b in domain for a, b in g)

        losses = list(map(remaining, absent))
        complete = [i for i, d in enumerate(losses) if not d]
        count = sum(not remaining(gaps(p)) for p in partitions)
        alternatives = sum(not remaining(gaps(p)) for p in choices)
        require(
            complete == ([local_only, 15] if label == "local" else [15])
            and count == len(complete)
            and alternatives == 2 * count,
            "unverified group or object alternatives",
        )
        result[f"{label}_subset_solutions"] = len(complete)
        result[f"{label}_partition_solutions"] = count
        result[f"{label}_object_solutions"] = alternatives
        if label != "local":
            result[f"{label}_runner_up"] = min(losses[:-1])
    return result


def _sheet(damaged):
    doc, page, _ = supply._schematic(damaged)
    devices, pads = boards.predict(damaged)
    require(len(pads) <= 512, "large pin inventory")
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    proof, _, segments, _ = snapshot
    (failure,) = proof["faults"]
    selected = failure["segment"]
    net, _, pins, _, _ = segments[selected]
    require(
        not proof["unexpected"]
        and failure["detached_marks"] == 1
        and sum(
            n.get("name").casefold() == net.casefold() for n in page.findall("nets/net")
        )
        == 1,
        "unverified damage",
    )
    locations, physical, symbols = sheet.ports(doc, page, devices)
    refs = [
        k
        for k, n in sheet.supply_names(doc, symbols).items()
        if n.casefold() == net.casefold()
    ]
    require(
        len(refs) == len({k[0].casefold() for k in refs}) == 5
        and all(k[0] not in devices for k in refs),
        "ambiguous supply identities",
    )
    center, heads = _rays(snapshot, selected, Counter(locations.values()))
    records, singles = _records(damaged, page, selected, center)
    remote, leaf, candidates = _peers(
        snapshot, selected, locations, {locations[k] for k in refs}
    )
    roles = _arms(snapshot, selected, heads, remote)
    # Also count unused pins, which cannot be seen in the net's pinrefs.
    aliases = Counter(
        (owner.casefold(), pad.casefold())
        for (owner, _, _), names in physical.items()
        for pad in names
    )
    require(
        roles.keys() == {k for k, n in pads.items() if n == net}
        and all(aliases[k.casefold(), p.casefold()] == 1 for k, p in roles),
        "different supply inventory",
    )
    return (
        net,
        set(roles),
        candidates,
        {
            "arms": len(heads),
            "local_pads": len(pins),
            "remote_leaf_pads": len(leaf),
            "signal_pads": len(roles),
            "single_sites": singles,
            "center_records": len(records),
            "records_preserved": True,
            **_hypotheses(roles, pins.keys(), leaf, records, proof["missing"]),
        },
    )


def _board(damaged, board, name, terminals, candidates):
    sch, pcb, mapping, devices, pads = tree._inputs(damaged, board)
    supply._check_lands(sch, devices, terminals)
    require(
        not mapping["multi_pad_pins"]
        and terminals == {p for p, n in pads.items() if n == name}
        and tree._lands(sch, "parts/part", devices, terminals)
        == tree._lands(pcb, "elements/element", devices, terminals),
        "different paired inventory",
    )
    signals = sheet.index(pcb.findall("signals/signal"))
    signal = signals[name]
    (setup,) = pcb.findall("designrules/param[@name='layerSetup']")
    layers = sheet.index(
        sheet.ET.fromstring(board).findall("drawing/layers/layer"), "number"
    )
    require(
        setup.get("value") == "(1*16)"
        and all(
            layers[i].get("name") == title and layers[i].get("active") == "yes"
            for i, title in (("1", "Top"), ("16", "Bottom"), ("19", "Unrouted"))
        )
        and sum(n.casefold() == name.casefold() for n in signals) == 1
        and signal.attrib.keys() == {"name"}
        and not (signal.text or "").strip()
        and not any((child.tail or "").strip() for child in signal)
        and not signal.findall("wire[@curve]"),
        "different layers or signal",
    )
    (wire,) = signal.findall("wire[@layer='19']")
    edges, skipped = routes._routes(pcb)
    placed = routes._pads(pcb)
    endpoints = {("1", sheet.xy(wire, i)) for i in ("1", "2")}
    (anchor,) = [k for k, (points, _) in placed.items() if points & endpoints]
    require(
        skipped == 1
        and len(edges) <= 1024
        and Counter(len(placed[k][0]) for k in terminals) == {1: 13, 2: 3}
        and len({p for k in terminals for _, p in placed[k][0]}) == len(terminals)
        and anchor in candidates
        and [x for x in pcb.iter("wire") if x.get("layer") == "19"] == [wire]
        and Counter(x.get("layer") for x in signal.findall("wire"))
        == {"1": 38, "16": 13, "19": 1}
        and len(signal.findall("via")) == 3,
        "different unresolved path",
    )
    # There is no proposed route. The unresolved guide is on this same net
    # and its sole pad centre belongs to the remote five-pad segment.
    witness = gap.observe(sch, pcb, devices, pads, edges, placed, target=None)
    return {
        "unrouted": witness["unrouted"],
        "other_segment": True,
        "separate_stub_edges": witness["separate_stub_edges"],
        "centres_inside_one_pad": witness["centres_inside_one_pad"],
        "board_complete": witness["board_complete"],
        "physical_continuity_verified": witness["physical_continuity_verified"],
    }


def inspect(damaged: bytes, board: bytes) -> dict:
    """Return aggregate observations only. No file access, patches or repair plan."""
    try:
        with tree._validation():
            require(
                all(type(d) is bytes and 0 < len(d) < 2**21 for d in (damaged, board)),
                "invalid pair",
            )
            name, terminals, candidates, report = _sheet(damaged)
            return {
                "status": "double_supply_observed",
                **report,
                **_board(damaged, board, name, terminals, candidates),
                "review_only": True,
                "write_authorized": False,
                "object_identity_verified": False,
                "engineering_verified": False,
            }
    except ValueError:
        raise ValueError("unverified double supply") from None
