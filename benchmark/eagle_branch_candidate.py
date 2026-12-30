"""Read-only single-sheet review of one isolated four-arm break.

Find the crossing before inspecting its declared net. Each disconnected arm
needs distinct terminal evidence. Off-segment wiring, copper, artwork and
physical continuity are outside the claim. No board or reference input.
"""

from collections import Counter
from itertools import combinations, product

import eagle_ground_scope as scope
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect", "inspect_staged"]

probe = scope.probe


def _partitions(groups, missing):
    # Restricted growth strings enumerate all set partitions exactly once.
    require(
        len(groups) == 4
        and all(groups)
        and sum(map(len, groups)) == len(set().union(*groups)),
        "ambiguous terminal witnesses",
    )
    gaps = {
        (min(a, b), max(a, b))
        for left, right in combinations(groups, 2)
        for a in left
        for b in right
    }
    require(gaps == set(missing), "different missing pairs")
    count = good = 0
    for ids in product(range(4), repeat=4):
        if ids[0] or any(ids[j] > max(ids[:j]) + 1 for j in range(1, 4)):
            continue
        count += 1
        assignments = {
            k: i for i, group in zip(ids, groups, strict=True) for k in group
        }
        if gaps <= sheet.pairs(assignments):
            require(not any(ids), "ambiguous partition")
            good += 1
    require(count == 15 and good == 1, "unresolved partition")
    return count, good


def _isolated(wires, ids, owners, anchors, foreign):
    # The new spans have already passed the width check. On existing
    # conductors exclude contacts at foreign ends and foreign symbols.
    # Unmarked interior crossings are unchanged, never counted as links.
    external = set(range(len(wires))) - set(ids)
    obstacles = (set(owners) - anchors) | foreign
    for i in ids:
        line = wires[i]
        require(
            not any(sheet.contains(line, p) for p in obstacles), "foreign point on arm"
        )
        for j in external:
            other = wires[j]
            require(
                not any(sheet.contains(line, p) for p in other)
                and not any(sheet.contains(other, p) for p in line),
                "foreign endpoint on arm",
            )


def _roles(snapshot, selected, site, owners):
    proof, wires, segments, _ = snapshot
    net, ids, pins, entries, marks = segments[selected]
    components = sheet.components(wires, ids)
    degree = Counter(p for i in ids for p in wires[i])
    ports = set(pins.values()) | entries
    tips = {wires[i][side] for i, side in site.heads}
    anchors = set(pins.values()) | entries.supplies
    require(
        len(components) == len(tips) == 4
        and len(degree) == len(ids) + 4
        and marks - degree.keys() == {site.center}
        and {p for p, n in degree.items() if n >= 3} <= marks
        and {p for p, n in degree.items() if n == 1} - ports == tips
        and not (tips & (marks | ports))
        and len(entries) == len(entries.supplies) + entries.label_count
        and all(owners[p] == 1 for p in anchors)
        and anchors <= degree.keys(),
        "unbound forest",
    )
    foreign = set()
    for j, (_, _, _, port, dots) in enumerate(segments):
        if j != selected:
            foreign.update(port | dots)
    _isolated(wires, ids, owners, anchors, foreign)
    for i, j in combinations(ids, 2):
        a, b = wires[i], wires[j]
        shared = set(a) & set(b)
        if shared:
            require(
                len(shared) == 1
                and not any(sheet.contains(a, p) for p in set(b) - shared)
                and not any(sheet.contains(b, p) for p in set(a) - shared),
                "overlapping branches",
            )
        else:
            require(not sheet.intersects(a, b), "ambiguous local intersection")
    remote = set()
    for j, (name, other, keys, links, _) in enumerate(segments):
        if j == selected or name != net:
            continue
        require(
            keys
            and links
            and links.verified
            and len(links) == len(links.supplies) + links.label_count
            and (
                not other
                or all(any(sheet.contains(wires[i], p) for i in other) for p in links)
            ),
            "unsupported remote segment",
        )
        remote.update(keys)
    groups = []
    bridge = []
    for component in components:
        require(sum(i in component for i, _ in site.heads) == 1, "unbound arm")
        nodes = {p for i in component for p in wires[i]}
        groups.append({k for k, p in pins.items() if p in nodes})
        linked = {
            p for p in entries if any(sheet.contains(wires[i], p) for i in component)
        }
        if linked:
            bridge.append((groups[-1], linked))
    # At most one arm can carry the external net. Other arms have to
    # contribute physical terminal identities, never just empty labels.
    if entries or remote:
        require(len(bridge) == 1, "ambiguous net entry")
        ((witnesses, linked),) = bridge
        require(linked == entries, "unverified net entry")
        if remote:
            witnesses.update(remote)
        else:
            # A local supply name cannot stand in for a missing physical
            # endpoint. Keep all four pad groups intact, with one unique
            # supply leaf, no aliases and no labels anywhere on this net.
            require(
                entries.verified
                and len(entries) == len(entries.supplies) == 1
                and not entries.label_count
                and not entries.intersection(marks)
                and degree[next(iter(entries))] == 1
                and all(groups),
                "unverified local supply",
            )
    total, good = _partitions(groups, proof["missing"])
    return remote, total, good, bool(entries and not remote)


def _assess(raw, *, staged=False):
    site, before, owners, rows, doc, page = probe._discover(raw, staged=staged)
    devices, pads = probe.boards.predict(raw)
    require(len(pads) <= 512, "terminal bound")
    snapshot = sheet.inspect_sheet(raw, devices, pads)
    proof, wires, segments, _ = snapshot
    heads = {i for i, _ in site.heads}
    (selected,) = [j for j, s in enumerate(segments) if heads <= set(s[1])]
    net, _, local, _, marks = segments[selected]
    (failure,) = proof["faults"]
    require(
        tuple(wires) == before
        and failure["segment"] == selected
        and not proof["unexpected"]
        and len({x.get("name").casefold() for x in page.findall("nets/net")})
        == len(page.findall("nets/net"))
        and len({x.get("name").casefold() for x in doc.findall("parts/part")})
        == len(doc.findall("parts/part")),
        "different graph",
    )
    points, physical, _ = sheet.ports(doc, page, devices)
    aliases = Counter(
        (k[0].casefold(), pad.casefold()) for k, ps in physical.items() for pad in ps
    )
    require(
        Counter(points.values()) == owners
        and all(aliases[a.casefold(), b.casefold()] == 1 for a, b in pads),
        "ambiguous terminal mapping",
    )
    widths = [sheet.D(item.attrib["width"]) for item in rows]
    forbidden = set(owners)
    for j, (_, _, _, ports, dots) in enumerate(segments):
        forbidden.update(ports)
        forbidden.update(dots - {site.center} if j == selected else dots)
    probe._clear(wires, widths, site, forbidden)
    records = probe._markers(raw, page, selected, site.center, marks - {site.center})
    remote, total, good, local_supply = _roles(snapshot, selected, site, owners)
    require(
        local.keys() | remote == {k for k, v in pads.items() if v == net},
        "incomplete witnesses",
    )
    edits = scope._plan(site, rows)
    out = scope._apply(raw, edits, len(before))
    inverse = {i: (field, b, a) for i, (field, a, b) in edits.items()}
    require(
        scope._apply(out, inverse, len(before)) == raw
        and probe.boards.predict(out) == (devices, pads)
        and probe.duplicates.JUNCTION.findall(raw)
        == probe.duplicates.JUNCTION.findall(out),
        "not reversible",
    )
    result, after, *_ = sheet.inspect_sheet(out, devices, pads)
    require(
        not any(result[k] for k in ("faults", "missing", "unexpected"))
        and len(after) == len(before)
        and all(
            after[i][side] == (site.center if (i, side) in site.heads else pt)
            for i, line in enumerate(before)
            for side, pt in enumerate(line)
        ),
        "different reconstruction",
    )
    return (
        out,
        edits,
        {
            "changed_endpoints": len(edits),
            "unchanged_wires": len(before) - len(edits),
            "changed_markers": 0,
            "center_records": records,
            "inverse_byte_match": True,
            "arm_groups": 4,
            "partitions": total,
            "partitions_restored": good,
            "missing_before": len(proof["missing"]),
            "remote_pads": len(remote),
            "local_supply_leaf": local_supply,
            "candidate_only": True,
            "marker_identity_unique": records == 1,
            "physical_continuity_verified": False,
            "repair_authorized": False,
            "original_bytes_verified": False,
            "review_only": True,
            "write_authorized": False,
            "board_verified": False,
            "engineering_verified": False,
        },
    )


def _observe(damaged: bytes, *, staged=False) -> tuple[bytes, dict, dict]:
    """Internal in-memory proposal. Never write XML or edit a drawing."""
    try:
        with probe.supply.tree._validation():
            require(type(staged) is bool, "unsupported budget")
            return _assess(damaged, staged=staged)
    except ValueError:
        raise ValueError("unverified branch candidate") from None


def inspect(damaged: bytes) -> dict:
    """Return only the aggregate report for a unique verifiable proposal."""
    return _observe(damaged)[2]


def inspect_staged(damaged: bytes) -> dict:
    """Check placement costs first and connection costs after unique localization."""
    return _observe(damaged, staged=True)[2]
