"""Check explicit model-space wiring against a caller-supplied terminal netlist."""

import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from itertools import combinations, islice, product

PAIR_LIMIT = 1000


def _point(value):
    from ezdxf.math import Vec3

    if (
        not isinstance(value, (list, tuple))
        or len(value) not in (2, 3)
        or any(type(v) not in (int, float) or not math.isfinite(v) for v in value)
    ):
        raise ValueError("expected a finite 2D or 3D point")
    return Vec3(value)


def _schema(names):
    if not all(isinstance(name, str) and name.strip() for name in names):
        raise ValueError("expected nonempty names")
    folded = {name.casefold() for name in names}
    if len(folded) != len(names):
        raise ValueError("duplicate name")
    return folded


def _truth(nets):
    labels = {}
    for index, net in enumerate(nets):
        if not isinstance(net, (list, tuple)) or not net:
            raise ValueError("empty or malformed reference net")
        for key in net:
            if not isinstance(key, str) or ":" not in key or key in labels:
                raise ValueError("invalid or repeated reference port")
            labels[key] = index
    return labels


def _reference_ids(layout, tag, issues):
    """Use only unique literal INSERT attributes, never entity order or proximity."""
    if not isinstance(tag, str) or not tag or tag.strip() != tag:
        raise ValueError("invalid reference attribute")
    labels = {}
    occurrences = defaultdict(list)
    for entity in layout:
        if entity.dxftype() != "INSERT":
            continue
        matches = [a for a in entity.attribs if a.dxf.tag.casefold() == tag.casefold()]
        name = matches[0].dxf.text if len(matches) == 1 else ""
        handle = entity.dxf.handle
        if (
            not name
            or name.strip() != name
            or not name.isprintable()
            or any(c in name for c in (":", "%<", ">%", "\\", "{", "}"))
            or matches[0].has_embedded_mtext_entity
            or matches[0].plain_text() != name
        ):
            issues.append(dict(code="unresolved_reference", handle=handle))
            continue
        labels[handle] = name
        occurrences[name.casefold()].append(handle)
    for handles in occurrences.values():
        if len(handles) > 1:
            issues.append(dict(code="duplicate_reference", handles=sorted(handles)))
            for handle in handles:
                del labels[handle]
    return labels


def _collect(doc, layers, definitions, tol, issues, references):
    from ezdxf.math import Vec3

    wires = {}
    ports = {}
    seen = set()
    for entity in doc.modelspace():
        d = entity.dxf
        kind = entity.dxftype()
        handle = d.handle
        if kind == "INSERT":
            if references is not None and handle not in references:
                continue
            ref = references[handle] if references is not None else handle
            spec = definitions.get(d.name.casefold())
            block = entity.block()
            if (
                not spec
                or block is None
                or block.block.dxf.flags & 12
                or d.row_count != 1
                or d.column_count != 1
            ):
                issues.append(dict(code="unresolved_insert", handle=handle))
                continue
            matrix = entity.matrix44()
            base = Vec3(block.block.dxf.base_point)
            for name, offset in spec.items():
                point = matrix.transform(base + offset)
                if not all(map(math.isfinite, point)):
                    raise ValueError("invalid INSERT transformation")
                ports[f"{ref}:{name}"] = point
            continue
        layer = getattr(d, "layer", None)
        if layer is None:
            layer = entity.graphic_properties().get("layer", "0")
        if layer.casefold() not in layers:
            continue
        seen.add(layer.casefold())
        if kind == "LINE":
            points = [d.start, d.end]
        elif kind == "LWPOLYLINE" and not entity.closed and not entity.has_arc:
            points = list(entity.vertices_in_wcs())
        else:
            issues.append(dict(code="unsupported_wire", handle=handle, type=kind))
            continue
        if (
            len(points) < 2
            or not all(math.isfinite(x) for p in points for x in p)
            or any(a.distance(b) <= tol for a, b in zip(points, points[1:], strict=False))
            or points[0].distance(points[-1]) <= tol
        ):
            issues.append(dict(code="degenerate_wire", handle=handle))
            continue
        wires[handle] = points
    for layer in sorted(layers - seen):
        issues.append(dict(code="missing_wire_layer", layer=layer))
    return wires, ports


def _contacts(points, wires, tolerance):
    """Index point queries along both axes. Test only the narrower range in 3D."""
    touches = {point: set() for point in points}
    axes = []
    for i in (0, 1):
        ordered = sorted(touches, key=lambda p, i=i: p[i])
        axes.append(([p[i] for p in ordered], ordered))
    for handle, path in wires.items():
        for a, b in zip(path, path[1:], strict=False):
            ranges = []
            for axis, (values, _) in enumerate(axes):
                lo = bisect_left(values, min(a[axis], b[axis]) - tolerance)
                hi = bisect_right(values, max(a[axis], b[axis]) + tolerance)
                ranges.append((hi - lo, axis, lo, hi))
            _, axis, lo, hi = min(ranges)
            direction = b - a
            for point in axes[axis][1][lo:hi]:
                t = (point - a).dot(direction) / direction.magnitude_square
                if point.distance(a + direction * max(0.0, min(1.0, t))) <= tolerance:
                    touches[point].add(handle)
    return touches


def _disagreements(groups, other):
    """Count all pairs together here and apart there, bounding only the example list."""
    examples = []
    count = 0
    for group in groups:
        partitions = defaultdict(list)
        for port in group:
            if port in other:
                partitions[other[port]].append(port)
        total = sum(map(len, partitions.values()))
        count += (total**2 - sum(len(p) ** 2 for p in partitions.values())) // 2
        if len(examples) < PAIR_LIMIT:
            for a, b in combinations(partitions.values(), 2):
                examples.extend(
                    sorted(p) for p in islice(product(a, b), PAIR_LIMIT - len(examples))
                )
                if len(examples) == PAIR_LIMIT:
                    break
    return count, sorted(examples)


def _fault_groups(expected, actual, networks, truth):
    """Group faults by complete partitions, including nets beyond the pair example limit."""
    faults = []
    for index, ports in enumerate(expected):
        parts = defaultdict(list)
        unknown = []
        for name in ports:
            if name in actual:
                parts[actual[name]].append(name)
            else:
                unknown.append(name)
        if len(parts) > 1 or unknown:
            faults.append(
                dict(
                    code="split_net" if len(parts) > 1 else "unresolved_net",
                    net=index,
                    groups=sorted(sorted(p) for p in parts.values()),
                    unknown=sorted(unknown),
                )
            )
    for network in networks:
        indices = sorted({truth[p] for p in network["ports"] if p in truth})
        if len(indices) > 1:
            faults.append(dict(code="merged_nets", nets=indices, **network))
    return faults


def _trace_chains(owners, links, spans, blocked):
    """Trace simple anonymous runs only. Stop at a branch, cycle or conflicting anchor."""
    visited = set()
    for first in sorted(spans):
        if first in visited or first not in links or len(spans[first]) != 1:
            continue
        route = []
        points = []
        start = spans[first][0]
        previous = None
        current = first
        while current not in visited and current not in blocked:
            visited.add(current)
            route.append(current)
            edges = links[current]
            if len(edges) + len(spans[current]) != 2:
                break
            if previous is not None and spans[current]:
                end = spans[current][0]
                if end["net"] == start["net"]:
                    break
                if end["net"] < start["net"]:
                    route.reverse()
                    points.reverse()
                    start, end = end, start
                owners[first]["contact_evidence"].append(
                    dict(kind="chain", wires=route, contacts=[start, end], via=points)
                )
                break
            onward = [(at, h) for at, h in edges if h != previous]
            if len(onward) != 1:
                break
            at, nxt = onward[0]
            points.append(list(at))
            previous, current = current, nxt


def _trace_forks(owners, wires, links, spans, blocked, forks):
    """Report a single three-way meeting only when every leg has a unique net witness."""
    for center, starts in forks:
        arms = []
        seen = set()
        for current in starts:
            previous, at = None, center
            route, via = [], []
            while current not in seen and current not in blocked:
                seen.add(current)
                path = wires[current]
                if at not in (path[0], path[-1]) or path[0] == path[-1]:
                    break
                far = path[-1] if at == path[0] else path[0]
                route.append(current)
                edges = links[current]
                contacts = spans[current]
                if len(edges) + len(contacts) != (1 if previous is None else 2):
                    break
                if contacts:
                    if len(contacts) == 1 and list(far) == contacts[0]["point"]:
                        arms.append(dict(wires=route, via=via, contact=contacts[0]))
                    break
                onward = [(p, h) for p, h in edges if h != previous]
                if len(onward) != 1 or onward[0][0] != far:
                    break
                via.append(list(far))
                previous, current, at = current, onward[0][1], far
        if len({a["contact"]["net"] for a in arms}) == 3:
            arms.sort(key=lambda a: a["contact"]["net"])
            owners[starts[0]]["contact_evidence"].append(
                dict(kind="fork", point=list(center), arms=arms)
            )


def _conflicts(faults, ports, truth, touches, joints, wires):
    """Local witnesses only. Never infer a deletion or count paths as physical shorts."""
    merged = [f for f in faults if f["code"] == "merged_nets"]
    if not merged:
        return
    owners = {h: f for f in merged for h in f["wires"]}
    direct = defaultdict(set)
    for name, at in ports.items():
        hits = touches[at]
        if name in truth and len(hits) == 1:
            direct[next(iter(hits))].add(truth[name])
    split = {f["net"] for f in faults if f["code"] == "split_net"}
    for f in merged:
        f["split_members"] = sorted(split.intersection(f["nets"]))
        f["contact_evidence"] = []
        for h in f["wires"]:
            if len(direct[h]) > 1:
                f["contact_evidence"].append(dict(kind="wire", handle=h, nets=sorted(direct[h])))
    spans = defaultdict(list)
    links = defaultdict(list)
    blocked = set()
    forks = []
    fork_wires = set()
    for at in sorted(joints, key=tuple):
        hits = sorted(touches[at])
        if len(hits) < 2 or hits[0] not in owners:
            continue
        nets = sorted({next(iter(direct[h])) for h in hits if len(direct[h]) == 1})
        anonymous = [h for h in hits if not direct[h]]
        if len(anonymous) == len(hits) == 2:
            a, b = anonymous
            links[a].append((at, b))
            links[b].append((at, a))
        elif len(anonymous) == len(hits) == 3:
            # Mark multi-fork links ambiguous at both ends.
            blocked.update(fork_wires.intersection(anonymous))
            fork_wires.update(anonymous)
            forks.append((at, anonymous))
        elif len(hits) != 2 or len(nets) != 1 or any(len(direct[h]) > 1 for h in hits):
            # A branch meeting an anchored wire and another anonymous run at
            # once can hide a doubled-back segment. Do not truncate the path.
            blocked.update(anonymous)
        if len(nets) > 1:
            owners[hits[0]]["contact_evidence"].append(
                dict(kind="contact", point=list(at), wires=hits, nets=nets)
            )
        elif len(nets) == 1:
            for h in hits:
                if not direct[h]:
                    spans[h].append(dict(point=list(at), net=nets[0]))
    for h, ends in sorted(spans.items()):
        if h not in blocked and len({e["net"] for e in ends}) > 1:
            owners[h]["contact_evidence"].append(dict(kind="bridge", handle=h, contacts=ends))
    _trace_forks(owners, wires, links, spans, blocked, forks)
    _trace_chains(owners, links, spans, blocked | fork_wires)


def verify_connections(
    doc,
    *,
    wire_layers: list[str],
    block_ports: dict[str, dict[str, list[float]]],
    expected_nets: list[list[str]],
    junctions: list[list[float]] | None = None,
    tolerance: float = 1e-6,
    reference_attribute: str | None = None,
    equipment: dict | None = None,
):
    """Inspect model-space LINE and open straight LWPOLYLINE conductors.

    Block port vectors are relative to the definition base point. Junctions
    are WCS points. Reference groups use "INSERT-handle:port" identifiers,
    or "reference:port" when a unique attribute tag is explicitly selected.
    A port on an unmarked crossover is ambiguous and cannot join two nets.
    """
    if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("invalid tolerance")
    if not isinstance(wire_layers, list) or not isinstance(block_ports, dict):
        raise ValueError("expected explicit wire layers and block ports")
    if not isinstance(expected_nets, list) or (
        junctions is not None and not isinstance(junctions, list)
    ):
        raise ValueError("invalid reference groups or junctions")
    layers = _schema(wire_layers)
    _schema(block_ports)
    definitions = {}
    for block_name, spec in block_ports.items():
        if not isinstance(spec, dict):
            raise ValueError("invalid block port definition")
        _schema(spec)
        definitions[block_name.casefold()] = {k: _point(v) for k, v in spec.items()}
    truth = _truth(expected_nets)
    issues = []
    references = None
    if reference_attribute is not None:
        references = _reference_ids(doc.modelspace(), reference_attribute, issues)
    evidence = {}
    if equipment is not None:
        from .native_equipment import check_equipment

        evidence["equipment"] = check_equipment(doc, references, equipment, issues)
    wires, ports = _collect(doc, layers, definitions, tolerance, issues, references)
    if not truth or not wires or not ports:
        issues.append(dict(code="incomplete_inputs"))
    for name in sorted(truth.keys() - ports.keys()):
        issues.append(dict(code="missing_port", port=name))
    for name in sorted(ports.keys() - truth.keys()):
        issues.append(dict(code="unlabelled_port", port=name))

    endpoints = {p for path in wires.values() for p in (path[0], path[-1])}
    dots = {_point(p) for p in junctions or []}
    touches = _contacts(endpoints | dots | set(ports.values()), wires, tolerance)
    parent = {h: h for h in wires}

    def root(h):
        while h != parent[h]:
            parent[h] = parent[parent[h]]
            h = parent[h]
        return h

    for point in sorted(endpoints | dots, key=tuple):
        hits = sorted(touches[point])
        if point in dots and len(hits) < 2:
            issues.append(dict(code="unresolved_junction", point=list(point)))
        for h in hits[1:]:
            parent[root(h)] = root(hits[0])

    # A port can observe a wire, but it cannot create a junction.
    groups = defaultdict(list)
    actual = {}
    covered = set()
    for name, point in ports.items():
        hits = touches[point]
        components = {root(h) for h in hits}
        if len(components) != 1:
            issues.append(dict(code="ambiguous_port" if hits else "open_port", port=name))
            if not hits:
                # Known isolated ports are evidence of missing pairs.
                actual[name] = (None, name)
            continue
        key = components.pop()
        actual[name] = key
        groups[key].append(name)
        for h in hits:
            for end in (wires[h][0], wires[h][-1]):
                if point.distance(end) <= tolerance:
                    covered.add(end)
    members = defaultdict(list)
    for handle in wires:
        members[root(handle)].append(handle)
    networks = []
    for component, handles in members.items():
        if not groups[component]:
            issues.append(dict(code="unassigned_wire_component", handle=handles[0]))
        networks.append(dict(wires=sorted(handles), ports=sorted(groups[component])))
    for point in sorted(endpoints - covered, key=tuple):
        if len(touches[point]) < 2:
            issues.append(dict(code="open_wire_end", point=list(point)))
    nets = sorted(n["ports"] for n in networks if n["ports"])
    missed, missed_pairs = _disagreements(expected_nets, actual)
    false, false_pairs = _disagreements(nets, truth)
    faults = _fault_groups(expected_nets, actual, networks, truth)
    _conflicts(faults, ports, truth, touches, endpoints | dots, wires)
    return dict(
        scope="dxf-modelspace-explicit-ports",
        tolerance=tolerance,
        reference_attribute=reference_attribute,
        reference_handles={name: handle for handle, name in (references or {}).items()},
        passed=not (issues or missed or false),
        issues=issues,
        ports={k: list(p) for k, p in ports.items()},
        wire_count=len(wires),
        networks=networks,
        actual_nets=nets,
        missed_pair_count=missed,
        missed_pairs=missed_pairs,
        false_pair_count=false,
        false_pairs=false_pairs,
        pair_example_limit=PAIR_LIMIT,
        fault_groups=faults,
        **evidence,
    )
