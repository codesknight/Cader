"""Describe one unresolved EAGLE airwire outside a proposed signal.

The unrouted link is never added to the graph. Only a detached trace and
a separate terminal tree on the same foreign net are admissible. The
observation leaves the board unresolved even when all centres are in a pad.
"""

from collections import Counter

import eagle_five_tree as tree
import eagle_routes as routes
import walrus_sheet as sheet
from walrus_sheet import require


def _stub(edges, graph, signal, start, end, placed, terminal, keys):
    main = routes.component(graph, start)
    detached = routes.component(graph, end)
    main_edges = [e for e in edges if e[0] in main]
    rest = [e for e in edges if e[0] in detached]
    require(
        main.isdisjoint(detached)
        and len(detached) == 2
        and len(rest) == 1
        and len(main_edges) + 1 == len(main)
        and all(e[3] is signal for e in main_edges + rest)
        and {e[2] for e in main_edges + rest}
        == {x for x in signal if x.tag in ("wire", "via") and x.get("layer") != "19"},
        "foreign route membership",
    )
    require(
        {k for k, (p, _) in placed.items() if p & main} == keys
        and all(len(placed[k][0] & main) == 1 for k in keys)
        and not any(p & detached for p, _ in placed.values()),
        "incomplete terminal tree",
    )
    a, b, stub, _, _ = rest[0]
    require(
        stub.tag == "wire"
        and a[0] == b[0] == start[0] == end[0]
        and end in (a, b)
        and start in placed[terminal][0],
        "unresolved stub",
    )
    return [a[1], b[1]]


def observe(sch, pcb, devices, pads, edges, placed, target):
    gaps = [
        (s, w)
        for s in pcb.findall("signals/signal")
        for w in s.findall("wire")
        if w.get("layer") == "19"
    ]
    require(len(gaps) == 1, "different unresolved inventory")
    signal, wire = gaps[0]
    require(
        signal is not target
        and not signal.findall("polygon")
        and set(wire.attrib) == {"x1", "y1", "x2", "y2", "layer", "width", "extent"}
        and not len(wire)
        and wire.get("extent") == "1-1"
        and wire.get("width") == "0",
        "unusable airwire",
    )
    span = sheet.xy(wire, "1"), sheet.xy(wire, "2")
    require(span[0] != span[1], "zero-length airwire")
    sites = {("1", p) for p in span}
    contacts = [(k, next(iter(v & sites))) for k, (v, _) in placed.items() if v & sites]
    require(len(contacts) == 1, "expected a single terminal centre")
    terminal, start = contacts[0]
    (end,) = sites - {start}
    refs = signal.findall("contactref")
    keys = {key for key, n in pads.items() if n == signal.get("name")}
    require(
        terminal in keys
        and len(keys) == len(refs) > 1
        and {(v.get("element"), v.get("pad")) for v in refs} == keys
        and all(set(v.attrib) == {"element", "pad"} and not len(v) for v in refs),
        "wrong airwire contact",
    )
    shape = tree._lands(sch, "parts/part", devices, {terminal})
    kind, attrs = shape[terminal]
    require(
        kind == "smd"
        and not attrs.keys() - {"name", "x", "y", "dx", "dy", "layer", "rot"}
        and shape == tree._lands(pcb, "elements/element", devices, {terminal}),
        "different pad geometry",
    )
    stub = _stub(
        edges, routes._graph(edges), signal, start, end, placed, terminal, keys
    )
    center, half = start[1], placed[terminal][1]
    require(
        all(
            abs(a - b) < size
            for p in (*span, *stub)
            for a, b, size in zip(p, center, half, strict=True)
        )
        and all(
            not routes._touches(span, p, size, sheet.D("0"))
            for k, (nodes, size) in placed.items()
            if k != terminal
            for layer, p in nodes
            if layer == "1"
        ),
        "airwire outside single rectangular pad",
    )
    incident = Counter()
    for a, b, item, owner, radius in edges:
        if "1" not in (a[0], b[0]):
            continue
        line = a[1], b[1]
        require(not item.get("curve"), "arc near unresolved trace")
        if owner is not signal:
            require(not routes.close(span, line, radius), "different net at airwire")
        elif sheet.intersects(span, line):
            hits = {a, b} & sites
            require(len(hits) == 1 and item.tag == "wire", "interior airwire contact")
            (hit,) = hits
            other = b if a == hit else a
            require(
                not sheet.contains(span, other[1])
                and not sheet.contains(line, (end if hit == start else start)[1]),
                "overlap",
            )
            incident[hit] += 1
    require(incident[start] >= 1 and incident[end] == 1, "incomplete airwire endpoints")
    return {
        "unrouted": 1,
        "foreign_contacts": len(keys),
        "separate_stub_edges": 1,
        "centres_inside_one_pad": True,
        "board_complete": False,
        "physical_continuity_verified": False,
    }
