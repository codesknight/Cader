"""Post-reveal review of one supply with a crossed remote branch.

The observer receives only a damaged schematic. No board, trial identity,
nominal gap, reference or supplied edit. A strict interior crossing is a
geometric observation, never a connection. Only release anonymous counts.
"""

from collections import Counter

import eagle_ground_probe as probe
import eagle_ground_scope as scope
import eagle_remote_crossings as crossings
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


def _peers(snapshot, selected, owners, portals, widths):
    """Three separate terminals, only the isolated one-wire leaf is a witness."""
    _, wires, segments, _ = snapshot
    name, _, local, _, _ = segments[selected]
    remote, strict, ports, crossed = set(), set(), set(), set()
    sizes = []
    for i, (net, ids, pins, entries, marks) in enumerate(segments):
        if name != net:
            continue
        require(
            entries.verified
            and not entries.label_count
            and len(entries) == len(entries.supplies) == 1
            and not ports & entries,
            "ambiguous supply entry",
        )
        ports.update(entries)
        if i == selected:
            continue
        require(
            len(ids) in (1, 2)
            and len(pins) == 1
            and not marks
            and entries.chain_clear
            and not remote.intersection(pins),
            "unsupported remote leaf",
        )
        sizes.append(len(ids))
        remote.update(pins)
        # The old _forest also refused all foreign intersections. Keep its
        # structural checks, audit the one exception in both directions, and
        # require the crossing review to verify the entire opposing network.
        probe.supply._tree(snapshot, i, owners)
        hits = list(probe.supply._contacts(snapshot, i))
        if hits:
            (hit,) = hits
            a, b, other = hit
            require(
                len(ids) == 2
                and segments[other][0] != net
                and (b, a, i) in probe.supply._contacts(snapshot, other),
                "unexpected remote contact",
            )
            crossed.update(pins)
            for j in ids:
                require(
                    not any(
                        probe.routes.close(
                            wires[j], segment, (widths[j] + widths[k]) / 2
                        )
                        for k, segment in enumerate(wires)
                        if k not in ids and (j, k) != (a, b)
                    )
                    and not any(
                        probe.routes.close(wires[j], (p, p), widths[j] / 2)
                        for p in owners.keys() - set(wires[j])
                    ),
                    "occupied remote branch",
                )
        else:
            probe._isolate(wires, widths, ids, owners)
            if len(ids) == 1:
                strict.update(pins)
    require(
        sorted(sizes) == [1, 2, 2]
        and len(remote) == 3
        and len(strict) == len(crossed) == 1
        and not strict & crossed
        and len(ports) == 4
        and ports == portals
        and len({k[0].casefold() for k in local.keys() | remote}) == 6,
        "incomplete supply branches",
    )
    return remote, strict


def _evidence(raw, discovery, prediction):
    site, wires, owners, rows, doc, page = discovery
    devices, pads = prediction
    parts = doc.findall("parts/part")
    require(
        len(pads) <= 512
        and len({x.get("name").casefold() for x in parts}) == len(parts)
        and all(n == 1 for n in owners.values()),
        "ambiguous terminal identity",
    )
    snapshot = sheet.inspect_sheet(raw, devices, pads)
    proof, actual, segments, _ = snapshot
    heads = {i for i, _ in site.heads}
    (selected,) = [j for j, s in enumerate(segments) if heads <= set(s[1])]
    (fault,) = proof["faults"]
    net, _, local, _, _ = segments[selected]
    locations, physical, symbols = sheet.ports(doc, page, devices)
    require(
        tuple(actual) == wires
        and not proof["unexpected"]
        and fault["segment"] == selected
        and Counter(locations.values()) == owners
        and len(local) == 3
        and sum(
            n.get("name").casefold() == net.casefold() for n in page.findall("nets/net")
        )
        == 1,
        "unbound local evidence",
    )
    refs = {
        k
        for k, name in sheet.supply_names(doc, symbols).items()
        if name.casefold() == net.casefold()
    }
    require(
        len(refs) == len({k[0].casefold() for k in refs}) == 4
        and all(k[0] not in devices for k in refs),
        "unbound supply symbol",
    )
    widths = [sheet.D(row.attrib["width"]) for row in rows]
    roles, slot, branches = probe._components(snapshot, site, selected, owners, widths)
    records = probe._markers(raw, page, selected, site.center, branches)
    require(not branches and records == 2, "different local junctions")
    remote, leaves = _peers(
        snapshot, selected, owners, {locations[k] for k in refs}, widths
    )
    terminals = local.keys() | remote
    aliases = Counter(
        (part.casefold(), pad.casefold())
        for (part, _, _), names in physical.items()
        for pad in names
    )
    require(
        terminals == {k for k, v in pads.items() if v == net}
        and all(aliases[k.casefold(), p.casefold()] == 1 for k, p in terminals),
        "unbound package terminal",
    )
    probe.supply._check_lands(doc, devices, terminals)
    measured = probe.leaves._measure(proof, roles, slot, remote, leaves)
    require(
        measured["local_partition_solutions"] == measured["local_complete"] == 2
        and measured["leaf_partition_solutions"]
        == measured["with_leaves_complete"]
        == 1,
        "different supply witness",
    )
    other = crossings._check(raw, snapshot, selected, owners, site.center)
    checked = {
        "center_records": records,
        "peer_center_records": 2,
        "networks": len(set(pads.values())),
        "terminal_keys": len(pads),
        "segments": len(segments),
        "wires": len(wires),
        "crossings": 6,
    }
    require(
        all(type(other.get(k)) is int and other[k] == v for k, v in checked.items())
        and other.get("marker_identity_unique") is False
        and other.get("electrical_isolation_verified") is False,
        "incomplete crossing review",
    )
    return {
        "geometric_candidates": 1,
        "local_pads": len(local),
        "remote_pads": len(remote),
        "single_wire_witnesses": len(leaves),
        "two_wire_members": len(remote - leaves),
        "crossed_members": 1,
        "marker_identity_unique": False,
        "crossing_review": checked,
        "electrical_isolation_verified": False,
        "schematic_pairs_before": proof["matched_pairs"],
        **measured,
    }


def _confirm(raw, candidate, edits, discovery, prediction, report):
    site, before, _, rows, *_ = discovery
    expected = scope._plan(site, rows)
    require(
        type(edits) is dict
        and edits == expected
        and type(candidate) is bytes
        and candidate == scope._apply(raw, edits, len(before)),
        "unbound changes",
    )
    inverse = {i: (k, b, a) for i, (k, a, b) in expected.items()}
    require(
        scope._apply(candidate, inverse, len(before)) == raw
        and probe.duplicates.JUNCTION.findall(raw)
        == probe.duplicates.JUNCTION.findall(candidate)
        and probe.boards.predict(candidate) == prediction,
        "collateral change",
    )
    proof, after, *_ = sheet.inspect_sheet(candidate, *prediction)
    require(
        not any(proof[k] for k in ("missing", "unexpected", "faults"))
        and proof["matched_pairs"]
        == report["schematic_pairs_before"] + report["missing_network"]
        and len(after) == len(before)
        and all(
            after[i][j] == (site.center if (i, j) in site.heads else p)
            for i, line in enumerate(before)
            for j, p in enumerate(line)
        ),
        "different endpoint recovery",
    )
    return {
        **report,
        "schematic_pairs_after": proof["matched_pairs"],
        "changed_endpoints": len(expected),
        "untouched_endpoints": 2 * len(before) - len(expected),
        "unchanged_wires": len(before) - len(expected),
        "changed_markers": 0,
        "inverse_byte_match": True,
        "reference_verified": False,
        "board_verified": False,
        "candidate_only": True,
        "review_only": True,
        "physical_continuity_verified": False,
        "engineering_verified": False,
        "write_authorized": False,
        "repair_authorized": False,
    }


def _scope(damaged):
    with probe.supply.tree._validation():
        discovery = probe._discover(damaged)
        site, wires, _, rows, *_ = discovery
        # Commit to the line end, field and exact old and new lexemes before
        # resolving net roles. A failed witness cannot redirect this proposal.
        edits = scope._plan(site, rows)
        prediction = probe.boards.predict(damaged)
        report = _evidence(damaged, discovery, prediction)
        candidate = scope._apply(damaged, edits, len(wires))
        checked = _confirm(damaged, candidate, edits, discovery, prediction, report)
        return candidate, edits, checked


def inspect(damaged: bytes) -> dict:
    """Report one post-reveal schematic observation. Do not expose edits."""
    try:
        return _scope(damaged)[2]
    except ValueError:
        raise ValueError("unverified remote supply") from None
