"""Read-only local counterfactuals on four previously revealed EAGLE releases.

No branch is routed through a marker identity. A board graph uses only exact
layer endpoints, explicit vias and the selected through-pad assumptions.
Neither graph continuity nor a published drawing establishes physical continuity.
"""

import argparse
import io
import json
from collections import Counter
from itertools import combinations
from math import comb
from pathlib import Path

import eagle_multi
import eagle_p369
import eagle_p380 as prior
import eagle_routes as routes
import walrus_sheet as sheet
from walrus_sheet import D, require, sha, xy

blind = prior.cohort
previous = prior.previous
XBEE = "XBee-USB-Adapter/XBee-Adapter_v10"
SONAR = "SparkFun_Ultrasonic_Distance_Sensor-Qwiic/SparkFun_Ultrasonic_Sensor"
NANITE = (prior.NEIGHBOURS[prior.NANITE], prior.NANITE)
FIRST369 = "168ea9c79b3819144b931810ed576c7adb573a164d56e7abf4a82ab3f7fd5595"
FIRST367 = "c8ae52696dfea53e49bbc31e6392150c8bd96d12db10ba152e7d31b8704a9e01"
DAMAGE = {
    (
        NANITE[0],
        "D_N",
    ): "0bdae650eecf05f9330bb80d6a808bd1d51ffb3693d376ad4b23518a0feae2ff",
    (
        NANITE[1],
        "D_N",
    ): "dd99b79b94a96e9b23ce9291b9c342af525d25de38409eec1820ce513e12e8f7",
    (SONAR, "INT"): "e336f3945aa07caadfc954f4bab86f2311b6022a0d29a354fbbf226f05133c5e",
    (SONAR, "N$12"): "406f31dd1d8f16ecc9858b3e770e358aeefaec198e19844ab7b6ab2969a18152",
    (SONAR, "N$31"): "1e992187f0bb7eb5eb11d1dcd060663194d79dbe923b49feaadacd857a62a261",
}
SCOPE = {**previous.duplicate.SCOPE, "post_reveal": True, "electrical_verified": False}
BEND = "ambiguous bend contact"
OVERLAP = "overlapping conductors at detached junction"


def _refusal(data, devices, pads):
    try:
        sheet.inspect_sheet(data, devices, pads)
    except ValueError as exc:
        require(str(exc) == BEND, "different inspection refusal")
        return BEND
    raise ValueError("missing inspection refusal")


def _crossing(wires, reserved):
    ids = [i for i, (a, b) in enumerate(wires) if a[0] != b[0] and a[1] != b[1]]
    require(len(ids) == 2, "expected two diagonals")
    centers = set()
    directions = set()
    for i in ids:
        a, b = wires[i]
        dx, dy = a[0] - b[0], a[1] - b[1]
        require(
            abs(dx) == abs(dy)
            and not any(sheet.contains(wires[i], p) for p in reserved),
            "not a bare 45 degree segment",
        )
        centers.add(tuple((x + y) / 2 for x, y in zip(a, b, strict=True)))
        directions.add(dx == dy)
    require(len(centers) == 1 and len(directions) == 2, "not a shared midpoint")
    (center,) = centers
    require(
        [i for i, w in enumerate(wires) if sheet.contains(w, center)] == ids,
        "additional midpoint contact",
    )
    return ids


def _clear(wires, segments, points, k, allowed=()):
    """Reject hidden contacts, including collinear overlaps at shared endpoints."""
    _, ids, pins, ports, marks = segments[k]
    blocked = (points - set(pins.values())).union(
        *(s[3] | s[4] for j, s in enumerate(segments) if j != k)
    )
    require(ports.verified and len(set(pins.values())) == len(pins), "ambiguous pins")
    for i in ids:
        w = wires[i]
        require(
            w[0] != w[1] and not any(sheet.contains(w, p) for p in blocked),
            "unexpected pin or annotation",
        )
        for j, v in enumerate(wires):
            if i == j or not sheet.intersects(w, v) or {i, j} == set(allowed):
                continue
            common = set(w) & set(v)
            require(
                j in ids
                and len(common) == 1
                and not any(sheet.contains(w, p) for p in set(v) - common)
                and not any(sheet.contains(v, p) for p in set(w) - common),
                "overlap or contact",
            )
        require(
            not any(
                sheet.contains(w, p) for p in (set(pins.values()) | marks) - set(w)
            ),
            "internal terminal",
        )


def _profile(snapshot):
    wires, segments, points = snapshot
    ids = _crossing(wires, points.union(*(s[3] | s[4] for s in segments)))
    nets = {}
    for i in ids:
        (local,) = [j for j, s in enumerate(segments) if i in s[1]]
        name, arms, pins, ports, marks = segments[local]
        require(
            name not in nets
            and len(arms) == 3
            and not marks
            and ports == ports.xrefs
            and len(ports) == ports.label_count <= 1
            and len(pins) + len(ports) == 2,
            "invalid diagonal anchors",
        )
        (remote,) = [j for j, s in enumerate(segments) if s[0] == name and j != local]
        _, edges, far, entries, dots = segments[remote]
        require(
            len(edges) == 1 and len(entries) == entries.label_count == 1 and not dots,
            "different remote segment",
        )
        _clear(wires, segments, points, local, ids)
        _clear(wires, segments, points, remote)
        degree = Counter(q for a in arms for q in wires[a])
        require(
            sorted(degree.values()) == [1, 1, 2, 2]
            and {q for q, n in degree.items() if n == 1} == set(pins.values()) | ports
            and all(degree[q] == 2 for q in wires[i]),
            "unverified diagonal chain",
        )
        edge = wires[edges[0]]
        if ports:
            require(
                not entries.xrefs
                and len(far) == 2
                and set(edge) == set(far.values())
                and sheet.contains(edge, next(iter(entries)))
                and not set(edge) & entries,
                "missing plain inline label",
            )
        else:
            require(
                entries == entries.xrefs
                and len(far) == 1
                and set(edge) == set(far.values()) | entries,
                "missing remote xref",
            )
        nets[name] = (set(pins), set(far))
    require(len({len(x) for x, _ in nets.values()}) == 1, "mixed endpoint roles")
    return nets, ids


def _libraries(schematic, board, devices, pins):
    def lookup(doc, path):
        libraries = sheet.library_index(doc)
        owners = sheet.index(doc.findall(path))
        shapes = {}
        for owner, land in pins:
            lib = sheet.resolve_library(libraries, owners[owner])
            pkg = sheet.index(lib.findall("packages/package"))[
                devices[owner]["Package"]
            ]
            e = sheet.index([a for a in pkg if a.tag in ("pad", "smd")])[land]
            require(not len(e) and not e.text, "unsupported land payload")
            if e.tag == "pad":
                drill = routes._length(e, "drill")
                require(
                    e.get("shape", "round") in ("round", "octagon")
                    and (
                        "diameter" not in e.attrib
                        or routes._length(e, "diameter") > drill
                    )
                    and set(e.attrib)
                    <= {"x", "y", "name", "drill", "shape", "diameter", "rot"},
                    "unsupported through pad",
                )
            shapes[owner, land] = e.tag, e.attrib
        return shapes

    source = lookup(schematic, "parts/part")
    require(source == lookup(board, "elements/element"), "different package geometry")
    return {pin for pin, (tag, _) in source.items() if tag == "pad"}


def _masks(edges, pads, networks, holes):
    """Only occupied surfaces count. Never join layers merely by pad names."""
    nodes = routes._graph(edges).keys()
    require(holes <= set.union(*networks), "unrelated bridge")
    active = {p: pads[p][0] & nodes for network in networks for p in network}
    require(all(active.values()) and len(holes) <= 4, "incomplete physical endpoints")
    bridges = [tuple(sorted(pads[p][0])) for p in sorted(holes)]
    require(
        all(
            len(b) == 2 and {x[0] for x in b} == {"1", "16"} and b[0][1] == b[1][1]
            for b in bridges
        ),
        "unverified layer change",
    )
    masks = [set().union(*(active[p] for p in group)) for group in networks]
    require(sum(map(len, masks)) == len(set.union(*masks)), "shared network surface")
    counts = []
    for bits in range(1 << len(bridges)):
        graph = routes._graph(
            [*edges, *[e for j, e in enumerate(bridges) if bits & (1 << j)]]
        )
        reached = 0
        for group, targets in zip(networks, masks, strict=True):
            todo = set(targets)
            while todo:
                component = routes.component(graph, min(todo))
                require(
                    not any(
                        q not in group and places & component
                        for q, (places, _) in pads.items()
                    ),
                    "foreign terminal",
                )
                todo -= component
                reached += targets <= component
        counts.append(reached)
    require(counts[-1] == len(networks), "incomplete physical component")
    return counts


def _cuts(target, joins, anchors):
    """Delete one graph edge at a time under the all-through condition."""
    lost = {"wire": [], "via": []}
    for i, (_, _, item, *_) in enumerate(target):
        graph = routes._graph(target[:i] + target[i + 1 :] + joins)
        count = sum(
            b not in routes.component(graph, a) for a, b in combinations(anchors, 2)
        )
        require(count > 0, "redundant or dangling route")
        lost[item.tag].append(count)
    return {key: sorted(values) for key, values in lost.items()}


def _routes(board, networks, holes, *, airwires=False):
    """No pours, layer 19, arbitrary crossings or net names as conducting edges."""
    edges, skipped = routes._routes(board)
    if skipped:
        require(
            airwires
            and "GND" not in networks
            and skipped
            == len(board.findall("signals/signal[@name='GND']/wire[@layer='19']")),
            "unknown airwires",
        )
    pads = routes._pads(board)
    masks = _masks(edges, pads, list(networks.values()), holes)
    signals = sheet.index(board.findall("signals/signal"))
    stats = {}
    for net, terminals in networks.items():
        sig = signals[net]
        target = [e for e in edges if e[3] is sig]
        require(
            {(c.get("element"), c.get("pad")) for c in sig.findall("contactref")}
            == terminals
            and {e[2] for e in target} == set(sig) - set(sig.findall("contactref")),
            "unsupported signal evidence",
        )
        routes._screen(target, edges, pads, terminals, crossings=0)
        # The all-through graph must be one tree even when some pad surfaces
        # have no incident track. Only actual route edges enter the cuts.
        joins = [tuple(pads[p][0]) for p in terminals & holes]
        graph = routes._graph(target + joins)
        require(
            len(graph) == len(target) + len(joins) + 1
            and routes.component(graph, min(graph)) == graph.keys()
            and all(pads[p][0] <= graph.keys() for p in terminals),
            "disconnected path",
        )
        stats[net] = {
            "edges": len(target),
            "vias": sum(e[2].tag == "via" for e in target),
            "lost_pairs_by_single_cut": _cuts(
                target, joins, [min(pads[p][0]) for p in terminals]
            ),
        }
    return {
        "through_pads": len(holes),
        "mask_order": [list(key) for key in sorted(holes)],
        "complete_nets_by_mask": masks,
        "all_complete_masks": masks.count(len(networks)),
        "unrelated_airwires": skipped,
        "routes": stats,
        "drc": False,
    }


def _annotations(schematic, names):
    for group in schematic.findall("sheets/sheet/nets/net"):
        if group.get("name") not in names:
            continue
        for label in group.findall("segment/label"):
            require(
                label.get("layer") == "95"
                and label.get("size") == "1.27"
                and label.get("rot", "R0") in ("R0", "R180")
                and label.get("xref") in (None, "yes")
                and label.get("font") in (None, "vector")
                and label.attrib.keys()
                <= {"x", "y", "size", "layer", "rot", "font", "xref"}
                and not len(label)
                and not label.text,
                "unsupported label",
            )


def crossing(source, board):
    blind.lands.audit(source, board)
    devices, pads, _ = blind.boards._inventory(source, board)
    refusal = _refusal(source, devices, pads)
    schematic = sheet.ET.fromstring(source).find("drawing/schematic")
    snapshot = sheet.collect(schematic, devices, pads)
    nets, _ = _profile(snapshot)
    _annotations(schematic, nets)
    pcb = sheet.ET.fromstring(board).find("drawing/board")
    terminals = {k: x | y for k, (x, y) in nets.items()}
    holes = _libraries(schematic, pcb, devices, set.union(*terminals.values()))
    require(
        all(len(v) == 3 for v in terminals.values())
        and all(not x & holes and y <= holes for x, y in nets.values()),
        "different land roles",
    )
    proof = _routes(pcb, terminals, holes)
    inline = len(holes) == 4
    return {
        **SCOPE,
        "status": "refused",
        "source_refusal": refusal,
        "midpoint_marked": False,
        "local_xrefs": 2 if inline else 0,
        "remote_inline_labels": 2 if inline else 0,
        "reciprocal_xrefs": False,
        "board": proof,
        "two_physical_ends_per_diagonal": not inline,
    }


def _marks(data, selected):
    elements = sheet.ET.fromstring(data).findall(
        "drawing/schematic/sheets/sheet/nets/net/segment"
    )
    own = elements[selected]
    counts = Counter(map(xy, own.findall("junction")))
    repeated = [p for p, n in counts.items() if n > 1]
    require(len(repeated) == 1 and counts[repeated[0]] == 2, "different marker count")
    center = repeated[0]
    marks = [e for group in elements for e in group.findall("junction")]
    tokens = previous.duplicate.JUNCTION.findall(data)
    require(
        b"<!--" not in data
        and len(tokens) == len(marks)
        and all(
            set(e.attrib) == {"x", "y"}
            and not len(e)
            and not e.text
            and sheet.ET.fromstring(t).attrib == e.attrib
            for e, t in zip(marks, tokens, strict=True)
        ),
        "unknown marker semantics",
    )
    both = [t for e, t in zip(marks, tokens, strict=True) if xy(e) == center]
    require(len(both) == 2 and both[0] == both[1], "different or foreign marks")
    return center, tokens, [i for i, e in enumerate(own) if e.tag == "junction"]


def _secondary(snapshot, selected, center):
    _, wires, segments, points = snapshot
    name, ids, pins, entries, marks = segment = segments[selected]
    found = list(blind.contacts._approaches(wires, segment, center))
    directions = []
    for i, side, axis, _ in found:
        far = wires[i][1 - side]
        directions.append((axis, far[axis] > center[axis]))
    require(len(set(directions)) == len(directions), OVERLAP)
    require(
        len(marks) == 2
        and len(found) == len({i for i, *_ in found}) == 3
        and found
        == list(sheet.candidates(wires, segment, points, blind.contacts.LIMIT)),
        "unverified three-arm approaches",
    )
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, *_ in found]
    sheet.validate_joint(arms, center, blind.contacts.LIMIT, count=3)
    tips = {b for _, b in arms}
    (fork,) = marks - {center}
    degree = Counter(q for i in ids for q in wires[i])
    require(
        degree[fork] == 3
        and set(degree.values()) <= {1, 2, 3}
        and {q for q, n in degree.items() if n == 1}
        == set(pins.values()) | entries | tips
        and len(pins) + len(entries) == 4
        and len(entries) <= 1
        and not tips & (points | entries)
        and center not in points | entries,
        "different secondary branch",
    )
    groups = sheet.components(wires, ids)
    require(
        len(groups) == 3
        and all(
            len({q for i in group for q in wires[i]} & tips) == 1 for group in groups
        ),
        "dependent arms",
    )
    members = [j for j, t in enumerate(segments) if t[0] == name]
    require(len(members) == (3 if entries else 1), "unresolved remote entries")
    for j in members:
        _, edges, ends, ports, other = segments[j]
        require(
            ports == ports.xrefs
            and len(ports) == ports.label_count == len(entries)
            and all(q in degree for q in ports if j == selected),
            "unverified xref",
        )
        if j != selected:
            require(
                len(edges) == len(ends) == 1
                and not other
                and set(wires[edges[0]]) == set(ends.values()) | ports,
                "unverified remote leg",
            )
        _clear(wires, segments, points, j)
    return previous.duplicate._check_extensions(snapshot, selected, found)


def _pairs(snapshot, name):
    """The graph never assigns a wire to one of the repeated XML elements."""
    _, wires, segments, _ = snapshot
    edges = []
    terminals = []
    for j, (net, ids, pins, ports, _) in enumerate(segments):
        if net == name:
            edges.extend(tuple((j, q) for q in wires[i]) for i in ids)
            edges.extend(((j, q), "xref") for q in ports.xrefs)
            terminals.extend((j, q) for q in pins.values())
    graph = routes._graph(edges)
    return sum(b in routes.component(graph, a) for a, b in combinations(terminals, 2))


def review(damaged, board):
    """Independently evaluate a damaged XML and PCB. Return no edit or drawing."""
    blind.lands.audit(damaged, board)
    devices, pads, _ = blind.boards._inventory(damaged, board)
    schematic = sheet.ET.fromstring(damaged).find("drawing/schematic")
    pcb = sheet.ET.fromstring(board).find("drawing/board")

    def parse(raw):
        scheme = sheet.ET.fromstring(raw).find("drawing/schematic")
        return None, *sheet.collect(scheme, devices, pads)

    snapshot = parse(damaged)
    _, wires, segments, points = snapshot
    loose = [
        i
        for i, (_, ids, _, ports, marks) in enumerate(segments)
        if not ports.chain_clear and marks - {p for j in ids for p in wires[j]}
    ]
    require(len(loose) == 1, "ambiguous damaged location")
    selected = loose[0]
    name, ids, pins, _, marks = segments[selected]
    _annotations(schematic, {name})
    raw_marks = _marks(damaged, selected)
    center = raw_marks[0]
    require(not any(center in wires[i] for i in ids), "attached marker")
    members = {pin for pin, label in pads.items() if label == name}
    stats = {**SCOPE, "status": "refused", "marker_count": 2}
    if len(marks) == 1:
        _refusal(damaged, devices, pads)
        require(set(pins) == members, "different terminal inventory")
        found, edits = previous._direct(snapshot, selected)
        require(found == center, "different axes")
        previous._markers(damaged, schematic.find("sheets/sheet"), selected, center)
        require(
            previous._lands(schematic, "parts/part", devices, pins)
            == previous._lands(pcb, "elements/element", devices, pins),
            "different land shapes",
        )
        stats.update(
            source_refusal=BEND,
            board=previous._board(pcb, name, members),
            conservative_screen=prior._pcb(pcb, name, min(members))[0][
                "screen_refusal"
            ],
        )
        fixed = blind.supply._existing(
            wires, segments, selected, points, pads, set(ids)
        )
        require(
            len(fixed) == 2 and len({n for _, _, n, _ in fixed}) == 1,
            "different intersections",
        )
        stats["unchanged_crossings"] = len(fixed)
    else:
        edits = _secondary(snapshot, selected, center)
        require(
            not _libraries(schematic, pcb, devices, members),
            "unexpected through contacts",
        )
        stats["board"] = _routes(pcb, {name: members}, set(), airwires=True)
        stats["secondary_forks"] = 1
        stats["xref_entries"] = sum(len(t[3]) for t in segments if t[0] == name)
    counts = []
    for mask in range(1 << len(edits)):
        subset = {i: e for j, (i, e) in enumerate(edits.items()) if mask & (1 << j)}
        candidate = sheet.patch(damaged, subset)
        require(_marks(candidate, selected) == raw_marks, "changed annotation")
        view = parse(candidate)
        if len(marks) == 1:
            require(
                blind.supply._existing(
                    view[1], view[2], selected, view[3], pads, set(ids)
                )
                == fixed,
                "changed crossing",
            )
        counts.append(_pairs(view, name))
    complete = [j for j, v in enumerate(counts) if v == comb(len(members), 2)]
    require(
        complete == [len(counts) - 1]
        and sheet.patch(candidate, blind.branches._inverse(edits)) == damaged,
        "nonunique or irreversible",
    )
    if len(marks) == 1:
        _refusal(candidate, devices, pads)
    else:
        # Check the unchanged engine only after the independent local calculation.
        actual, _, before, after = sheet.repair(
            damaged, devices, pads, blind.contacts.LIMIT
        )
        require(
            actual == candidate and len(before["missing"]) == counts[-1] - counts[0],
            "different existing solver result",
        )
        stats.update(
            existing_solver_matches=True,
            matched_before=before["matched_pairs"],
            matched_after=after["matched_pairs"],
        )
    return stats | {
        "pairs_by_mask": counts,
        "single_complete_mask": complete[0],
        "conditional_sha256": sha(candidate),
        "inverse": True,
    }


def _injury(source, board, name):
    """Prepare the registered shortfalls outside the local reviewer."""
    devices, pads, _ = blind.boards._inventory(source, board)
    schematic = sheet.ET.fromstring(source).find("drawing/schematic")
    wires, segments, _ = sheet.collect(schematic, devices, pads)
    groups = schematic.findall("sheets/sheet/nets/net/segment")
    (selected,) = [
        j for j, t in enumerate(segments) if t[0] == name and not t[3].chain_clear
    ]
    centers = Counter(map(xy, groups[selected].findall("junction")))
    (center,) = [p for p, v in centers.items() if v == 2]
    changes = {}
    for i in segments[selected][1]:
        if center in wires[i]:
            side = wires[i].index(center)
            end = wires[i][1 - side]
            (axis,) = [d for d in (0, 1) if end[d] != center[d]]
            tip = center[axis] + (D(".4") if end[axis] > center[axis] else D("-.4"))
            changes[i] = ("xy"[axis] + str(side + 1), str(center[axis]), str(tip))
    return changes


def _trial(key, net, source, board):
    damaged = sheet.patch(source, _injury(source, board, net))
    require(sha(damaged) == DAMAGE[key, net], "different damage")
    if net == "N$31":
        devices, pads, _ = blind.boards._inventory(damaged, board)
        before = sheet.inspect_sheet(damaged, devices, pads)[0]
        for method in (
            lambda: review(damaged, board),
            lambda: sheet.repair(damaged, devices, pads, blind.contacts.LIMIT),
        ):
            try:
                method()
            except ValueError as exc:
                require(str(exc) == OVERLAP, "different overlap refusal")
            else:
                raise ValueError("overlap accepted")
        return {
            **SCOPE,
            "status": "refused",
            "reason": OVERLAP,
            "damage": sha(damaged),
            "matched_before": before["matched_pairs"],
        }
    report = review(damaged, board)
    require(
        report["conditional_sha256"] == sha(source),
        "different conditional reconstruction",
    )
    return report | {"damage": sha(damaged), "source_exact_under_hypothesis": True}


def _relative(wires, ids, origin):
    """Preserve orientation, lengths and multiplicities. Ignore only translation."""
    return tuple(
        sorted(
            tuple(sorted((x - origin[0], y - origin[1]) for x, y in wires[i]))
            for i in ids
        )
    )


def _shapes(source, board):
    devices, pads, _ = blind.boards._inventory(source, board)
    sch = sheet.ET.fromstring(source).find("drawing/schematic")
    wires, segments, points = sheet.collect(sch, devices, pads)
    duplicates = {}
    groups = sch.findall("sheets/sheet/nets/net/segment")
    for j, (name, ids, _, ports, _) in enumerate(segments):
        if ports.chain_clear:
            continue
        centers = Counter(map(xy, groups[j].findall("junction")))
        (center,) = [p for p, n in centers.items() if n == 2]
        duplicates[name] = _relative(wires, ids, center)
    crossing_shape = None
    if any(a[0] != b[0] and a[1] != b[1] for a, b in wires):
        bends = _crossing(wires, points.union(*(s[3] | s[4] for s in segments)))
        origin = tuple((x + y) / 2 for x, y in zip(*wires[bends[0]], strict=True))
        paths = [i for _, ids, *_ in segments if set(ids) & set(bends) for i in ids]
        crossing_shape = _relative(wires, paths, origin)
    return duplicates, crossing_shape


def _publication(folder, key):
    """Withhold the two diagonals and all four arms from the final calibration."""
    import pdfplumber

    published = prior.published
    design = prior._design(folder / "public", key)
    page, data = published._inputs(folder / "public", folder / "other-views", key)
    with pdfplumber.open(io.BytesIO(data)) as doc:
        require(len(doc.pages) == 2, "different publication")
        view = doc.pages[0]
        ref, lines = published._lines(page, view)
        if key == prior.NANITE:
            rough, other, extra, _ = prior._controls(ref, lines)
            require(
                len(extra) == 1
                and all(
                    i
                    in {j for n, ids, *_ in design.segments if n == "+5V" for j in ids}
                    for i in other
                ),
                "different publication conflict",
            )
        else:
            rough, _, _ = published._fit(ref, lines)
            other = []
        (arms,) = [ids for n, ids, *_ in design.segments if n == "D_N"]
        bends = [i for i, (a, b) in enumerate(ref) if a[0] != b[0] and a[1] != b[1]]
        withheld = arms + bends
        require(len(arms) == 4 and len(bends) == 2, "different vector targets")
        context = [w for i, w in enumerate(ref) if i not in withheld + other]
        missing, extra, _ = prior._hits(prior._project(rough, context), lines)
        require(not missing, "missing calibration control")
        conv, _, error = published._fit(
            context, [w for i, w in enumerate(lines) if i not in extra]
        )
        targets = prior._project(conv, [ref[i] for i in withheld])
        missing, left, delta = prior._hits(targets, [lines[i] for i in extra])
        require(
            not missing and len(left) == int(bool(other)), "different local vectors"
        )
        return {
            "same_publisher": True,
            "control_lines": len(context),
            "arm_lines": len(arms),
            "diagonals": len(bends),
            "max_control_error_pt": round(error, 7),
            "max_target_error_pt": round(delta, 7),
            "unresolved_xml_wires": len(other),
            "junctions": prior._dots(page, view, (0.0, 0.501960784, 0.0), conv),
        }


def _frozen(folder, manifest, name):
    _, source, board = next(
        blind.boards._frozen_inputs(folder / "public", {name: manifest[name]})
    )
    return source, board


def measure(p378, p369, p367):
    for file, digest in (
        (p378 / "first/audit.json", blind.FIRST["audit"]),
        (p369 / "first/audit.json", FIRST369),
        (p367 / "first/multi.json", FIRST367),
    ):
        require(
            sha(sheet.read(file).replace(b"\r\n", b"\n")) == digest,
            "different first round",
        )
    known = {
        _shapes(*_frozen(p378, blind.P378, name))[0]["D_N"] for name in previous.CASES
    }
    shapes = set()
    rows = {}
    for name in (*NANITE, XBEE):
        files = (
            _frozen(p369, eagle_p369.P369, name)
            if name == XBEE
            else _frozen(p378, blind.P378, name)
        )
        row = {"diagonal_review": crossing(*files)}
        duplicates, shape = _shapes(*files)
        shapes.add(shape)
        if name in NANITE:
            require(duplicates["D_N"] in known, "different four-arm layout")
            row.update(
                same_local_geometry_as_841=True,
                duplicate=_trial(name, "D_N", *files),
                publication=_publication(p378, name),
            )
        rows[name] = row
    files = _frozen(p367, eagle_multi.P367, SONAR)
    duplicates, _ = _shapes(*files)
    rows[SONAR] = {net: _trial(SONAR, net, *files) for net in ("INT", "N$12", "N$31")}
    require(
        len(shapes) == 2
        and None not in shapes
        and len(known) == 1
        and duplicates["INT"] != duplicates["N$12"],
        "different layout census",
    )
    return {
        **SCOPE,
        "diagonal_versions": 3,
        "diagonal_layouts": len(shapes),
        "distinct_secondary_layouts": 2,
        "new_four_arm_layouts": 0,
        "results": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("p378", "p369", "p367", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    require(not args.output.exists(), "output already exists")
    report = measure(args.p378, args.p369, args.p367)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "branches.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({k: v for k, v in report.items() if k != "results"}))
