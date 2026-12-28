"""Physical endpoint witness for the offline duplicate-mark experiment.

The graph connects only identical (layer, point) endpoints and explicit vias.
Pours, holes, crossing interiors and names never supply a missing connection.
Clearance screens cover trace widths, via drills and pad envelopes. This is
not a board DRC or evidence of manufacturing continuity.
"""

from collections import defaultdict
from itertools import pairwise

import walrus_sheet as sheet
from walrus_sheet import D, require, xy

LAYERS = {"1", "16"}


def component(graph, start):
    seen, todo = set(), [start]
    while todo:
        point = todo.pop()
        if point not in seen:
            seen.add(point)
            todo.extend(graph.get(point, set()) - seen)
    return seen


def _graph(edges):
    graph = defaultdict(set)
    for a, b, *_ in edges:
        graph[a].add(b)
        graph[b].add(a)
    return graph


def _length(item, attr):
    value = D(item.get(attr, "0"))
    require(value.is_finite() and value > 0, "invalid board dimension")
    return value


def _routes(root):
    edges, skipped = [], 0
    for signal in root.findall("signals/signal"):
        for item in signal:
            if item.tag == "wire":
                layer = item.get("layer")
                if layer == "19":
                    skipped += 1
                    continue
                require(
                    layer in LAYERS
                    and set(item.attrib)
                    <= {"x1", "x2", "y1", "y2", "layer", "width", "curve"}
                    and not len(item),
                    "unsupported route layer or attribute",
                )
                a, b = (layer, xy(item, "1")), (layer, xy(item, "2"))
                radius = _length(item, "width") / 2
                require(item.get("curve") in (None, "-90", "90"), "unknown arc")
            elif item.tag == "via":
                require(
                    item.get("extent") == "1-16"
                    and set(item.attrib)
                    <= {"x", "y", "extent", "drill", "diameter", "alwaysstop"}
                    and not len(item),
                    "unsupported via extent or attribute",
                )
                a, b = ("1", xy(item)), ("16", xy(item))
                radius = _length(item, "drill") / 2
                if "diameter" in item.attrib:
                    outer = _length(item, "diameter") / 2
                    require(outer > radius, "invalid via ring")
                    radius = outer
            else:
                require(item.tag in ("contactref", "polygon"), "unknown route")
                continue
            require(a != b, "zero-length route")
            edges.append((a, b, item, signal, radius))
    return edges, skipped


def _pads(root):
    """Map placed pad centres and axis-aligned envelopes, including mirrors."""
    libraries = sheet.library_index(root)
    result = {}
    for name, item in sheet.index(root.findall("elements/element")).items():
        lib = sheet.resolve_library(libraries, item)
        package = sheet.index(lib.findall("packages/package"))[item.attrib["package"]]
        rotation = item.get("rot", "R0")
        for pad in package:
            if pad.tag not in ("smd", "pad"):
                continue
            key = name, pad.attrib["name"]
            point = sheet.transform(item, xy(pad))
            angle = pad.get("rot", "R0")
            require(angle in ("R0", "R90", "R180", "R270"), "pad rotation")
            if pad.tag == "smd":
                layer = pad.get("layer")
                require(layer in LAYERS, "bad pad layer")
                layers = LAYERS - {layer} if rotation.startswith("M") else {layer}
                dx, dy = _length(pad, "dx"), _length(pad, "dy")
            else:
                layers = LAYERS
                dx = dy = _length(
                    pad, "diameter" if "diameter" in pad.attrib else "drill"
                )
                if pad.get("shape") == "long":
                    dx *= 2
            if (int(rotation.split("R")[1]) + int(angle[1:])) % 180:
                dx, dy = dy, dx
            require(key not in result, "ambiguous footprint")
            result[key] = {(layer, point) for layer in layers}, (dx / 2, dy / 2)
    return result


def _near(segment, point, radius):
    a, b = segment
    dx, dy = b[0] - a[0], b[1] - a[1]
    x, y = point[0] - a[0], point[1] - a[1]
    dot, length = x * dx + y * dy, dx * dx + dy * dy
    if 0 < dot < length:
        return (x * dy - y * dx) ** 2 <= radius**2 * length
    end = a if dot <= 0 else b
    return sum((p - e) ** 2 for p, e in zip(point, end, strict=True)) <= radius**2


def close(first, second, radius):
    return (
        sheet.intersects(first, second)
        or any(_near(first, p, radius) for p in second)
        or any(_near(second, p, radius) for p in first)
    )


def _touches(span, center, half, radius):
    x, y = center
    dx, dy = half[0] + radius, half[1] + radius
    if abs(span[0][0] - x) <= dx and abs(span[0][1] - y) <= dy:
        return True
    a, b = (x - dx, y - dy), (x + dx, y + dy)
    corners = a, (a[0], b[1]), b, (b[0], a[1]), a
    return any(sheet.intersects(span, side) for side in pairwise(corners))


def _screen(routed, edges, pads, terminals, *, crossings=1):
    """Check every occupied layer. Proper crossings are counted, never joined."""
    for pad, node in ((key, p) for key in terminals for p in pads[key][0]):
        _, half = pads[pad]
        for other, (nodes, size) in pads.items():
            if other == pad:
                continue
            for layer, point in nodes:
                require(
                    layer != node[0]
                    or any(
                        abs(a - b) > u + v
                        for a, b, u, v in zip(node[1], point, half, size, strict=True)
                    ),
                    "touching pad envelopes",
                )
    internal = set()
    local = {e for _, _, e, _, _ in routed}
    for a, b, item, _, width in edges:
        own = item in local
        span = a[1], b[1]
        if item.get("curve"):
            require(not own, "curved target route")
            # Quarter-circle sagitta/chord = (sqrt(2) - 1)/2 < 1/4.
            width += sum(abs(x - y) for x, y in zip(*span, strict=True)) / 4
        for key, (nodes, size) in pads.items():
            if own == (key in terminals):
                continue
            for layer, point in nodes:
                if layer in (a[0], b[0]):
                    require(
                        not _touches(span, point, size, width), "foreign pad contact"
                    )
        for c, d, other, _, radius in routed:
            if item is other or not {a[0], b[0]} & {c[0], d[0]}:
                continue
            line = c[1], d[1]
            if not own:
                require(not close(span, line, width + radius), "foreign route contact")
            elif sheet.intersects(span, line):
                shared = {a, b} & {c, d}
                require(
                    not any(
                        sheet.contains(span, p[1])
                        for p in {c, d} - shared
                        if p[0] == a[0]
                    )
                    and not any(
                        sheet.contains(line, p[1])
                        for p in {a, b} - shared
                        if p[0] == c[0]
                    ),
                    "interior vertex or overlap",
                )
                if not shared:
                    require(item.tag == other.tag == "wire", "unmarked via contact")
                    internal.add(frozenset((item, other)))
    require(len(internal) == crossings, "different board crossing profile")


def witness(board, name, terminals):
    """Resolve the connected component before reading the expected signal name."""
    root = sheet.ET.fromstring(board).find("drawing/board")
    edges, skipped = _routes(root)
    graph, pads = _graph(edges), _pads(root)
    require(
        len(terminals) == 6 and all(len(pads[t][0]) == 1 for t in terminals),
        "six surface terminals required",
    )
    nodes = set().union(*(pads[t][0] for t in terminals))
    require(len(nodes) == 6 and nodes <= graph.keys(), "missing physical endpoint")
    start = min(nodes)
    connected = component(graph, start)
    require(nodes <= connected, "disconnected route")
    require(
        {k for k, (placed, _) in pads.items() if placed & connected} == terminals,
        "additional pad on route",
    )
    routed = [edge for edge in edges if edge[0] in connected]
    require(
        len(connected) == len(routed) + 1
        and {p for p in connected if len(graph[p]) == 1} <= nodes,
        "not a terminal tree",
    )
    signal = sheet.index(root.findall("signals/signal"))[name]
    require(
        {s for _, _, _, s, _ in routed} == {signal}
        and {e for _, _, e, _, _ in routed}
        == {e for e in signal if e.tag != "contactref"},
        "unverified signal, pour or island",
    )
    require(
        {(e.get("element"), e.get("pad")) for e in signal.findall("contactref")}
        == terminals
        and len(signal.findall("contactref")) == len(terminals),
        "contact disagreement",
    )
    vias = sum(e.tag == "via" for _, _, e, _, _ in routed)
    require(vias == 2, "unexpected via inventory")
    _screen(routed, edges, pads, terminals)
    # Omit every track and via in turn and rebuild adjacency from the other
    # edges. No terminal pair can use an implicit link through a signal name.
    for i in range(len(routed)):
        cut = _graph(routed[:i] + routed[i + 1 :])
        require(not nodes <= component(cut, start), "non-essential route")
    return {
        "terminals": len(nodes),
        "connected_pairs": len(nodes) * (len(nodes) - 1) // 2,
        "vertices": len(connected),
        "tracks": len(routed) - vias,
        "vias": vias,
        "cut_refusals": len(routed),
        "other_airwires": skipped,
        "internal_crossings": 1,
    }
