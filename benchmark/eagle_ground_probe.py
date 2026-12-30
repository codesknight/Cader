"""One candidate for a broken four-way shared supply, from a damaged sheet alone.

Search the unlabelled endpoint graph first. Only after committing to one
intersection may the net declarations, XML dots and remote leaves veto it.
No board, expected location, nominal gap, clean sheet, patch or authorization.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations, pairwise, product

import eagle_duplicates as duplicates
import eagle_ground_leaves as leaves
import eagle_holdout as boards
import eagle_routes as routes
import eagle_supply_cross as supply
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


class _NoOpposedRays(ValueError):
    """No four-arm intersection survives the geometry filters."""


class _CompetingIntersections(ValueError):
    """Two or more geometric intersections compete for a single proposal."""


@dataclass(frozen=True, repr=False)
class _Candidate:
    center: tuple
    heads: tuple
    exposed: int
    opposing: tuple


def _locate(wires, anchors):
    """Only unordered wire geometry and pin locations. Never consult a marker."""
    degree = Counter(p for line in wires for p in line)
    rows = defaultdict(list)
    for i, (a, b) in enumerate(wires):
        if not ((a[0] == b[0]) ^ (a[1] == b[1])):
            continue
        axis = int(a[0] == b[0])
        for side, (tip, base) in enumerate(((a, b), (b, a))):
            if degree[tip] == 1 and tip not in anchors:
                rows[axis, tip[1 - axis]].append(
                    (tip[axis], base[axis] < tip[axis], i, side)
                )
    # Any intervening exposed point would obstruct a longer span on this axis.
    spans = [[], []]
    for (axis, offset), ends in rows.items():
        for lo, hi in pairwise(sorted(ends)):
            if lo[1] and not hi[1]:
                spans[axis].append((offset, lo, hi))
    found = None
    for (y, left, right), (x, bottom, top) in product(*spans):
        if left[0] < x < right[0] and bottom[0] < y < top[0] and (x, y) not in anchors:
            if found is not None:
                raise _CompetingIntersections("competing geometric intersections")
            heads = tuple(v[2:] for v in (left, right, bottom, top))
            found = _Candidate(
                (x, y), heads, sum(map(len, rows.values())), tuple(map(len, spans))
            )
    if found is None:
        raise _NoOpposedRays("no opposed rays")
    return found


def _locations(doc, page):
    # Resolve symbol anchors before reading any pinrefs, package or supply role.
    libraries = sheet.library_index(doc)
    parts = sheet.index(doc.findall("parts/part"))
    for instance in page.findall("instances/instance"):
        part = parts[instance.attrib["part"]]
        lib = sheet.resolve_library(libraries, part)
        model = sheet.index(lib.findall("devicesets/deviceset"))[
            part.attrib["deviceset"]
        ]
        gate = sheet.index(model.findall("gates/gate"))[instance.attrib["gate"]]
        symbol = sheet.index(lib.findall("symbols/symbol"))[gate.attrib["symbol"]]
        for pin in symbol.findall("pin"):
            yield sheet.transform(instance, sheet.xy(pin))


def _discover(data, *, staged=False):
    doc, page, _ = supply._schematic(data, staged=staged)
    rows = page.findall("nets/net/segment/wire")
    wires = tuple((sheet.xy(e, "1"), sheet.xy(e, "2")) for e in rows)
    owners = Counter(_locations(doc, page))
    candidate = _locate(wires, frozenset(owners))
    if staged is True:
        supply.budget.connections(doc, page)
    return candidate, wires, owners, rows, doc, page


def _markers(raw, page, selected, center, branches):
    marks = page.findall("nets/net/segment/junction")
    tokens = list(duplicates.JUNCTION.finditer(raw))
    require(
        len(tokens) == len(marks)
        and all(
            sheet.ET.fromstring(t[0]).attrib == m.attrib
            for t, m in zip(tokens, marks, strict=True)
        ),
        "unmatched mark",
    )
    own = page.findall("nets/net/segment")[selected]
    records = [t for t, m in zip(tokens, marks, strict=True) if sheet.xy(m) == center]
    expected = Counter(branches)
    expected[center] = len(records)
    require(
        len(records) in (1, 2)
        and Counter(map(sheet.xy, own.findall("junction"))) == expected,
        "unsupported marking",
    )
    if len(records) == 2:
        a, b = records
        require(
            a[0] == b[0] and not raw[a.end() : b.start()].strip(),
            "different duplicate records",
        )
    return len(records)


def _clear(wires, widths, site, forbidden):
    # Model-space line envelopes only. A junction glyph may still conceal a gap.
    for i, side in site.heads:
        span = wires[i][side], site.center
        require(
            not any(
                routes.close(span, w, (widths[i] + widths[j]) / 2)
                for j, w in enumerate(wires)
                if i != j
            )
            and not any(routes.close(span, (p, p), widths[i] / 2) for p in forbidden),
            "overlap or occupied ray",
        )


def _isolate(wires, widths, ids, owners):
    own = set(ids)
    for i in ids:
        line = wires[i]
        require(
            not any(
                routes.close(line, other, (widths[i] + widths[j]) / 2)
                for j, other in enumerate(wires)
                if j not in own
            )
            and not any(
                routes.close(line, (p, p), widths[i] / 2)
                for p in owners.keys() - set(line)
            ),
            "branch clearance",
        )


def _components(snapshot, site, selected, owners, widths):
    _, wires, segments, _ = snapshot
    _, ids, pins, entries, marks = segments[selected]
    groups = sheet.components(wires, ids)
    degree = Counter(p for i in ids for p in wires[i])
    tips = {wires[i][side] for i, side in site.heads}
    anchors = set(pins.values()) | entries
    branches = {p for p, n in degree.items() if n == 3}
    require(
        len(groups) == len(tips) == 4
        and len(degree) == len(ids) + 4
        and max(degree.values()) <= 3
        and len(branches) <= 1
        and marks == branches | {site.center}
        and len(anchors) == len(pins) + 1 == len({k[0].casefold() for k in pins}) + 1
        and all(owners[p] == 1 for p in anchors)
        and {p for p, n in degree.items() if n == 1} == anchors | tips
        and not any(supply._contacts(snapshot, selected)),
        "unsupported local forest",
    )
    forbidden = set(owners) | branches
    for j, (_, _, _, ports, dots) in enumerate(segments):
        if j != selected:
            forbidden.update(ports | dots)
    _clear(wires, widths, site, forbidden)
    _isolate(wires, widths, ids, owners)
    for i in ids:
        a, b = wires[i]
        require((a[0] == b[0]) ^ (a[1] == b[1]), "non-axial branch")
    for i, j in combinations(ids, 2):
        a, b = wires[i], wires[j]
        shared = set(a) & set(b)
        if shared:
            require(
                len(shared) == 1
                and not any(sheet.contains(a, p) for p in set(b) - shared)
                and not any(sheet.contains(b, p) for p in set(a) - shared),
                "overlap",
            )
        else:
            require(
                not routes.close(a, b, (widths[i] + widths[j]) / 2), "local contact"
            )
    roles = {}
    supplies = []
    for group in groups:
        (slot,) = [i for i, (line, _) in enumerate(site.heads) if line in group]
        vertices = {p for j in group for p in wires[j]}
        pads = {k for k, p in pins.items() if p in vertices}
        if vertices & entries:
            require(not pads, "mixed supply arm")
            supplies.append(slot)
        else:
            require(1 <= len(pads) <= 2, "unanchored arm")
            roles.update(dict.fromkeys(pads, slot))
    (slot,) = supplies
    require(roles.keys() == pins.keys(), "missing pad")
    return roles, slot, branches


def _peers(snapshot, selected, owners, portals, widths):
    """Single-wire leaves are witnesses. Other branches supply membership only."""
    _, wires, segments, _ = snapshot
    name, _, local, _, _ = segments[selected]
    remote = set()
    strict = set()
    ports = set()
    direct = set()
    for i, (net, ids, pins, entries, marks) in enumerate(segments):
        if name != net:
            continue
        require(
            pins
            and entries.verified
            and not entries.label_count
            and len(entries) == len(entries.supplies) == 1
            and not ports & entries,
            "ambiguous supply",
        )
        ports.update(entries)
        if i == selected:
            continue
        require(
            entries.chain_clear and len(set(pins.values())) == len(pins),
            "ambiguous member",
        )
        remote.update(pins)
        if len(ids) == 1:
            require(len(pins) == 1 and not marks, "ambiguous leaf")
            supply._forest(snapshot, i, owners)
            _isolate(wires, widths, ids, owners)
            strict.update(pins)
        elif not ids:
            (pt,) = entries
            require(
                len(pins) == 1
                and not marks
                and set(pins.values()) == {pt}
                and owners[pt] == 2
                and not any(
                    routes.close(w, (pt, pt), widths[j] / 2)
                    for j, w in enumerate(wires)
                ),
                "unsupported direct contact",
            )
            direct.update(pins)
        else:
            nodes = {p for k in ids for p in wires[k]}
            require(
                set(pins.values()) | entries | marks <= nodes
                and not any(supply._contacts(snapshot, i)),
                "unsupported remote membership",
            )
    require(
        ports == portals
        and strict
        and not {k[0].casefold() for k in local} & {k[0].casefold() for k in strict},
        "no independent supply witness",
    )
    return remote, strict, direct


def _probe(data):
    site, edges, owners, rows, doc, page = _discover(data)
    devices, pads = boards.predict(data)
    parts = doc.findall("parts/part")
    require(
        len(pads) <= 512
        and len({part.attrib["name"].casefold() for part in parts}) == len(parts),
        "terminal limit or ambiguous device identity",
    )
    snapshot = sheet.inspect_sheet(data, devices, pads)
    proof, wires, segments, _ = snapshot
    heads = {i for i, side in site.heads}
    (selected,) = [j for j, s in enumerate(segments) if heads <= set(s[1])]
    net, _, local, _, _ = segments[selected]
    locations, physical, symbols = sheet.ports(doc, page, devices)
    (failure,) = proof["faults"]
    require(
        not proof["unexpected"]
        and failure["segment"] == selected
        and Counter(locations.values()) == owners
        and tuple(wires) == edges
        and sum(
            n.get("name").casefold() == net.casefold() for n in page.findall("nets/net")
        )
        == 1,
        "unbound geometric evidence",
    )
    refs = {
        k
        for k, v in sheet.supply_names(doc, symbols).items()
        if v.casefold() == net.casefold()
    }
    portals = {locations[k] for k in refs}
    require(
        len(portals) == len(refs) == len({k[0].casefold() for k in refs})
        and all(k[0] not in devices for k in refs),
        "supply collision",
    )
    widths = [sheet.D(v.attrib["width"]) for v in rows]
    roles, slot, branches = _components(snapshot, site, selected, owners, widths)
    records = _markers(data, page, selected, site.center, branches)
    remote, witnesses, direct = _peers(snapshot, selected, owners, portals, widths)
    aliases = Counter(
        (part.casefold(), pad.casefold())
        for (part, _, _), names in physical.items()
        for pad in names
    )
    terminals = local.keys() | remote
    require(
        terminals == {k for k, v in pads.items() if v == net}
        and all(aliases[k.casefold(), p.casefold()] == 1 for k, p in terminals),
        "conflicting pin mapping",
    )
    supply._check_lands(doc, devices, local.keys() | witnesses | direct)
    measured = leaves._measure(proof, roles, slot, remote, witnesses)
    return {
        "exposed_tips": site.exposed,
        "opposing_horizontal": site.opposing[0],
        "opposing_vertical": site.opposing[1],
        "geometric_candidates": 1,
        "arms": len(site.heads),
        "secondary_junctions": len(branches),
        "center_records": records,
        "marker_identity_unique": records == 1,
        "local_pads": len(local),
        "remote_pads": len(remote),
        "single_wire_leaves": len(witnesses),
        "direct_supply_contacts": len(direct),
        **measured,
        "candidate_only": True,
        "review_only": True,
        "physical_continuity_verified": False,
        "write_authorized": False,
    }


def inspect(damaged: bytes) -> dict:
    """Return anonymous evidence only. Reject competing geometry before reading roles."""
    try:
        with supply.tree._validation():
            return _probe(damaged)
    except ValueError:
        raise ValueError("unverified supply candidate") from None
