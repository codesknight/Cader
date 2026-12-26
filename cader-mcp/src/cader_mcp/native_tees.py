"""Detect a shortened, straight branch meeting the interior of one conductor.

No endpoint-to-endpoint joins, four-way crossovers or elbow snaps. A unique
intersection is geometric evidence only. An independent netlist is required
before any operational use of a proposed extension.
"""

import math
from collections import defaultdict
from itertools import pairwise

from .native_connections import _contacts, _point
from .native_spans import _crosses


def _intersection(a, unit, p, q, tolerance):
    """Distance along a ray and fraction along a segment, in the drawing plane."""
    delta = q - p
    denom = unit.x * delta.y - unit.y * delta.x
    if abs(denom) <= tolerance:
        return None
    d = p - a
    distance = (d.x * delta.y - d.y * delta.x) / denom
    fraction = (d.x * unit.y - d.y * unit.x) / denom
    if distance <= tolerance or not 0 < fraction < 1:
        return None
    if min(fraction, 1 - fraction) * delta.magnitude <= tolerance:
        return None
    if unit.x == 0 and delta.y == 0:
        hit = a.replace(y=p.y)
    elif unit.y == 0 and delta.x == 0:
        hit = a.replace(x=p.x)
    else:
        hit = a + unit * distance
    if hit.distance(p + delta * fraction) > tolerance:
        return None
    return hit


class TeeIndex:
    """View of one immutable drawing. Rebuild after any change to geometry or ports."""

    def __init__(self, view, *, explicit_ports=None):
        self.view = view
        self.explicit = explicit_ports is not None
        if self.explicit:
            if not isinstance(explicit_ports, dict) or not explicit_ports:
                raise ValueError("expected named ports")
            self.points = {name: _point(p) for name, p in explicit_ports.items()}
            self.anchors = defaultdict(list)
            hits = _contacts(self.points.values(), view.wires, view.tol)
            for name, point in self.points.items():
                for h in hits[point]:
                    if h in view.lines:
                        for i, end in enumerate(view.wires[h]):
                            if point.distance(end) <= view.tol:
                                self.anchors[h, i].append(name)
        else:
            self.points = view.points
            self.anchors = view.contacts
        self.vertices = {p for path in view.wires.values() for p in path}
        self.touches = _contacts(self.vertices, view.wires, view.tol)

    def _support(self, h, i):
        links = self.anchors.get((h, i), ())
        if len(links) != 1:
            return None
        if self.explicit:
            return links[0]
        port = links[0]
        peers = self.view._peers(port, self.view.lines[h], {port[0]})
        return port if len(peers) >= 2 else None

    def _host(self, h, i):
        """Return a single perpendicular host, excluding joints at any polyline vertex."""
        wire = self.view.wires[h]
        end = wire[i]
        hosts = self.touches[end] - {h}
        if len(hosts) != 1 or self.anchors.get((h, i)):
            return None
        handle = next(iter(hosts))
        host = self.view.wires[handle]
        segments = {k: [a, b] for k, (a, b) in enumerate(pairwise(host))}
        hits = _contacts([end], segments, self.view.tol)[end]
        if len(hits) != 1:
            return None
        a, b = segments[next(iter(hits))]
        if a.z != end.z or b.z != end.z or wire[1 - i].z != end.z:
            return None
        axis = b - a
        if abs(axis.dot((end - wire[1 - i]).normalize())) > axis.magnitude * 1e-7:
            return None
        u = (end - a).dot(axis) / axis.magnitude_square
        if min(u, 1 - u) * axis.magnitude > self.view.tol:
            return handle
        return None

    def branches(self):
        """Observed (device contact, host) pairs keyed by wire and terminal side."""
        if self.view.blockers:
            return {}
        branches = {}
        for h in self.view.lines:
            for i in (0, 1):
                anchor = self._support(h, 1 - i)
                if anchor is not None and (host := self._host(h, i)) is not None:
                    branches[h, i] = (anchor, host)
        return branches

    def _clear(self, h, tip, hit, target):
        """Reject intervening end contacts, symbols, T branches and interior crossings."""
        view = self.view
        segment = {h: [tip, hit]}
        if any(_contacts(self.points.values(), segment, view.tol).values()):
            return False
        if any(_contacts(self.vertices - {tip}, segment, view.tol).values()):
            return False
        if _contacts([hit], view.wires, view.tol)[hit] != {target}:
            return False
        host = {i: [a, b] for i, (a, b) in enumerate(pairwise(view.wires[target]))}
        segments = _contacts([hit], host, view.tol)[hit]
        if len(segments) != 1 or any(
            _crosses(tip, hit, a, b) for i, (a, b) in host.items() if i not in segments
        ):
            return False
        return not any(
            _crosses(tip, hit, a, b)
            for other, path in view.wires.items()
            if other != h and other != target
            for a, b in pairwise(path)
        )

    def _anchor_clear(self, h, start, ray):
        """A fixed pin may also terminate one collinear wire facing away from the gap."""
        others = self.touches[start] - {h}
        if not others:
            return True
        if len(others) != 1:
            return False
        path = self.view.wires[next(iter(others))]
        if len(path) != 2:
            return False
        for i in (0, 1):
            if path[i].distance(start) <= self.view.tol:
                direction = (path[1 - i] - path[i]).normalize()
                return direction.dot(ray) < 0 and direction.cross(ray).magnitude <= 1e-7
        return False

    def _locate(self, h, index, limit):
        view = self.view
        ends = view.wires[h]
        start, tip = ends[1 - index], ends[index]
        if self.touches[tip] != {h} or start.z != tip.z:
            return
        ray = tip - start
        unit = ray.normalize()
        if not self._anchor_clear(h, start, unit):
            return
        maximum = min(limit, ray.magnitude / 4)
        options = []
        for target, path in view.wires.items():
            if target == h:
                continue
            for a, b in pairwise(path):
                if a.z != tip.z or b.z != tip.z:
                    continue
                axis = b - a
                if abs(axis.dot(unit)) > axis.magnitude * 1e-7:
                    continue
                point = _intersection(tip, unit, a, b, view.tol)
                if point is not None and point.distance(tip) <= maximum:
                    options.append((target, point))
                    if len(options) > 1:
                        return
        if len(options) != 1:
            return
        target, point = options[0]
        if not self._clear(h, tip, point, target):
            return
        return dict(
            target=target,
            gap=point.distance(tip),
            edit=dict(
                handle=h,
                expected=list(map(list, ends)),
                endpoint={("start", "end")[index]: list(point)},
            ),
        )

    def _witnesses(self, h, anchor, expected):
        """Other copies of the same pin with a completed perpendicular branch."""
        view = self.view
        ref, pin = anchor
        witnessed = set()
        for (other, i), links in view.contacts.items():
            if len(links) != 1 or view.lines.get(other) != view.lines[h]:
                continue
            owner, index = links[0]
            if owner == ref or index != pin or view.devices[owner] != view.devices[ref]:
                continue
            wire = view.wires[other]
            end = wire[1 - i]
            if (end - wire[i]).distance(expected) > view.tol:
                continue
            if self._host(other, 1 - i) is not None:
                witnessed.add(owner)
        return sorted(witnessed)

    def inspect(self, *, max_gap):
        """Keep intentional-looking repeated gaps and unsupported guesses out of edit plans."""
        from ezdxf.math import Vec3

        if (
            type(max_gap) not in (float, int)
            or not math.isfinite(max_gap)
            or max_gap <= self.view.tol
        ):
            raise ValueError("invalid gap limit")
        if self.view.blockers:
            return []
        found = []
        for h in self.view.lines:
            for i in (0, 1):
                if self.anchors.get((h, i)):
                    continue
                anchor = self._support(h, 1 - i)
                if anchor is None:
                    continue
                result = self._locate(h, i, max_gap)
                if result is None:
                    continue
                if self.explicit:
                    found.append(dict(status="needs_net_check", anchor=anchor, **result))
                    continue
                ends = self.view.wires[h]
                target = Vec3(next(iter(result["edit"]["endpoint"].values())))
                expected = target - ends[1 - i]
                peers = self._witnesses(h, anchor, expected)
                found.append(dict(anchor=anchor, witnesses=peers, **result))
        if self.explicit:
            return found
        for item in found:
            ref, pin = item["anchor"]
            repeated = any(
                other["anchor"][0] != ref
                and other["anchor"][1] == pin
                and self.view.devices[other["anchor"][0]] == self.view.devices[ref]
                and abs(other["gap"] - item["gap"]) <= self.view.tol
                for other in found
            )
            if repeated or len(item["witnesses"]) < 2:
                item["status"] = "repeated_open" if repeated else "unconfirmed"
                item["handle"] = item.pop("edit")["handle"]
            else:
                item["status"] = "witnessed"
        return found

    def proposals(self, *, max_gap):
        return [item for item in self.inspect(max_gap=max_gap) if "edit" in item]
