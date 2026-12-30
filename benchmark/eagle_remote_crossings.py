"""Read-only crossing and attachment checks for one damaged supply topology.

Rebuild the graph from the supplied schematic. No named nets, expected
positions, board, patch or intact reference. These checks cannot establish
an original terminal assignment, electrical isolation or physical continuity.
"""

from collections import Counter, defaultdict
from itertools import combinations

import eagle_ground_probe as probe
import walrus_sheet as sheet
from eagle_supply_review import _intersection
from walrus_sheet import require


def _terminals(doc, page, devices, pads, owners):
    locations, physical, symbols = sheet.ports(doc, page, devices)
    declared = sheet.supply_names(doc, symbols)
    names = [node.attrib["name"] for node in page.findall("nets/net")]
    parts = doc.findall("parts/part")
    require(
        len(names) == len(set(map(str.casefold, names))) == 7
        and len({part.attrib["name"].casefold() for part in parts}) == len(parts)
        # Graphics may use additional packages. Count owners of electrical
        # keys and require every symbol pin to be accounted for below.
        and len({owner for owner, _ in pads}) == 8
        and len(symbols) == len({k[0] for k in symbols}) == 8
        and sorted(Counter(declared.values()).values()) == [4, 4]
        and all(key[0] not in devices for key in symbols)
        and set(locations) == physical.keys() | symbols
        and len(locations) == len(owners) == 34
        and len(physical) == len(pads) == 26
        and all(len(keys) == 1 for keys in physical.values())
        and {(key[0], keys[0]) for key, keys in physical.items()} == pads.keys()
        and len({(a.casefold(), b.casefold()) for a, b in pads}) == len(pads),
        "ambiguous terminal mapping",
    )
    probe.supply._check_lands(doc, devices, pads)
    lands = probe.supply.tree._lands(doc, "parts/part", devices, pads)
    require(
        len({(a, sheet.D(m["x"]), sheet.D(m["y"])) for (a, _), (_, m) in lands.items()})
        == len(pads),
        "coincident package contacts",
    )
    return {locations[k]: name for k, name in declared.items()}


def _label(node, entries, pins, lines, degree):
    (tag,) = node.findall("label")
    point = sheet.xy(tag)
    require(
        not entries.supplies
        and entries.label_count == 1
        and entries == {point}
        and point not in pins
        and set(tag.attrib) == {"x", "y", "size", "layer"}
        and tag.get("layer") == "95"
        and probe.supply.tree.xml._NUMBER.fullmatch(tag.get("size"))
        and sheet.D(tag.get("size")) > 0
        and not len(tag)
        and not tag.text
        and sum(sheet.contains(line, point) for line in lines) == 1
        and degree[point] in (0, 1),
        "unsupported label",
    )
    return point


def _paths(raw, page, snapshot, site, selected, portals, widths):
    _, wires, segments, points = snapshot
    reserved = set(points)
    tips = {wires[i][s] for i, s in site.heads}
    peer = None
    attached = {}
    end_labels = set()
    inline = set()
    nodes = page.findall("nets/net/segment")
    for k, ((name, ids, pins, entries, marks), node) in enumerate(
        zip(segments, nodes, strict=True)
    ):
        lines = [wires[i] for i in ids]
        degree = Counter(p for line in lines for p in line)
        leaves = {p for p, v in degree.items() if v == 1}
        hubs = {p for p, v in degree.items() if v > 2}
        groups = 4 if k == selected else 1
        anchors = set(pins.values()) | entries.supplies
        require(
            ids
            and not node.attrib
            and len(degree) == len(ids) + groups
            and len(sheet.components(wires, ids)) == groups
            and len(entries.supplies) <= 1
            and all(portals.get(p) == name for p in entries.supplies)
            and anchors <= leaves
            and not marks & reserved,
            "unsupported segment",
        )
        if k == selected:
            require(
                not hubs and site.center not in degree and leaves == anchors | tips,
                "different damaged center",
            )
            double = site.center
        elif max(degree.values()) == 4:
            (double,) = hubs
            require(peer is None and leaves == anchors, "ambiguous opposite center")
            peer = k
        else:
            double = None
        if double is not None:
            require(
                probe._markers(raw, page, k, double, set()) == 2,
                "unbound duplicate records",
            )
        else:
            require(
                max(degree.values()) <= 3 and marks == hubs and entries.chain_clear,
                "unverified branch records",
            )
        reserved.update(marks)
        allowed = anchors | marks
        if entries.label_count:
            label = _label(node, entries, points, lines, degree)
            require(label not in reserved and not marks, "coincident label")
            reserved.add(label)
            allowed.add(label)
            if degree[label]:
                require(leaves == anchors | {label}, "unbound label end")
                end_labels.add(k)
            else:
                require(
                    len(leaves) == 2 and len(pins) == len(ids),
                    "unbound inline counterpart",
                )
                inline.add(k)
        elif k != selected:
            require(leaves == anchors, "unattached terminal")
        for i in ids:
            attached[i] = (k, allowed)
    require(
        peer is not None
        and len(end_labels) == len(inline) == 4
        and {p for row in segments for p in row[3].supplies} == portals.keys(),
        "incomplete paths",
    )
    for i, line in enumerate(wires):
        for p in reserved:
            if probe.routes.close(line, (p, p), widths[i] / 2):
                require(
                    p in attached[i][1] and sheet.contains(line, p),
                    "foreign protected point",
                )
    probe._clear(wires, widths, site, reserved - {site.center})
    return peer, attached, reserved, end_labels, inline


def _crossings(snapshot, attached, protected, widths):
    _, wires, segments, pins = snapshot
    hits = defaultdict(list)
    visited = set()
    for a, b in combinations(range(len(wires)), 2):
        first, second = wires[a], wires[b]
        radius = (widths[a] + widths[b]) / 2
        if not probe.routes.close(first, second, radius):
            continue
        i, j = attached[a][0], attached[b][0]
        if i == j:
            shared = set(first) & set(second)
            require(
                len(shared) == 1
                and not any(sheet.contains(first, p) for p in set(second) - shared)
                and not any(sheet.contains(second, p) for p in set(first) - shared),
                "internal intersection",
            )
            continue
        point = _intersection(first, second, pins, protected)
        margin = max(widths[a], widths[b]) / 2
        require(
            len(visited) < 6
            and segments[i][0] != segments[j][0]
            and not any(
                probe.routes.close(line, (point, point), margin + widths[n] / 2)
                for n, line in enumerate(wires)
                if n not in (a, b)
            )
            and not any(
                probe.routes.close((p, p), (point, point), margin)
                for p in protected | visited
            ),
            "ambiguous intersection",
        )
        visited.add(point)
        hits[i].append((a, j))
        hits[j].append((b, i))
    require(len(visited) == 6, "wrong crossing count")
    return hits


def _roles(segments, selected, peer, hits, end_labels, inline):
    """Bind segment roles by topology, not XML order or component identifiers."""
    by_net = defaultdict(set)
    for k, row in enumerate(segments):
        by_net[row[0]].add(k)
    local = by_net[segments[selected][0]]
    other = by_net[segments[peer][0]]

    def owners(k):
        return {part for part, _ in segments[k][2]}

    def index(group):
        return {
            (len(segments[k][1]), len(segments[k][2]), len(hits[k])): k for k in group
        }

    a, b = index(local), index(other)
    require(
        len(local) == len(other) == 4
        and a.keys() == {(6, 3, 0), (1, 1, 0), (2, 1, 0), (2, 1, 1)}
        and b.keys() == {(6, 3, 0), (4, 2, 0), (4, 2, 2), (2, 1, 4)}
        and a[6, 3, 0] == selected
        and b[6, 3, 0] == peer
        and all(len(segments[k][3].supplies) == 1 for k in local | other)
        and owners(selected) == owners(peer)
        and len(owners(selected)) == 3,
        "different supply topology",
    )
    remote, header = a[2, 1, 1], a[2, 1, 0]
    tee, fan = b[4, 2, 2], b[2, 1, 4]
    (hub,) = owners(remote)
    (connector,) = owners(header)
    (leaf,) = owners(a[1, 1, 0])
    pair = owners(b[4, 2, 0])
    require(
        owners(tee) == {hub}
        and owners(fan) == {connector}
        and len(pair | owners(peer) | {hub, connector, leaf}) == 8
        and hits[remote][0][1] == tee
        and len({edge for edge, _ in hits[tee]}) == 1
        and len({edge for edge, _ in hits[fan]}) == 1,
        "different devices or carriers",
    )
    # The second tee contact belongs to a direct two-terminal path.
    (plain,) = {k for _, k in hits[tee]} - {remote}
    require(
        len(by_net[segments[plain][0]]) == 1
        and len(segments[plain][1]) == 2
        and owners(plain) == {hub, leaf}
        and {k for _, k in hits[fan]} == end_labels,
        "unbound bystander",
    )
    used = set()
    for k in end_labels:
        (mate,) = by_net[segments[k][0]] - {k}
        require(
            mate in inline
            and mate not in used
            and len(segments[k][1]) == len(segments[k][2]) == 1
            and owners(k) == {connector}
            and hub in owners(mate)
            and len(owners(mate)) == len(segments[mate][2]) <= 2,
            "unsupported label pair",
        )
        used.add(mate)
    require(
        Counter(p for k in used for p in owners(k))
        == Counter({hub: 4, **dict.fromkeys(pair, 1)}),
        "different label witnesses",
    )


def _check(raw, snapshot, selected, owners, center):
    """Private damaged-only check. Caller supplies the common decimal context."""
    site, _, observed, rows, doc, page = probe._discover(raw)
    devices, pads = probe.boards.predict(raw)
    fresh = sheet.inspect_sheet(raw, devices, pads)
    _, wires, segments, _ = fresh
    require(
        type(selected) is int
        and 0 <= selected < len(segments) == 17
        and len(wires) == 39
        and site.center == center
        and type(owners) is Counter
        and owners.keys() == observed.keys()
        and all(type(n) is int and n == 1 for n in owners.values())
        and owners == observed
        and {i for i, _ in site.heads} <= set(segments[selected][1])
        and snapshot == fresh
        and all(
            vars(a[3]) == vars(b[3]) for a, b in zip(snapshot[2], segments, strict=True)
        )
        and all((a[0] == b[0]) != (a[1] == b[1]) for a, b in wires),
        "unbound graph",
    )
    portals = _terminals(doc, page, devices, pads, observed)
    widths = [sheet.D(e.get("width")) for e in rows]
    peer, attached, protected, ends, inline = _paths(
        raw, page, fresh, site, selected, portals, widths
    )
    hits = _crossings(fresh, attached, protected, widths)
    _roles(segments, selected, peer, hits, ends, inline)
    return {
        "networks": len({row[0] for row in segments}),
        "crossings": sum(map(len, hits.values())) // 2,
        "terminal_keys": len(pads),
        "center_records": 2,
        "peer_center_records": 2,
        "segments": len(segments),
        "wires": len(wires),
        "peer_segments": 4,
        "peer_terminal_keys": 8,
        "supply_ports": len(portals),
        "labels": len(ends) + len(inline),
        "marker_identity_unique": False,
        "electrical_isolation_verified": False,
    }
