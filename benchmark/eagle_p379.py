"""Post-reveal, read-only Wattuino comparison of three representations.

Only the damaged sheet and paired layout enter the coordinate hypothesis.
PDF paths are a same-publisher cross-check, never a second design authority.
No marker is chosen or removed. No edited bytes or instructions are returned.
"""

import argparse
import io
import json
from collections import Counter
from itertools import combinations
from math import comb, dist
from pathlib import Path

import eagle_blind as blind
import eagle_duplicates as duplicate
import eagle_routes as routes
import walrus_sheet as sheet
from walrus_sheet import D, require, sha, xy

boards, contacts = blind.boards, blind.contacts
RECEIPTS = "5a09cb2178580d91fa7136f45b14c1878ec91541dd184aee6295c86704a04b43"
CASES = {
    "Wattuino/Wattuino-Nanite841_v10": (
        "1025063239ebd7a675dc5236bd8c9ed13bc93b52323b1eab678fab5ca848dc2a",
        "db23f7683ada3a9e8bee321dbcabe38db0d8a6cc5dc4355cf97f3ca9933d811f",
    ),
    "Wattuino/Wattuino-Nanite841_v11": (
        "1d8ae3e9a5791483d5a4b2177e914d9f15520e0d82d9d376af9d9fbe0a8cf24c",
        "6960306ddcc3bd21bc7c3262fdd3361deb1b0a68e68fb491c927cf642c2f8af9",
    ),
}
TOL = 0.09  # PDF points, including plot quantization. Identical on both pages.


def _markers(raw, page, selected, center):
    """Count XML elements, not unique points. Preserve their positions and spelling."""
    marks = page.findall("nets/net/segment/junction")
    tags = duplicate.JUNCTION.findall(raw)
    require(
        len(tags) == len(marks)
        and all(
            set(m.attrib) == {"x", "y"}
            and not len(m)
            and not m.text
            and sheet.ET.fromstring(t).attrib == m.attrib
            for m, t in zip(marks, tags, strict=True)
        ),
        "unknown marker semantics",
    )
    own = page.findall("nets/net/segment")[selected]
    counts = Counter(map(xy, marks))
    positions = [i for i, e in enumerate(own) if e.tag == "junction"]
    tokens = [t for m, t in zip(marks, tags, strict=True) if xy(m) == center]
    require(
        {p: n for p, n in counts.items() if n > 1} == {center: 2}
        and len(positions) == 2
        and all(xy(own[i]) == center for i in positions)
        and [m.tag for m in own[positions[0] + 1 : positions[1]]] == ["pinref", "wire"]
        and tokens[0] == tokens[1],
        "different separated marks",
    )
    return positions, tags


def _direct(snapshot, selected):
    _, wires, segments, points = snapshot
    name, ids, pins, ports, marks = segment = segments[selected]
    require(
        len(ids)
        == len(pins)
        == len(set(pins.values()))
        == len({p[0] for p in pins})
        == 4
        and not ports
        and not ports.label_count
        and not ports.peers
        and ports.verified
        and ports.distinct_pins
        and len(marks) == 1
        and sum(s[0] == name for s in segments) == 1,
        "expected four direct terminals",
    )
    # Derive the intersection from the four axes independently of the marks.
    axes = [[a[d] for i in ids for a, b in [wires[i]] if a[d] == b[d]] for d in (0, 1)]
    require(all(len(v) == 2 and v[0] == v[1] for v in axes), "conflicting axes")
    center = tuple(v[0] for v in axes)
    found = list(contacts._approaches(wires, segment, center))
    require(
        marks == {center}
        and center not in points
        and len(found) == 4
        and {i for i, *_ in found} == set(ids)
        and found == list(sheet.candidates(wires, segment, points, contacts.LIMIT)),
        "ambiguous approaches",
    )
    arms = [(wires[i][1 - side], wires[i][side]) for i, side, *_ in found]
    sheet.validate_joint(arms, center, contacts.LIMIT, count=4)
    require(
        {a for a, _ in arms} == set(pins.values())
        and all(
            sum(abs(x - y) for x, y in zip(b, center, strict=True)) == D(".4")
            for _, b in arms
        ),
        "different terminal or shortfall",
    )
    return center, duplicate._check_extensions(snapshot, selected, found)


def _top(root):
    """Top endpoint edges plus conservative obstacles. Vias never join nodes."""
    edges, undersized = [], 0
    for net in root.findall("signals/signal"):
        for item in net:
            if item.tag == "wire":
                layer = item.get("layer")
                require(
                    layer in routes.LAYERS
                    and not len(item)
                    and item.attrib.keys()
                    <= {"x1", "y1", "x2", "y2", "layer", "width", "curve"}
                    and item.get("curve") in (None, "90", "-90"),
                    "unsupported copper",
                )
                if layer != "1":
                    continue
                a, b = xy(item, "1"), xy(item, "2")
                require(a != b, "zero length")
                radius = routes._length(item, "width") / 2
                if item.get("curve"):
                    # Quarter-circle sagitta/chord = (sqrt(2)-1)/2 < .208.
                    radius += (
                        D(".208")
                        * sum((x - y) ** 2 for x, y in zip(a, b, strict=True)).sqrt()
                    )
                    item = sheet.ET.Element("arc_envelope")
                edges.append((("1", a), ("1", b), item, net, radius))
            elif item.tag == "via":
                require(item.get("extent") == "1-16", "unsupported via")
                drill = routes._length(item, "drill")
                outer = (
                    routes._length(item, "diameter")
                    if "diameter" in item.attrib
                    else drill
                )
                undersized += outer < drill
                edges.append(
                    (
                        ("1", xy(item)),
                        ("16", xy(item)),
                        item,
                        net,
                        max(drill, outer) / 2,
                    )
                )
            else:
                require(item.tag in ("contactref", "polygon"), "unknown route")
    return edges, undersized


def _lands(root, path, devices, terminals):
    libs = sheet.library_index(root)
    owners = sheet.index(root.findall(path))
    result = {}
    for owner, pad in terminals:
        lib = sheet.resolve_library(libs, owners[owner])
        package = sheet.index(lib.findall("packages/package"))[
            devices[owner]["Package"]
        ]
        node = sheet.index([x for x in package if x.tag in ("smd", "pad")])[pad]
        require(
            node.tag == "smd"
            and not len(node)
            and not node.text
            and node.get("layer") == "1"
            and node.attrib.keys()
            <= {"name", "x", "y", "dx", "dy", "layer", "rot", "roundness"}
            and 0 <= D(node.get("roundness", "0")) <= 100,
            "unsupported land",
        )
        result[owner, pad] = node.attrib
    return result


def _board(root, name, terminals):
    edges, undersized = _top(root)
    pads = routes._pads(root)
    nodes = set().union(*(pads[t][0] for t in terminals))
    require(
        len(nodes) == len(terminals) == 4 and all(layer == "1" for layer, _ in nodes),
        "four top lands required",
    )
    # Do not consult the signal name until the endpoint component is known.
    straight = [e for e in edges if e[2].tag == "wire"]
    graph = routes._graph(straight)
    component = routes.component(graph, min(nodes))
    path = [e for e in straight if e[0] in component]
    require(
        nodes <= component
        and len(path) + 1 == len(component)
        and {k for k, (where, _) in pads.items() if where & component} == terminals
        and sorted(len(graph[n]) for n in nodes) == [1, 1, 1, 2]
        and sorted(len(graph[n]) for n in component - nodes)
        == [2] * (len(path) - 4) + [3],
        "unverified endpoint tree",
    )
    net = sheet.index(root.findall("signals/signal"))[name]
    require(
        all(e[3] is net and e[4] == D(".1016") for e in path)
        and set(net) == {e[2] for e in path} | set(net.findall("contactref"))
        and len(net.findall("contactref")) == 4
        and {(c.get("element"), c.get("pad")) for c in net.findall("contactref")}
        == terminals,
        "different target route",
    )
    routes._screen(path, edges, pads, terminals, crossings=0)
    cuts = []
    for i in range(len(path)):
        reduced = routes._graph(path[:i] + path[i + 1 :])
        cuts.append(
            sum(b in routes.component(reduced, a) for a, b in combinations(nodes, 2))
        )
    require(max(cuts) < 6, "redundant graph edge")
    return {
        "top_straight_edges": len(path),
        "connected_pairs": 6,
        "pairs_after_single_graph_cut": sorted(cuts),
        "foreign_vias_below_drill": undersized,
        "pours_used": False,
        "drc": False,
    }


def review(damaged, board):
    """No clean drawing, release PDF, expected endpoint or source digest input."""
    mapping = blind.lands.audit(damaged, board)
    devices, pads, _ = boards._inventory(damaged, board)
    require(
        not any(
            boards.compare_prediction(boards.predict(damaged), devices, pads).values()
        ),
        "inventory disagreement",
    )
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    before, wires, segments, points = snapshot
    require(
        len(before["faults"]) == 1
        and len(before["missing"]) == 6
        and not before["unexpected"],
        "different damage",
    )
    selected = before["faults"][0]["segment"]
    name, ids, pins, *_ = segments[selected]
    sch = sheet.ET.fromstring(damaged).find("drawing/schematic")
    page = sch.find("sheets/sheet")
    require(
        b"<!--" not in damaged
        and all(
            w.get("width") == "0.1524"
            and w.get("layer") == "91"
            and set(w.attrib) == {"x1", "x2", "y1", "y2", "width", "layer"}
            for w in page.findall("nets/net/segment/wire")
        ),
        "unexpected wires",
    )
    center, edits = _direct(snapshot, selected)
    markers = _markers(damaged, page, selected, center)
    counts = Counter(sheet.ports(sch, page, devices)[0].values())
    require(
        all(counts[p] == 1 for p in pins.values())
        and set(pins) == {k for k, n in pads.items() if n == name},
        "ambiguous terminals",
    )
    root = sheet.ET.fromstring(board).find("drawing/board")
    require(
        _lands(root, "elements/element", devices, pins)
        == _lands(sch, "parts/part", devices, pins),
        "different terminal geometry",
    )
    physical = _board(root, name, set(pins))
    existing = blind.supply._existing(wires, segments, selected, points, pads, set(ids))
    require(
        len(existing) == len({a for a, *_ in existing}) == 2
        and len({n for _, _, n, _ in existing}) == 1,
        "different crossings",
    )
    subsets = blind.dual._subsets(damaged, devices, pads, edits)
    require(
        subsets["complete"] == subsets["fault_free"] == [15]
        and subsets["matched_pairs"]
        == [before["matched_pairs"] + comb(m.bit_count(), 2) for m in range(16)],
        "different subset profile",
    )
    candidate = sheet.patch(damaged, edits)
    after, new, restored, pts = sheet.inspect_sheet(candidate, devices, pads)
    require(
        _markers(
            candidate,
            sheet.ET.fromstring(candidate).find("drawing/schematic/sheets/sheet"),
            selected,
            center,
        )
        == markers
        and blind.supply._existing(new, restored, selected, pts, pads, set(ids))
        == existing
        and blind.lands.audit(candidate, board) == mapping
        and sheet.patch(candidate, blind.branches._inverse(edits)) == damaged,
        "non-reversible hypothesis",
    )
    return {
        **duplicate.SCOPE,
        "status": "refused",
        "post_reveal": True,
        "reason": "ambiguous junction marks",
        "preserved_markers": 2,
        "direct_terminals": 4,
        "preserved_crossings": len(existing),
        "board": physical,
        "subsets": subsets,
        "matched_before": before["matched_pairs"],
        "conditional_pairs": after["matched_pairs"],
        "coordinate_hypothesis_sha256": sha(candidate),
        "inverse": True,
    }


def _error(line, other):
    return min(
        max(dist(a, b) for a, b in zip(line, w, strict=True))
        for w in (other, other[::-1])
    )


def _compare(lines, observed):
    used = set()
    errors = []
    for line in lines:
        distances = [_error(line, w) for w in observed]
        matches = [i for i, v in enumerate(distances) if v <= TOL]
        require(
            distances and len(matches) <= 1 and not used.intersection(matches),
            "ambiguous vector",
        )
        used.update(matches)
        errors.append(min(distances))
    return {
        "total": len(errors),
        "matched": len(used),
        "max_error_pt": round(max(errors), 6),
    }


def _fit(lines, observed, scale):
    """Register only controls, without relying on a PDF drawing order."""
    require(len(lines) == len(observed) > 1, "missing controls")

    def extent(seq, d):
        data = [p[d] for w in seq for p in w]
        return min(data), max(data)

    axes = []
    for d in (0, 1):
        a, b = extent(lines, d)
        c, e = extent(observed, d)
        require(b > a and abs((e - c) / (b - a) - scale) < 0.01, "unexpected scale")
        axes.append((a, c, (e - c) / (b - a)))

    def project(point):
        return tuple(c + (v - a) * s for v, (a, c, s) in zip(point, axes, strict=True))

    result = _compare([tuple(map(project, w)) for w in lines], observed)
    return project, result


def _circle(e):
    """Check the four cubic arcs, including their control points, in page space."""
    path = e["path"]
    require(
        e["stroke"]
        and e["fill"]
        and e["linewidth"] == 0
        and e["stroking_color"] == e["non_stroking_color"]
        and [p[0] for p in path] == list("mcccch"),
        "different dot",
    )
    x, y = path[0][1]
    r = 1.56
    x -= r
    a, b = r, 0
    k = 0.55228475
    for _, p, q, t in path[1:5]:
        require(
            dist(p, (x + a - k * b, y + b + k * a)) < 0.001
            and dist(q, (x - b + k * a, y + a + k * b)) < 0.001
            and dist(t, (x - b, y + a)) < 0.001,
            "different circle",
        )
        a, b = -b, a
    return x, 842 - y


def _vectors(page, color):
    for line in page.lines:
        if line["stroking_color"] == color:
            require(line["stroke"] and len(line["pts"]) == 2, "different line")
            yield line["linewidth"], tuple((x, 842 - y) for x, y in line["pts"])


def _schematic(page, wires, ids, center):
    green = (0.0, 0.501960784, 0.0)
    dots = Counter(_circle(e) for e in page.curves if e["non_stroking_color"] == green)
    repeated = [v for v, n in dots.items() if n > 1]
    require(len(repeated) == 1 and dots[repeated[0]] == 2, "different printed marks")
    dot = repeated[0]
    targets, controls = [], []
    for width, line in _vectors(page, green):
        require(abs(width - 0.48) < 0.001, "different stroke")
        (targets if min(dist(p, dot) for p in line) <= TOL else controls).append(line)

    def local(p):
        return -float(p[1]), float(p[0])

    ctx = [tuple(map(local, w)) for i, w in enumerate(wires) if i not in ids]
    project, result = _fit(ctx, controls, 3.04)
    pivot = project(local(center))
    require(
        len(targets) == 4
        and result["matched"] == len(ctx)
        and dist(dot, pivot) <= TOL
        and len(set.intersection(*(set(w) for w in targets))) == 1,
        "registration failed",
    )
    full, short, margin = [], [], []
    for i in ids:
        tip, far = sorted(
            (project(local(p)) for p in wires[i]), key=lambda p: dist(p, pivot)
        )
        full.append((pivot, far))
        short.append((tip, far))
        margin.append(1.56 - dist(tip, dot) - 0.24)
    aligned = _compare(full, targets)
    missing = min(_error(w, t) for w in short for t in targets)
    require(aligned["matched"] == 4 and missing > 1, "unconfirmed centre traces")
    return {
        "controls": result,
        "full_arms": aligned,
        "short_min_error_pt": round(missing, 6),
        "dot_error_pt": round(dist(dot, pivot), 6),
        "coincident_filled_paths": 2,
        "estimated_tips_inside_ink": sum(v > 0 for v in margin),
    }


def _copper(page, root, name):
    red = list(_vectors(page, (0.502, 0.0, 0.0)))

    def line(item):
        return tuple(tuple(map(float, xy(item, s))) for s in ("1", "2"))

    controls = [
        line(e)
        for e in root.findall("signals/signal/wire")
        if e.get("layer") == "1" and D(e.get("width")) > D(".24")
    ]
    project, result = _fit(controls, [w for width, w in red if width > 2.8], 11.33)
    net = sheet.index(root.findall("signals/signal"))[name]
    traces = [tuple(map(project, line(e))) for e in net.findall("wire")]
    matches = _compare(traces, [w for width, w in red if abs(width - 2.34) < 0.001])
    return {
        "controls": result,
        "target": matches,
        "consistent": all(v["matched"] == v["total"] for v in (matches, result)),
    }


def _publication(damaged, board, pdf, digest):
    require(
        sha(pdf) == digest and digest in {p for _, p in CASES.values()},
        "different publication",
    )
    import pdfplumber

    devices, pads, _ = boards._inventory(damaged, board)
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    before, wires, segments, _ = snapshot
    selected = before["faults"][0]["segment"]
    name, ids, *_ = segments[selected]
    center, _ = _direct(snapshot, selected)
    root = sheet.ET.fromstring(board).find("drawing/board")
    with pdfplumber.open(io.BytesIO(pdf)) as book:
        require(
            len(book.pages) == 2
            and all(
                p.height == 842 and p.width == 595 and not p.rotation
                for p in book.pages
            ),
            "unexpected pages",
        )
        return {
            "same_publisher": True,
            "pdf_sha256": digest,
            "schematic": _schematic(book.pages[0], wires, ids, center),
            "copper": _copper(book.pages[1], root, name),
        }


def measure(folder):
    for key in blind.FIRST:
        blind._verify(folder / "first", key)
    views = folder / "other-views"
    receipts = sheet.read(views / "receipts.json")
    require(sha(receipts) == RECEIPTS, "different receipts")
    rows = {}
    for key, source, board in boards._frozen_inputs(
        folder / "public", {k: blind.P378[k] for k in CASES}
    ):
        digest, publication = CASES[key]
        require(json.loads(receipts)[key] == publication, "different view")
        devices, pads, _ = boards._inventory(source, board)
        snapshot = sheet.inspect_sheet(source, devices, pads)
        ((_, arms),) = contacts.crosses.bare_crosses(snapshot)
        options = contacts.multi._shortfalls(source, devices, pads)
        damaged = sheet.patch(
            source, contacts.multi._injection([{"arms": arms}], options)
        )
        require(sha(damaged) == digest, "different mutation")
        row = review(damaged, board)
        require(
            row["coordinate_hypothesis_sha256"] == sha(source),
            "different conditional result",
        )
        row.update(
            damage_sha256=digest,
            source_exact_under_hypothesis=True,
            publication=_publication(
                damaged, board, sheet.read(views / (key + ".pdf")), publication
            ),
        )
        rows[key] = row
    require(rows.keys() == CASES.keys(), "missing cases")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("holdout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    results = measure(args.holdout)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "views.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print("2 conditional coordinate matches, 2 marker refusals")
