"""Offline device terminal hypotheses and local straight-span recovery on native DXF.

An INSERT tip is a geometric observation, not a device type or an electrical
net. Only other placements of the same block can support a missing contact.
No CAD dispatch, file publication or automatic acceptance here.
"""

import math
from collections import Counter, defaultdict

from .native_connections import _contacts, _schema
from .native_dxf_view import editable, wire_endpoints


def _symbol_key(entities):
    """Only simple planar symbol outlines. Ignore annotations, never drop nested geometry."""
    from ezdxf.path import make_path

    from .corpus_symbols import canonical

    lines = []
    for entity in entities:
        kind = entity.dxftype()
        if kind in ("TEXT", "MTEXT", "ATTDEF", "POINT"):
            continue
        if kind not in ("LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE"):
            return None
        if kind == "POLYLINE" and not entity.is_2d_polyline:
            return None
        if kind == "LINE":
            vertices = [entity.dxf.start, entity.dxf.end]
        else:
            try:
                vertices = make_path(entity).approximate(segments=8)
            except (ValueError, ArithmeticError):
                # A zero-chord bulge can leave ezdxf without a valid major axis.
                # Reject this entire prototype, not the rest of the drawing.
                return None
        previous = None
        for vertex in vertices:
            if not all(map(math.isfinite, vertex)):
                return None
            if previous is not None:
                if previous.z != vertex.z or len(lines) >= 400:
                    return None
                lines.append(((previous.x, previous.y), (vertex.x, vertex.y)))
            previous = vertex
    normalized = canonical(lines)
    return normalized[0] if normalized else None


class SymbolIndex:
    """Resolve anonymous strokes against local block definitions. Refuse shape aliases."""

    def __init__(self, doc):
        self.templates = defaultdict(list)
        for block in doc.blocks:
            if block.is_any_layout or block.block.dxf.flags & 12 or len(block) > 400:
                continue
            signature = _symbol_key(block)
            if signature:
                self.templates[signature].append(block.name)

    def identify(self, entities):
        key = _symbol_key(entities)
        matches = self.templates.get(key, ())
        if len(matches) == 1:
            return dict(status="matched", block=matches[0])
        return dict(status="ambiguous" if matches else "unmatched")


def _tips(block):
    """Do not treat a shared corner, curve, or internal polyline vertex as a pin."""
    count = Counter()
    for entity in block:
        if entity.dxftype() in ("LINE", "LWPOLYLINE"):
            for p in wire_endpoints(entity) or ():
                count[tuple(p)] += 1
    return [p for p, n in count.items() if n == 1 and all(map(math.isfinite, p))]


def _crosses(a, b, c, d):
    # Conservative even at different elevations. Endpoint contacts are tested separately.
    def side(p, q, r):
        return (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x)

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


class DeviceSpans:
    """Index an immutable model-space view, scoped to explicitly supplied wire layers."""

    def __init__(self, doc, *, wire_layers, tolerance=1e-6):
        from ezdxf.math import Vec3

        if not isinstance(wire_layers, list) or not wire_layers:
            raise ValueError("explicit wire layers required")
        if type(tolerance) not in (float, int) or not math.isfinite(tolerance) or tolerance <= 0:
            raise ValueError("invalid tolerance")
        self.tol = tolerance
        layers = _schema(wire_layers)
        self.wires = {}
        self.devices = {}
        self.blockers = []
        self.points = {}
        self.lines = {}
        prototypes = {}
        for e in doc.modelspace():
            h, kind = e.dxf.handle, e.dxftype()
            if kind == "INSERT":
                block = e.block()
                if (
                    block is None
                    or block.block.dxf.flags & 12
                    or e.dxf.row_count != 1
                    or e.dxf.column_count != 1
                ):
                    self.blockers.append(h)
                    continue
                name = block.name
                if name not in prototypes:
                    prototypes[name] = _tips(block)
                self.devices[h] = name
                matrix = e.matrix44()
                for index, local in enumerate(prototypes[name]):
                    point = matrix.transform(local)
                    if not all(map(math.isfinite, point)):
                        raise ValueError("invalid insertion")
                    self.points[h, index] = point
                continue
            if e.dxf.get("layer", "0").casefold() not in layers:
                continue
            ends = wire_endpoints(e) if kind in ("LINE", "LWPOLYLINE") else None
            if not ends:
                self.blockers.append(h)
                continue
            path = list(map(Vec3, ends)) if kind == "LINE" else list(e.vertices_in_wcs())
            if any(not all(map(math.isfinite, p)) for p in path) or any(
                a.distance(b) <= tolerance for a, b in zip(path, path[1:], strict=False)
            ):
                self.blockers.append(h)
                continue
            self.wires[h] = path
            if len(path) == 2 and "endpoint" in editable(e):
                self.lines[h] = e.dxf.layer.casefold()

        self.contacts = defaultdict(list)
        self.support = defaultdict(set)
        hits = _contacts(self.points.values(), self.wires, tolerance)
        for port, point in self.points.items():
            for h in hits[point]:
                path = self.wires[h]
                for i, end in enumerate((path[0], path[-1])):
                    if end.distance(point) <= tolerance:
                        self.contacts[h, i].append(port)
        for (h, _), ports in self.contacts.items():
            if len(ports) == 1 and h in self.lines:
                ref, index = ports[0]
                self.support[self.devices[ref], index, self.lines[h]].add(ref)

    def _peers(self, port, layer, excluded):
        handle, index = port
        return sorted(self.support[self.devices[handle], index, layer] - excluded)

    def contact_graph(self):
        """Directed port/end-to-conductor incidence, including T contacts but not crossovers."""
        points = {
            ("wire", h, i): p
            for h, path in self.wires.items()
            for i, p in enumerate((path[0], path[-1]))
        }
        points.update({("port", h, i): p for (h, i), p in self.points.items()})
        hits = _contacts(points.values(), self.wires, self.tol)
        return {(*key, h) for key, point in points.items() for h in hits[point] if h != key[1]}

    def _clear(self, handle, a, b, destination):
        extension = {handle: [a, b]}
        tips = [point for port, point in self.points.items() if port != destination]
        if any(_contacts(tips, extension, self.tol).values()):
            return False
        if any(handles - {handle} for handles in _contacts([a, b], self.wires, self.tol).values()):
            return False
        vertices = [p for h, path in self.wires.items() if h != handle for p in path]
        if any(_contacts(vertices, extension, self.tol).values()):
            return False
        for other, path in self.wires.items():
            if other == handle:
                continue
            if any(_crosses(a, b, c, d) for c, d in zip(path, path[1:], strict=False)):
                return False
        return True

    def inspect(self, handle, *, max_gap):
        """Infer at most one extension, never by nearest-neighbour alone."""
        if type(max_gap) not in (int, float) or not math.isfinite(max_gap) or max_gap <= self.tol:
            raise ValueError("invalid gap limit")
        if handle not in self.lines:
            return {"status": "unsupported"}
        ends = self.wires[handle]
        links = [self.contacts.get((handle, i), []) for i in (0, 1)]
        if any(len(entries) > 1 for entries in links):
            return {"status": "ambiguous_contact"}
        if all(links):
            ports = [entries[0] for entries in links]
            excluded = {p[0] for p in ports}
            return {
                "status": "observed",
                "ports": ports,
                "witnesses": [self._peers(p, self.lines[handle], excluded) for p in ports],
            }
        if not any(links):
            return {"status": "unanchored"}
        i = 0 if not links[0] else 1
        anchor = links[1 - i][0]
        end = ends[i]
        delta = end - ends[1 - i]
        direction = delta.normalize()
        choices = []
        for port, point in self.points.items():
            gap = point - end
            if (
                self.tol < gap.magnitude <= min(max_gap, delta.magnitude / 4)
                and gap.dot(direction) > 0
                and gap.cross(direction).magnitude <= self.tol
                and point.z == end.z
            ):
                choices.append(port)
        if len(choices) != 1:
            return {"status": "ambiguous_gap" if choices else "no_match"}
        target = choices[0]
        excluded = {anchor[0], target[0]}
        if len(excluded) != 2:
            return {"status": "same_device"}
        ports = [target, anchor] if i == 0 else [anchor, target]
        peers = [self._peers(p, self.lines[handle], excluded) for p in ports]
        if min(map(len, peers)) < 2:
            return {"status": "insufficient_witnesses"}
        point = self.points[target]
        if not self._clear(handle, end, point, target):
            return {"status": "obstructed"}
        result = dict(status="review", ports=ports, witnesses=peers, gap=end.distance(point))
        if not self.blockers:
            result.update(
                status="proposal",
                edit=dict(
                    handle=handle,
                    expected=list(map(list, ends)),
                    endpoint={("start", "end")[i]: list(point)},
                ),
            )
        return result
