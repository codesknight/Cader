"""Read-only branch observability on six old EAGLE faults.

The replay harness regenerates the already registered damage. The diagnostic
receives only the damaged schematic. External controls are original drawings
from two other vendors, with no PCB, grading, repair or rendering inputs.
Neither local consistency nor precedent establishes intended connectivity.
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import eagle_branches as original
import eagle_crossings as contacts
import eagle_holdout as boards
import eagle_p369 as layouts
import walrus_sheet as sheet
from walrus_sheet import require, sha

TMC = "SilentStepStick/SilentStepStick-TMC2100_v"
DAMAGE = {
    TMC + "12_5V": "abd12ca228cc64b8c21c4bbf851bf7e88fc0d34607e4e2fa5efe64918b569209",
    TMC + "13_5V": "e361b6ef00837188287857cf6e065018c87a3c415ba049c3d385c37ce697ff1d",
    TMC + "20_5V": "49205bfa036375f25bebf5071932ac039b7a7425baef6f2b7efa5d2a4915ff8c",
    **{k: v for k, v in original.DAMAGE.items() if k.startswith(original.FTDI)},
}


def _partition(edges, points):
    """Partition the supplied observers, keeping isolated points in the result."""
    graph = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)
        graph[b].add(a)
    rest = set(points)
    groups = set()
    while rest:
        seen = set()
        todo = [next(iter(rest))]
        while todo:
            vertex = todo.pop()
            if vertex not in seen:
                seen.add(vertex)
                todo.extend(graph[vertex] - seen)
        groups.add(frozenset(rest & seen))
        rest -= seen
    return frozenset(groups)


def _check_partition(edges, points):
    """Cross-check by merging endpoint equivalence classes, without graph search."""
    parent = {}

    def find(p):
        while p in parent:
            p = parent[p]
        return p

    for a, b in edges:
        x, y = find(a), find(b)
        if x != y:
            parent[x] = y
    classes = defaultdict(set)
    for p in points:
        classes[find(p)].add(p)
    result = _partition(edges, points)
    require(
        result == frozenset(map(frozenset, classes.values())), "inconsistent partition"
    )
    return result


def _pair_count(groups):
    return sum(len(group) * (len(group) - 1) // 2 for group in groups)


def _branches(edges, marks):
    incidence = Counter(p for edge in edges for p in edge)
    return {p for p in marks if incidence[p] >= 3}


def _supply_pins(scheme, segment):
    """Count marked supply *symbols*, not inferred electrical connectivity."""
    parts = sheet.index(scheme.findall("parts/part"))
    libraries = sheet.library_index(scheme)
    total = 0
    for ref in segment.findall("pinref"):
        part = parts[ref.attrib["part"]]
        lib = sheet.resolve_library(libraries, part)
        model = sheet.index(lib.findall("devicesets/deviceset"))[
            part.attrib["deviceset"]
        ]
        gate = sheet.index(model.findall("gates/gate"))[ref.attrib["gate"]]
        symbol = sheet.index(lib.findall("symbols/symbol"))[gate.attrib["symbol"]]
        pin = sheet.index(symbol.findall("pin"))[ref.attrib["pin"]]
        total += pin.get("direction") == "sup"
    return total


def control(data):
    """Study existing forks using just segment membership and wire endpoints.

    Only explicit marked vertices with three or more incident wire ends
    qualify. Their identities are frozen before each one-edge deletion.
    Retain disconnected controls rather than filtering on the result.
    """
    require(b"<!ENTITY" not in data and b"<![CDATA" not in data, "unsupported XML")
    root = sheet.ET.fromstring(data)
    pages = root.findall("drawing/schematic/sheets/sheet")
    require(pages, "no sheets")
    counts = Counter(pages=len(pages))
    for page in pages:
        for seg in page.findall("nets/net/segment"):
            counts["segments"] += 1
            raw = seg.findall("wire")
            edges = [(sheet.xy(w, "1"), sheet.xy(w, "2")) for w in raw]
            if any(w.get("layer") != "91" for w in raw) or any(
                a == b for a, b in edges
            ):
                counts["unsupported_segments"] += 1
                continue
            marks = list(map(sheet.xy, seg.findall("junction")))
            counts["duplicate_segments"] += len(set(marks)) < len(marks)
            points = _branches(edges, marks)
            if len(points) < 2:
                continue
            counts["eligible"] += 1
            # Descriptive strata only. They cannot filter out a failed case.
            labels = seg.findall("label")
            supplies = _supply_pins(root.find("drawing/schematic"), seg)
            counts["with_labels"] += bool(labels)
            counts["with_supplies"] += bool(supplies)
            counts["with_label_and_supply"] += bool(labels and supplies)
            counts["multiple_ports"] += len(labels) + supplies > 1
            counts["at_least_four"] += len(points) >= 4
            groups = _check_partition(edges, points)
            base = _pair_count(groups)
            counts["connected"] += len(groups) == 1
            counts["disconnected"] += len(groups) != 1
            counts["connected_pairs"] += base
            counts["expected_pairs"] += len(points) * (len(points) - 1) // 2
            for i in range(len(edges)):
                reduced = _pair_count(
                    _check_partition(edges[:i] + edges[i + 1 :], points)
                )
                require(reduced <= base, "deletion created connectivity")
                counts["cuts"] += 1
                counts["separating_cuts" if reduced < base else "unchanged_cuts"] += 1
    return counts


def _controls(runs):
    """Separate authors, never use the target family or any paired board."""
    seen = set()
    results = {}
    for batch, cases in ((366, contacts.crosses.P366), (367, contacts.multi.P367)):
        folder = _public(runs, batch)
        counts = Counter(registered=len(cases))
        for name, (digest, _) in cases.items():
            if name.startswith("Adafruit-BMP280-Breakout-PCB/"):
                counts["prior_overlap"] += 1
                continue
            raw = sheet.read(folder / (name + ".sch"))
            require(sha(raw) == digest, "different control")
            shape = layouts._shape(raw)
            if not shape:
                counts["unreadable"] += 1
                continue
            if shape in seen:
                counts["repeated_layout"] += 1
                continue
            seen.add(shape)
            row = control(raw)
            counts.update(row)
            counts["layouts"] += 1
            counts["with_branches"] += row["eligible"] > 0
        results[str(batch)] = dict(sorted(counts.items()))
    return results


def _tokens(data, page, selected, center):
    """The model admits no per-marker attributes, links or hidden identifiers."""
    raw = list(re.finditer(rb"<junction\b[^<>]*/>", data))
    marks = page.findall("nets/net/segment/junction")
    own = page.findall("nets/net/segment")[selected]
    require(len(marks) == len(raw) and b"<!--" not in data, "unsupported encoding")
    allowed = {
        "wire": {"x1", "y1", "x2", "y2", "layer", "width"},
        "pinref": {"part", "gate", "pin"},
        "junction": {"x", "y"},
        "label": {"x", "y", "layer", "size", "rot", "xref"},
    }
    require(
        not own.attrib
        and all(
            node.attrib.keys() <= allowed[node.tag] and not len(node) and not node.text
            for node in own
        ),
        "possible marker or incidence metadata",
    )
    target = []
    for token, mark in zip(raw, marks, strict=True):
        require(
            set(mark.attrib) == {"x", "y"}
            and not len(mark)
            and not mark.text
            and sheet.ET.fromstring(token[0]).attrib == mark.attrib,
            "non-geometric junction",
        )
        if sheet.xy(mark) == center:
            require(mark in own, "different marker owner")
            target.append(token)
    require(
        len(target) in (1, 2)
        and len(set(map(sheet.xy, marks))) == len(marks) - len(target) + 1,
        "ambiguous markers",
    )
    if len(target) == 2:
        a, b = target
        require(
            a[0] == b[0] and not data[a.end() : b.start()].strip(),
            "distinguishable marker tokens",
        )
    return len(target)


def _observations(wires, segments, selected):
    """Each segment has private coordinates. Only explicit ports use the bus."""
    target = segments[selected][0]
    anchors, remote, aliases = set(), [], []
    for k, (name, ids, pins, entries, _) in enumerate(segments):
        if name != target:
            continue
        require(
            entries == entries.supplies | entries.xrefs
            and len(entries.xrefs) == entries.label_count
            and len(entries) == len(entries.supplies) + entries.label_count
            and len(pins) == len(set(pins.values())),
            "ambiguous terminal",
        )
        degree = Counter(p for i in ids for p in wires[i])
        ends = set(pins.values()) | entries
        require(
            len(ends) == len(entries) + len(pins) and all(degree[p] == 1 for p in ends),
            "unverified branch endpoint",
        )
        anchors.update((k, p) for p in pins.values())
        aliases.extend(((k, p), "bus") for p in sorted(entries))
        if k != selected:
            require(
                len(entries) == 1 and len(sheet.components(wires, ids)) == 1,
                "unverified remote port",
            )
            remote.extend(_lift([wires[i] for i in ids], k))
    return anchors, remote + aliases


def _target(wires, ids, found, mask, assignment=None):
    """Bits follow the approach wires' order in the damaged XML."""
    changes = {}
    for bit, (i, side, _, center) in enumerate(found):
        if mask & (1 << bit):
            changes[i, side] = (
                center if assignment is None else ("token", (assignment >> bit) & 1)
            )
    return [tuple(changes.get((i, j), p) for j, p in enumerate(wires[i])) for i in ids]


def _lift(edges, selected):
    return [((selected, a), (selected, b)) for a, b in edges]


def _swap_witness(wires, ids, found, selected, external, anchors):
    """Construct an isomorphism, preserving each wire index and terminal.

    With two identical marker objects, complementing all four bits exchanges
    their roles. The proof fixes both the label bus and every non-marker
    vertex. XML order is observable but carries no incident-wire references.
    """
    left, right = (selected, ("token", 0)), (selected, ("token", 1))
    exchange = {left: right, right: left}
    graphs = []
    complete = []
    for assignment in range(16):
        local = _target(wires, ids, found, 15, assignment)
        edges = _lift(local, selected) + external
        graphs.append(edges)
        if len(_check_partition(edges, anchors)) == 1:
            complete.append(assignment)
    require(complete == [0, 15], "unexpected token assignments")
    for a in range(8):
        swapped = [(exchange.get(p, p), exchange.get(q, q)) for p, q in graphs[a]]
        require(
            swapped == graphs[a ^ 15] and not anchors & exchange.keys(),
            "asymmetric observation",
        )
    for i in range(len(graphs[0])):
        first, last = (edges[:i] + edges[i + 1 :] for edges in (graphs[0], graphs[15]))
        require(
            _check_partition(first, anchors) == _check_partition(last, anchors),
            "terminal cut distinguishes markers",
        )
    return {
        "complete_assignments": complete,
        "both_active_complete": 0,
        "complement_pairs": 8,
        "identical_cut_partitions": len(graphs[0]),
    }


def diagnose(damaged):
    """No board, pristine sheet, fault location or answer is passed here."""
    require(
        b"<!ENTITY" not in damaged and b"<![CDATA" not in damaged, "unsupported XML"
    )
    devices, pads = boards.predict(damaged)
    scheme = sheet.ET.fromstring(damaged).find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    wires, segs, points = sheet.collect(scheme, devices, pads)
    loose = [
        (i, p)
        for i, (_, ids, _, _, dots) in enumerate(segs)
        for p in dots - {pt for j in ids for pt in wires[j]}
    ]
    require(len(loose) == 1, "expected one detached center")
    ((sel, center),) = loose
    _, ids, pins, ports, marks = segment = segs[sel]
    multiplicity = _tokens(damaged, page, sel, center)
    found = list(contacts._approaches(wires, segment, center))
    require(
        len(found) == len({i for i, *_ in found}) == 4
        and found == list(sheet.candidates(wires, segment, points, contacts.LIMIT)),
        "ambiguous approaches",
    )
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, *_ in found]
    sheet.validate_joint(arms, center, contacts.LIMIT, count=4)
    reserved = points.union(*(s[3] | s[4] for s in segs))
    require(
        center not in points
        and not any(
            center in entries or (k != sel and center in dots)
            for k, (_, _, _, entries, dots) in enumerate(segs)
        ),
        "occupied center",
    )
    for i, side, _, _ in found:
        span = wires[i][side], center
        require(
            not any(sheet.contains(span, p) for p in reserved - {center})
            and not any(
                i != j and sheet.intersects(span, w) for j, w in enumerate(wires)
            ),
            "blocked observation",
        )
    edges = [wires[i] for i in ids]
    degree = Counter(p for edge in edges for p in edge)
    branches = _branches(edges, marks)
    tips = {tip for _, tip in arms}
    groups = _check_partition(edges, degree)
    require(
        len(groups) == 4
        and len(edges) + 4 == len(degree)
        and all(len(g & tips) == 1 for g in groups)
        and {p for p, d in degree.items() if d >= 3} == marks - {center} == branches
        and {p for p, d in degree.items() if d == 1}
        == set(pins.values()) | ports | tips,
        "unsupported branch forest",
    )
    anchors, external = _observations(wires, segs, sel)
    terminal_matches = []
    for mask in range(16):
        local = _target(wires, ids, found, mask)
        graph = _lift(local, sel) + external
        if len(_check_partition(graph, anchors)) != 1:
            continue
        local_degree = Counter(p for edge in local for p in edge)
        no_anchor = (
            {p for p, d in local_degree.items() if d == 1} - set(pins.values()) - ports
        )
        terminal_matches.append(
            {
                "mask": mask,
                "center_degree": local_degree[center],
                "secondary_pairs": _pair_count(_check_partition(local, branches)),
                "local_pin_pairs": _pair_count(_check_partition(local, pins.values())),
                "free_ends": len(no_anchor),
            }
        )
    require(
        terminal_matches and terminal_matches[-1]["mask"] == 15,
        "missing full assignment",
    )
    possible = len(branches) * (len(branches) - 1) // 2
    connected = [
        row["mask"] for row in terminal_matches if row["secondary_pairs"] == possible
    ]
    # Count untouched free wire ends independently. A free end alone
    # cannot establish that a conductor in the damaged segment was cut.
    outside = 0
    for i, (_, other, owners, entries, _) in enumerate(segs):
        if i != sel:
            occurrences = Counter(p for j in other for p in wires[j])
            outside += len(
                {p for p, d in occurrences.items() if d == 1}
                - set(owners.values())
                - entries
            )
    # Group replicated local wire layouts without treating revisions as
    # independent evidence. Endpoint order and whole-sheet shift do not matter.
    shape = sorted(
        sorted(
            ((x - center[0]).normalize(), (y - center[1]).normalize()) for x, y in edge
        )
        for edge in edges
    )
    report = {
        "observer": "damaged_schematic_only",
        "review_only": True,
        "write_authorized": False,
        "projection_authorized": False,
        "engineering_verified": False,
        "status": "refused",
        "terminals": len(anchors),
        "local_wire_shape": sha(repr(shape).encode()),
        "other_unanchored_ends": outside,
        "local_labels": ports.label_count,
        "local_supplies": len(ports.supplies),
        "secondary_junctions": len(branches),
        "possible_secondary_pairs": possible,
        "terminal_matches": terminal_matches,
        "branch_continuous_masks": connected if possible else None,
        "marker_count": multiplicity,
    }
    if multiplicity == 2:
        report["symmetry"] = _swap_witness(wires, ids, found, sel, external, anchors)
    return report


def _public(runs, batch):
    return runs / f"p{batch}-20261228" / "holdout" / "public"


def _reproduce(runs, name):
    """Recreate a hash-locked damaged file. No other evidence leaves the harness."""
    if name.startswith(TMC):
        batch, pair = 369, layouts.P369[name]
    else:
        batch, pair = 372, original.previous.P372[name]
    _, source, board = next(boards._frozen_inputs(_public(runs, batch), {name: pair}))
    devices, pads, _ = boards._inventory(source, board)
    snapshot = sheet.inspect_sheet(source, devices, pads)
    ((_, arms),) = contacts.crosses.bare_crosses(snapshot)
    options = contacts.multi._shortfalls(source, devices, pads)
    damaged = sheet.patch(source, contacts.multi._injection([{"arms": arms}], options))
    require(sha(damaged) == DAMAGE[name], "different damaged sheet")
    return damaged


def measure(runs, output):
    output.mkdir(parents=True, exist_ok=False)
    evidence = {"controls": _controls(runs), "targets": {}}
    for name, digest in DAMAGE.items():
        data = _reproduce(runs, name)
        row = diagnose(data)
        evidence["targets"][name] = {"damaged": digest, **row}
    with (output / "observations.json").open("x", encoding="utf8", newline="\n") as out:
        json.dump(evidence, out, indent=2)
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = measure(args.runs, args.output)
    print(json.dumps(report["controls"], indent=2))
    for key, row in report["targets"].items():
        print(
            key,
            row["status"],
            "terminal masks",
            [c["mask"] for c in row["terminal_matches"]],
            "branch masks",
            row["branch_continuous_masks"],
        )
