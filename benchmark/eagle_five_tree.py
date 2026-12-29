"""Offline post-reveal review of one four-arm gap and a marked secondary tee.

simulate receives only a damaged, single-sheet EAGLE XML and its paired PCB.
Its candidate stays in memory. Only grade can compare it with an intact
reference and the original four edits. Neither function grants write access.
The board witness uses explicit trace endpoints. It does not model pours,
manufacturing tolerances, or prove electrical continuity.
"""

from collections import Counter
from contextlib import contextmanager
from decimal import Context, localcontext

import eagle_branches as branches
import eagle_four_arm as crosses
import eagle_holdout as boards
import eagle_lands as lands
import eagle_multi as multi
import eagle_p377 as four
import eagle_power_contacts as xml
import eagle_routes as routes
import walrus_sheet as sheet
from walrus_sheet import require

_SCOPE = {
    "review_only": True,
    "write_authorized": False,
    "projection_authorized": False,
    "engineering_verified": False,
    "electrical_verified": False,
}
_FIELDS = {
    "wire": {"x1", "y1", "x2", "y2", "width", "layer"},
    "junction": {"x", "y"},
    "pinref": {"part", "gate", "pin"},
}
_NUMBERS = {
    "x",
    "y",
    "x1",
    "y1",
    "x2",
    "y2",
    "dx",
    "dy",
    "width",
    "diameter",
    "drill",
    "roundness",
}


def _document(raw, kind):
    require(type(raw) is bytes and 0 < len(raw) < 2**21, "expected bounded XML bytes")
    doc = xml._document(raw, kind)
    containers = (
        (
            "parts",
            "sheets",
            "sheets/sheet",
            "sheets/sheet/nets",
            "sheets/sheet/instances",
        )
        if kind == "schematic"
        else ("elements", "signals")
    )
    require(
        all(len(doc.findall(tag)) == 1 for tag in ("libraries", *containers)),
        "ambiguous document",
    )
    for node in doc.iter():
        if node.tag in {
            "wire",
            "instance",
            "pin",
            "junction",
            "via",
            "pad",
            "smd",
            "label",
            "element",
        }:
            require(
                all(
                    xml._NUMBER.fullmatch(node.attrib[k])
                    for k in _NUMBERS & node.attrib.keys()
                ),
                "unsupported numeric form",
            )
    return doc


def _inputs(damaged, board):
    sch = _document(damaged, "schematic")
    pcb = _document(board, "board")
    page = sch.find("sheets/sheet")
    require(
        not page.findall("busses/bus")
        and all(n.tag == "net" for n in page.find("nets"))
        and all(n.tag == "segment" for n in page.findall("nets/net/*")),
        "unsupported net contents",
    )
    require(
        all(n.tag == "signal" for n in pcb.find("signals"))
        and all(n.tag == "element" for n in pcb.find("elements"))
        and not any(
            (item.text or "").strip() for item in pcb.findall("signals/signal/*")
        ),
        "unsupported board contents",
    )
    segs = page.findall("nets/net/segment")
    require(
        0 < len(segs) <= 512 and len(segs) == len(list(sch.iter("segment"))),
        "invalid segment inventory",
    )
    # Cap repeated graph and subset work independently of the XML byte limit.
    rows = page.findall("nets/net/segment/wire")
    largest_package = max(
        (sum(x.tag in {"pad", "smd"} for x in pkg) for pkg in pcb.iter("package")),
        default=0,
    )
    largest_symbol = max((len(x.findall("pin")) for x in sch.iter("symbol")), default=0)
    require(
        4 <= len(rows) <= 1024
        and max(len(g.findall("wire")) for g in segs) <= 128
        and len(pcb.findall("elements/element")) * largest_package <= 8192
        and len(page.findall("instances/instance")) * largest_symbol <= 8192
        and len(page.findall("nets/net/segment/pinref")) <= 512
        and len(pcb.findall("signals/signal/contactref")) <= 512
        and len(pcb.findall("signals/signal/*")) <= 4096,
        "input complexity",
    )
    require(
        [x for x in sch.iter("wire") if x.get("layer") == "91"] == rows,
        "misplaced conductor",
    )
    for x in page.findall("nets/net/segment/*"):
        if x.tag in _FIELDS:
            require(
                x.attrib.keys() == _FIELDS[x.tag] and not len(x) and not x.text,
                "unsupported schematic object",
            )
        if x.tag == "wire":
            require(
                x.get("layer") == "91"
                and 0 < sheet.D(x.get("width")) <= sheet.D("0.1524"),
                "unsupported wire",
            )
    mapping = lands.audit(damaged, board)
    devices, pads, _ = boards._inventory(damaged, board)
    require(
        not any(
            boards.compare_prediction(boards.predict(damaged), devices, pads).values()
        ),
        "inventory mismatch",
    )
    return sch, pcb, mapping, devices, pads


def _tree(snapshot, selected, at, center, tips):
    _, lines, segs, _ = snapshot
    net, ids, pins, _, marks = seg = segs[selected]
    degree, groups = branches._forest(lines, seg, at, tips=tips, center=center)
    require(len(marks) == 2 and center in marks, "missing junction")
    (tee,) = marks - {center}
    require(
        degree[tee] == 3 and all(degree[p] == 1 for p in set(pins.values()) | tips),
        "unverified tee or leaf",
    )
    require(degree[center] == (0 if tips else 4), "center degree")
    sizes = []
    for group in groups:
        points = {p for i in group for p in lines[i]}
        require(len(points & tips) == int(bool(tips)), "non-independent paths")
        sizes.append(len(points & set(pins.values())))
    require(
        sorted(sizes) == ([1, 1, 1, 2] if tips else [5]),
        "unsupported terminal partition",
    )
    for j, other in enumerate(segs):
        if j == selected:
            continue
        require(other[0] != net, "additional segment on network")
        for i in ids:
            require(
                not any(sheet.intersects(lines[i], lines[k]) for k in other[1]),
                "foreign line",
            )
            require(
                not any(sheet.contains(lines[i], p) for p in other[3] | other[4]),
                "foreign marker",
            )


def _lands(doc, refs, devices, terminals):
    libraries = sheet.library_index(doc)
    parts = sheet.index(doc.findall(refs))
    shapes = {}
    for owner, pad in terminals:
        lib = sheet.resolve_library(libraries, parts[owner])
        package = sheet.index(lib.findall("packages/package"))[
            devices[owner]["Package"]
        ]
        land = sheet.index([x for x in package if x.tag in ("pad", "smd")])[pad]
        require(not len(land) and not land.text, "unsupported pad payload")
        if land.tag == "pad":
            require(
                land.attrib.keys()
                <= {"name", "x", "y", "drill", "diameter", "shape", "rot"}
                and land.get("shape", "round") in {"round", "square", "octagon"}
                and sheet.D(land.get("drill", "0")) > 0
                and (
                    "diameter" not in land.attrib
                    or sheet.D(land.get("diameter")) > sheet.D(land.get("drill"))
                ),
                "unsupported through pad",
            )
        else:
            require(
                land.attrib.keys()
                <= {"name", "x", "y", "dx", "dy", "layer", "rot", "roundness"}
                and 0 <= sheet.D(land.get("roundness", "0")) <= 100,
                "unsupported surface pad",
            )
        shapes[owner, pad] = land.tag, land.attrib
    return shapes


def _route(sch, pcb, devices, net, terminals):
    """Find the five placed lands without using the signal name as an edge."""
    require(
        _lands(sch, "parts/part", devices, terminals)
        == _lands(pcb, "elements/element", devices, terminals),
        "different copper geometry",
    )
    edges, skipped = routes._routes(pcb)
    require(not skipped, "airwires")
    graph = routes._graph(edges)
    placed = routes._pads(pcb)
    require(len(placed) <= 2048, "too many placed pads")
    active = [placed[p][0] & graph.keys() for p in terminals]
    require(all(len(hits) == 1 for hits in active), "missing or ambiguous endpoint")
    nodes = set().union(*active)
    require(len(nodes) == 5, "coincident endpoints")
    start = min(nodes)
    reached = routes.component(graph, start)
    require(
        nodes <= reached
        and {key for key, (points, _) in placed.items() if points & reached}
        == terminals,
        "incomplete or foreign route",
    )
    routed = [e for e in edges if e[0] in reached]
    require(
        len(routed) <= 64
        and len(reached) == len(routed) + 1
        and all(x.tag == "wire" for _, _, x, _, _ in routed),
        "expected a trace tree",
    )
    signal = sheet.index(pcb.findall("signals/signal"))[net]
    refs = signal.findall("contactref")
    require(
        len(refs) == 5
        and all(c.attrib.keys() == {"element", "pad"} for c in refs)
        and {(c.get("element"), c.get("pad")) for c in refs} == terminals
        and {q for _, _, _, q, _ in routed} == {signal}
        and {x for _, _, x, _, _ in routed}
        == {x for x in signal if x.tag != "contactref"},
        "unverified signal, pour or island",
    )
    routes._screen(routed, edges, placed, terminals, crossings=0)
    for i in range(len(routed)):
        cut = routes._graph(routed[:i] + routed[i + 1 :])
        require(not nodes <= routes.component(cut, start), "nonessential edge")
    return {
        "terminals": len(nodes),
        "trace_edges": len(routed),
        "edge_cuts": len(routed),
        "unmodeled_signal_polygons": len(pcb.findall("signals/signal/polygon")),
    }


def _simulate(damaged, board):
    sch, pcb, audit, devices, pads = _inputs(damaged, board)
    snapshot = sheet.inspect_sheet(damaged, devices, pads)
    proof, _, segments, _ = snapshot
    require(
        len(proof["faults"]) == 1
        and len(proof["missing"]) == 9
        and not proof["unexpected"],
        "expected one fault and nine missing pairs",
    )
    selected = proof["faults"][0]["segment"]
    name, _, pins, entries, marks = segments[selected]
    require(
        not entries
        and not entries.label_count
        and not entries.supplies
        and len(marks) == 2
        and len(pins) == len({p[0] for p in pins}) == 5
        and {p for p, n in pads.items() if n == name} == pins.keys(),
        "unverified five-device network",
    )
    locations, _, _ = sheet.ports(sch, sch.find("sheets/sheet"), devices)
    at = Counter(locations.values())
    center, tips, edits = four._approaches(snapshot, selected)
    _tree(snapshot, selected, at, center, tips)
    route = _route(sch, pcb, devices, name, set(pins))
    subsets = four._subsets(damaged, devices, pads, edits)
    require(
        len(subsets["matched_pairs"]) == 16
        and subsets["complete"] == subsets["fault_free"] == [15],
        "ambiguous or incomplete four-edge solution",
    )
    fixed = sheet.patch(damaged, edits)
    after = sheet.inspect_sheet(fixed, devices, pads)
    require(
        not any(after[0][key] for key in ("faults", "missing", "unexpected"))
        and lands.audit(fixed, board) == audit,
        "incomplete recovery",
    )
    _tree(after, selected, at, center, set())
    require(sheet.patch(fixed, branches._inverse(edits)) == damaged, "inverse mismatch")
    return (
        fixed,
        edits,
        {
            **_SCOPE,
            "status": "candidate",
            "secondary_junctions": 1,
            "missing_pairs": len(proof["missing"]),
            "subsets_tested": len(subsets["matched_pairs"]),
            "complete_masks": subsets["complete"],
            "route": route,
        },
    )


@contextmanager
def _validation():
    # Keep endpoint, distance and orientation tests independent of caller precision.
    try:
        with localcontext(Context(prec=96)):
            yield
    except (
        sheet.ET.ParseError,
        LookupError,
        ArithmeticError,
        TypeError,
        AttributeError,
        UnicodeError,
    ) as exc:
        raise ValueError("invalid XML, geometry or mapping") from exc


def simulate(damaged: bytes, board: bytes) -> tuple[bytes, dict, dict]:
    """Return in-memory XML, four edits and counts. Raise ValueError on refusal."""
    with _validation():
        return _simulate(damaged, board)


def _trial(damaged, board, original, injection):
    """Only intact admitted schematics and the original injection protocol."""
    require(
        type(damaged) is bytes
        and type(injection) is dict
        and len(injection) == 4
        and all(
            type(i) is int
            and type(e) is tuple
            and len(e) == 3
            and e[0] in ("x1", "x2", "y1", "y2")
            and all(type(v) is str and xml._NUMBER.fullmatch(v) for v in e[1:])
            and e[1] != e[2]
            for i, e in injection.items()
        ),
        "invalid trial",
    )
    _, _, _, devices, pads = _inputs(original, board)
    snapshot = sheet.inspect_sheet(original, devices, pads)
    options = multi._shortfalls(original, devices, pads)
    require(
        any(
            multi._injection([{"arms": arms}], options) == injection
            for _, arms in crosses.bare_crosses(snapshot)
        ),
        "expected a natural four-arm trial",
    )
    require(sheet.patch(original, injection) == damaged, "trial mismatch")


def grade(damaged: bytes, board: bytes, original: bytes, injection: dict) -> dict:
    """Grade a registered natural four-arm shortfall after reveal.

    The injection maps wire ordinals to (field, original, damaged) tuples.
    A wrong answer or an invalid trial is an error, never a measured refusal.
    """
    with _validation():
        _trial(damaged, board, original, injection)
    try:
        fixed, edits, stats = simulate(damaged, board)
    except ValueError:
        return {**_SCOPE, "post_reveal": True, "status": "refused"}
    if (
        fixed != original
        or edits != branches._inverse(injection)
        or sheet.patch(fixed, injection) != damaged
    ):
        raise AssertionError("incorrect recovery or rollback")
    return {
        **stats,
        "post_reveal": True,
        "status": "recovered",
        "edits": len(edits),
        "exact_inverse": True,
    }
