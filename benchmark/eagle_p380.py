"""Post-reveal diagnostics for the frozen Watterott sheet-one publications.

Keep the P3.79 survey sealed. Try each entire stroke colour independently,
without subsets, merging, or relaxed tolerances. In two rejected publications,
characterise local discrepancies separately from whole-sheet registration.
The illustrations, neighbouring versions and PCB evidence are from one source.
No marker identity, electrical correctness, write operation or plan is inferred.
"""

import argparse
import io
import json
import math
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import NamedTuple

import eagle_p379 as previous
import eagle_published as published
import eagle_routes as routes
import walrus_sheet as sheet
from walrus_sheet import D, require, sha, xy

SURVEY = "2a4543b6369d635c6a1d066b7a2b9705227a797ecb30b34a3898296e202e199e"
CO2 = "CO2-Ampel/CO2-Ampel-Pro_v12"
NANITE = published.NANITE + "85_v11"
LORA = "LoRa-Bee/LoRa-Bee_v12"
NEIGHBOURS = {NANITE: published.NANITE + "85_v10", LORA: "LoRa-Bee/LoRa-Bee_v11"}
TOL = 0.12  # Same endpoint limit (points) as published._fit.
cohort = published.cohort


def _baseline(path):
    data = sheet.read(path).replace(b"\r\n", b"\n")
    require(sha(data) == SURVEY, "different first-page survey")
    rows = json.loads(data)
    require(
        rows.keys() == published.SHEET_ONE.keys()
        and {k for k, v in rows.items() if v["status"] != "wire_geometry_only"}
        == {CO2, NANITE, LORA},
        "unexpected baseline",
    )
    return rows


def _groups(view):
    require(
        view.height == 842 and view.width == 595 and not view.rotation,
        "unexpected plot frame",
    )
    groups = defaultdict(list)
    for obj in view.lines:
        color = obj["stroking_color"]
        require(
            isinstance(color, tuple)
            and len(color) == 3
            and all(0 <= c <= 1 for c in color)
            and obj["stroke"]
            and len(obj["pts"]) == 2,
            "unsupported line",
        )
        groups[color].append(tuple((view.height - y, -x) for x, y in obj["pts"]))
    require(groups, "missing paths")
    return groups


def _scan(reference, groups):
    """No fallback to a preferred group when several groups qualify."""
    results = []
    for color, lines in sorted(groups.items()):
        row = {"rgb": list(color), "lines": len(lines)}
        try:
            _, _, maximum = published._fit(reference, lines)
        except ValueError as err:
            row["failure"] = str(err)
        else:
            row["max_error_pt"] = round(maximum, 7)
        results.append(row)
    hits = [tuple(row["rgb"]) for row in results if "failure" not in row]
    return {
        "schematic_wires": len(reference),
        "groups": results,
        "matching_groups": len(hits),
        "unique_rgb": list(hits[0]) if len(hits) == 1 else None,
    }


def _hits(expected, observed):
    """Orientation independent, one-to-one, with explicit residuals on both sides."""
    missing, used, errors = [], set(), []
    for i, line in enumerate(expected):
        matches = [
            (j, d)
            for j, other in enumerate(observed)
            if (d := previous._error(line, other)) <= TOL
        ]
        if not matches:
            missing.append(i)
            continue
        require(len(matches) == 1 and matches[0][0] not in used, "ambiguous vector")
        used.add(matches[0][0])
        errors.append(matches[0][1])
    return (
        missing,
        [j for j in range(len(observed)) if j not in used],
        max(errors, default=None),
    )


def _project(transform, lines):
    return [tuple(transform(tuple(map(float, p))) for p in line) for line in lines]


def _controls(reference, observed):
    """Locate two discrepant lines, then exclude them from the registration fit."""
    axes = []
    for i in (0, 1):
        a = [p[i] for line in reference for p in line]
        b = [p[i] for line in observed for p in line]
        require(max(a) > min(a) and max(b) > min(b), "degenerate controls")
        axes.append((min(a), min(b), (max(b) - min(b)) / (max(a) - min(a))))

    def rough(p):
        return tuple(c + (v - a) * s for v, (a, c, s) in zip(p, axes, strict=True))

    miss, extra, _ = _hits(_project(rough, reference), observed)
    require(len(miss) == 2 and len(extra) in (1, 2), "different residual inventory")
    conv, _, err = published._fit(
        [w for i, w in enumerate(reference) if i not in miss],
        [w for j, w in enumerate(observed) if j not in extra],
    )
    require(
        _hits(_project(conv, reference), observed)[:2] == (miss, extra),
        "unstable registration",
    )
    return conv, miss, [observed[j] for j in extra], round(err, 7)


def _dots(page, view, color, transform):
    """Compare multiplicities without choosing between coincident path identities."""
    source = Counter(
        transform(tuple(map(float, xy(m))))
        for m in page.findall("nets/net/segment/junction")
    )
    observed = Counter()
    for obj in view.curves:
        if obj["stroking_color"] == color:
            x, y = previous._circle(obj)
            observed[y, -x] += 1
    used = set()
    errors = []
    for center, n in source.items():
        hits = [q for q in observed if math.dist(q, center) <= TOL]
        require(
            len(hits) == 1 and hits[0] not in used and observed[hits[0]] == n,
            "ambiguous or missing junction paths",
        )
        used.add(hits[0])
        errors.append(math.dist(hits[0], center))
    require(used and used == observed.keys(), "different junction inventory")
    return {
        "paths": sum(source.values()),
        "distinct_centers": len(source),
        "max_error_pt": round(max(errors), 7),
    }


def _multipage(pages, views):
    """Report two additional pages as controls only, outside the 27-page count."""
    require(len(pages) == 3 and len(views) == 4, "different CO2 publication")
    groups = [_groups(v) for v in views[:3]]
    results = []
    colors = set()
    for i, page in enumerate(pages):
        ref, _ = published._lines(page, views[i])
        matches = [_scan(ref, g) for g in groups]
        counts = [r["matching_groups"] for r in matches]
        require(counts == [int(i == j) for j in range(3)], "ambiguous sheet comparison")
        color = tuple(matches[i]["unique_rgb"])
        colors.add(color)
        conv, _, err = published._fit(ref, groups[i][color])
        results.append(
            {
                "matches_by_page": counts,
                "lines": len(ref),
                "max_error_pt": round(err, 7),
                "junctions": _dots(page, views[i], color, conv),
            }
        )
    require(len(colors) == 1, "different colours across pages")
    return results


def _cut(wires, segments, name, removed):
    """Count declared terminal pairs using explicit endpoints and verified entries.

    A named supply or a pair of xrefs joins only their own declared segments.
    Each segment has its own node namespace. A component is never a wire.
    """
    terminals, edges, known = {}, [], set()
    kinds = set()
    branches = entries = 0
    for k, (net, ids, pins, ports, marks) in enumerate(segments):
        if net != name:
            continue
        require(
            ports.verified
            and ports.chain_clear
            and len(ports) <= 1
            and not ports.supplies & ports.xrefs
            and ports.label_count == len(ports.xrefs)
            and ports == ports.supplies | ports.xrefs
            and not terminals.keys() & pins.keys()
            and len(set(pins.values())) == len(pins),
            "unverified terminals",
        )
        degree = Counter(
            [q for i in ids for q in wires[i]] + list(pins.values()) + list(ports)
        )
        require(
            set(degree.values()) <= {2, 3}
            and {q for q, n in degree.items() if n == 3} == marks
            and len(degree) == len(ids) + 1
            and (not ids or len(sheet.components(wires, ids)) == 1),
            "unexpected branch",
        )
        for i, j in combinations(ids, 2):
            a, b = wires[i], wires[j]
            shared = set(a) & set(b)
            require(
                not sheet.intersects(a, b)
                or (
                    len(shared) == 1
                    and not any(sheet.contains(a, p) for p in set(b) - shared)
                    and not any(sheet.contains(b, p) for p in set(a) - shared)
                ),
                "overlap or interior contact",
            )
        known.update(ids)
        terminals.update({pin: (k, q) for pin, q in pins.items()})
        for q in ports:
            kinds.add("supply" if ports.supplies else "xref")
            edges.append((None, (k, q), "entry"))
        entries += len(ports)
        branches += len(marks)
        for i in ids:
            a, b = wires[i]
            require(
                a != b
                and not any(
                    sheet.intersects((a, b), w)
                    for j, w in enumerate(wires)
                    if j not in ids
                ),
                "foreign contact",
            )
            edges.append((i, (k, a), (k, b)))
    require(
        len(kinds) <= 1
        and ("xref" not in kinds or entries == 2)
        and set(removed) <= known
        and len(terminals) > 1,
        "different anchors",
    )

    def pairs(cut):
        graph = routes._graph([(a, b) for i, a, b in edges if i not in cut])
        return sum(
            q in routes.component(graph, p)
            for p, q in combinations(terminals.values(), 2)
        )

    full = pairs(set())
    require(full == math.comb(len(terminals), 2), "disconnected declared route")
    return {
        "declared_pairs": full,
        "pairs_without_disputed_lines": pairs(removed),
        "terminals": len(terminals),
        "branches": branches,
        "entries": entries,
    }


def _pcb(board, name, start):
    """Separate exact layer/endpoint evidence from full-signal clearance."""
    edges, skipped = routes._routes(board)
    require(not skipped, "unrouted board")
    pads = routes._pads(board)
    require(len(pads[start][0]) == 1, "ambiguous start land")
    connected = routes.component(routes._graph(edges), next(iter(pads[start][0])))
    seen = {k for k, (nodes, _) in pads.items() if nodes & connected}
    part = [e for e in edges if e[0] in connected]
    signal = sheet.index(board.findall("signals/signal"))[name]
    expected = {(e.get("element"), e.get("pad")) for e in signal.findall("contactref")}
    require(
        start in seen
        and seen <= expected
        and part
        and all(e[3] is signal for e in part),
        "unexpected route ownership",
    )
    target = [e for e in edges if e[3] is signal]
    try:
        routes._screen(target, edges, pads, expected, crossings=0)
    except ValueError as exc:
        reason = str(exc)
    else:
        reason = None
    return {
        "declared_lands": len(expected),
        "endpoint_lands": len(seen),
        "component_edges": len(part),
        "signal_edges": len(target),
        "screen_refusal": reason,
    }, seen


class Design(NamedTuple):
    schematic: sheet.ET.Element
    board: sheet.ET.Element
    page: sheet.ET.Element
    wires: list
    segments: list
    points: set
    audit: dict
    refusal: str | None


def _design(folder, name):
    _, source, board = next(
        cohort.boards._frozen_inputs(folder, {name: cohort.P378[name]})
    )
    audit = cohort.lands.audit(source, board)
    devices, pads, _ = cohort.boards._inventory(source, board)
    schematic = sheet.ET.fromstring(source).find("drawing/schematic")
    page = schematic.find("sheets/sheet")
    wires, segments, points = sheet.collect(schematic, devices, pads)
    try:
        proof = sheet.inspect_sheet(source, devices, pads)[0]
    except ValueError as exc:
        refusal = str(exc)
    else:
        require(
            not any(proof[x] for x in ("missing", "unexpected", "faults")),
            "unexpected fault",
        )
        refusal = None
    return Design(
        schematic,
        sheet.ET.fromstring(board).find("drawing/board"),
        page,
        wires,
        segments,
        points,
        audit,
        refusal,
    )


def _corner(wires, missing, reserved, anchors):
    """Only an unoccupied degree-two turn with no new interior contact."""
    a, b = (wires[i] for i in missing)
    shared = set(a) & set(b)
    require(len(shared) == 1 and not shared & reserved, "occupied or missing turn")
    (turn,) = shared
    require(
        (set(a) | set(b)) - shared == anchors
        and len(anchors) == 2
        and {p[0] == turn[0] for p in anchors} == {False, True}
        and {p[1] == turn[1] for p in anchors} == {False, True}
        and all(p[0] == turn[0] or p[1] == turn[1] for p in anchors),
        "not a right angle",
    )
    diagonal = tuple(sorted(anchors))
    for line in (a, b, diagonal):
        require(
            not any(sheet.contains(line, q) for q in reserved - anchors),
            "additional terminal or marker",
        )
        for j, w in enumerate(wires):
            if j in missing or not sheet.intersects(line, w):
                continue
            joined = set(line) & set(w)
            require(
                len(joined) == 1
                and joined <= anchors
                and not any(sheet.contains(line, p) for p in set(w) - joined)
                and not any(sheet.contains(w, p) for p in set(line) - joined),
                "additional wire contact",
            )
    return diagonal


def _other_conflicts(design):
    """Locate the unrelated crossing and repeated marks. Do not clear either."""
    wires = design.wires
    owners = {i: name for name, ids, *_ in design.segments for i in ids}
    bends = [i for i, (a, b) in enumerate(wires) if a[0] != b[0] and a[1] != b[1]]
    crosses = [
        (i, j)
        for i, j in combinations(bends, 2)
        if owners[i] != owners[j] and sheet.intersects(wires[i], wires[j])
    ]
    require(
        len(crosses) == 1
        and {owners[i] for i in crosses[0]} == {"PB3", "PB4"}
        and not set(wires[crosses[0][0]]) & set(wires[crosses[0][1]]),
        "different remote crossing",
    )
    repeated = [s for s in design.segments if not s[3].chain_clear]
    require(len(repeated) == 1 and repeated[0][0] == "D_N", "different duplicate")
    _, ids, pins, _, marks = repeated[0]
    require(
        len(ids) == len(pins) == 4
        and len(marks) == 1
        and set.intersection(*(set(wires[i]) for i in ids)) == marks
        and {p for i in ids for p in wires[i]} - marks == set(pins.values()),
        "different remote arms",
    )
    return {
        "different_net_diagonal_crossings": len(crosses),
        "separate_duplicate_mark_arms": len(ids),
    }


def _nanite(design, old, conv, miss, extra):
    require(
        design.refusal == old.refusal == "ambiguous bend contact" and len(extra) == 1,
        "different bend controls",
    )
    name, ic, cap = "+5V", ("IC2", "15"), ("C1", "2")

    def local(sample):
        candidates = [s for s in sample.segments if s[0] == name and ic in s[2]]
        require(len(candidates) == 1, "different supply branch")
        _, ids, pins, ports, marks = candidates[0]
        require(
            set(pins) == {ic, cap}
            and marks == {pins[ic]}
            and len(ports.supplies) == 1
            and any(set(sample.wires[i]) == marks | ports.supplies for i in ids),
            "different supply entry",
        )
        return ids, pins

    ids, pins = local(design)
    prev, adjacent = local(old)
    require(
        len(ids) == 3
        and set(miss) <= set(ids)
        and len(prev) == 2
        and adjacent[cap] == pins[cap]
        and adjacent[ic][0] == pins[ic][0]
        and adjacent[ic][1] == pins[cap][1]
        and any(set(old.wires[i]) == set(adjacent.values()) for i in prev),
        "different neighbour",
    )
    reserved = design.points.union(*(s[3] | s[4] for s in design.segments))
    line = _corner(design.wires, miss, reserved, set(pins.values()))
    error = previous._error(_project(conv, [line])[0], extra[0])
    require(error <= TOL, "not a direct diagonal")
    signal, seen = _pcb(design.board, name, cap)
    require(
        ic in seen and signal["screen_refusal"] == "foreign pad contact",
        "different PCB evidence",
    )
    # A foreign trace reaches the opposite pad envelope of the NC jumper.
    # This is why the local graph cannot certify the whole supply.
    pad = ("VBUS", "1")
    nodes, size = routes._pads(design.board)[pad]
    (node,) = nodes
    contact = sum(
        net.get("name") == "VBUS"
        and a[0] == node[0] == b[0]
        and routes._touches((a[1], b[1]), node[1], size, r)
        for a, b, _, net, r in routes._routes(design.board)[0]
    )
    require(
        contact
        and sheet.index(design.board.findall("elements/element"))["VBUS"].get("package")
        == "JUMPER2-0603_NC",
        "different jumper",
    )
    return {
        "kind": "two_orthogonal_segments_vs_diagonal",
        "diagonal_error_pt": round(error, 7),
        "xml_length_mm": round(sum(math.dist(*design.wires[i]) for i in miss), 6),
        "endpoint_distance_mm": round(math.dist(*line), 6),
        "ic_pin_change_y_mm": float(pins[ic][1] - adjacent[ic][1]),
        "supply": _cut(design.wires, design.segments, name, set(miss)),
        "pcb": signal,
        "foreign_jumper_envelope_contacts": contact,
        "unrelated": _other_conflicts(design),
    }


def _symbol(design, owner):
    """Read the normal, unsmashed Schottky symbol and both short pin strokes."""
    part = sheet.index(design.schematic.findall("parts/part"))[owner]
    lib = sheet.resolve_library(sheet.library_index(design.schematic), part)
    model = sheet.index(lib.findall("devicesets/deviceset"))[part.get("deviceset")]
    instance = sheet.index(design.page.findall("instances/instance"), "part")[owner]
    gate = sheet.index(model.findall("gates/gate"))[instance.get("gate")]
    symbol = sheet.index(lib.findall("symbols/symbol"))[gate.get("symbol")]
    require(
        instance.get("rot", "R0") == "R0"
        and not len(instance)
        and set(instance.attrib) <= {"part", "gate", "x", "y", "rot"}
        and symbol.get("name") == "DIODE_SCHOTTKY",
        "unsupported diode",
    )
    wires = symbol.findall("wire")
    require(
        len(wires) == 9
        and all(
            e.get("layer") == "94" and not e.get("curve") and e.get("width") == "0.254"
            for e in wires
        ),
        "different symbol",
    )
    body = [
        tuple(sheet.transform(instance, xy(e, d)) for d in ("1", "2")) for e in wires
    ]
    ends = {}
    for pin in symbol.findall("pin"):
        name = pin.get("name")
        require(
            name in {"A", "C"}
            and name not in ends
            and pin.get("length") == "short"
            and pin.get("rot", "R0") == ("R0" if name == "A" else "R180")
            and xy(pin) == (D("-2.54" if name == "A" else "2.54"), 0),
            "different pin",
        )
        ends[name] = sheet.transform(instance, xy(pin))
    captions = [
        t
        for t in symbol.findall("text")
        if t.text == ">NAME" and t.get("layer") == "95"
    ]
    require(len(captions) == 1 and len(ends) == 2, "missing symbol anchor")
    return xy(instance), body, ends, sheet.transform(instance, xy(captions[0]))


def _symbol_evidence(design, owner, conv, red, chars):
    pos, body, ends, label = _symbol(design, owner)
    lines = body + [(end, pos) for end in ends.values()]
    missing, _, error = _hits(_project(conv, lines), red)
    x, y = conv(tuple(map(float, label)))
    glyphs = sorted(
        (obj["y0"], obj["y1"], obj["text"])
        for obj in chars
        if abs(obj["matrix"][4] + y) <= TOL
        and obj["y1"] >= x - TOL
        and obj["y0"] <= x + 12
        and obj["matrix"][0] == obj["matrix"][3] == 0
        and obj["matrix"][1] > 0 > obj["matrix"][2]
    )
    caption = (
        len(glyphs) == 2
        and abs(glyphs[0][0] - x) <= TOL
        and abs(glyphs[0][1] - glyphs[1][0]) <= TOL
        and "".join(c[2] for c in glyphs) == owner
    )
    return {
        "body_strokes": 9 - sum(i < 9 for i in missing),
        "pin_strokes": 2 - sum(i >= 9 for i in missing),
        "max_error_pt": None if error is None else round(error, 7),
        "name_at_anchor": caption,
    }


def _shift(wires, before, indices, pins, old_pins):
    """Check both ends against the neighbouring version, with fixed remote anchors."""
    require(
        len(indices) == 2
        and old_pins.keys() == pins.keys() == {"A", "C"}
        and len(wires) == len(before)
        and {
            i
            for i, (a, b) in enumerate(zip(wires, before, strict=True))
            if set(a) != set(b)
        }
        == set(indices),
        "other version differences",
    )
    deltas = set()
    used = set()
    for i in indices:
        changed = set(wires[i]) - set(before[i])
        require(len(changed) == 1, "multiple changed endpoints")
        names = [
            n
            for n, e in pins.items()
            if e in changed and old_pins[n] in before[i] and old_pins[n] not in wires[i]
        ]
        require(len(names) == 1, "not a translated terminal")
        n = names[0]
        deltas.add(tuple(a - b for a, b in zip(pins[n], old_pins[n], strict=True)))
        used.add(n)
    require(len(used) == 2 and len(deltas) == 1, "inconsistent displacement")
    return deltas.pop()


def _lora(design, old, conv, miss, extra, red, chars):
    require(
        design.refusal is old.refusal is None and len(extra) == 2,
        "different branch controls",
    )
    pins = _symbol(design, "D2")[2]
    delta = _shift(design.wires, old.wires, miss, pins, _symbol(old, "D2")[2])
    require(delta == (D("1.27"), 0), "different displacement")
    missed, unused, err = _hits(_project(conv, [old.wires[i] for i in miss]), extra)
    require(not missed and not unused, "not neighbouring wire geometry")
    prior = _symbol_evidence(old, "D2", conv, red, chars)
    now = _symbol_evidence(design, "D2", conv, red, chars)
    fixed = _symbol_evidence(design, "D1", conv, red, chars)
    require(
        all(
            r["body_strokes"] == 9 and r["pin_strokes"] == 2 and r["name_at_anchor"]
            for r in (prior, fixed)
        )
        and not now["name_at_anchor"]
        and not now["body_strokes"]
        and not now["pin_strokes"],
        "no unambiguous drawing displacement",
    )
    result = {}
    for pin, net in (("A", "N$2"), ("C", "INT")):
        pad = "D2", pin
        disputed = [
            i
            for n, ids, terminals, *_ in design.segments
            if n == net and terminals.get(pad) == pins[pin]
            for i in ids
            if i in miss and pins[pin] in design.wires[i]
        ]
        require(len(disputed) == 1, "different connected lead")
        route, _ = _pcb(design.board, net, pad)
        require(
            route["endpoint_lands"] == route["declared_lands"]
            and route["component_edges"] == route["signal_edges"]
            and route["screen_refusal"] is None,
            "incomplete route",
        )
        result[pin] = {
            **_cut(design.wires, design.segments, net, set(disputed)),
            "pcb": route,
        }

    def location(obj):
        return xy(sheet.index(obj.board.findall("elements/element"))["D2"])

    return {
        "kind": "two_nets_one_translated_diode",
        "at_neighbour_position": prior,
        "at_current_position": now,
        "adjacent_diode": fixed,
        "adjacent_version_wire_error_pt": round(err, 7),
        "schematic_change_mm": list(map(float, delta)),
        "pcb_change_mm": [
            float(a - b) for a, b in zip(location(design), location(old), strict=True)
        ],
        "independent_nets": result,
    }


def _local(folder, key, reference, groups, view):
    # These residuals can explain a non-match. They never count as registrations.
    candidates = [
        (k, g) for k, g in groups.items() if len(reference) - len(g) in (0, 1)
    ]
    require(len(candidates) == 1, "nonunique residual colour")
    color, observed = candidates[0]
    conv, miss, extra, error = _controls(reference, observed)
    design = _design(folder, key)
    old = _design(folder, NEIGHBOURS[key])
    data = {
        "unaffected_wires": len(reference) - len(miss),
        "control_error_pt": error,
        "unmatched_xml": len(miss),
        "unmatched_pdf": len(extra),
        "junctions": _dots(design.page, view, color, conv),
        "source_inspection_refusal": design.refusal,
        "pad_audit": design.audit,
        "neighbour_pad_audit": old.audit,
    }
    if key == NANITE:
        result = _nanite(design, old, conv, miss, extra)
    else:
        old_ref, _ = published._lines(old.page, view)
        _, _, whole = published._fit(old_ref, observed)
        data.update(
            neighbour_wire_count=len(old_ref), neighbour_max_error_pt=round(whole, 7)
        )
        red = groups[(0.501960784, 0.0, 0.0)]
        result = _lora(design, old, conv, miss, extra, red, view.chars)
    return data | result


def measure(holdout, baseline):
    """Load the old score verbatim and write nothing in its directory."""
    import pdfplumber

    original = _baseline(baseline)
    folder = holdout / "public"
    views = holdout / "other-views"
    results = {}
    for key in published.SHEET_ONE:
        page, data = published._inputs(folder, views, key)
        with pdfplumber.open(io.BytesIO(data)) as book:
            view = book.pages[0]
            reference, _ = published._lines(page, view)
            groups = _groups(view)
            row = _scan(reference, groups)
            require(
                len(reference) == original[key]["schematic_wires"],
                "different sheet inventory",
            )
            row["baseline_status"] = original[key]["status"]
            if key in NEIGHBOURS:
                require(row["matching_groups"] == 0, "different conflict inventory")
                row.update(
                    status="geometric_conflict",
                    diagnosis=_local(folder, key, reference, groups, view),
                )
            else:
                require(row["matching_groups"] == 1, "no unique registration")
                if key == CO2:
                    source = sheet.read(folder / (key + ".sch"))
                    require(
                        sha(source) == cohort.P378[key][0],
                        "different multipage schematic",
                    )
                    pages = sheet.ET.fromstring(source).findall(
                        "drawing/schematic/sheets/sheet"
                    )
                    row.update(
                        status="alternate_colour_only",
                        page_controls=_multipage(pages, book.pages),
                    )
                else:
                    row["status"] = "confirmed_wire_geometry_only"
            results[key] = row
    return {
        "review_only": True,
        "post_reveal": True,
        "write_authorized": False,
        "projection_authorized": False,
        "engineering_verified": False,
        "independent_publication": False,
        "baseline_lf_sha256": SURVEY,
        "baseline_matches": sum(
            v["status"] == "wire_geometry_only" for v in original.values()
        ),
        "first_pages": len(results),
        "colour_groups": sum(len(v["groups"]) for v in results.values()),
        "unique_registrations": sum(
            v["matching_groups"] == 1 for v in results.values()
        ),
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "holdout", type=Path, help="P3.78 public/ and other-views/ parent"
    )
    parser.add_argument("baseline", type=Path, help="frozen P3.79 survey.json")
    parser.add_argument("output", type=Path, help="fresh directory")
    args = parser.parse_args()
    require(not args.output.exists(), "output already exists")
    summary = measure(args.holdout, args.baseline)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "views.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}))
