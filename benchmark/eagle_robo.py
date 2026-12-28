"""Post-reveal read-only Robo-Badge controls for the three P3.83 natural joints.

Review uses only a damaged schematic and its independently mapped PCB. The
intact XML, first scores and optional publication are held out of that step.
No marker assignment, edited bytes, projection plan or CAD authorization.
"""

import argparse
import io
import json
from collections import Counter
from copy import deepcopy
from itertools import combinations
from math import comb
from pathlib import Path

import eagle_blind as blind
import eagle_p379 as direct
import eagle_p380 as vectors
import eagle_p381 as prior
import eagle_p382 as layer
import eagle_routes as routes
import walrus_sheet as sheet
from eagle_p383 import FIRST, P383
from walrus_sheet import D, require, sha, xy

NAME = "Robo-Badge/Robo-Badge_v10"
PAIR = P383[NAME]
PDF = "b0a6e1f7bebb0e9bcd010c206b3220c020ba10b380314b8a27d9770ceb541aeb"
FREEZE = "fa96726b5eda66918088abccaaa5d01bfe566e82dca4cc2033e9a7a7660a2201"
SCOPE = {**prior.SCOPE, "portable": False}


def _obstacles(pcb, terminals):
    """Keep oblique, unrelated wearable pads as outer bounds only.

    A rotation cannot put a point farther from the package origin than its
    original L1 norm. These envelopes must never serve as endpoint witnesses.
    """
    root = deepcopy(pcb)
    libraries = sheet.library_index(root)
    elements = root.find("elements")
    bounds = {}
    for name, owner in sheet.index(elements.findall("element")).items():
        if owner.get("rot") not in {"R47", "R67", "R113", "R133"}:
            continue
        require(owner.get("package") == "PAD-WEARABLE", "unknown oblique footprint")
        lib = sheet.resolve_library(libraries, owner)
        pkg = sheet.index(lib.findall("packages/package"))[owner.get("package")]
        lands = [e for e in pkg if e.tag in {"pad", "smd"}]
        require(
            Counter(e.tag for e in lands) == {"pad": 1, "smd": 2}
            and all(e.tag in {"pad", "smd", "text"} for e in pkg),
            "unknown oblique copper",
        )
        for pad in lands:
            key = name, pad.get("name")
            require(
                key not in terminals
                and key not in bounds
                and pad.get("name")
                and not len(pad),
                "oblique witness or duplicate",
            )
            if pad.tag == "pad":
                require(
                    set(pad.attrib) == {"name", "x", "y", "diameter", "drill"}
                    and routes._length(pad, "diameter") > routes._length(pad, "drill"),
                    "unbounded barrel",
                )
                reach = D(pad.get("diameter")) / 2
            else:
                require(
                    pad.get("layer") in routes.LAYERS
                    and set(pad.attrib)
                    <= {"name", "x", "y", "dx", "dy", "layer", "roundness", "cream"},
                    "unbounded pad",
                )
                reach = sum(routes._length(pad, d) for d in ("dx", "dy")) / 2
            reach += sum(map(abs, xy(pad)))
            bounds[key] = ({(n, xy(owner)) for n in routes.LAYERS}, (reach, reach))
        elements.remove(owner)
    return routes._pads(root), bounds


def _squares(root, path, devices, keys):
    owners = sheet.index(root.findall(path))
    libs = sheet.library_index(root)
    result = {}
    for name, land in keys:
        lib = sheet.resolve_library(libs, owners[name])
        package = sheet.index(lib.findall("packages/package"))[devices[name]["Package"]]
        e = sheet.index([p for p in package if p.tag in {"smd", "pad"}])[land]
        require(
            e.tag == "pad"
            and e.get("shape") == "square"
            and not len(e)
            and not e.text
            and set(e.attrib) <= {"name", "x", "y", "rot", "shape", "diameter", "drill"}
            and routes._length(e, "diameter") > routes._length(e, "drill"),
            "unverified square through pad",
        )
        result[name, land] = e.attrib
    return result


def _tail(bottom, pads, holes):
    """Measure a two-edge bottom stub without using it to join any pads."""
    require(
        len(bottom) == 2
        and all(a[0] == b[0] == "16" and a != b for a, b, *_ in bottom),
        "unexpected bottom route",
    )
    graph = routes._graph(bottom)
    matches = [(pin, node) for pin in holes for node in pads[pin][0] if node in graph]
    require(len(graph) == 3 and len(matches) == 1, "non-isolated bottom tail")
    ((pad, anchor),) = matches
    require(len(graph[anchor]) == 1, "wrong bottom anchor")
    half = pads[pad][1]
    clearance = []
    for a, b, _, _, radius in bottom:
        for p in (a, b):
            for x, y, h in zip(p[1], anchor[1], half, strict=True):
                distance = abs(x - y)
                require(distance < h, "bottom centreline escapes pad")
                clearance.append(h - distance - radius)
    # A contained centreline is insufficient to claim a contained trace.
    return {
        "edges": 2,
        "centreline_inside_square": True,
        "width_inside_square": min(clearance) >= 0,
        "max_overhang_mm": str(max(-min(clearance), D(0))),
        "used_for_connectivity": False,
    }


def _network(pcb, name, keys, pads, obstacles, edges):
    """Find paths by endpoint alone before checking intended membership."""
    top = [e for e in edges if e[0][0] == e[1][0] == "1"]
    graph = routes._graph(top)
    nodes = {min(pads[p][0]) for p in keys}
    require(len(nodes) == len(keys) and all(n[0] == "1" for n in nodes), "bad anchors")
    linked = routes.component(graph, min(nodes))
    path = [e for e in top if e[0] in linked]
    require(
        nodes <= linked
        and len(linked) == len(path) + 1
        and {k for k, (pts, _) in pads.items() if pts & linked} == keys,
        "incomplete or foreign endpoint tree",
    )
    net = sheet.index(pcb.findall("signals/signal"))[name]
    contacts = net.findall("contactref")
    routed = [e for e in edges if e[3] is net]
    bottom = [e for e in routed if e[0][0] == "16"]
    require(
        len(contacts) == len(keys)
        and {(p.get("element"), p.get("pad")) for p in contacts} == keys
        and all(e[3] is net for e in path)
        and set(net) == set(contacts) | {e[2] for e in path + bottom}
        and all(e.tag == "wire" and not e.get("curve") for _, _, e, _, _ in routed),
        "unexpected island, via, pour or membership",
    )
    routes._screen(routed, edges, pads | obstacles, keys, crossings=0)
    holes = {key for key in keys if len(pads[key][0]) == 2}
    lost = prior._cuts(path, [], nodes)["wire"]
    info = {
        "top_edges": len(path),
        "top_pairs": comb(len(nodes), 2),
        "lost_pairs_by_single_top_cut": lost,
        "square_through_pads": len(holes),
    }
    if holes:
        require(len(holes) == 3 and len(keys) == 4, "unexpected through contacts")
        info["bottom_tail"] = _tail(bottom, pads, holes)
        # Recheck each top cut with every barrel and the full bottom route present.
        joins = [tuple(pads[k][0]) for k in holes]
        require(
            prior._cuts(path, joins + bottom, nodes)["wire"] == lost,
            "bottom bypass",
        )
    else:
        require(not bottom, "unverified back layer")
    return info


def _evidence(pcb, schematic, devices, networks, bent):
    terminals = set.union(*networks.values())
    pads, obstacles = _obstacles(pcb, terminals)
    holes = {p for p in terminals if len(pads[p][0]) == 2}
    require(len(holes) == (3 if bent else 0), "different terminal profile")
    for reader, keys in ((direct._lands, terminals - holes), (_squares, holes)):
        require(
            reader(schematic, "parts/part", devices, keys)
            == reader(pcb, "elements/element", devices, keys),
            "different terminal geometry",
        )
    setup = pcb.findall("designrules/param[@name='layerSetup']")
    edges, skipped = routes._routes(pcb)
    require(
        len(setup) == 1
        and setup[0].get("value") == "(1*16)"
        and not skipped
        and not any(e[2].get("curve") for e in edges),
        "unknown layer or trace",
    )
    return {
        "routes": {
            name: _network(pcb, name, keys, pads, obstacles, edges)
            for name, keys in networks.items()
        },
        "oblique_foreign_pads_bounded": len(obstacles),
        "drc": False,
        "pours_used": False,
    }


def _bent(snapshot, selected):
    """Two direct arms and two opposite one-elbow leaves, no other contacts."""
    _, wires, segments, points = snapshot
    _, ids, pins, entries, marks = group = segments[selected]
    require(
        entries.single_mark
        and entries.four_pad_net
        and entries.distinct_pins
        and not entries
        and len(ids) == 6
        and len(marks) == 1
        and len(pins) == len({p[0] for p in pins}) == 4,
        "expected isolated folded leads",
    )
    (center,) = marks
    found = list(blind.contacts._approaches(wires, group, center))
    require(
        len(found) == len({i for i, *_ in found}) == 4
        and center not in points
        and all(center not in wires[i] for i in ids)
        and found == list(sheet.candidates(wires, group, points, blind.contacts.LIMIT)),
        "different loose ends",
    )
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, *_ in found]
    sheet.validate_joint(arms, center, blind.contacts.LIMIT, count=4)
    prior._clear(wires, segments, points, selected)
    groups = sheet.components(wires, ids)
    require(sorted(map(len, groups)) == [1, 1, 2, 2], "unverified bends")
    bent_axes = []
    ends = []
    for i, side, axis, _ in found:
        head, tip = wires[i][1 - side], wires[i][side]
        require(
            abs(tip[axis] - center[axis])
            == min(D(".4"), abs(head[axis] - center[axis]) / 10),
            "different shortfall",
        )
        (path,) = [g for g in groups if i in g]
        if len(path) == 2:
            (tail,) = path - {i}
            require(head in wires[tail], "elbow at loose tip")
            (end,) = set(wires[tail]) - {head}
            require(end[axis] == head[axis], "not a right-angle elbow")
            bent_axes.append(axis)
        else:
            end = head
        ends.append(end)
    require(
        len(set(bent_axes)) == 1 and set(ends) == set(pins.values()),
        "wrong remote ends",
    )
    return center, direct.duplicate._check_extensions(snapshot, selected, found)


def _crossings(snapshot, selected, pads):
    _, wires, segments, points = snapshot
    _, ids, pins, _, marks = segments[selected]
    hits = blind.supply._existing(wires, segments, selected, points, pads, set(ids))
    require(
        len(hits) == len({i for i, *_ in hits}) == len({j for _, j, *_ in hits}) == 2
        and len({n for _, _, n, _ in hits}) == 1,
        "changed crossings",
    )
    peer = next(iter(hits))[2]
    others = [j for j, t in enumerate(segments) if t[0] == peer]
    require(len(others) == 1, "multiple crossing segments")
    j = others[0]
    _, edges, ends, entries, dots = segments[j]
    require(
        len(edges) == len(ends) == len(set(ends.values())) == 3
        and not entries
        and len(dots) == 1
        and entries.single_mark
        and set(ends) == {p for p, n in pads.items() if n == peer}
        and all(dots <= set(wires[i]) for i in edges)
        and {q for i in edges for q in wires[i]} == set(ends.values()) | dots,
        "different crossing witness",
    )
    # The four damaged arms are deliberately disconnected before evaluation.
    # Only the intact three-pad peer serves as a crossing witness. Check the
    # peer's full geometric extent independently in both states.
    reverse = {
        (b, a)
        for b in edges
        for a, w in enumerate(wires)
        if a not in edges and sheet.intersects(wires[b], w)
    }
    require(
        reverse == {(b, a) for a, b, _, _ in hits}
        and all(
            not any(sheet.contains(wires[i], p) for p in set(wires[k]) - dots)
            and not any(sheet.contains(wires[k], p) for p in set(wires[i]) - dots)
            for i, k in combinations(edges, 2)
        ),
        "additional crossing on witness",
    )
    for k, own, anchors, nodes in (
        (selected, ids, pins, marks),
        (j, edges, ends, dots),
    ):
        blocked = (points - set(anchors.values())).union(
            *(s[3] | s[4] for t, s in enumerate(segments) if t != k)
        )
        for i in own:
            segment = wires[i]
            require(
                (segment[0][0] == segment[1][0]) != (segment[0][1] == segment[1][1])
                and not any(
                    sheet.contains(segment, p)
                    for p in blocked | ((set(anchors.values()) | nodes) - set(segment))
                ),
                "ambiguous local terminal or mark",
            )
    return peer, set(ends), hits


def _record(raw, devices, mapping, board, edits, baseline, detail):
    expected = blind.dual._subsets(raw, devices, mapping, edits)
    counts = expected["matched_pairs"]
    require(
        expected["complete"] == expected["fault_free"] == [15]
        and (
            baseline == "recovered"
            or counts == [counts[0] + comb(i.bit_count(), 2) for i in range(16)]
        ),
        "non-unique or unexpected subset profile",
    )
    candidate = sheet.patch(raw, edits)
    require(
        sheet.patch(candidate, blind.branches._inverse(edits)) == raw
        and direct.duplicate.JUNCTION.findall(raw)
        == direct.duplicate.JUNCTION.findall(candidate)
        and blind.lands.audit(candidate, board) == blind.lands.audit(raw, board),
        "non-reversible hypothesis",
    )
    return {
        **SCOPE,
        "baseline": baseline,
        "subsets": expected,
        "conditional_sha256": sha(candidate),
        "inverse": True,
        **detail,
    }


def review(damaged, board):
    """Evaluate the unique detached centre. Return evidence only."""
    devices, pads, _ = blind.boards._inventory(damaged, board)
    require(
        not any(
            blind.boards.compare_prediction(
                blind.boards.predict(damaged), devices, pads
            ).values()
        ),
        "inventory disagreement",
    )
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    proof, _, segments, _ = snapshot
    require(
        len(proof["faults"]) == 1 and proof["missing"] and not proof["unexpected"],
        "unexpected damage",
    )
    selected = proof["faults"][0]["segment"]
    name, _, pins, entries, _ = segments[selected]
    scheme = sheet.ET.fromstring(damaged).find("drawing/schematic")
    page = scheme.find("sheets/sheet")
    require(
        b"<!--" not in damaged
        and all(
            set(w.attrib) == {"x1", "y1", "x2", "y2", "width", "layer"}
            and w.get("width") == "0.1524"
            and w.get("layer") == "91"
            and not len(w)
            for w in page.findall("nets/net/segment/wire")
        ),
        "unexpected schematic wires",
    )
    limit = blind.contacts.LIMIT
    if entries.supplies:
        _, edits, *_ = sheet.repair(damaged, devices, pads, limit)
        require(len(edits) == 4 and len(pins) == 3, "different baseline supply")
        return _record(
            damaged,
            devices,
            pads,
            board,
            edits,
            "recovered",
            {
                "case": "supply_control",
                "explicit_trace_audited": False,
                "supply_witnesses": len(entries.supply_witnesses),
            },
        )
    try:
        sheet.repair(damaged, devices, pads, limit)
    except ValueError as exc:
        require(str(exc) == layer.REFUSAL, "unexpected default refusal")
    else:
        raise ValueError("baseline unexpectedly accepted")
    require(
        len(proof["missing"]) == 6
        and sum(t[0] == name for t in segments) == 1
        and set(pins) == {p for p, n in pads.items() if n == name},
        "unverified standalone network",
    )
    networks = {name: set(pins)}
    bent = entries.single_mark
    detail = {"reason": layer.REFUSAL}
    if bent:
        center, edits = _bent(snapshot, selected)
        (mark,) = page.findall("nets/net/segment")[selected].findall("junction")
        require(
            set(mark.attrib) == {"x", "y"}
            and xy(mark) == center
            and not len(mark)
            and not mark.text
            and sum(xy(m) == center for m in page.findall("nets/net/segment/junction"))
            == 1,
            "unexpected marker semantics",
        )
        detail.update(
            case="two_right_angle_leaves", preserved_markers=1, preserved_crossings=0
        )
    else:
        center, edits = direct._direct(snapshot, selected)
        direct._markers(damaged, page, selected, center)
        peer, others, crossings = _crossings(snapshot, selected, pads)
        networks[peer] = others
        detail.update(
            case="duplicate_with_crossings", preserved_markers=2, preserved_crossings=2
        )
    points = Counter(sheet.ports(scheme, page, devices)[0].values())
    require(
        all(
            points[q] == 1 for t in segments if t[0] in networks for q in t[2].values()
        ),
        "shared schematic terminal",
    )
    pcb = sheet.ET.fromstring(board).find("drawing/board")
    detail["board"] = _evidence(pcb, scheme, devices, networks, bent)
    fixed = sheet.patch(damaged, edits)
    restored = sheet.inspect_sheet(fixed, devices, pads)
    if bent:
        prior._clear(*restored[1:], selected)
    else:
        require(
            _crossings(restored, selected, pads) == (peer, others, crossings),
            "different restored crossings",
        )
    return _record(damaged, devices, pads, board, edits, "refused", detail)


def _schematic_view(page, view, excluded):
    ref, obs = vectors.published._lines(page, view)
    rough, _ = direct._fit(ref, obs, 3.039)
    controls = [w for i, w in enumerate(ref) if i not in excluded]
    missing, left, _ = vectors._hits(vectors._project(rough, controls), obs)
    require(not missing and len(left) == len(excluded) > 0, "unstable controls")
    convert, fit = direct._fit(
        controls, [w for i, w in enumerate(obs) if i not in left], 3.039
    )
    target = direct._compare(
        vectors._project(convert, [ref[i] for i in sorted(excluded)]),
        [obs[i] for i in left],
    )
    require(
        fit["matched"] == len(controls) and target["matched"] == len(excluded),
        "unmatched schematic vectors",
    )
    marks = [
        convert(tuple(map(float, xy(m))))
        for m in page.findall("nets/net/segment/junction")
    ]
    seen = [(y, -x) for x, y in layer._centres(view, layer.GREEN)]
    return {
        "controls": fit,
        "target_and_peer": target,
        "marks": len(marks),
        "distinct_centres": len(set(marks)),
        "max_mark_error_pt": layer._match(marks, seen, 0.12),
    }


def _register(holes, circles):
    """Determine the board transform solely from the doubled via rings."""
    require(
        len(holes) == len(set(holes)) > 2 and len(circles) == 2 * len(holes),
        "different hole count",
    )
    axes = []
    for d in (0, 1):
        a, b = [p[d] for p in holes], [p[d] for p in circles]
        require(max(a) > min(a), "degenerate via field")
        scale = (max(b) - min(b)) / (max(a) - min(a))
        require(abs(scale - 5.668) < 0.01, "different board scale")
        axes.append((scale, min(b) - scale * min(a)))
    require(abs(axes[0][0] - axes[1][0]) < 0.001, "anisotropic board frame")

    def convert(q):
        return tuple(a * float(x) + b for x, (a, b) in zip(q, axes, strict=True))

    return convert, layer._match([convert(p) for p in holes] * 2, circles, 0.09)


def _board_view(pcb, view):
    vias = [tuple(map(float, xy(t))) for t in pcb.findall("signals/signal/via")]
    # The larger green paths include bare board holes, not the via rings.
    shapes = [
        q
        for q in view.curves
        if q["non_stroking_color"] == layer.GREEN and len(q["path"]) == 6
    ]
    circles = [
        p
        for q, p in zip(shapes, layer._centres(view, layer.GREEN), strict=True)
        if abs(q["width"] - 3.96) < 0.001
    ]
    convert, error = _register(vias, circles)
    colours = {"1": (0.501960784, 0.0, 0.0), "16": (0.0, 0.0, 0.501960784)}
    widths = {"0.254": 1.44, "0.4064": 2.34, "0.6096": 3.48, "1.016": 5.76}
    stats = {}
    for side, colour in colours.items():
        wires = pcb.findall(f"signals/signal/wire[@layer='{side}']")
        drawn = [q for q in view.lines if q["stroking_color"] == colour]
        require(
            len(wires) == len(drawn) and all(w.get("width") in widths for w in wires),
            "different copper inventory",
        )
        errors = []
        for width, plotted in widths.items():
            expected = [
                tuple(convert(xy(w, i)) for i in ("1", "2"))
                for w in wires
                if w.get("width") == width
            ]
            observed = [
                tuple((x, view.height - y) for _, (x, y) in q["path"])
                for q in drawn
                if abs(q["linewidth"] - plotted) < 0.001
            ]
            require(len(expected) == len(observed) > 0, "different width group")
            result = direct._compare(expected, observed)
            require(result["matched"] == len(expected), "different board tracks")
            errors.append(result["max_error_pt"])
        stats[side] = {"matched": len(wires), "max_error_pt": max(errors)}
    return {"via_centres": len(vias), "max_via_error_pt": error, "layers": stats}


def publication(raw, source, board, excluded):
    """Optional, same-publisher presentation evidence. Never an electrical input."""
    require(sha(raw) == PDF, "different release")
    import pdfplumber

    with pdfplumber.open(io.BytesIO(raw)) as book:
        require(
            len(book.pages) == 4
            and all(
                p.width == 595 and p.height == 842 and p.rotation == 0
                for p in book.pages[:2]
            ),
            "unexpected publication",
        )
        return {
            "same_publisher": True,
            "schematic": _schematic_view(
                sheet.ET.fromstring(source).find("drawing/schematic/sheets/sheet"),
                book.pages[0],
                excluded,
            ),
            "board": _board_view(
                sheet.ET.fromstring(board).find("drawing/board"), book.pages[1]
            ),
            "other_pages_not_scored": 2,
        }


def _archive(root, scores_dir=None):
    def checked(path, digest):
        data = sheet.read(path).replace(b"\r\n", b"\n")
        require(sha(data) == digest, "different frozen record")
        return json.loads(data)

    if scores_dir is None:
        lock = checked(root / "freeze.json", FREEZE)
        require(tuple(lock["cases"][NAME]) == PAIR, "different frozen pair")
    first_dir = root / "first" if scores_dir is None else scores_dir
    scores = {}
    for stem, digest in FIRST.items():
        first = checked(first_dir / (stem + ".json"), digest)
        if scores_dir is None:
            checked(root / "replay" / (stem + ".json"), digest)
        if stem in {"audit", "fanout"}:
            scores[stem] = first[NAME]
    folder = root / "public" if scores_dir is None else root
    source, board = (
        sheet.read(folder / (NAME + suffix)) for suffix in (".sch", ".brd")
    )
    require((sha(source), sha(board)) == PAIR, "unfrozen payload")
    return folder, source, board, scores["audit"]["natural"], scores["fanout"]["trials"]


def measure(root, with_pdf=False, *, scores_dir=None):
    folder, source, board, audit, trials = _archive(root, scores_dir)
    devices, pads, _ = blind.boards._inventory(source, board)
    snapshot = sheet.inspect_sheet(source, devices, pads)
    options = blind.contacts.multi._shortfalls(source, devices, pads)
    crosses = list(blind.contacts.crosses.bare_crosses(snapshot))
    require(len(crosses) == len(audit) == len(trials) == 3, "different natural joints")
    rows = []
    held = set()
    for (j, arms), base, trial in zip(crosses, audit, trials, strict=True):
        changes = blind.contacts.multi._injection([{"arms": arms}], options)
        require(changes and len(changes) == 4, "different injection")
        damaged = sheet.patch(source, changes)
        require(
            sha(damaged) == base["digest"] == trial["digest"]
            and trial["baseline"] == base["recovery"]
            and len(trial["methods"]) == 5
            and all(m["status"] == "refused" for m in trial["methods"].values()),
            "different first score",
        )
        row = review(damaged, board)
        require(
            row["baseline"] == base["recovery"]
            and row["conditional_sha256"] == sha(source),
            "different conditional result",
        )
        held.update(snapshot[2][j][1])
        if row["case"] == "duplicate_with_crossings":
            peer, _, _ = _crossings(snapshot, j, pads)
            held.update(i for n, ids, *_ in snapshot[2] if n == peer for i in ids)
        rows.append(
            row
            | {
                "damaged_sha256": sha(damaged),
                "first_specialist_refusals": 5,
                "source_exact_under_hypothesis": True,
            }
        )
    require(len({r["case"] for r in rows}) == 3, "different design profiles")
    result = {**SCOPE, "results": rows}
    if with_pdf:
        result["publication"] = publication(
            sheet.read(folder / (NAME + ".pdf")), source, board, held
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "holdout", type=Path, help="archive root or public input folder with --scores"
    )
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--pdf", action="store_true", help="also check the locked release"
    )
    parser.add_argument(
        "--scores", type=Path, help="verified output directory of eagle_p383.py"
    )
    args = parser.parse_args()
    require(not args.output.exists(), "output already exists")
    report = measure(args.holdout, args.pdf, scores_dir=args.scores)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "robo.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps({**SCOPE, "cases": len(report["results"]), "publication": args.pdf})
    )
