"""Read-only EAGLE diagnosis for a supply cross with two secondary tees.

The candidate domain is one axial continuation per free lead. Counts establish
no uniqueness across alternative wire representations, PCB copper or intent.
Only witness() uses a registered original and independent board, after reveal.
"""

from collections import Counter
from dataclasses import dataclass
from itertools import combinations, product

import eagle_branches as branches
import eagle_crossings as crossings
import eagle_five_tree as tree
import eagle_holdout as boards
import eagle_p377 as four
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect", "witness"]


def _schematic(data):
    doc = tree._document(data, "schematic")
    page = doc.find("sheets/sheet")
    nodes = page.findall("nets/net/segment")
    rows = page.findall("nets/net/segment/wire")
    largest = max((len(x.findall("pin")) for x in doc.iter("symbol")), default=0)
    require(
        not page.findall("busses/bus")
        and all(x.tag == "net" for x in page.find("nets"))
        and all(x.tag == "segment" for x in page.findall("nets/net/*"))
        and 0 < len(nodes) <= 512
        and nodes == list(doc.iter("segment"))
        and 4 <= len(rows) <= 1024
        and max(len(x.findall("wire")) for x in nodes) <= 128
        and len(page.findall("instances/instance")) * largest <= 8192
        and len(page.findall("nets/net/segment/pinref")) <= 512
        and page.findall("nets/net/segment/label") == list(doc.iter("label"))
        and [x for x in doc.iter("wire") if x.get("layer") == "91"] == rows,
        "unsupported diagram",
    )
    for node in page.findall("nets/net/segment/*"):
        if node.tag in tree._FIELDS:
            require(
                node.attrib.keys() == tree._FIELDS[node.tag]
                and not len(node)
                and not node.text,
                "unexpected object",
            )
    require(
        all(
            x.get("layer") == "91" and 0 < sheet.D(x.get("width")) <= sheet.D("0.1524")
            for x in rows
        ),
        "unsupported wire",
    )
    return doc, page, nodes


def _center(snapshot, selected, raw):
    # Intersect the four exposed rays first, independently of any junction.
    _, wires, segments, _ = snapshot
    _, ids, pins, entries, marks = segments[selected]
    degree = Counter(p for i in ids for p in wires[i])
    loose = {p for p, n in degree.items() if n == 1} - set(pins.values()) - entries
    free = [(i, k) for i in ids for k, pt in enumerate(wires[i]) if pt in loose]
    require(len(free) == len({i for i, _ in free}) == 4, "expected four distinct leads")
    axes = [set(), set()]
    for i, _ in free:
        a, b = wires[i]
        require((a[0] == b[0]) != (a[1] == b[1]), "invalid ray")
        constant = int(a[0] != b[0])
        axes[constant].add(a[constant])
    require(all(len(v) == 1 for v in axes), "multiple centers")
    center = tuple(next(iter(v)) for v in axes)
    sheet.validate_joint(
        [(wires[i][1 - k], wires[i][k]) for i, k in free],
        center,
        crossings.LIMIT,
        count=4,
    )
    records = Counter(sheet.xy(j) for j in raw.findall("junction"))
    require(
        records == Counter(marks)
        and len(records) == 3
        and records[center] == 1
        and {p for p, n in degree.items() if n == 3} == marks - {center}
        and not any(
            center in links | dots
            for j, (_, _, _, links, dots) in enumerate(segments)
            if j != selected
        ),
        "ambiguous junction records",
    )
    # Cross-check the detached marker, alternative approaches and clearance.
    found, tips, edits = four._approaches(snapshot, selected)
    require(
        found == center and tips == loose and list(edits) == [i for i, _ in free],
        "competing leads",
    )
    return center, tips, edits


def _tree(snapshot, selected, owners, center=None, tips=frozenset()):
    _, wires, segments, _ = snapshot
    _, _, pins, entries, _ = segment = segments[selected]
    degree, groups = branches._forest(wires, segment, owners, center=center, tips=tips)
    require(
        {p for p, n in degree.items() if n == 1} == set(pins.values()) | entries | tips
        and len(groups) == (4 if tips else 1),
        "non-independent path",
    )
    return groups


def _contacts(snapshot, selected):
    """Enumerate other segments touching the tree. Foreign annotations always fail."""
    _, wires, segments, _ = snapshot
    ids = segments[selected][1]
    for j, (_, others, _, links, marks) in enumerate(segments):
        if j == selected:
            continue
        require(
            not any(sheet.contains(wires[i], p) for i in ids for p in links | marks),
            "foreign contact",
        )
        for i in ids:
            for k in others:
                if sheet.intersects(wires[i], wires[k]):
                    yield i, k, j


def _forest(snapshot, selected, owners, center=None, tips=frozenset()):
    groups = _tree(snapshot, selected, owners, center, tips)
    require(not any(_contacts(snapshot, selected)), "foreign contact")
    return groups


def _network(doc, page, devices, pads, snapshot, selected, center, tips, edits):
    _, wires, segments, _ = snapshot
    name, _, local, entries, marks = segments[selected]
    peers = [i for i, seg in enumerate(segments) if seg[0] == name and i != selected]
    require(
        len(peers) == 1
        and sum(
            n.get("name").casefold() == name.casefold()
            for n in page.findall("nets/net")
        )
        == 1,
        "ambiguous network",
    )
    (remote,) = peers
    _, _, other, peer, dots = segments[remote]
    terminals = local.keys() | other.keys()
    require(
        not dots
        and len(other) == 1
        and len(local) == 5
        and len(terminals) == len({k[0].casefold() for k in terminals}) == 6
        and terminals == {k for k, v in pads.items() if v == name},
        "expected independent anchors",
    )
    _check_lands(doc, devices, terminals)
    locations, _, supplies = sheet.ports(doc, page, devices)
    owners = Counter(locations.values())
    refs = [
        k
        for k, value in sheet.supply_names(doc, supplies).items()
        if value.casefold() == name.casefold()
    ]
    ports = {locations[k] for k in refs}
    require(
        len(ports) == len(refs) == len({k[0].casefold() for k in refs}) == 2
        and all(k[0] not in devices for k in refs)
        and all(
            len(x.supplies) == len(x) == 1 and not x.label_count
            for x in (entries, peer)
        )
        and entries.supplies | peer.supplies == ports,
        "supply identity",
    )
    # Each entry point checks remote contacts separately. Neither accepts
    # a crossing on the local tree, the four tips or their extensions.
    _tree(snapshot, remote, owners)
    groups = _forest(snapshot, selected, owners, center, tips)
    assignment = {}
    shapes = []
    for group in groups:
        points = {p for i in group for p in wires[i]}
        bound = {k for k, v in local.items() if v in points}
        supply = points & entries
        shapes.append((len(bound), len(supply), len(points & marks)))
        (arm,) = [i for i, wire in enumerate(edits) if wire in group]
        for key in bound | (other.keys() if supply else set()):
            assignment[key] = arm
    require(
        sorted(shapes) == [(0, 1, 0), (1, 0, 0), (2, 0, 1), (2, 0, 1)]
        and assignment.keys() == terminals,
        "mixed branch roles",
    )
    return remote, assignment, owners


def _check_lands(doc, devices, terminals):
    # A connect reference alone cannot establish a placed package pad.
    shapes = tree._lands(doc, "parts/part", devices, terminals)
    require(
        all(
            "x" in fields
            and "y" in fields
            and (
                kind == "pad"
                or (
                    fields.get("layer") in ("1", "16")
                    and all(sheet.D(fields[v]) > 0 for v in ("dx", "dy"))
                )
            )
            for kind, fields in shapes.values()
        ),
        "unverified terminal geometry",
    )


def _measure(proof, assignment, local):
    pairs = list(combinations(sorted(assignment), 2))

    def gaps(groups):
        return {
            (a, b) for a, b in pairs if groups[assignment[a]] != groups[assignment[b]]
        }

    def inside(missing):
        return sum(a in local and b in local for a, b in missing)

    # A mask joins selected arms at the center. Restricted growth strings
    # independently enumerate every possible connectivity partition of four arms.
    masks = [
        gaps([4 if mask & (1 << j) else j for j in range(4)]) for mask in range(16)
    ]
    partitions = [
        gaps((0, *tail))
        for tail in product(range(4), repeat=3)
        if all(k <= max((0, *tail[:i])) + 1 for i, k in enumerate(tail))
    ]
    (remote,) = assignment.keys() - local.keys()
    require(
        sorted(masks[0]) == [tuple(x) for x in sorted(proof["missing"])]
        and [i for i, missing in enumerate(masks) if not missing] == [15]
        and [i for i, missing in enumerate(masks) if not inside(missing)]
        == [15 ^ (1 << assignment[remote]), 15],
        "inconsistent pairs",
    )
    return {
        "missing_local": inside(masks[0]),
        "missing_including_remote": len(masks[0]),
        "subsets": len(masks),
        "local_complete": sum(not inside(v) for v in masks),
        "all_complete": sum(not v for v in masks),
        "partitions": len(partitions),
        "local_partition_solutions": sum(not inside(v) for v in partitions),
        "network_partition_solutions": sum(not v for v in partitions),
    }, masks


@dataclass(frozen=True)
class _Local:
    doc: sheet.ET.Element
    devices: dict
    pads: dict
    snapshot: tuple
    selected: int
    remote: int
    assignment: dict
    edits: dict
    owners: Counter


def _local(data):
    doc, page, nodes = _schematic(data)
    devices, pads = boards.predict(data)
    require(len(pads) <= 512, "terminal limit")
    snapshot = sheet.inspect_sheet(data, devices, pads)
    proof = snapshot[0]
    require(
        len(proof["faults"]) == 1 and proof["missing"] and not proof["unexpected"],
        "wrong fault",
    )
    selected = proof["faults"][0]["segment"]
    center, tips, edits = _center(snapshot, selected, nodes[selected])
    remote, assignment, owners = _network(
        doc, page, devices, pads, snapshot, selected, center, tips, edits
    )
    return _Local(
        doc, devices, pads, snapshot, selected, remote, assignment, edits, owners
    )


def _report(state):
    proof, _, segments, _ = state.snapshot
    selected, remote = state.selected, state.remote
    local = segments[selected][2]
    counts, masks = _measure(proof, state.assignment, local)
    report = {
        "status": "bounded_candidate_only",
        "free_tips": len(state.edits),
        "secondary_forks": len(segments[selected][4]) - 1,
        "local_pads": len(local),
        "remote_pads": len(segments[remote][2]),
        "remote_edges": len(segments[remote][1]),
        **counts,
        "review_only": True,
        "write_authorized": False,
        "engineering_verified": False,
    }
    return report, selected, remote, state.edits, masks


def _probe(data):
    state = _local(data)
    require(not any(_contacts(state.snapshot, state.remote)), "foreign contact")
    return _report(state)


def inspect(damaged: bytes) -> dict:
    """Count the bounded solutions from schematic bytes alone. No patch or file access.

    Local completeness ignores the peer supply terminal. Full completeness also
    includes that terminal. Raise ValueError on unsupported or ambiguous evidence.
    """
    try:
        with tree._validation():
            return _probe(damaged)[0]
    except ValueError:
        raise ValueError("unverified supply cross") from None


def witness(folder) -> dict:
    """Verify the pinned B1 negative control separately from the double-tee trial.

    After reveal only. No edits or source contents are returned. The board
    checks package and net assignments, without attesting physical continuity.
    """
    from eagle_supply_cross_checks import _witness

    try:
        with tree._validation():
            return _witness(folder, _probe, inspect)
    except (ValueError, OSError, RuntimeError):
        raise ValueError("unverified supply cross witness") from None
