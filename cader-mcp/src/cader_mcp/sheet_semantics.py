"""Evidence-limited device hypotheses and axial port networks. Coordinates are source pixels."""

import hashlib
import json
import math
import re
import unicodedata
from collections import defaultdict
from itertools import combinations, pairwise

from .sheet_wires import continuous, junction

DEVICES = {
    "QF": "breaker",
    "KA": "relay",
    "KM": "contactor",
    "XT": "terminal",
    "X": "terminal",
    "KT": "time_relay",
    "FU": "fuse",
    "HL": "indicator",
    "SB": "button",
}


def designator(text):
    value = unicodedata.normalize("NFKC", text).upper().strip()
    match = re.fullmatch(r"-?(\d{0,3})(QF|KA|KM|XT|X|KT|FU|HL|SB)(\d{1,5}(?:[.:-]\d{1,4})?)", value)
    if match:
        return DEVICES[match[2]], value.lstrip("-")
    return None


def identify(records, labels):
    """Require one unambiguous adjacent body with leads. Never expand a bare K or Q."""
    candidates = defaultdict(list)
    claims = defaultdict(int)
    for label in labels:
        tag = designator(label["text"])
        if not tag or label["score"] < 0.9:
            continue
        xs, ys = zip(*label["quad"], strict=True)
        x, y, r, b = min(xs), min(ys), max(xs), max(ys)
        unit = min(r - x, b - y)
        choices = []
        for i, rec in enumerate(records):
            left, t, a, d = rec["bounds"]
            if (
                not rec.get("ports")
                or min(a - left, d - t) < 6
                or max(a - left, d - t) > max(100, 12 * unit)
            ):
                continue
            if x < a and r > left and y < d and b > t:
                continue
            dx = max(left - r, x - a, 0)
            dy = max(t - b, y - d, 0)
            if min(dx, dy) > unit / 2 or max(dx, dy) > 2.5 * unit:
                continue
            cost = math.hypot(dx, dy) + 0.15 * math.hypot(left + a - x - r, t + d - y - b)
            choices.append((cost, i))
        choices.sort()
        if not choices or (len(choices) > 1 and choices[1][0] - choices[0][0] < 0.45 * unit):
            continue
        # Reject the nearest body on a geometry conflict. Searching farther
        # would silently attach a neighbouring circuit's designator.
        target = records[choices[0][1]]
        claims[choices[0][1]] += 1
        left, top, right, bottom = target["bounds"]
        short, long = sorted((right - left, bottom - top))
        ports = len(target["ports"])
        if tag[0] == "terminal":
            if ports < 2 or long > 1.35 * short:
                continue
        elif tag[0] != "indicator" and (
            ports > 2 or long < 1.25 * short or (ports < 2 and tag[0] != "contactor")
        ):
            continue
        candidates[choices[0][1]].append(
            dict(kind=tag[0], tag=tag[1], label=[x, y, r, b], score=label["score"])
        )
    return {i: rows[0] for i, rows in candidates.items() if claims[i] == 1}


def insert_body(doc, rec, kind, paths):
    """Share only exactly equal local path definitions. No nearest-neighbour substitution."""
    origin = rec["bounds"][:2]
    local = [((pts - origin) * [1, -1], closed, width) for pts, closed, width in paths]
    data = json.dumps([(pts.tolist(), closed, width) for pts, closed, width in local])
    name = "CADER_" + kind.upper() + "_" + hashlib.sha256(data.encode()).hexdigest()[:20]
    if name not in doc.blocks:
        block = doc.blocks.new(name)
        for pts, closed, width in local:
            block.add_lwpolyline(pts, format="xy", close=closed, dxfattribs={"const_width": width})
    ref = doc.modelspace().add_blockref(
        name, (origin[0], -origin[1]), dxfattribs={"layer": "DEVICES"}
    )
    return dict(block=name, handle=ref.dxf.handle)


def network(ink, records, graph):
    """Use the same measured port and junction sites on source and readback.

    Never walk through a device. At four-way crossings share an axis but do not
    union axes unless the observed ink supports a solid dot or a three-way tee.
    """
    groups = defaultdict(set)
    port_ids = {}
    parent = {}
    wires = []

    def find(node):
        parent.setdefault(node, node)
        while node != parent[node]:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def join(a, b):
        parent[find(a)] = find(b)

    def site(p, axis):
        groups[axis, p[1 - axis]].add(p[axis])
        return (*p, axis)

    sites = {tuple(n["at"]) for n in graph["nodes"] if n["kind"] != "frame"}
    blocked = set()
    for i, rec in enumerate(records):
        for k, port in enumerate(rec["ports"]):
            a, b = port["start"], port["end"]
            axis = int(a[0] == b[0])
            node = site(a, axis)
            port_ids[f"{i}.{k}"] = node
            site(b, axis)
            blocked.add(tuple(a))
            if port["stop"] == "branch":
                sites.add(tuple(b))
    for p in sorted(sites - blocked):
        h, v = site(p, 0), site(p, 1)
        if junction(ink, *p) in ("tee", "dot"):
            join(h, v)
    bodies = [r["bounds"] for r in records]
    for (axis, c), values in groups.items():
        occupied = [
            (box[axis], box[axis + 2] - 1) for box in bodies if box[1 - axis] <= c < box[3 - axis]
        ]
        for lo, hi in pairwise(sorted(values)):
            if any(max(left, lo) < min(r, hi) for left, r in occupied):
                continue
            a, b = ([c, lo], [c, hi]) if axis else ([lo, c], [hi, c])
            if continuous(ink, a, b):
                join((*a, axis), (*b, axis))
                wires.append([a, b])
    nets = defaultdict(list)
    for pid, p in port_ids.items():
        nets[find(p)].append(pid)
    edges = defaultdict(list)
    for w, (a, b) in enumerate(wires):
        edges[find((*a, int(a[0] == b[0])))].append(w)
    return dict(
        wires=wires, nets=[dict(ports=pids, wires=edges[root]) for root, pids in nets.items()]
    )


def compare(expected, actual):
    def pairs(net):
        return {p for n in net["nets"] for p in combinations(sorted(n["ports"]), 2)}

    a, b = pairs(expected), pairs(actual)
    return dict(missing=sorted(a - b), unexpected=sorted(b - a))
