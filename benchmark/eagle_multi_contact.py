"""Post-reveal observation of a damaged supply with multi-contact pins.

Only the damaged schematic enters this module. Declared logical pins and
package keys are different populations. A shared center is never a key.
The subset calculation is virtual and confers no editing or connectivity claim.
"""

from collections import Counter
from itertools import combinations
from math import comb

import eagle_ground_probe as probe
import walrus_sheet as sheet
from eagle_supply_review import _intersection
from walrus_sheet import require

__all__ = ["inspect"]


def _triple(lands):
    """Recognize declarations, without treating opposing faces as one contact."""
    (hole,) = [e for e in lands if e.tag == "pad"]
    first, second = sorted(
        (e for e in lands if e.tag == "smd"), key=lambda e: e.get("layer")
    )
    require(
        sheet.D(hole.get("drill")) > 0
        and [e.get("layer") for e in (first, second)] == ["1", "16"]
        and sheet.xy(first) == sheet.xy(second) != sheet.xy(hole)
        and all(
            e.get("cream") == "no"
            and set(e.attrib)
            == {"name", "layer", "x", "y", "dx", "dy", "roundness", "cream"}
            and all(sheet.D(e.get(k)) > 0 for k in ("dx", "dy"))
            and 0 <= sheet.D(e.get("roundness")) <= 100
            for e in (first, second)
        ),
        "unverified three-key role",
    )


def _hierarchy(doc, page, devices, pads, owners, target):
    locations, physical, supply = sheet.ports(doc, page, devices)
    parts = sheet.index(doc.findall("parts/part"))
    libraries = sheet.library_index(doc)
    names = [n.get("name").casefold() for n in page.findall("nets/net")]
    require(
        len(names) == len(set(names))
        and len(parts) == len(set(map(str.casefold, parts)))
        and Counter(locations.values()) == owners
        and locations.keys() == physical.keys() | supply
        and len(physical) <= 512,
        "ambiguous pin inventory",
    )
    # Include unused symbol links in alias detection, but not the pair count.
    declared = [
        (k[0].casefold(), pad.casefold())
        for k, values in physical.items()
        for pad in values
    ]
    require(len(declared) == len(set(declared)) <= 512, "duplicate pad identity")
    binding = {}
    logical = {}
    used_supply = set()
    for node in page.findall("nets/net/segment/pinref"):
        pin = tuple(node.attrib[k] for k in ("part", "gate", "pin"))
        if pin in supply:
            used_supply.add(pin)
            continue
        owner, gate, name = pin
        part = parts[owner]
        lib = sheet.resolve_library(libraries, part)
        model = sheet.index(lib.findall("devicesets/deviceset"))[part.get("deviceset")]
        variant = sheet.index(model.findall("devices/device"))[part.get("device")]
        (link,) = [
            e
            for e in variant.findall("connects/connect")
            if (e.get("gate"), e.get("pin")) == (gate, name)
        ]
        links = physical[pin]
        require(
            pin not in logical
            and set(link.attrib) == {"gate", "pin", "pad"}
            and link.get("pad").split() == links
            and len(links) in (1, 2, 3, 8),
            "unresolved routing semantics",
        )
        package = sheet.index(lib.findall("packages/package"))[
            devices[owner]["Package"]
        ]
        lands = sheet.index([e for e in package if e.tag in ("pad", "smd")])
        keys = [(owner, pad) for pad in links]
        (net,) = {pads[k] for k in keys}
        logical[pin] = net
        binding.update(dict.fromkeys(keys, pin))
        shapes = [lands[key] for key in links]
        require(all(not len(e) and not e.text for e in shapes), "nested contacts")
        if len(keys) == 3:
            _triple(shapes)
        if net == target:
            if len(keys) == 1:
                probe.supply._check_lands(doc, devices, keys)
            else:
                require(len(keys) == 3, "different target multiplicity")
                probe.supply._check_lands(
                    doc, devices, [k for k in keys if lands[k[1]].tag == "pad"]
                )
    require(binding.keys() == pads.keys() and used_supply == supply, "lost identities")
    return logical, binding


def _contacts(snapshot, selected, widths):
    """Four strict interior crossings on the same remote carrier."""
    _, wires, groups, pins = snapshot
    target = groups[selected][0]
    source = {k for k, row in enumerate(groups) if row[0] == target}
    occupied = pins.union(*(row[3] | row[4] for row in groups))
    involved = set()
    carrier = set()
    hits = set()
    for k in source:
        for a, b, j in probe.supply._contacts(snapshot, k):
            row = groups[j]
            require(
                len(groups[k][1]) == 2
                and k != selected
                and row[0] != target
                and row[0] not in involved
                and len(row[1]) == len(row[2]) == row[3].label_count == 1
                and (b, a, k) in probe.supply._contacts(snapshot, j),
                "different crossing",
            )
            pos = _intersection(wires[a], wires[b], pins, occupied)
            r = max(widths[a], widths[b]) / 2
            require(
                not any(
                    probe.routes.close((pt, pt), (pos, pos), r)
                    for pt in occupied | hits
                )
                and not any(
                    probe.routes.close(w, (pos, pos), r + widths[i] / 2)
                    for i, w in enumerate(wires)
                    if i not in (a, b)
                ),
                "occupied crossing",
            )
            involved.add(row[0])
            carrier.add(a)
            hits.add(pos)
    require(len(involved) == len(hits) == 4 and len(carrier) == 1, "ambiguous carrier")
    peers = {k for k, row in enumerate(groups) if row[0] in involved}
    require(
        len(peers) == 11
        and sum(len(list(probe.supply._contacts(snapshot, k))) for k in peers) == 4,
        "unsupported crossing chain",
    )
    return source, peers


def _clearance(snapshot, chosen, widths):
    """Check line envelopes across the target and its four neighboring nets."""
    _, wires, groups, pins = snapshot
    owner = {i: k for k, row in enumerate(groups) for i in row[1]}
    for i in range(len(wires)):
        k = owner[i]
        if k not in chosen:
            continue
        line = wires[i]
        for j, other in enumerate(wires):
            if j == i or not probe.routes.close(
                line, other, (widths[i] + widths[j]) / 2
            ):
                continue
            if owner[j] != k:
                # All cross-segment intersections have been reviewed above.
                require(sheet.intersects(line, other), "near contact")
            else:
                shared = set(line) & set(other)
                require(
                    len(shared) == 1
                    and not any(sheet.contains(line, p) for p in set(other) - shared)
                    and not any(sheet.contains(other, p) for p in set(line) - shared),
                    "overlap",
                )
        own = set(groups[k][2].values()) | groups[k][3].supplies
        blocked = pins - (set(line) & own)
        for j, row in enumerate(groups):
            if j != k:
                blocked.update(row[3] | row[4])
        require(
            not any(probe.routes.close(line, (p, p), widths[i] / 2) for p in blocked),
            "occupied path",
        )


def _closure(raw, snapshot, page, selected, owners, widths, site, binding):
    _, wires, groups, pins = snapshot
    source, peers = _contacts(snapshot, selected, widths)
    _clearance(snapshot, source | peers, widths)
    nodes = page.findall("nets/net/segment")
    witness = set()
    profiles = Counter()
    labels = Counter()
    opposite = Counter()
    for k in source | peers:
        _, ids, keys, entries, marks = groups[k]
        lines = [wires[i] for i in ids]
        degree = Counter(pt for line in lines for pt in line)
        anchors = set(keys.values()) | entries.supplies
        terminals = {binding[key] for key in keys}
        require(
            len(anchors) == len(terminals) + len(entries.supplies)
            and all(owners[p] == 1 for p in anchors)
            and entries.chain_clear
            and len(entries) == 1
            and entries.verified,
            "ambiguous contacts",
        )
        if k in source:
            require(
                len(entries.supplies) == 1 and not entries.label_count, "missing supply"
            )
            profiles[len(ids), len(keys), len(terminals)] += 1
        else:
            (tag,) = nodes[k].findall("label")
            point = sheet.xy(tag)
            require(
                entries.label_count == 1
                and not entries.supplies
                and point not in pins | marks
                and entries == {point}
                and not len(tag)
                and not tag.text
                and tag.get("layer") == "95"
                and set(tag.attrib) <= {"x", "y", "size", "layer", "xref", "rot"}
                and tag.get("rot") in (None, "R180", "MR0")
                and probe.supply.tree.xml._NUMBER.fullmatch(tag.get("size"))
                and sheet.D(tag.get("size")) > 0
                and sum(sheet.contains(line, point) for line in lines) == 1
                and (
                    (degree[point] == 1 and tag.get("xref") == "yes")
                    or (degree[point] == 0 and tag.get("xref") is None)
                ),
                "unbound label",
            )
            labels[len(lines), len(keys), len(terminals), degree[point]] += 1
            opposite[groups[k][0]] += len(keys)
            if degree[point]:
                anchors.add(point)
        if k == selected:
            require(
                probe._markers(raw, page, k, site.center, set()) == 1, "unbound center"
            )
            continue
        # A two-valent dot on an explicit terminal is not a free tee.
        expected = {p for p, n in degree.items() if n == 3 or (n == 2 and p in anchors)}
        require(
            len(sheet.components(wires, ids)) == 1
            and len(degree) == len(ids) + 1
            and max(degree.values()) <= 3
            and expected == marks
            and all(degree[p] in (1, 2) for p in anchors)
            and {p for p, n in degree.items() if n == 1} <= anchors,
            "different remote topology",
        )
        if k in source and len(ids) == 1:
            probe._isolate(wires, widths, ids, owners)
            witness.update(keys)
    require(
        profiles
        == Counter(
            {(6, 3, 3): 1, (1, 1, 1): 3, (2, 1, 1): 2, (3, 2, 2): 2, (4, 12, 4): 1}
        )
        and labels == Counter({(1, 1, 1, 1): 7, (1, 3, 1, 1): 3, (3, 4, 3, 0): 1})
        and sorted(opposite.values()) == [5, 5, 5, 5]
        and len(witness) == 3
        and len({p[0] for k in source for p in groups[k][2]}) == 16,
        "different supply profile",
    )
    return witness


def _gaps(assignments):
    return {
        pair
        for pair in combinations(sorted(assignments), 2)
        if assignments[pair[0]] != assignments[pair[1]]
    }


def _subsets(snapshot, site, selected, assignment, slot, remote, witness, binding):
    """Rebuild endpoint components without patching XML. Use no proximity joins."""
    proof, wires, segments, _ = snapshot
    _, ids, keys, entries, _ = segments[selected]
    local = set(keys)
    totals = probe.leaves._measure(proof, assignment, slot, remote, witness)
    roles = {k: assignment.get(k, slot) for k in local | remote}
    fanout = Counter(binding[k] for k in roles)
    counts = Counter()
    for mask in range(16):
        virtual = list(wires)
        for bit, (i, side) in enumerate(site.heads):
            if mask & (1 << bit):
                ends = list(wires[i])
                ends[side] = site.center
                virtual[i] = tuple(ends)
        components = sheet.components(virtual, ids)
        groups = {}
        for j, component in enumerate(components):
            points = {p for i in component for p in virtual[i]}
            groups.update({k: j for k, p in keys.items() if p in points})
            if points & entries.supplies:
                groups.update(dict.fromkeys(remote, j))
        merged = {k: 4 if mask & (1 << v) else v for k, v in roles.items()}
        missing = _gaps(groups)
        require(
            groups.keys() == roles.keys() and missing == _gaps(merged),
            "unbound arm grouping",
        )
        logical = {binding[k]: v for k, v in groups.items()}
        require(
            all(logical[binding[k]] == v for k, v in groups.items()),
            "split logical pin",
        )
        gaps = _gaps(logical)
        require(
            len(missing) == sum(fanout[a] * fanout[b] for a, b in gaps),
            "incorrect pair expansion",
        )
        restricted = {x for x in missing if set(x) <= local}
        leaves = {x for x in missing if set(x) <= local | witness}
        if mask == 0:
            counts["missing_logical"] = len(gaps)
            counts["missing_terminals"] = len(missing)
        counts["local_complete_subsets"] += int(not restricted)
        counts["leaf_complete_subsets"] += int(not leaves)
        counts["complete_subsets"] += int(
            not missing and not gaps and len(components) == 1
        )
    require(
        counts["local_complete_subsets"] == totals["local_partition_solutions"] == 2
        and counts["leaf_complete_subsets"]
        == counts["complete_subsets"]
        == totals["leaf_partition_solutions"]
        == 1,
        "ambiguous witnesses",
    )
    return {
        **counts,
        "subsets": 16,
        "partitions": totals["partitions"],
        "missing_with_leaves": totals["missing_with_leaves"],
    }


def _review(raw):
    site, wires, owners, rows, doc, page = probe._discover(raw)
    devices, pads = probe.boards.predict(raw)
    require(
        len(pads) <= 256
        and len(wires) <= 256
        and all((a[0] == b[0]) != (a[1] == b[1]) for a, b in wires),
        "unsupported extent",
    )
    snap = sheet.inspect_sheet(raw, devices, pads)
    proof, actual, groups, _ = snap
    (selected,) = [
        j for j, row in enumerate(groups) if {i for i, _ in site.heads} <= set(row[1])
    ]
    target, _, local, _, _ = groups[selected]
    (fault,) = proof["faults"]
    require(
        tuple(actual) == wires
        and fault["segment"] == selected
        and not proof["unexpected"],
        "unbound fault",
    )
    widths = [sheet.D(t.attrib["width"]) for t in rows]
    assignment, slot, branches = probe._components(snap, site, selected, owners, widths)
    require(not branches, "unsupported secondary branch")
    logical, binding = _hierarchy(doc, page, devices, pads, owners, target)
    witness = _closure(raw, snap, page, selected, owners, widths, site, binding)
    selected_keys = {k for k, name in pads.items() if name == target}
    remote = selected_keys - local.keys()
    multi = Counter(binding.values())
    profiles = Counter(multi[binding[k]] for k in selected_keys)
    pairs = sheet.pairs(logical)
    same_pin = sum(comb(m, 2) for m in multi.values())
    require(
        profiles == {1: 12, 3: 12}
        and same_pin + sum(multi[a] * multi[b] for a, b in pairs)
        == proof["expected_pairs"]
        and all(multi[binding[k]] == 1 for k in local.keys() | witness),
        "wrong fanout",
    )
    return {
        "networks": len(set(pads.values())),
        "logical_pins": len(logical),
        "terminals": len(pads),
        "logical_pairs": len(pairs),
        "terminal_pairs": proof["expected_pairs"],
        "same_pin_terminal_pairs": same_pin,
        "target_logical_pins": len({binding[k] for k in selected_keys}),
        "target_terminals": len(selected_keys),
        "target_three_key_pins": len(
            {binding[k] for k in selected_keys if multi[binding[k]] == 3}
        ),
        "single_wire_leaves": len(witness),
        "remote_crossings": 4,
        **_subsets(snap, site, selected, assignment, slot, remote, witness, binding),
        "review_only": True,
        "write_authorized": False,
        "engineering_verified": False,
        "physical_continuity_verified": False,
        "board_verified": False,
        "repair_authorized": False,
    }


def inspect(damaged: bytes) -> dict:
    """Return only counts and negative authorization facts."""
    try:
        with probe.supply.tree._validation():
            return _review(damaged)
    except ValueError:
        raise ValueError("unverified multi-contact supply") from None
