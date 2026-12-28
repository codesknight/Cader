"""P3.76 post-reveal FTDI review. Never emit a drawing, edit or projection.

Test only whether four endpoint extensions are uniquely consistent with the
board under a shared-coordinate hypothesis. Both XML markers survive intact.
The board cannot establish which marker, if either, an editor would select.
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import eagle_branches as prior
import eagle_crossings as contacts
import eagle_holdout as boards
import eagle_lands as lands
import eagle_routes as routes
import eagle_supply_review as supply
import walrus_sheet as sheet
from walrus_sheet import require, sha

CASES = tuple(prior.FTDI + suffix for suffix in ("20", "21", "30"))
# Frozen LF-only review of the three revisions, separate from every first score.
REFERENCE = "510f2e7e3597fbf01f28ea2011e3555d19622bb6aa469a2b43204cc5aba2bc55"
SCOPE = {
    "review_only": True,
    "write_authorized": False,
    "projection_authorized": False,
    "engineering_verified": False,
    "marker_identity_resolved": False,
}
JUNCTION = re.compile(rb"<junction\b[^<>]*/>")
LABEL = re.compile(rb"<label\b[^<>]*/>")


def _markers(raw, page, selected, center):
    """Check multiplicity and ownership independently of the parsed point set."""
    marks = page.findall("nets/net/segment/junction")
    tokens = list(JUNCTION.finditer(raw))
    require(
        len(tokens) == len(marks)
        and all(
            set(mark.attrib) == {"x", "y"}
            and sheet.ET.fromstring(token[0]).attrib == mark.attrib
            and not mark.text
            and not len(mark)
            for token, mark in zip(tokens, marks, strict=True)
        ),
        "unknown junction semantics",
    )
    own = page.findall("nets/net/segment")[selected]
    locations = Counter(map(sheet.xy, marks))
    require(
        {p: n for p, n in locations.items() if n > 1} == {center: 2}
        and len(own.findall("junction")) == 3
        and all(e in own for e in marks if sheet.xy(e) == center),
        "unverified duplicate",
    )
    a, b = (t for t, e in zip(tokens, marks, strict=True) if sheet.xy(e) == center)
    require(
        a[0] == b[0] and not raw[a.end() : b.start()].strip(),
        "non-identical or separated markers",
    )
    return sha(a[0])


def _leads(wires, segments, selected, center, tips):
    name, ids, pins, ports, marks = segments[selected]
    require(
        ports.verified
        and not ports.chain_clear
        and ports.distinct_pins
        and len(ids) == 7
        and len(marks) == 2
        and sorted(Counter(p[0] for p in pins).values()) == [1, 3]
        and len(ports.peers - {p[0] for p in pins}) == 2,
        "different branch inventory",
    )
    degree = Counter(p for i in ids for p in wires[i])
    require(
        {p for p, d in degree.items() if d == 1} == set(pins.values()) | ports | tips
        and {p for p, d in degree.items() if d == 3} == marks - {center}
        and sorted(degree.values()) == [1] * 9 + [2, 3],
        "unverified branch",
    )
    profile = []
    for group in sheet.components(wires, ids):
        points = {p for i in group for p in wires[i]}
        require(
            len(points & tips) == 1 and len(points) == len(group) + 1,
            "dependent or cyclic leads",
        )
        profile.append(
            (len(group), len(points & set(pins.values())), len(points & ports))
        )
    require(
        sorted(profile) == [(1, 0, 1), (1, 1, 0), (1, 1, 0), (4, 2, 0)],
        "different lead inventory",
    )
    members = [k for k, s in enumerate(segments) if s[0] == name]
    require(len(members) == 3, "different label inventory")
    return members


def _anchors(page, wires, segments, selected, members, at, heads):
    elements = page.findall("nets/net/segment")
    for k in members:
        _, edges, pins, ports, marks = segments[k]
        require(
            ports == ports.xrefs
            and len(ports) == ports.label_count == 1
            and not ports.supplies
            and not ports & at.keys()
            and all(at[p] == 1 for p in pins.values()),
            "ambiguous anchor",
        )
        label = elements[k].find("label")
        require(
            {key: value for key, value in label.attrib.items() if key not in ("x", "y")}
            == {"xref": "yes", "layer": "95", "rot": "R180", "size": "1.27"}
            and not label.text
            and not len(label),
            "unsupported label",
        )
        if k != selected:
            require(
                len(edges) == len(pins) == 1
                and not marks
                and set(wires[edges[0]]) == set(pins.values()) | ports,
                "unverified remote device",
            )
        forbidden = at.keys() - set(pins.values())
        forbidden.update(
            p for j, s in enumerate(segments) if j != k for p in s[3] | s[4]
        )
        for i in edges:
            a, b = wires[i]
            require(a != b and (a[0] == b[0] or a[1] == b[1]), "non-orthogonal lead")
            require(
                not any(
                    routes.close(wires[i], (p, p), contacts.LIMIT) for p in forbidden
                ),
                "nearby terminal or mark",
            )
            for j, other in enumerate(wires):
                if j not in edges and (
                    k != selected or not sheet.intersects(wires[i], other)
                ):
                    require(
                        not routes.close(wires[i], other, contacts.LIMIT), "nearby wire"
                    )
        for i, j in combinations(edges, 2):
            a, b = wires[i], wires[j]
            if sheet.intersects(a, b):
                shared = set(a) & set(b)
                require(
                    len(shared) == 1
                    and not any(sheet.contains(a, p) for p in set(b) - shared)
                    and not any(sheet.contains(b, p) for p in set(a) - shared),
                    "overlap or internal crossing",
                )
            elif i not in heads or j not in heads:
                require(not routes.close(a, b, contacts.LIMIT), "nearby branch")


def _pairs(wires, segments, members, found, mask, assignment=None):
    """Count reachable terminal pairs. Separate segments meet only at verified xrefs."""
    graph, anchors = defaultdict(set), []
    replacements = {}
    for bit, (i, side, _, point) in enumerate(found):
        if mask & (1 << bit):
            # Counterfactual: electrically distinct duplicate nodes, no
            # automatic joining by coordinate. Neither token is modified.
            replacements[i, side] = (
                point if assignment is None else (point, (assignment >> bit) & 1)
            )
    for k in members:
        _, ids, pins, ports, _ = segments[k]
        for i in ids:
            a, b = ((k, replacements.get((i, j), p)) for j, p in enumerate(wires[i]))
            graph[a].add(b)
            graph[b].add(a)
        for p in ports:
            graph[k, p].add("xref")
            graph["xref"].add((k, p))
        anchors.extend((k, p) for p in pins.values())
    return sum(b in routes.component(graph, a) for a, b in combinations(anchors, 2))


def _hypotheses(wires, segments, members, found, expected):
    values = [_pairs(wires, segments, members, found, m) for m in range(16)]
    complete = [m for m, count in enumerate(values) if count == expected]
    separate = [
        a
        for a in range(16)
        if _pairs(wires, segments, members, found, 15, a) == expected
    ]
    require(
        values[0] == 2 and complete == [15] and separate == [0, 15],
        "non-unique or unsupported coordinate hypothesis",
    )
    return {
        "pairs_by_extension_count": [
            sorted(n for m, n in enumerate(values) if m.bit_count() == k)
            for k in range(5)
        ],
        "complete_subsets": len(complete),
        "complete_assignments": len(separate),
        "complete_with_both_active": sum(0 < m < 15 for m in separate),
    }


def _approaches(snapshot, selected):
    _, wires, segments, points = snapshot
    _, ids, _, ports, marks = segment = segments[selected]
    loose = marks - {p for i in ids for p in wires[i]}
    require(
        len(loose) == 1 and not loose & (points | ports), "expected one bare location"
    )
    (center,) = loose
    found = list(contacts._approaches(wires, segment, center))
    require(
        len(found) == len({i for i, *_ in found}) == 4
        and found == list(sheet.candidates(wires, segment, points, contacts.LIMIT)),
        "ambiguous or obstructed approaches",
    )
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, *_ in found]
    sheet.validate_joint(arms, center, contacts.LIMIT, count=4)
    members = _leads(wires, segments, selected, center, {tip for _, tip in arms})
    return center, members, found


def _check_extensions(snapshot, selected, found):
    _, wires, segments, points = snapshot
    reserved = points.union(*(s[3] | s[4] for s in segments))
    heads = {i for i, *_ in found}
    edits = []
    for i, side, axis, center in found:
        tip = wires[i][side]
        span = tip, center
        require(
            not any(
                routes.close(span, (p, p), contacts.LIMIT) for p in reserved - {center}
            )
            and not any(
                sheet.intersects(span, edge)
                if j in heads
                else routes.close(span, edge, contacts.LIMIT)
                for j, edge in enumerate(wires)
                if j != i
            ),
            "obstructed extension",
        )
        change = "xy"[axis] + str(side + 1), str(tip[axis]), str(center[axis])
        edits.append((i, tip, center, change))
    return sheet.combine([(selected, edits)])


def review(damaged, board):
    """Return counts and hashes only. No reference schematic or edit identity."""
    try:
        return {**SCOPE, **_check(damaged, board)}
    except (KeyError, sheet.ET.ParseError, ArithmeticError) as exc:
        raise ValueError("invalid XML, geometry or mapping") from exc


def _check(damaged, board):
    mapping = lands.audit(damaged, board)
    devices, pads, _ = boards._inventory(damaged, board)
    require(
        not any(
            boards.compare_prediction(boards.predict(damaged), devices, pads).values()
        ),
        "inventory disagreement",
    )
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    proof, wires, segments, points = snapshot
    require(
        len(proof["faults"]) == 1
        and len(proof["missing"]) == 13
        and not proof["unexpected"],
        "unexpected damage",
    )
    selected = proof["faults"][0]["segment"]
    name, ids, *_ = segments[selected]
    scheme = sheet.ET.fromstring(damaged).find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    require(
        b"<!--" not in damaged
        and all(
            set(w.attrib) == {"x1", "x2", "y1", "y2", "layer", "width"}
            and w.get("width") == "0.1524"
            for w in page.findall("nets/net/segment/wire")
        ),
        "unsupported wire spelling",
    )
    center, members, found = _approaches(snapshot, selected)
    marker = _markers(damaged, page, selected, center)
    at = Counter(sheet.ports(scheme, page, devices)[0].values())
    heads = {i for i, *_ in found}
    _anchors(page, wires, segments, selected, members, at, heads)
    terminals = {p for k in members for p in segments[k][2]}
    require(
        terminals == {p for p, net in pads.items() if net == name},
        "incomplete terminals",
    )
    board_proof = routes.witness(board, name, terminals)
    existing = supply._existing(wires, segments, selected, points, pads, set(ids))
    require(
        len(existing) == len({net for _, _, net, _ in existing}) == 3
        and sum(i in heads for i, *_ in existing) == 1,
        "different crossings",
    )
    outcomes = _hypotheses(
        wires, segments, members, found, board_proof["connected_pairs"]
    )
    edits = _check_extensions(snapshot, selected, found)
    candidate = sheet.patch(damaged, edits)
    require(
        all(p.findall(damaged) == p.findall(candidate) for p in (JUNCTION, LABEL)),
        "annotation changed",
    )
    after, new, restored, pins = sheet.inspect_sheet(candidate, devices, pads)
    require(
        not any(after[k] for k in ("missing", "unexpected", "faults"))
        and lands.audit(candidate, board) == mapping,
        "incomplete restoration",
    )
    require(
        supply._existing(new, restored, selected, pins, pads, set(ids)) == existing,
        "changed crossing",
    )
    require(sheet.patch(candidate, prior._inverse(edits)) == damaged, "inverse failed")
    return {
        "hypothesis": "shared_coordinate",
        "candidate_sha256": sha(candidate),
        "inverse": True,
        "marker_sha256": marker,
        "preserved_markers": 2,
        "preserved_xrefs": len(members),
        "preserved_crossings": len(existing),
        "board": board_proof,
        "missing_before": len(proof["missing"]),
        "matched_after": after["matched_pairs"],
        **outcomes,
    }


def _trial(name, source, board):
    require(name in CASES, "unexpected revision")
    damaged, _, devices, pads, _ = prior._prepare(name, source, board)
    try:
        sheet.repair(damaged, devices, pads, contacts.LIMIT)
    except ValueError as exc:
        require(str(exc) == "unverified four-arm contact", "different default refusal")
    else:
        raise AssertionError("unexpected default recovery")
    row = {
        "digest": sha(damaged),
        "post_reveal": True,
        "default_refused": True,
        **SCOPE,
    }
    try:
        stats = review(damaged, board)
    except ValueError as exc:
        row.update(status="refused", reason=str(exc))
    else:
        require(
            stats["candidate_sha256"] == sha(source), "incorrect conditional result"
        )
        row.update(status="conditional_coordinate_match", **stats)
    return row


def measure(folder, output):
    """Replay the pinned dual first round and P3.74 refusals before reviewing."""
    output.mkdir(parents=True, exist_ok=False)
    original = prior.measure(folder, output / "p374")
    report = {}
    for name in CASES:
        row = original[name]
        require(
            row["digest"] == prior.DAMAGE[name]
            and row["status"] == "refused"
            and row["reason"] == "target inventory",
            "different P3.74 evidence",
        )
        source, board = (sheet.read(folder / (name + ext)) for ext in (".sch", ".brd"))
        report[name] = _trial(name, source, board)
    raw = json.dumps(report, indent=2).encode()
    require(sha(raw) == REFERENCE, "different duplicate review")
    with (output / "duplicates.json").open("xb") as stream:
        stream.write(raw)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="fresh results directory")
    args = parser.parse_args()
    rows = measure(args.source, args.output)
    print("Post-reveal, read-only", dict(Counter(r["status"] for r in rows.values())))
