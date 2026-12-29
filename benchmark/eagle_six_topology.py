"""Read one six-terminal EAGLE subset and its in-memory DXF back independently.

A bit selects a central incident line in XML wire order. Only logical endpoint
pairs are measured. Version, edit identity and display checks belong to the
caller. No files, patch planner, board or CAD host are consulted here.
"""

from collections import Counter, defaultdict
from itertools import combinations

import eagle_crossings as crossings
import eagle_five_tree as tree
import eagle_holdout as boards
import eagle_routes as routes
import eagle_supply_cross as cross
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["check"]


def _xyz(point):
    # Distinct XML endpoints must not collapse at DXF double precision.
    x, y = map(float, point)
    require((sheet.D(str(x)), sheet.D(str(y))) == point, "lossy coordinate")
    return (x, y, 0.0)


def _bound(doc, entity, owner, layer):
    d = entity.dxf
    require(
        entity.doc is doc
        and doc.entitydb[d.handle] is entity
        and d.owner == owner
        and d.layer == layer
        and not d.invisible
        and not getattr(d, "thickness", 0)
        and tuple(d.extrusion) == (0, 0, 1),
        "unbound entity",
    )


def _wires(doc, handles, wires, page):
    space = doc.modelspace()
    require(
        len(doc.entitydb) <= 65536
        and type(handles) in (list, tuple)
        and len(wires) == len(handles) == len(set(handles))
        and all(type(h) is str for h in handles),
        "wire inventory",
    )
    for name in ("WIRE", "NET", "DEVICE"):
        layer = doc.layers.get(name)
        require(
            not layer.is_off() and not layer.is_frozen() and layer.dxf.plot == 1,
            "hidden layer",
        )
    lines, dots, bound = [], [], []
    for e in doc.entitydb.values():
        layer = getattr(e.dxf, "layer", "").upper()
        if layer == "WIRE" or (layer == "NET" and e.dxftype() == "CIRCLE"):
            _bound(doc, e, space.layout_key, layer)
            require(layer != "WIRE" or e.dxftype() == "LINE", "unsupported conductor")
            bound.append(e)
    for e in space:
        if e.dxf.layer == "WIRE":
            lines.append(e)
        if e.dxf.layer == "NET" and e.dxftype() == "CIRCLE":
            dots.append(e)
    require(Counter(lines + dots) == Counter(bound), "orphan entity")
    for e, mark in zip(dots, page.findall("nets/net/segment/junction"), strict=True):
        require(
            e.dxf.radius == 0.4 and tuple(e.dxf.center) == _xyz(sheet.xy(mark)),
            "junction",
        )
    measured = []
    for line, h, pair in zip(lines, handles, wires, strict=True):
        edge = tuple(line.dxf.start), tuple(line.dxf.end)
        require(
            doc.entitydb[h] is line
            and line.dxf.handle == h
            and edge == tuple(map(_xyz, pair)),
            "changed wire identity or geometry",
        )
        measured.append(edge)
    return measured


def _pins(doc, sch, page, row, physical, pins):
    """Bind each selected pad to a placed gate and an actual block pin."""
    libraries = sheet.library_index(sch)
    parts = sheet.index(sch.findall("parts/part"))
    instances = page.findall("instances/instance")
    inserts = list(doc.modelspace().query("INSERT"))
    placed = {
        (item.get("part"), item.get("gate")): (i, item, ref)
        for i, (item, ref) in enumerate(zip(instances, inserts, strict=True), 1)
    }
    require(len(placed) == len(instances), "duplicate gate")
    for key in row.findall("pinref"):
        part, gate, name = (key.attrib[k] for k in ("part", "gate", "pin"))
        (pad,) = physical[part, gate, name]
        i, item, ref = placed[part, gate]
        _bound(doc, ref, doc.modelspace().layout_key, "DEVICE")
        d = ref.dxf
        rot = item.get("rot", "R0")
        sign = -1 if rot.startswith("M") else 1
        (attr,) = ref.attribs
        require(
            d.name == f"SYMBOL_{i}"
            and tuple(d.insert) == _xyz(sheet.xy(item))
            and d.rotation == (int(rot.split("R")[1]) * sign) % 360
            and d.xscale == sign
            and d.yscale == d.zscale == 1
            and d.row_count == d.column_count == 1
            and doc.entitydb[attr.dxf.handle] is attr
            and attr.dxf.owner in (d.handle, d.owner)
            and attr.dxf.layer == "REF"
            and attr.dxf.insert == d.insert
            and (attr.dxf.tag, attr.dxf.text, attr.dxf.flags) == ("REF", part, 1),
            "insert identity",
        )
        part_node = parts[part]
        lib = sheet.resolve_library(libraries, part_node)
        model = sheet.index(lib.findall("devicesets/deviceset"))[
            part_node.attrib["deviceset"]
        ]
        symbol = sheet.index(model.findall("gates/gate"))[gate].attrib["symbol"]
        definition = sheet.index(lib.findall("symbols/symbol"))[symbol]
        pin = sheet.index(definition.findall("pin"))[name]
        block = doc.blocks[d.name]
        start = _xyz(sheet.xy(pin))
        (stub,) = [e for e in block.query("LINE") if tuple(e.dxf.start) == start]
        _bound(doc, stub, block.layout_key, "0")
        length = {"short": 2.54, "middle": 5.08}[pin.attrib["length"]]
        dx, dy = {"R0": (1, 0), "R90": (0, 1), "R180": (-1, 0), "R270": (0, -1)}[
            pin.get("rot", "R0")
        ]
        projected = ref.matrix44().transform(stub.dxf.start)
        require(
            pin.get("function", "none") == "none"
            and tuple(block.block.dxf.base_point) == (0, 0, 0)
            and tuple(stub.dxf.end)
            == (start[0] + dx * length, start[1] + dy * length, 0)
            and projected.isclose(_xyz(pins[part, pad]), abs_tol=1e-9, rel_tol=0),
            "unverified physical pin",
        )


def _arms(snapshot, selected, locations, mask):
    _, wires, segments, points = snapshot
    _, ids, _, _, marks = segment = segments[selected]
    candidates = []
    for mark in marks:
        hits = {i: wires[i].index(mark) for i in ids if mark in wires[i]}
        hits.update(
            (i, side) for i, side, *_ in crossings._approaches(wires, segment, mark)
        )
        if len(hits) == 4:
            candidates.append((mark, sorted(hits.items())))
    ((center, arms),) = candidates
    reserved = points.union(
        *(
            entry | dots
            for j, (_, _, _, entry, dots) in enumerate(segments)
            if j != selected
        )
    )
    require(center not in reserved, "foreign anchor")
    directions = set()
    full = list(wires)
    heads = {i for i, _ in arms}
    for bit, (i, side) in enumerate(arms):
        tip, other = wires[i][side], wires[i][1 - side]
        require((tip == center) == bool(mask & (1 << bit)), "wrong subset")
        directions.add(
            tuple((p > q) - (p < q) for p, q in zip(other, center, strict=True))
        )
        if tip != center:
            span = tip, center
            require(
                not any(
                    routes.close(span, (p, p), crossings.LIMIT)
                    for p in reserved | (marks - {center})
                )
                and not any(
                    routes.close(span, e, crossings.LIMIT)
                    for j, e in enumerate(wires)
                    if j not in heads
                ),
                "obstructed gap",
            )
            full[i] = (other, center) if side else (center, other)
    require(len(directions) == 4, "parallel arms")
    # Check all ten full spans for crossings, overlap, extra pins, missing
    # branch marks and foreign conductors, including across the missing tips.
    cross._forest(
        (None, full, segments, points), selected, Counter(locations.values()), center
    )
    return _xyz(center), arms


def _components(edges, cut=None):
    graph = defaultdict(set)
    count = 0
    for a, b in edges:
        if cut in (a, b):
            graph.setdefault(b if a == cut else a, set())
            continue
        require(a != b and b not in graph[a], "duplicate edge")
        graph[a].add(b)
        graph[b].add(a)
        count += 1
    labels = {}
    for root in graph:
        stack = [root]
        while stack:
            node = stack.pop()
            if node not in labels:
                labels[node] = root
                stack.extend(graph[node])
    require(len(labels) - len(set(labels.values())) == count, "cycle")
    return labels


def _read(raw, devices, pads, doc, handles, mask):
    require(type(mask) is int and 0 <= mask < 16, "invalid subset")
    sch, page, rows = cross._schematic(raw)
    require(
        boards.predict(raw) == (devices, pads) and len(pads) <= 512,
        "different inventory",
    )
    snapshot = sheet.inspect_sheet(raw, devices, pads)
    proof, wires, segments, _ = snapshot
    (selected,) = [
        i
        for i, (_, ids, pins, entries, marks) in enumerate(segments)
        if len(ids) == 10 and len(pins) == 6 and len(marks) == 3 and not entries
    ]
    name, ids, pins, _, _ = segments[selected]
    require(
        len({key[0].casefold() for key in pins}) == 6
        and len({name.casefold() for name in devices}) == len(devices)
        and {key for key, n in pads.items() if n == name} == pins.keys()
        and sum(n.casefold() == name.casefold() for n, *_ in segments) == 1
        and sum(
            n.get("name").casefold() == name.casefold()
            for n in page.findall("nets/net")
        )
        == 1
        and [(x["segment"], x["net"]) for x in proof["faults"]]
        == ([] if mask == 15 else [(selected, name)])
        and not proof["unexpected"],
        "different tree",
    )
    cross._check_lands(sch, devices, set(pins))
    locations, physical, _ = sheet.ports(sch, page, devices)
    center, arms = _arms(snapshot, selected, locations, mask)
    measured = _wires(doc, handles, wires, page)
    _pins(doc, sch, page, rows[selected], physical, pins)
    edges = [measured[i] for i in ids]
    # Split at the center even for an intact tree, then compare the abstract
    # mask prediction with a second traversal over the actual DXF endpoints.
    cut = _components(edges, center)
    roots = {cut[measured[i][1 - side]]: bit for bit, (i, side) in enumerate(arms)}
    leaves = {k: _xyz(v) for k, v in pins.items()}
    roles = {k: roots[cut[v]] for k, v in leaves.items()}
    require(
        len(set(cut.values())) == len(roots) == 4
        and sorted(Counter(roles.values()).values()) == [1, 1, 1, 3],
        "arm population",
    )
    actual = _components(edges)
    pairs = list(combinations(sorted(pins), 2))
    missing = [(a, b) for a, b in pairs if actual[leaves[a]] != actual[leaves[b]]]
    expected = [
        (a, b)
        for a, b in pairs
        if roles[a] != roles[b]
        and not (mask & (1 << roles[a]) and mask & (1 << roles[b]))
    ]
    total = sum(n * (n - 1) // 2 for n in Counter(pads.values()).values())
    require(
        missing == expected == sorted(map(tuple, proof["missing"]))
        and proof["matched_pairs"] + len(missing) == proof["expected_pairs"] == total
        and (not missing) == (mask == 15),
        "missing pair identity",
    )
    return len(missing)


def check(raw, devices, pads, doc, handles, mask) -> int:
    """Count missing unordered terminal pairs. Refuse mismatches without returning content."""
    from ezdxf.document import Drawing
    from ezdxf.lldxf.const import DXFError

    try:
        with tree._validation():
            require(isinstance(doc, Drawing), "expected drawing")
            return _read(raw, devices, pads, doc, handles, mask)
    except (ValueError, DXFError):
        raise ValueError("unverified six-terminal topology") from None
