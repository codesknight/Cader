"""Read-only observation of two supply paths on one complete EAGLE sheet.

Order is structural. One supply has a branched segment elsewhere, the
other consists solely of single-terminal segments. Neither role implies
ground, voltage, copper continuity or isolation.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from itertools import combinations

import eagle_supply_cross as base
import eagle_supply_peer as peer
import walrus_sheet as sheet
from eagle_supply_review import _intersection
from walrus_sheet import require

__all__ = ["inspect"]


@dataclass(frozen=True)
class _Sheet:
    # Fields consumed by the whole-supply checks in eagle_supply_peer._signal.
    doc: sheet.ET.Element
    devices: dict
    pads: dict
    snapshot: tuple
    owners: Counter
    remote: int
    nodes: list


def _pair(snapshot):
    """Count all candidate contacts before filtering out malformed paths."""
    _, wires, segments, _ = snapshot
    by_owner = defaultdict(list)
    for i, (_, _, pins, entries, _) in enumerate(segments):
        if len(pins) == 1 and entries.supplies:
            by_owner[next(iter(pins))[0]].append(i)
    candidates = []
    for paths in by_owner.values():
        for i, j in combinations(paths, 2):
            left, right = segments[i], segments[j]
            if left[0] != right[0] and any(
                sheet.intersects(wires[a], wires[b]) for a in left[1] for b in right[1]
            ):
                candidates.append((i, j))
    require(len(candidates) == 1, "ambiguous supply pair")
    ((i, j),) = candidates
    # Ordering here is provisional. Every mark and every segment must
    # subsequently pass the anchored tree and supply symbol checks.
    marked = {name for name, _, _, _, dots in segments if dots}
    require(
        (segments[i][0] in marked) != (segments[j][0] in marked),
        "ambiguous branch roles",
    )
    return (i, j) if segments[i][0] in marked else (j, i)


def _paths(data):
    doc, page, nodes = base._schematic(data)
    nets = page.findall("nets/net")
    require(
        len({net.attrib["name"].casefold() for net in nets}) == len(nets)
        and all(net.findall("segment") for net in nets),
        "ambiguous net",
    )
    devices, pads = base.boards.predict(data)
    require(len(pads) <= 512, "terminal limit")
    snapshot = sheet.inspect_sheet(data, devices, pads)
    proof, _, segments, _ = snapshot
    require(
        len(nodes) == len(segments)
        and not any(proof[k] for k in ("faults", "missing", "unexpected")),
        "incomplete sheet",
    )
    branch, single = _pair(snapshot)
    locations, physical, _ = sheet.ports(doc, page, devices)
    state = _Sheet(
        doc, devices, pads, snapshot, Counter(locations.values()), branch, nodes
    )
    # Validate both complete signal inventories, with the opposite path
    # as reference each time. No use of a board, damaged copy or edit plan.
    right, right_keys = peer._signal(state, single)
    left, left_keys = peer._signal(replace(state, remote=single), branch)
    first, second = (next(iter(segments[i][2])) for i in (branch, single))
    host = first[0]
    host_pins = {key for key in locations if key[0] == host}
    require(
        min(len(left), len(right)) >= 2
        and {k for k in left_keys | right_keys if k[0] == host} == {first, second}
        and len(host_pins) == sum(k[0] == host for k in pads)
        and all(len(physical[k]) == 1 for k in host_pins)
        and all(len(segments[i][2]) == 1 for i in right),
        "unverified independent paths",
    )
    # Even an unused pin must not alias a claimed package pad.
    aliases = Counter(
        (ref[0], pad.casefold()) for ref, names in physical.items() for pad in names
    )
    require(
        all(
            aliases[owner, pad.casefold()] == 1
            for owner, pad in pads
            if owner == host or (owner, pad) in left_keys or (owner, pad) in right_keys
        ),
        "ambiguous terminal mapping",
    )
    return state, left, right, single, (first, second)


def _label(state, index):
    (mark,) = state.nodes[index].findall("label")
    require(
        set(mark.attrib) == {"x", "y", "size", "layer"}
        and mark.get("layer") == "95"
        and base.tree.xml._NUMBER.fullmatch(mark.attrib["size"])
        and sheet.D(mark.attrib["size"]) > 0
        and not len(mark)
        and not mark.text,
        "unsupported label",
    )
    return sheet.xy(mark)


def _label_path(state, other, hit):
    """The only allowed bystander is one straight, labelled lead on this device."""
    _, wires, segments, points = state.snapshot
    name, indices, pins, entries, dots = segments[other]
    a, b = hit
    edge = wires[b]
    require(
        indices == [b]
        and len(pins) == len(entries) == entries.label_count == 1
        and not entries.supplies
        and not dots
        and list(base._contacts(state.snapshot, other)) == [(b, a, state.remote)],
        "unsupported additional crossing",
    )
    ((key, pt),) = pins.items()
    label = _label(state, other)
    require(
        pt in edge
        and state.owners[pt] == 1
        and label not in edge
        and sheet.contains(edge, label)
        and not any(sheet.contains(edge, p) for p in points - {pt}),
        "unverified labelled path",
    )
    # A local label with no independently placed namesake cannot establish
    # the intended non-supply role of another contact on this component.
    peers = [
        i for i, segment in enumerate(segments) if i != other and segment[0] == name
    ]
    require(peers, "missing label witness")
    for i in peers:
        _, path, pads, links, marks = segments[i]
        point = _label(state, i)
        require(
            len(pads) == len(links) == links.label_count == 1
            and not (links.supplies or marks)
            and next(iter(pads))[0] != key[0]
            and point not in points
            and any(sheet.contains(wires[u], point) for u in path),
            "unwitnessed label",
        )
    return key


def _crossings(state, left, right, single, keys):
    _, wires, segments, points = state.snapshot
    marks = {p for _, _, _, links, dots in segments for p in links | dots}
    # Exhaust both sides, including segments with no expected contacts.
    mutual = None
    for i in right:
        for a, b, j in base._contacts(state.snapshot, i):
            require(
                mutual is None and i == single and j == state.remote,
                "unexpected contact on single-pad supply",
            )
            mutual = (b, a, single)
    require(mutual is not None, "missing mutual contact")
    seen = set()
    extra = set()
    names = {segments[i][0] for i in (single, state.remote)}
    for i in left:
        for a, b, j in base._contacts(state.snapshot, i):
            require(i == state.remote and len(seen) < 64, "unexpected remote contact")
            p = _intersection(wires[a], wires[b], points, marks)
            require(
                p not in seen
                and {k for k, w in enumerate(wires) if sheet.contains(w, p)} == {a, b},
                "coincident crossings",
            )
            seen.add(p)
            if (a, b, j) == mutual:
                continue
            name = segments[j][0]
            key = _label_path(state, j, (a, b))
            require(
                name not in names and key[0] == keys[0][0],
                "additional signal not independent",
            )
            names.add(name)
            extra.add(key)
    require(len(seen) == len(extra) + 1, "missing reciprocal crossing")
    return extra


def _host(state, keys, extra):
    used = set(keys) | extra
    host = keys[0][0]
    part = sheet.index(state.doc.findall("parts/part"))[host]
    library = sheet.resolve_library(sheet.library_index(state.doc), part)
    package = sheet.index(library.findall("packages/package"))[
        state.devices[host]["Package"]
    ]
    require(
        used == {k for k in state.pads if k[0] == host}
        and len(used) == sum(x.tag in ("pad", "smd") for x in package)
        and len({pad.casefold() for _, pad in used}) == len(used),
        "unexpected component terminals",
    )
    # Both supplies' lands passed _signal. Also check the remaining
    # component contacts, then exclude coincident centres on any owner.
    base._check_lands(state.doc, state.devices, extra)
    names = {state.pads[key] for key in keys}
    required = extra | {k for k, n in state.pads.items() if n in names}
    shapes = base.tree._lands(state.doc, "parts/part", state.devices, required)
    centers = {
        (owner, sheet.D(m["x"]), sheet.D(m["y"]))
        for (owner, _), (_, m) in shapes.items()
    }
    require(
        len(centers) == len(required),
        "coincident package contacts",
    )


def _probe(data: bytes):
    """Retain ordered terminal keys solely for a separate local board check."""
    with base.tree._validation():
        state, left, right, single, keys = _paths(data)
        extra = _crossings(state, left, right, single, keys)
        _host(state, keys, extra)
        segments = state.snapshot[2]

        def count(indices, field):
            return sum(len(segments[i][field]) for i in indices)

        return {
            "status": "observed_pair_only",
            "branched_segments": len(left),
            "branched_pads": count(left, 2),
            "branched_edges": count(left, 1),
            "branched_forks": count(left, 4),
            "branched_crossing_edges": len(segments[state.remote][1]),
            "branched_other_crossings": len(extra),
            "single_segments": len(right),
            "single_pads": count(right, 2),
            "single_edges": count(right, 1),
            "single_crossing_edges": len(segments[single][1]),
            "single_other_crossings": 0,
            "supply_symbols": len(left) + len(right),
            "mutual_crossings": 1,
            "same_device": True,
            "isolation_verified": False,
            "engineering_verified": False,
            "review_only": True,
            "write_authorized": False,
        }, keys


def inspect(data: bytes) -> dict:
    """Return schematic-only counts. Unsupported or incomplete evidence raises ValueError."""
    try:
        return _probe(data)[0]
    except ValueError:
        raise ValueError("unverified supply pair") from None
