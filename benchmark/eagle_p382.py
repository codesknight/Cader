"""Six-layer TMC5160 counterexamples on the already revealed P3.69 designs.

Separate explicit trace evidence, the deliberately wrong solid-outline model,
and the full declared netlist. The source answer is checked only after the
local hypotheses are evaluated. No copper fill, edit or projection is produced.
"""

import argparse
import io
import json
import math
from collections import Counter
from itertools import combinations, pairwise
from pathlib import Path

import eagle_p381 as prior
import eagle_routes as routes
import walrus_sheet as sheet
from walrus_sheet import D, require, sha, xy

LAYERS = ("1", "2", "3", "4", "15", "16")
SETUP = "(1+2*3+4*15+16)"
ROOT = "SilentStepStick/SilentStepStick-TMC5160_v"
CASES = {
    ROOT + "13": "994e99b0cbfac8798203a7a0513d52261004a1df7ea7cf6d9100d12faf4c4aee",
    ROOT + "14": "1b9323a78a5189e7aa28d7a4ef39f0a0f9990f0ddded3a8aa2906a2df7f5a6ee",
    ROOT + "15": "2b77b640bc2980eb3ebcd0c318c93abe60a9708f2ba34e8c7a25348f766ade37",
}
TARGET = "VCC_IO"
PDF = {
    ROOT + "13": "b433876922e5bed70b12a1ed10555ef01453f68e14c09b15ec619272c84a695b",
    ROOT + "14": "e36c46e0048a0b0a01698c1df70a200bc9fe9e8332b2326f57f2077d628a7f93",
    ROOT + "15": "071b1fa163317554ee26438e639915a0f86834b8811482010bff01ba50911dab",
}
REFUSAL = "unverified four-arm contact"
blind = prior.blind


def _polygon(signal):
    polys = signal.findall("polygon")
    require(len(polys) == 1, "expected one contour")
    poly = polys[0]
    require(
        poly.get("layer") == "4"
        and poly.get("thermals") == "no"
        and set(poly.attrib) == {"width", "layer", "thermals"}
        and routes._length(poly, "width") > 0
        and 3 <= len(poly) <= 64
        and all(
            e.tag == "vertex" and set(e.attrib) == {"x", "y"} and not len(e)
            for e in poly
        ),
        "unsupported contour",
    )
    points = list(map(xy, poly))
    require(len(set(points)) == len(points), "repeated vertex")
    sides = list(pairwise(points + points[:1]))
    for a, b in combinations(sides, 2):
        if sheet.intersects(a, b):
            shared = set(a) & set(b)
            require(
                len(shared) == 1
                and not any(sheet.contains(a, p) for p in set(b) - shared)
                and not any(sheet.contains(b, p) for p in set(a) - shared),
                "crossing or overlapping perimeter",
            )
    return sides


def _inside(point, sides):
    """Even-odd ray test. A boundary point has no unambiguous interior status."""
    x, y = point
    inside = False
    for a, b in sides:
        require(not sheet.contains((a, b), point), "ambiguous perimeter contact")
        if (a[1] > y) != (b[1] > y):
            left = (x - a[0]) * (b[1] - a[1])
            right = (b[0] - a[0]) * (y - a[1])
            if (left < right) == (b[1] > a[1]):
                inside = not inside
    return inside


def _bore(point):
    return [((a, point), (b, point)) for a, b in pairwise(LAYERS)]


def _tracks(board):
    """Read every signal, with no filtering by the intended net name."""
    settings = board.findall("designrules/param[@name='layerSetup']")
    require(
        len(settings) == 1 and settings[0].get("value") == SETUP,
        "different layer stack",
    )
    lines = []
    vias = set()
    for signal in board.findall("signals/signal"):
        for item in signal:
            if item.tag == "wire":
                layer = item.get("layer")
                a, b = xy(item, "1"), xy(item, "2")
                require(
                    layer in LAYERS
                    and a != b
                    and not len(item)
                    and set(item.attrib) == {"x1", "y1", "x2", "y2", "width", "layer"}
                    and routes._length(item, "width") > 0,
                    "unsupported trace",
                )
                lines.append(((layer, a), (layer, b)))
            elif item.tag == "via":
                pos = xy(item)
                require(
                    item.get("extent") == "1-16"
                    and not len(item)
                    and set(item.attrib) == {"x", "y", "drill", "extent"}
                    and routes._length(item, "drill") > 0
                    and pos not in vias,
                    "unsupported drill",
                )
                vias.add(pos)
            else:
                require(item.tag in {"polygon", "contactref"}, "unknown signal object")
    pads = routes._pads(board)
    bores = [min(pts)[1] for pts, _ in pads.values() if len(pts) == 2]
    require(
        len(bores) == len(set(bores)) and not vias.intersection(bores),
        "coincident through holes",
    )
    return lines, pads, vias, set(bores)


def _connections(graph, pads, targets):
    """Choose the top surface for a through pad in the no-barrel counterfactual."""
    groups = {t: frozenset(routes.component(graph, min(pads[t][0]))) for t in targets}
    pairs = {
        edge
        for edge in combinations(sorted(targets), 2)
        if groups[edge[0]] == groups[edge[1]]
    }
    reached = set().union(*groups.values())
    extra = {pin for pin, (pts, _) in pads.items() if pts & reached} - targets
    return pairs, extra, set(groups.values())


def _contrast(tracks, pads, vias, bores, outline, targets):
    """Positive evidence is limited to paths already present before joining a region."""
    holes = [edge for pt in bores for edge in _bore(pt)]
    barrels = [edge for pt in vias for edge in _bore(pt)]
    graph = routes._graph(tracks + holes + barrels)
    known, foreign, groups = _connections(graph, pads, targets)
    require(not foreign, "foreign contact in explicit graph")
    interior = {q for q in graph if q[0] == "4" and _inside(q[1], outline)}
    # Adversarial comparison only. Never send an assumed region to the solver.
    optimistic = routes._graph(
        tracks + holes + barrels + [(q, "solid") for q in interior]
    )
    joined, extra, _ = _connections(optimistic, pads, targets)
    off = []
    for enabled in (holes, barrels):
        pairs, others, _ = _connections(routes._graph(tracks + enabled), pads, targets)
        require(not others and pairs <= known, "inconsistent cut")
        off.append(len(pairs))
    return known, {
        "terminals": len(targets),
        "components": len(groups),
        "explicit_pairs": len(known),
        "pairs_without_vias": off[0],
        "pairs_without_through_pads": off[1],
        "layer4_interior_nodes": len(interior),
        "component_sizes": sorted(
            sum(min(pads[t][0]) in g for t in targets) for g in groups
        ),
        "target_components_touching_region": sum(bool(g & interior) for g in groups),
        "unsafe_solid_counterexample": {
            "pairs": len(joined),
            "foreign_pads": len(extra),
        },
        "fill_verified": False,
        "drc": False,
    }


def _pcb(board, targets):
    sig = sheet.index(board.findall("signals/signal"))[TARGET]
    require(
        {(c.get("element"), c.get("pad")) for c in sig.findall("contactref")}
        == targets,
        "incorrect board membership",
    )
    outline = _polygon(sig)
    lines, pads, vias, bores = _tracks(board)
    known, result = _contrast(lines, pads, vias, bores, outline, targets)
    wires = Counter(item.get("layer") for item in sig.findall("wire"))
    return known, result | {
        "tracks_by_layer": dict(sorted(wires.items())),
        "target_vias": len(sig.findall("via")),
        "all_vias": len(vias),
        "all_through_pads": len(bores),
        "contour_sides": len(outline),
    }


def _members(snapshot):
    _, _, segments, _ = snapshot
    return [j for j, s in enumerate(segments) if s[0] == TARGET]


def _intersections(snapshot, pads, selected):
    """Allow only existing proper crossings with a separately anchored foreign path."""
    _, wires, segments, points = snapshot
    result = set()
    for j in _members(snapshot):
        ids = segments[j][1]
        for i, k in combinations(ids, 2):
            a, b = wires[i], wires[k]
            if sheet.intersects(a, b):
                shared = set(a) & set(b)
                require(
                    len(shared) == 1
                    and not any(sheet.contains(a, p) for p in set(b) - shared)
                    and not any(sheet.contains(b, p) for p in set(a) - shared),
                    "overlap or interior contact",
                )
        if any(
            sheet.intersects(wires[i], w)
            for i in ids
            for k, w in enumerate(wires)
            if k not in ids
        ):
            segments_hit = blind.supply._existing(
                wires, segments, j, points, pads, set(ids)
            )
            result.update((j == selected, *item) for item in segments_hit)
    return result


def _ends(snapshot, selected, center):
    _, wires, segments, points = snapshot
    name, ids, pins, entries, marks = segment = segments[selected]
    require(
        name == TARGET
        and len(ids) == 7
        and len(marks) == 2
        and len(pins) == 4
        and len(set(pins.values())) == 4
        and center not in points | entries
        and all(center not in wires[i] for i in ids),
        "different damaged branch",
    )
    (fork,) = marks - {center}
    found = list(blind.contacts._approaches(wires, segment, center))
    limit = blind.contacts.LIMIT
    require(
        len(found) == len({i for i, *_ in found}) == 4
        and found == list(sheet.candidates(wires, segment, points, limit)),
        "ambiguous approaches",
    )
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, *_ in found]
    sheet.validate_joint(arms, center, limit, count=4)
    tips = {tip for _, tip in arms}
    degree = Counter(p for i in ids for p in wires[i])
    require(
        degree[fork] == 3
        and sorted(degree.values()) == [1] * 9 + [2, 3]
        and {p for p, n in degree.items() if n == 1}
        == set(pins.values()) | entries | tips
        and len(entries) == 1,
        "different secondary fork",
    )
    groups = sheet.components(wires, ids)
    roles = []
    for i, side, axis, _ in found:
        (group,) = [g for g in groups if i in g]
        nodes = {p for k in group for p in wires[k]}
        require(
            len(nodes & tips) == 1
            and len(nodes) == len(group) + 1
            and abs(wires[i][side][axis] - center[axis]) == D(".4"),
            "dependent or changed lead",
        )
        roles.append(
            "secondary" if fork in nodes else "xref" if entries & nodes else "pin"
        )
    require(
        sorted(roles) == ["pin", "pin", "secondary", "xref"], "different branch roles"
    )
    return roles, prior.previous.duplicate._check_extensions(snapshot, selected, found)


def _xrefs(schematic, snapshot, selected):
    _, wires, segments, points = snapshot
    groups = schematic.findall("sheets/sheet/nets/net/segment")
    members = _members(snapshot)
    require(len(members) in (2, 3), "unsupported segment inventory")
    for j in members:
        _, ids, pins, entries, marks = segments[j]
        label = groups[j].find("label")
        require(
            entries.verified
            and entries == entries.xrefs
            and not entries.supplies
            and len(entries) == entries.label_count == 1
            and not entries & points
            and label.get("size") in {"1.27", "1.4224"}
            and label.get("layer") == "95"
            and label.get("rot", "R0") in ("R0", "R180")
            and not len(label)
            and not label.text
            and set(label.attrib) <= {"x", "y", "size", "layer", "rot", "xref"},
            "unverified xref",
        )
        if j != selected:
            require(
                len(ids) == len(pins) == 1
                and not marks
                and set(wires[ids[0]]) == set(pins.values()) | entries,
                "unverified remote leg",
            )


def _pairs(snapshot, with_labels):
    """Keep per-segment endpoint identities. An xref is a separate assumption."""
    _, wires, segments, _ = snapshot
    mapping = {}
    edges = []
    for j in _members(snapshot):
        _, ids, pins, entries, _ = segments[j]
        mapping.update({k: (j, q) for k, q in pins.items()})
        edges.extend(tuple((j, p) for p in wires[i]) for i in ids)
        if with_labels:
            edges.extend(((j, q), "xref") for q in entries.xrefs)
    graph = routes._graph(edges)
    return {
        (a, b)
        for a, b in combinations(sorted(mapping), 2)
        if mapping[b] in routes.component(graph, mapping[a])
    }


def _filter(tables, known, roles):
    """Reject only a missing positive witness. Silence in the PCB is not a cut."""
    require(
        len(tables) == 16 and len(roles) == 4 and known and known <= tables[-1],
        "inconsistent explicit evidence",
    )
    remaining = [i for i, pairs in enumerate(tables) if known <= pairs]
    uncertain = [
        role
        for i, role in enumerate(roles)
        if any(not (mask & (1 << i)) for mask in remaining)
    ]
    # Count (but do not assert) single missing links which would distinguish
    # the full mask from every other surviving hypothesis.
    separating = (
        sum(
            all(q not in tables[i] for i in remaining if i != 15)
            for q in tables[-1] - known
        )
        if len(remaining) > 1
        else 0
    )
    return {
        "compatible_masks": remaining,
        "unresolved_arms": uncertain,
        "single_additional_pair_witnesses": separating,
    }


def review(damaged, board):
    """Diagnostic only. No intact source, publication or answer digest enters."""
    blind.lands.audit(damaged, board)
    devices, pads, _ = blind.boards._inventory(damaged, board)
    schematic = sheet.ET.fromstring(damaged).find("drawing/schematic")
    pcb = sheet.ET.fromstring(board).find("drawing/board")
    targets = {pin for pin, signal in pads.items() if signal == TARGET}
    require(
        len(targets) in (5, 6)
        and len(prior._libraries(schematic, pcb, devices, targets)) == 1,
        "different terminals",
    )
    known, physical = _pcb(pcb, targets)
    before = sheet.inspect_sheet(damaged, devices, pads)
    proof = before[0]
    require(
        len(proof["faults"]) == 1 and proof["missing"] and not proof["unexpected"],
        "different damage",
    )
    selected = proof["faults"][0]["segment"]
    markers = prior._marks(damaged, selected)
    _xrefs(schematic, before, selected)
    crossings = _intersections(before, pads, selected)
    roles, edits = _ends(before, selected, markers[0])
    require(len(edits) == 4, "wrong subset width")
    try:
        sheet.repair(damaged, devices, pads, blind.contacts.LIMIT)
    except ValueError as exc:
        require(str(exc) == REFUSAL, "changed default refusal")
    else:
        raise ValueError("unexpected default acceptance")
    local, declared, counts = [], [], []
    for mask in range(16):
        subset = {i: e for j, (i, e) in enumerate(edits.items()) if mask & (1 << j)}
        candidate = sheet.patch(damaged, subset)
        snap = sheet.inspect_sheet(candidate, devices, pads)
        require(
            prior._marks(candidate, selected) == markers
            and _intersections(snap, pads, selected) == crossings
            and not snap[0]["unexpected"],
            "altered marks or crossings",
        )
        local.append(_pairs(snap, False))
        declared.append(_pairs(snap, True))
        counts.append(snap[0]["matched_pairs"])
        require(
            counts[-1] - counts[0] == len(declared[-1]) - len(declared[0]),
            "different pair accounting",
        )
    require(
        not snap[0]["missing"]
        and not snap[0]["faults"]
        and declared[-1] == set(combinations(sorted(targets), 2))
        and counts.count(counts[-1]) == 1,
        "different full-net hypothesis",
    )
    require(
        sheet.patch(candidate, blind.branches._inverse(edits)) == damaged,
        "inverse failed",
    )
    return {
        **prior.SCOPE,
        "status": "refused",
        "reason": REFUSAL,
        "board": physical,
        "marker_tokens_preserved": 2,
        "secondary_forks": 1,
        "preserved_crossings": len(crossings),
        "xrefs": len(_members(before)),
        "mask_order": roles,
        "matches_by_mask": counts,
        "explicit_only": _filter(local, known, roles),
        "including_xrefs": _filter(declared, known, roles),
        "all_declared_pairs_masks": [15],
        "conditional_sha256": sha(candidate),
        "inverse": True,
    }


GREEN = (0.0, 0.501960784, 0.0)
WHITE = (1.0, 1.0, 1.0)


def _centres(view, color):
    found = []
    for path in view.curves:
        if path["non_stroking_color"] != color or len(path["path"]) != 6:
            continue
        require(
            path["fill"]
            and path["stroke"]
            and [p[0] for p in path["path"]] == list("mcccch")
            and abs(path["width"] - path["height"]) < 0.001
            and path["width"] > 0,
            "unsupported round path",
        )
        x, y = (path["x0"] + path["x1"]) / 2, (path["y0"] + path["y1"]) / 2
        found.append((x, y))
    return found


def _match(expected, observed, tolerance):
    """Unordered centre comparison, retaining the number of co-located marks."""
    target = Counter(observed)
    used = set()
    errors = []
    for p, count in Counter(expected).items():
        hits = [q for q in target if math.dist(p, q) <= tolerance]
        require(
            len(hits) == 1 and hits[0] not in used and target[hits[0]] == count,
            "ambiguous or missing centre",
        )
        used.add(hits[0])
        errors.append(math.dist(p, hits[0]))
    require(used == target.keys() and errors, "extra or missing path")
    return round(max(errors), 7)


def _schematic_page(page, view):
    # The P3.80 3.0–3.1 pt/mm profile is inapplicable to this drawing frame.
    # Use P3.79's separate ±0.01 scale gate and 0.09 pt wire endpoint limit.
    ref, obs = prior.prior.published._lines(page, view)
    ids = [
        i
        for i, n in enumerate(
            n for n in page.findall("nets/net") for _ in n.findall("segment/wire")
        )
        if n.get("name") == TARGET
    ]
    ctx = [line for i, line in enumerate(ref) if i not in ids]
    rough, _ = prior.previous._fit(ref, obs, 2.044)
    missing, others, _ = prior.prior._hits(prior.prior._project(rough, ctx), obs)
    require(not missing and len(others) == len(ids) > 0, "unstable control set")
    convert, controls = prior.previous._fit(
        ctx, [w for i, w in enumerate(obs) if i not in others], 2.044
    )
    require(controls["matched"] == len(ctx), "different calibration lines")
    lines = prior.prior._project(convert, [ref[i] for i in ids])
    goals = prior.previous._compare(lines, [obs[i] for i in others])
    require(goals["matched"] == len(ids), "different target lines")
    marks = [
        convert(tuple(map(float, xy(q))))
        for q in page.findall("nets/net/segment/junction")
    ]
    green = [(y, -x) for x, y in _centres(view, GREEN)]
    return {
        "control_wires": controls,
        "target_wires": goals,
        "mark_paths": len(marks),
        "distinct_centres": len(set(marks)),
        "max_mark_error_pt": _match(marks, green, 0.12),
    }


def _hole_view(view, vias, bores, mirror):
    """Via ring centres set the transform. Independently check all white openings."""

    def local(q):
        return (-1 if mirror else 1) * float(q[0]), float(q[1])

    green = _centres(view, GREEN)
    white = _centres(view, WHITE)
    require(
        len(green) == len(vias) == len(set(green))
        and len(white) == len(vias) + len(bores),
        "different drill inventory",
    )
    points = list(map(local, vias))
    axes = []
    for d in (0, 1):
        a = [q[d] for q in points]
        b = [q[d] for q in green]
        require(max(a) > min(a), "degenerate via field")
        scale = (max(b) - min(b)) / (max(a) - min(a))
        require(min(abs(scale - 14.17), abs(scale - 16.44)) < 0.01, "wrong drill scale")
        axes.append((scale, min(b) - scale * min(a)))
    require(abs(axes[0][0] - axes[1][0]) < 0.01, "anisotropic drill scale")

    def convert(p):
        return tuple(x * a + b for x, (a, b) in zip(p, axes, strict=True))

    fit = list(map(convert, points))
    return {
        "mirrored": mirror,
        "via_centres": len(vias),
        "through_pad_centres": len(bores),
        "max_via_error_pt": _match(fit, green, 0.09),
        "max_opening_error_pt": _match(
            fit + [convert(local(p)) for p in bores], white, 0.09
        ),
    }


def _publication(folder, name, source, layouts):
    import pdfplumber

    raw = sheet.read(folder / (name.split("/")[-1] + ".pdf"))
    require(sha(raw) == PDF[name], "unfrozen publication")
    with pdfplumber.open(io.BytesIO(raw)) as book:
        pages = book.pages
        require(
            len(pages) == (3 if name.endswith("13") else 4)
            and all(
                p.width == 595 and p.height == 842 and p.rotation == 0 for p in pages
            ),
            "unexpected pages",
        )
        sch = sheet.ET.fromstring(source).find("drawing/schematic/sheets/sheet")
        controls = _schematic_page(sch, pages[0])
        views = [
            _hole_view(view, *layouts[name], view is pages[-1]) for view in pages[1:]
        ]
        for other, points in layouts.items():
            if other == name:
                continue
            try:
                _hole_view(pages[-2], *points, False)
            except ValueError:
                continue
            raise ValueError("another board revision fits")
        return {
            "same_publisher": True,
            "schematic": controls,
            "board_views": views,
            "other_boards_rejected": len(layouts) - 1,
            "inner_fill_verified": False,
        }


def measure(holdout, pdf=None):
    first = sheet.read(holdout / "first/audit.json").replace(b"\r\n", b"\n")
    require(sha(first) == prior.FIRST369, "different first audit")
    rows, layouts, sources, shapes = {}, {}, {}, set()
    for name, digest in CASES.items():
        source, board = prior._frozen(holdout, prior.eagle_p369.P369, name)
        shapes.add(prior._shapes(source, board)[0][TARGET])
        damaged = sheet.patch(source, prior._injury(source, board, TARGET))
        require(sha(damaged) == digest, "different controlled damage")
        report = review(damaged, board)
        require(
            report["conditional_sha256"] == sha(source),
            "different conditional restoration",
        )
        rows[name] = report | {
            "damage_sha256": digest,
            "source_exact_under_hypothesis": True,
        }
        sources[name] = source
        layouts[name] = _tracks(sheet.ET.fromstring(board).find("drawing/board"))[2:]
    require(len(shapes) == len(CASES), "repeated layout")
    if pdf is not None:
        for name, row in rows.items():
            row["publication"] = _publication(pdf, name, sources[name], layouts)
    return {
        **prior.SCOPE,
        "layouts": len(shapes),
        "publication_check": pdf is not None,
        "results": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("holdout", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--pdf", type=Path, help="optional folder with the three locked releases"
    )
    args = parser.parse_args()
    require(not args.output.exists(), "output already exists")
    summary = measure(args.holdout, args.pdf)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "branches.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps({key: value for key, value in summary.items() if key != "results"})
    )
