"""Offline board, BOM and physical connectivity checks for the Walrus HardMount case."""

import argparse
import csv
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations, pairwise
from pathlib import Path

from cader_mcp.native_joint import validate_joint

PREFIX = "TPDH-Walrus_HardMount"
BOARD = "2c4d0e996c62b00dde41c3f9d45cb423973c133c4f3fe556b87671102fcc97f7"
BOM = "69404865941f0e21a74b289368bcda31b9f4cbafd81b146fbee32883b2648ed9"
ORIGINAL = "195497fa865f3a79a6f674e429d9c2a079c422b42feefe4a0a358b6d409418da"
D = Decimal


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    require(
        not path.is_symlink() and path.is_file() and 0 < path.stat().st_size < 2**21,
        "invalid local input",
    )
    return path.read_bytes()


def index(items, key="name"):
    result = {}
    for item in items:
        value = item.attrib[key]
        require(value not in result, "duplicate key")
        result[value] = item
    return result


def xy(e, side=""):
    return (D(e.attrib["x" + side]), D(e.attrib["y" + side]))


def transform(instance, point):
    x, y = point
    rotation = instance.get("rot", "R0")
    require(re.fullmatch(r"M?R(0|90|180|270)", rotation), "unknown transform")
    for _ in range(int(rotation.split("R")[1]) // 90):
        x, y = -y, x
    if rotation.startswith("M"):
        x = -x
    a, b = xy(instance)
    return a + x, b + y


def reference(folder):
    board, bom = read(folder / (PREFIX + ".brd")), read(folder / (PREFIX + "_BOM.csv"))
    require(sha(board) == BOARD and sha(bom) == BOM, "reference revision mismatch")
    devices = {}
    for row in csv.DictReader(io.StringIO(bom.decode("utf-8-sig"))):
        names = [p.strip() for p in row["Parts"].split(",")]
        require(len(names) == int(row["Qty"]), "BOM quantity")
        for name in names:
            require(name and name not in devices, "duplicate BOM reference")
            devices[name] = row
    pcb = ET.fromstring(board).find("drawing/board")
    elements = index(pcb.findall("elements/element"))
    require(devices.keys() == elements.keys(), "BOM and board reference mismatch")
    for name, element in elements.items():
        require(
            devices[name]["Package"] == element.get("package"), "board package mismatch"
        )
    pads = {}
    for signal in pcb.findall("signals/signal"):
        for contact in signal.findall("contactref"):
            pin = contact.attrib["element"], contact.attrib["pad"]
            require(pin[0] in devices and pin not in pads, "invalid board pin")
            pads[pin] = signal.attrib["name"]
    return devices, pads


def library_index(parent):
    """Managed and local EAGLE libraries can have identical display names."""
    result = {}
    for library in parent.findall("libraries/library"):
        key = library.attrib["name"], library.get("urn")
        require(key not in result, "duplicate library identity")
        result[key] = library
    return result


def resolve_library(libraries, item):
    key = item.attrib["library"], item.get("library_urn")
    require(key in libraries, "missing library identity")
    return libraries[key]


def ports(schematic, sheet, devices):
    libraries = library_index(schematic)
    parts = index(schematic.findall("parts/part"))
    points, physical, supply, placed = {}, {}, set(), set()
    for instance in sheet.findall("instances/instance"):
        name = instance.attrib["part"]
        gate = instance.attrib["gate"]
        placed.add(name)
        part = parts[name]
        library = resolve_library(libraries, part)
        model = index(library.findall("devicesets/deviceset"))[part.attrib["deviceset"]]
        variant = index(model.findall("devices/device"))[part.attrib["device"]]
        symbol_name = index(model.findall("gates/gate"))[gate].attrib["symbol"]
        symbol = index(library.findall("symbols/symbol"))[symbol_name]
        if name in devices:
            row = devices[name]
            require(
                row["Package"] == variant.get("package"), "schematic package mismatch"
            )
            if part.get("value"):
                require(row["Value"] == part.get("value"), "part value mismatch")
        else:
            require(not variant.get("package"), "unlisted physical device")
        for pin in symbol.findall("pin"):
            key = name, gate, pin.attrib["name"]
            require(key not in points, "duplicate pin")
            points[key] = transform(instance, xy(pin))
            if pin.get("direction") == "sup":
                supply.add(key)
        for contact in variant.findall("connects/connect"):
            if contact.attrib["gate"] == gate:
                key = name, gate, contact.attrib["pin"]
                require(key in points and key not in physical, "bad mapping")
                physical[key] = contact.attrib["pad"].split()
    require(placed == parts.keys() and devices.keys() <= placed, "missing device")
    return points, physical, supply - physical.keys()


def supply_names(schematic, supply):
    """A generic positive supply can have an explicit instance voltage."""
    parts = index(schematic.findall("parts/part"))
    names = {}
    for key in supply:
        part = parts[key[0]]
        value = part.get("value")
        if (
            key[2] == "VCC"
            and part.get("deviceset") == "VCC"
            and value
            and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?V", value)
            and D(value[:-1]) > 0
        ):
            names[key] = value
        else:
            names[key] = key[2]
    return names


class NetEntries(set):
    """Keep supply ports distinct from labels even at identical coordinates."""

    def __init__(self):
        super().__init__()
        self.supplies = set()
        self.peers = set()
        self.inline_peers = set()
        self.xrefs = set()
        self.local_pair = False
        self.label_count = 0
        self.owners = set()
        self.distinct_pins = False
        self.verified = False
        self.chain_clear = False
        self.single_mark = False
        self.four_pad_net = False
        self.foreign_marks = set()
        self.supply_witnesses = set()


def collect(schematic, devices, reference_pads, *, disagreements=None):
    sheets = schematic.findall("sheets/sheet")
    require(len(sheets) == 1, "single sheet only")
    sheet = sheets[0]
    points, physical, supply = ports(schematic, sheet, devices)
    supply_nets = supply_names(schematic, supply)
    nets = index(sheet.findall("nets/net"))
    wires, segments, used, observed = [], [], set(), {}
    for name, net in nets.items():
        for segment in net.findall("segment"):
            require(
                all(e.tag in {"wire", "junction", "label", "pinref"} for e in segment),
                "unknown object",
            )
            pins, entries, indices = {}, NetEntries(), []
            for e in segment.findall("pinref"):
                key = e.attrib["part"], e.attrib["gate"], e.attrib["pin"]
                require(key not in used, "duplicate schematic pin")
                used.add(key)
                if key in supply:
                    require(supply_nets[key] == name, "wrong supply")
                    entries.supplies.add(points[key])
                else:
                    require(key in physical, "pin without a physical pad")
                    for pad in physical[key]:
                        terminal = key[0], pad
                        require(terminal not in observed, "duplicate board pad")
                        observed[terminal] = name
                        pins[terminal] = points[key]
            entries.update(entries.supplies)
            for label in segment.findall("label"):
                entries.label_count += 1
                entries.add(xy(label))
                if label.get("xref") == "yes":
                    entries.xrefs.add(xy(label))
            for e in segment.findall("wire"):
                a, b = xy(e, "1"), xy(e, "2")
                require(
                    e.get("layer") == "91" and e.get("curve") is None,
                    "unsupported conductor",
                )
                indices.append(len(wires))
                wires.append((a, b))
            junctions = segment.findall("junction")
            marks = set(map(xy, junctions))
            entries.chain_clear = len(marks) == len(junctions)
            entries.single_mark = len(junctions) == 1
            segments.append((name, indices, pins, entries, marks))
    if disagreements is None:
        require(
            observed == reference_pads, "schematic pad assignments disagree with board"
        )
        # An off-segment witness must be a complete, unbranched connection
        # between a board pad and a named entry, independent of all repairs.
        peers = defaultdict(set)
        inline = defaultdict(set)
        inventory = defaultdict(set)
        for pad, net in reference_pads.items():
            inventory[net].add(pad)
        for name, indices, pins, entries, marks in segments:
            if len(indices) == len(pins) == len(entries) == 1 and not marks:
                a, b = wires[indices[0]]
                port, point = next(iter(pins.items()))
                if a != b and {a, b} == {point, *entries}:
                    peers[name].add(port[0])
                elif (
                    point in (a, b)
                    and not entries.supplies
                    and entries.label_count == 1
                    and not entries.intersection((a, b))
                    and contains((a, b), next(iter(entries)))
                ):
                    inline[name].add(port[0])
        at = Counter(points.values())
        for name, _, pins, entries, marks in segments:
            entries.verified = True
            if marks:
                entries.distinct_pins = all(at[pt] == 1 for pt in pins.values())
                entries.owners = {pad[0] for pad in inventory[name]}
                entries.peers.update(peers[name])
                entries.inline_peers.update(inline[name])
                entries.local_pair = len(pins) == 2 and inventory[name] == pins.keys()
                if entries.single_mark and (
                    (len(pins) == 4 and not entries)
                    or (len(pins) == 3 and len(entries.supplies) == 1)
                ):
                    entries.four_pad_net = inventory[name] == pins.keys()
                    entries.foreign_marks = {
                        p
                        for _, _, _, other, dots in segments
                        if other is not entries
                        for p in other | dots
                    }
                    if entries.supplies and at[next(iter(entries.supplies))] == 1:
                        entries.supply_witnesses = supply_witnesses(
                            name, segments, wires, at
                        )
                if (
                    entries.chain_clear
                    and len(entries.supplies) == 1
                    and len(pins) >= 3
                    and marks == set(pins.values())
                ):
                    supply = next(iter(entries.supplies))
                    ends = marks | {supply}
                    span = min(ends), max(ends)
                    entries.chain_clear = (
                        at[supply] == 1
                        and not any(
                            contains(span, p) for p in points.values() if p not in ends
                        )
                        and not any(
                            contains(span, p)
                            for _, _, _, other, dots in segments
                            if other is not entries
                            for p in other | dots
                        )
                    )
    else:
        require(
            observed.keys() == reference_pads.keys(), "pad inventory differs from board"
        )
        disagreements.extend(
            dict(terminal=pad, board=reference_pads[pad], schematic=observed[pad])
            for pad in sorted(observed)
            if observed[pad] != reference_pads[pad]
        )
    return wires, segments, set(points.values())


def contains(wire, p):
    a, b = wire
    if a[0] != b[0] and a[1] != b[1] and orientation(a, b, p) != 0:
        return False
    return all(min(x, y) <= v <= max(x, y) for x, y, v in zip(a, b, p, strict=True))


def orientation(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def intersects(first, second):
    if not all(
        max(min(a, b), min(c, d)) <= min(max(a, b), max(c, d))
        for (a, b), (c, d) in zip(
            zip(*first, strict=True), zip(*second, strict=True), strict=True
        )
    ):
        return False
    a, b = first
    c, d = second
    return (
        orientation(a, b, c) * orientation(a, b, d) <= 0
        and orientation(c, d, a) * orientation(c, d, b) <= 0
    )


def check_bend(wires, indices, i, reserved):
    """A 45-degree bend can carry continuity but cannot be a repair target."""
    a, b = wires[i]
    require(abs(a[0] - b[0]) == abs(a[1] - b[1]), "unsupported conductor")
    require(not any(contains((a, b), p) for p in reserved), "marked bend")
    contacts = []
    for j, edge in enumerate(wires):
        if j == i or not intersects((a, b), edge):
            continue
        shared = {a, b}.intersection(edge)
        u, v = edge
        require(
            j in indices and len(shared) == 1 and (u[0] == v[0] or u[1] == v[1]),
            "ambiguous bend contact",
        )
        contacts.extend(shared)
    require(len(contacts) == 2 and set(contacts) == {a, b}, "unanchored bend")


def components(wires, indices):
    remaining = set(indices)
    groups = []
    while remaining:
        active = [remaining.pop()]
        group = set(active)
        while active:
            i = active.pop()
            for j in list(remaining):
                if set(wires[i]) & set(wires[j]):
                    group.add(j)
                    remaining.remove(j)
                    active.append(j)
        groups.append(group)
    return groups


def pairs(assignments):
    groups = defaultdict(list)
    for pad, net in assignments.items():
        groups[net].append(pad)
    return {
        edge for group in groups.values() for edge in combinations(sorted(group), 2)
    }


def inspect_sheet(data, devices, pads):
    return _inspect(data, devices, pads, disagreements=None)


class UnverifiedContact(ValueError):
    """The available evidence cannot establish a physical pin contact."""


def require_contact(condition, reason):
    if not condition:
        raise UnverifiedContact(reason)


def diagnose_sheet(data, devices, pads):
    """Read-only evidence. Never pass discrepant assignments to the repair planner."""
    disagreements = []
    uncertain = {}
    try:
        proof = _inspect(
            data, devices, pads, disagreements=disagreements, uncertain=uncertain
        )[0]
    except UnverifiedContact as err:
        if not disagreements:
            raise
        # The reference conflict is known even when continuity cannot be inferred.
        return dict(assignments=disagreements, unresolved=str(err))
    if uncertain:
        return dict(
            assignments=disagreements,
            unresolved=next(iter(uncertain.values())),
            uncertain_pairs=sorted(uncertain),
            partial=proof,
        )
    return dict(proof, assignments=disagreements)


def _inspect(data, devices, pads, *, disagreements, uncertain=None):
    # Only use the pinned project XML and local controlled variants. No DTD expansion.
    require(b"<!ENTITY" not in data and b"<![CDATA" not in data, "unexpected XML")
    scheme = ET.fromstring(data).find("drawing/schematic")
    wires, segments, points = collect(
        scheme, devices, pads, disagreements=disagreements
    )
    pin_map, _, supply = ports(scheme, scheme.find("sheets/sheet"), devices)
    observed = {}
    faults = []
    elements = scheme.findall("sheets/sheet/nets/net/segment")
    reserved = points.union(*(s[3] | s[4] for s in segments))
    for ordinal, (name, indices, pins, entries, marks) in enumerate(segments):
        local_supply = {
            (ref.attrib["part"], ref.attrib["gate"], ref.attrib["pin"])
            for ref in elements[ordinal].findall("pinref")
        } & supply
        for i in indices:
            a, b = wires[i]
            if a == b:
                # Keep the XML wire index, but never treat a dot as a free lead.
                require(
                    len(indices) == 1
                    and marks == {a}
                    and not entries
                    and len(pins) == 2
                    and set(pins.values()) == {a}
                    and len({pin[0] for pin in pins}) == 2
                    and len(elements[ordinal].findall("pinref")) == 2
                    and list(pin_map.values()).count(a) == 2
                    and not any(
                        j != i and contains(edge, a) for j, edge in enumerate(wires)
                    ),
                    "unsupported zero-length contact",
                )
                if {p for p, net in pads.items() if net == name} != pins.keys():
                    if (
                        uncertain is None
                        or not disagreements
                        or sum(s[0] == name for s in segments) != 1
                    ):
                        raise UnverifiedContact("unverified zero-length contact")
                    uncertain[tuple(sorted(pins))] = "unverified zero-length contact"
            elif a[0] != b[0] and a[1] != b[1]:
                check_bend(wires, indices, i, reserved)
        groups = components(wires, indices)
        if not groups:
            direct = set(pins.values())
            # Two bare pins may touch without any connecting wire only if the board
            # independently identifies exactly that pair and no third endpoint.
            bare_pair = (
                not entries
                and not local_supply
                and len(pins) == 2
                and len(elements[ordinal].findall("pinref")) == 2
                and len({p[0] for p in pins}) == 2
                and sum(pt in direct for pt in pin_map.values()) == 2
            )
            direct_pair = (
                bare_pair
                and {p for p, net in pads.items() if net == name} == pins.keys()
            )
            # An isolated, disputed pair cannot bridge any other terminals. Its
            # two possible contact states differ by exactly one unordered pair.
            if (
                uncertain is not None
                and disagreements
                and bare_pair
                and not direct_pair
                and len(direct) == 1
                and not marks
                and sum(s[0] == name for s in segments) == 1
                and not any(contains(w, next(iter(direct))) for w in wires)
            ):
                uncertain[tuple(sorted(pins))] = "unsupported segment without wires"
                observed.update(dict.fromkeys(pins, (name, ordinal)))
                continue
            require_contact(
                len(direct) == 1
                and not marks
                and (
                    direct_pair
                    or (
                        direct == entries
                        and len(local_supply) == 1
                        and {pin_map[k] for k in local_supply} == direct
                    )
                ),
                "unsupported segment without wires",
            )
            observed.update(dict.fromkeys(pins, name))
            continue
        endpoints = {p for i in indices for p in wires[i]}
        loose = marks - endpoints
        require(set(pins.values()) - endpoints <= loose, "pin off conductor")
        for spot in loose:
            # A free label or a dot on its own is not a physical anchor.
            physical = [pin for pin, pt in pins.items() if pt == spot]
            supplies = [key for key in local_supply if pin_map[key] == spot]
            two_devices = (
                len(physical) == 2
                and not supplies
                and len({pin[0] for pin in physical}) == 2
            )
            paired = two_devices and all(pads[pin] == name for pin in physical)
            # collect() already matched the supply pin name to the segment.
            # A label alone cannot back a physical pad or authorize a repair.
            powered = (
                len(physical) == len(supplies) == 1
                and physical[0][0] != supplies[0][0]
                and pads[physical[0]] == name
            )
            if (
                uncertain is not None
                and disagreements
                and two_devices
                and not paired
                and spot not in entries
            ):
                uncertain[tuple(sorted(physical))] = (
                    "floating junction without unique pin"
                )
                paired = True  # Still subject to the geometry checks below.
            bare = (
                not physical
                and not supplies
                and spot not in points
                and spot not in entries
            )
            require_contact(
                (len(physical) + len(supplies) == 1 or paired or bare or powered)
                and list(pin_map.values()).count(spot) == len(physical) + len(supplies)
                and not any(contains(w, spot) for w in wires),
                "floating junction without unique pin",
            )
            for pin in physical:
                # Two coincident pads in the same explicit segment stay in contact
                # with each other even when the wire to the rest of the net is open.
                observed[pin] = name if powered else (name, ordinal, spot)
        for group in groups:
            ends = {p for i in group for p in wires[i]}
            # EAGLE uses the containing net for disconnected labelled segments.
            # In a broken segment only a piece retaining its label or supply may join it.
            connected = len(groups) == 1 or any(
                contains(wires[i], p) for i in group for p in entries
            )
            for pad, pt in pins.items():
                if pt in ends:
                    observed[pad] = name if connected else (name, ordinal, min(group))
        if len(groups) > 1 or loose:
            faults.append(
                dict(
                    net=name,
                    segment=ordinal,
                    components=len(groups) + len(loose),
                    detached_marks=len(loose),
                )
            )
    require(observed.keys() == pads.keys(), "incomplete pad coverage")
    required, actual = pairs(pads), pairs(observed)
    if uncertain:
        # Compare only relationships invariant to every isolated contact state.
        required.difference_update(uncertain)
        actual.difference_update(uncertain)
    proof = dict(
        devices=len(devices),
        pads=len(pads),
        nets=len(set(pads.values())),
        segments=len(segments),
        wires=len(wires),
        expected_pairs=len(required),
        matched_pairs=len(required & actual),
        missing=sorted(required - actual),
        unexpected=sorted(actual - required),
        faults=faults,
    )
    return proof, wires, segments, points


def candidates(wires, segment, points, limit):
    _, indices, _, entries, marks = segment
    for i in indices:
        a, b = wires[i]
        if a == b or (a[0] != b[0] and a[1] != b[1]):
            continue
        for side, tip in enumerate(wires[i]):
            if tip in points or tip in entries or tip in marks:
                continue
            if any(j != i and contains(wires[j], tip) for j in range(len(wires))):
                continue
            fixed = wires[i][1 - side]
            axis = int(fixed[0] == tip[0])
            length = tip[axis] - fixed[axis]
            options = []
            for dest in marks:
                delta = dest[axis] - tip[axis]
                if (
                    dest[1 - axis] != tip[1 - axis]
                    or length * delta <= 0
                    or abs(delta) > min(limit, abs(length) / 4)
                ):
                    continue
                extension = (tip, dest)
                if any(
                    p != dest and contains(extension, p)
                    for p in points | entries | marks
                ):
                    continue
                hits = [
                    j
                    for j, w in enumerate(wires)
                    if j != i and intersects(w, extension)
                ]
                if any(j not in indices or dest not in wires[j] for j in hits):
                    continue
                if any(
                    contains(wires[j], tip)
                    or contains(extension, wires[j][1 - wires[j].index(dest)])
                    for j in hits
                ):
                    continue
                options.append(dest)
            require(len(options) <= 1, "ambiguous junction")
            if options:
                yield i, side, axis, options[0]


def compatible(segment, tip, dest, previous):
    """Two arms may meet only at the same witnessed mark in one segment."""
    for other, start, end in previous:
        if not intersects((tip, dest), (start, end)):
            continue
        if (
            segment != other
            or dest != end
            or contains((tip, dest), start)
            or contains((start, end), tip)
        ):
            return False
    return True


def separate_devices(wires, groups, pins, leads):
    """Each lead must reach a different component with disjoint device owners."""
    owners = set()
    sources = set()
    for i in leads:
        group = next(g for g in groups if i in g)
        ends = {pt for j in group for pt in wires[j]}
        devices = {pad[0] for pad, pt in pins.items() if pt in ends}
        if not devices or devices & owners or i in sources:
            return False
        owners.update(devices)
        sources.update(group)
    return True


def board_arms(wires, groups, segment, leads):
    """Require separate components and three independently witnessed arm ends."""
    _, _, pins, entries, _ = segment
    if not isinstance(entries, NetEntries) or not entries.verified:
        return False
    owners, used, remote = set(), set(), []
    for i in leads:
        group = next(g for g in groups if i in g)
        if i in used:
            return False
        used.update(group)
        ends = {p for j in group for p in wires[j]}
        pads = {pad for pad, pt in pins.items() if pt in ends}
        if pads:
            owners.update(pad[0] for pad in pads)
        else:
            witnesses = entries & ends
            if len(witnesses) != 1:
                return False
            remote.append(witnesses.pop())
    if not remote:
        return len(owners) >= 2
    if len(remote) != 1:
        return False
    if remote[0] in entries.supplies:
        return len(owners) >= 2 or bool(entries.peers - owners)
    return len(owners) >= 2 and bool(entries.peers - owners)


def labelled_tee(wires, segment, found, spot):
    """Three direct arms only. Never trace evidence through another repair."""
    _, indices, pins, entries, marks = segment
    if (
        not isinstance(entries, NetEntries)
        or not entries.verified
        or not entries.distinct_pins
        or entries.supplies
        or len(indices) != 3
        or marks != {spot}
        or len(found) != 3
        or entries.label_count != len(entries)
        or len(set(pins.values())) != len(pins)
        or {i for i, _, _, dest in found if dest == spot} != set(indices)
    ):
        return False
    labels = set()
    styles = set()
    ends = set()
    for i, side, _, _ in found:
        end = wires[i][1 - side]
        hits = {pt for pt in entries if contains(wires[i], pt)}
        if end in pins.values() and not hits:
            ends.add(end)
        elif end not in pins.values() and len(hits) == 1:
            labels.update(hits)
            styles.add(end in hits)
        else:
            return False
    if ends != set(pins.values()) or labels != entries:
        return False
    owners = {pad[0] for pad in pins}
    if len(pins) == 2:
        # An explicit cross-reference terminates the only non-device arm.
        return (
            entries.local_pair
            and len(owners) == 2
            and len(labels) == 1
            and labels == entries.xrefs
            and styles == {True}
        )
    # Two labelled arms require two distinct off-segment board owners,
    # one witnessed at a wire end, the other on an uninterrupted wire.
    return (
        len(pins) == 1
        and len(labels) == 2
        and len(styles) == 2
        and len(entries.owners) == 3
        and len(entries.peers) == len(entries.inline_peers) == 1
        and entries.owners == owners | entries.peers | entries.inline_peers
    )


def supported_joint(wires, segment, groups, found, loose, spot):
    """Trace a lead past other breaks, never through another floating joint."""
    leads = [i for i, _, _, dest in found if dest == spot]
    pins = segment[2]

    def witnessed(lines, parts):
        return separate_devices(lines, parts, pins, leads) or board_arms(
            lines, parts, segment, leads
        )

    if witnessed(wires, groups) or labelled_tee(wires, segment, found, spot):
        return True
    # Only simulate unique candidates ending at marks still on the conductor.
    # A forest is required: no support may depend on completing a loop.
    anchored = [(i, side, dest) for i, side, _, dest in found if dest not in loose]
    if not anchored:
        return False
    trial = list(wires)
    for i, side, dest in anchored:
        line = list(trial[i])
        line[side] = dest
        trial[i] = tuple(line)
    joined = components(trial, segment[1])
    return len(joined) == len(groups) - len(anchored) and witnessed(trial, joined)


class FoldedPair(tuple):
    """One proven pair sharing a final span, checked as a unit against other edits."""


def folded_pair(wires, segment, points, limit):
    """EAGLE-only endpoint topology for a returning stub already on its own feed.

    Require two explicit board pins and an independent same-net peer. The
    only admissible edit on either wire is to its endpoint at the marked pin.
    Never infer a junction from a coincident line in a native DWG.
    """
    _, indices, pins, entries, marks = segment
    if (
        not isinstance(entries, NetEntries)
        or not entries.verified
        or not entries.distinct_pins
        or len(indices) != 2
        or len(marks) != 1
        or len(pins) != 2
        or len(entries) != 1
        or entries.supplies
        or entries.label_count != 1
    ):
        return None
    owners = {pad[0] for pad in pins}
    if (
        len(owners) != 2
        or len(entries.owners) != 3
        or len(entries.peers) != 1
        or entries.owners != owners | entries.peers
    ):
        return None
    dest = next(iter(marks))
    label = next(iter(entries))
    ends = set(pins.values())
    if len(ends) != 2 or dest not in ends:
        return None
    source = (ends - {dest}).pop()
    axis = int(source[0] == dest[0])
    span = (source, dest)
    if source[1 - axis] != dest[1 - axis] or label in ends or not contains(span, label):
        return None
    if any(contains(span, p) for p in points - ends) or any(
        intersects(span, w) for j, w in enumerate(wires) if j not in indices
    ):
        return None
    feeds = [i for i in indices if source in wires[i]]
    if len(feeds) != 1:
        return None
    feed = feeds[0]
    stub = next(i for i in indices if i != feed)
    # Opposite XML traversal, labelled feed, unlabelled nested return.
    side = 1 - wires[feed].index(source)
    back = wires[stub][side]
    if (
        back in ends
        or not contains(wires[feed], back)
        or not contains(wires[feed], label)
        or contains((back, dest), label)
        or back == wires[feed][side]
    ):
        return None
    edits = []
    for i, end in ((feed, side), (stub, 1 - side)):
        tip = wires[i][end]
        fixed = wires[i][1 - end]
        if tip == dest:
            continue
        length = tip[axis] - fixed[axis]
        delta = dest[axis] - tip[axis]
        if (
            not contains(span, tip)
            or length * delta <= 0
            or abs(delta) > min(limit, abs(length) / 4)
        ):
            return None
        change = ("xy"[axis] + str(end + 1), str(tip[axis]), str(dest[axis]))
        edits.append((i, tip, dest, change))
    return FoldedPair(edits)


def supply_chain_end(wires, segment, found, spot):
    """A lone lead may end a straight row of marked pads tied to one supply."""
    _, indices, pins, entries, marks = segment
    owners = {pad[0] for pad in pins}
    if (
        not isinstance(entries, NetEntries)
        or not entries.verified
        or not entries.chain_clear
        or not entries.distinct_pins
        or entries.label_count
        or len(entries) != 1
        or entries != entries.supplies
        or len(owners) != 1
        or not entries.peers - owners
        or len(indices) != len(pins)
        or len(pins) < 3
        or len(marks) != len(pins)
        or marks != set(pins.values())
        or marks & entries
    ):
        return False
    supply = next(iter(entries))
    span = spot, supply
    if (
        spot not in marks
        or (spot[0] != supply[0] and spot[1] != supply[1])
        or not all(contains(span, p) for p in marks)
        or any(intersects(span, w) for i, w in enumerate(wires) if i not in indices)
    ):
        return False
    # candidates() already checked the extension limits and local clearance.
    # Each wire must independently match one adjacent interval after repair.
    trial = {i: list(wires[i]) for i in indices}
    for i, side, _, dest in found:
        trial[i][side] = dest
    row = sorted(marks | entries)
    return sorted(sorted(w) for w in trial.values()) == [
        [a, b] for a, b in pairwise(row)
    ]


def supply_witnesses(net, segments, wires, at):
    """Independent intact one-wire pad-to-supply paths outside the candidate."""
    owners = set()
    for name, idx, pads, entries, marks in segments:
        if (
            name != net
            or len(idx) != 1
            or len(pads) != 1
            or len(entries.supplies) != 1
            or entries.label_count
            or marks
        ):
            continue
        wire = wires[idx[0]]
        if (
            wire[0] != wire[1]
            and set(wire) == set(pads.values()) | entries.supplies
            and all(at[p] == 1 for p in wire)
            and not any(contains(wire, p) for p in at if p not in wire)
            and not any(intersects(wire, w) for j, w in enumerate(wires) if j != idx[0])
            and not any(
                contains(wire, p)
                for _, _, _, other, dots in segments
                if other is not entries
                for p in other | dots
            )
        ):
            owners.add(next(iter(pads))[0])
    return owners


def supply_spans(wires, segment, points, found, spot):
    """A direct supply and three physical pins, at most one right-angle bend per pin."""
    _, indices, pins, entries, _ = segment
    owners = {pad[0] for pad in pins}
    if (
        len(pins) != 3
        or len(entries.supplies) != 1
        or entries.label_count
        or not entries.supply_witnesses - owners
        or len(entries.supply_witnesses | owners) < 3
    ):
        return False
    parts = components(wires, indices)
    if len(parts) != 4:
        return False
    ends, spans = set(), []
    for i, side, axis, _ in found:
        group = next(g for g in parts if i in g)
        end = wires[i][1 - side]
        spans.append((spot, end))
        if len(group) == 2:
            branch = wires[next(iter(group - {i}))]
            if end in points or end not in branch:
                return False
            pin = branch[1 - branch.index(end)]
            if pin not in pins.values() or pin[axis] != end[axis]:
                return False
            spans.append((end, pin))
            end = pin
        elif len(group) != 1:
            return False
        ends.add(end)
    if len(ends) != 4 or ends != set(pins.values()) | entries.supplies:
        return False
    for span in spans:
        if any(contains(span, p) for p in (points - {span[1]}) | entries.foreign_marks):
            return False
    for a, b in combinations(spans, 2):
        if intersects(a, b) and not set(a).intersection(b):
            return False
    return spans


def supply_cross(wires, segment, points, found, spot):
    """The ordinary repair path rejects every foreign intersection."""
    spans = supply_spans(wires, segment, points, found, spot)
    return bool(spans) and not any(
        intersects(span, wire)
        for span in spans
        for i, wire in enumerate(wires)
        if i not in segment[1]
    )


def four_arm_contact(wires, segment, points, found, spot):
    """Only four direct device leads on an otherwise isolated EAGLE net."""
    _, indices, pins, entries, marks = segment
    if (
        not isinstance(entries, NetEntries)
        or not entries.verified
        or not entries.distinct_pins
        or not entries.single_mark
        or marks != {spot}
        or len(found) != 4
        or any(dest != spot for _, _, _, dest in found)
        or len({i for i, _, _, _ in found}) != 4
    ):
        return False
    if entries.supplies:
        return supply_cross(wires, segment, points, found, spot)
    if (
        not entries.four_pad_net
        or entries
        or len(indices) != 4
        or len({pad[0] for pad in pins}) != 4
        or {i for i, _, _, dest in found if dest == spot} != set(indices)
    ):
        return False
    ends = {wires[i][1 - side] for i, side, _, _ in found}
    if len(ends) != 4 or ends != set(pins.values()):
        return False
    # Check the full restored spans, not only the four short extensions.
    for end in ends:
        span = end, spot
        if any(contains(span, p) for p in (points - {end}) | entries.foreign_marks):
            return False
        if any(intersects(span, w) for i, w in enumerate(wires) if i not in indices):
            return False
    return True


def segment_edits(wires, segment, points, limit):
    folded = folded_pair(wires, segment, points, limit)
    if folded:
        return folded
    groups = components(wires, segment[1])
    found = list(candidates(wires, segment, points, limit))
    loose = segment[4] - {p for i in segment[1] for p in wires[i]}
    if loose:
        for a, b in combinations(segment[1], 2):
            first, second = wires[a], wires[b]
            for axis in (0, 1):
                if len({p[1 - axis] for p in (*first, *second)}) != 1:
                    continue
                lower = max(min(p[axis] for p in line) for line in (first, second))
                upper = min(max(p[axis] for p in line) for line in (first, second))
                require(lower >= upper, "overlapping conductors at detached junction")
    require(
        len(found) == len(groups) + len(loose) - 1,
        "not every break has a unique target",
    )
    for spot in loose:
        arms = [
            (wires[i][1 - side], wires[i][side])
            for i, side, _, dest in found
            if dest == spot
        ]
        if spot not in points and len(arms) == 4:
            validate_joint(arms, spot, limit, count=4)
            require(
                four_arm_contact(wires, segment, points, found, spot),
                "unverified four-arm contact",
            )
        elif spot not in points:
            # An explicit bare junction alone does not justify extending any lead.
            validate_joint(arms, spot, limit, count=3)
            require(
                supported_joint(wires, segment, groups, found, loose, spot),
                "three-arm junction without independent devices",
            )
        elif sum(pt == spot for pt in segment[2].values()) == 2:
            require(len(arms) == 1, "expected one lead at coincident device pins")
        elif len(arms) == 1 and supply_chain_end(wires, segment, found, spot):
            continue
        else:
            validate_joint(arms, spot, limit)
    edits = []
    for i, side, axis, dest in found:
        tip = wires[i][side]
        require(
            not any(i in g and any(dest in wires[j] for j in g) for g in groups),
            "same component",
        )
        change = ("xy"[axis] + str(side + 1), str(tip[axis]), str(dest[axis]))
        edits.append((i, tip, dest, change))
    return edits


def plan(snapshot, limit):
    proof, wires, segments, points = snapshot
    require(
        limit.is_finite() and limit > 0 and not proof["unexpected"],
        "invalid limit or short",
    )
    return combine(
        (
            fault["segment"],
            segment_edits(wires, segments[fault["segment"]], points, limit),
        )
        for fault in proof["faults"]
    )


def combine(plans):
    changes = {}
    extensions = []
    for ordinal, edits in plans:
        previous = extensions.copy() if isinstance(edits, FoldedPair) else extensions
        for i, tip, dest, change in edits:
            require(
                i not in changes and compatible(ordinal, tip, dest, previous),
                "interacting repairs",
            )
            extensions.append((ordinal, tip, dest))
            changes[i] = change
    require(2 <= len(changes) <= 8, "expected two to eight independent shortfalls")
    return changes


WIRE = re.compile(rb'(?m)^<wire [^>\n]*layer="91"[^>\n]*>')


def patch(data, changes):
    rows = list(WIRE.finditer(data))
    xml_wires = ET.fromstring(data).findall(
        "drawing/schematic/sheets/sheet/nets/net/segment/wire"
    )
    require(
        len(rows) == len(xml_wires) and all(0 <= i < len(rows) for i in changes),
        "unexpected wiring revision",
    )
    for i, (key, old, new) in sorted(changes.items(), reverse=True):
        match = rows[i]
        require(
            ET.fromstring(match[0]).attrib == xml_wires[i].attrib, "wire index mismatch"
        )
        previous = f'{key}="{old}"'.encode()
        replacement = f'{key}="{new}"'.encode()
        require(match[0].count(previous) == 1, "stale coordinate")
        data = (
            data[: match.start()]
            + match[0].replace(previous, replacement)
            + data[match.end() :]
        )
    return data


def repair(damaged, devices, pads, limit):
    snapshot = inspect_sheet(damaged, devices, pads)
    edits = plan(snapshot, limit)
    fixed = patch(damaged, edits)
    result = inspect_sheet(fixed, devices, pads)[0]
    require(
        not result["faults"] and not result["missing"] and not result["unexpected"],
        "incomplete repair",
    )
    return fixed, edits, snapshot[0], result


def shortfalls(original, devices, pads):
    """Enumerate endpoint perturbations only on a checked, intact sheet."""
    proof, wires, segments, _ = inspect_sheet(original, devices, pads)
    require(
        not any(proof[k] for k in ("faults", "missing", "unexpected")),
        "invalid baseline",
    )
    options = defaultdict(list)
    for name, indices, _, _, marks in segments:
        for i in indices:
            if wires[i][0] == wires[i][1]:
                continue
            for side, tip in enumerate(wires[i]):
                if tip not in marks:
                    continue
                other = wires[i][1 - side]
                axis = int(tip[0] == other[0])
                delta = other[axis] - tip[axis]
                offset = min(abs(delta) / 10, D("0.4"))
                changed = tip[axis] + (offset if delta > 0 else -offset)
                field = "xy"[axis] + str(side + 1)
                options[name].append((i, (field, str(tip[axis]), str(changed))))
    return options


def pair_matrix(original, devices, pads):
    """Exercise all pairs of different wires terminating at marks of one named net."""
    options = shortfalls(original, devices, pads)
    rows = []
    for name, choices in options.items():
        for a, b in combinations(choices, 2):
            if a[0] == b[0]:
                continue
            damaged = patch(original, dict((a, b)))
            row = dict(net=name, wires=[a[0], b[0]], input_sha256=sha(damaged))
            try:
                result, edits, before, _ = repair(damaged, devices, pads, D("0.6"))
            except ValueError as err:
                row.update(status="refused", reason=str(err))
            else:
                inverse = {i: (key, new, old) for i, (key, old, new) in (a, b)}
                require(result == original and edits == inverse, "incorrect recovery")
                row.update(status="recovered", missing=len(before["missing"]))
            rows.append(row)
    return rows


def run(folder, output, matrix=False):
    devices, pads = reference(folder)
    original = read(folder / (PREFIX + ".sch"))
    require(sha(original) == ORIGINAL, "unexpected source revision")
    baseline = inspect_sheet(original, devices, pads)[0]
    require(
        not baseline["missing"]
        and not baseline["unexpected"]
        and not baseline["faults"],
        "source did not pass independent checks",
    )
    # A controlled perturbation only. The solver receives neither originals nor target coordinates.
    damaged = patch(
        original, {46: ("x2", "35.56", "36.06"), 47: ("y2", "193.04", "192.64")}
    )
    fixed, edits, before, after = repair(damaged, devices, pads, D("0.6"))
    require(
        fixed == original and len(before["faults"]) == 1 and before["missing"],
        "recovery mismatch",
    )
    undo = {i: (k, b, a) for i, (k, a, b) in edits.items()}
    output.mkdir(parents=True, exist_ok=False)
    for name, raw in [
        ("before", damaged),
        ("fixed", fixed),
        ("restored", patch(fixed, undo)),
    ]:
        path = output / (name + ".sch")
        path.write_bytes(raw)
        require(
            read(path) == (original if name == "fixed" else damaged), "write mismatch"
        )
        inspect_sheet(read(path), devices, pads)
    report = dict(
        original=sha(original),
        bom=BOM,
        board=BOARD,
        damaged=sha(damaged),
        fixed=sha(fixed),
        controlled_fault=True,
        original_unchanged=sha(read(folder / (PREFIX + ".sch"))) == ORIGINAL,
        before=before,
        after=after,
        edits=edits,
        undo=undo,
        engineering_verified=False,
    )
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    if matrix:
        rows = pair_matrix(original, devices, pads)
        (output / "matrix.json").write_text(json.dumps(rows, indent=2), encoding="utf8")
        print(
            "recovered", sum(r["status"] == "recovered" for r in rows), "of", len(rows)
        )
    print(
        "devices",
        len(devices),
        "pad assignments",
        len(pads),
        "pairs",
        before["matched_pairs"],
        "->",
        after["matched_pairs"],
        "edits",
        len(edits),
        "byte identical",
        True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("new_directory", type=Path)
    parser.add_argument("--matrix", action="store_true")
    args = parser.parse_args()
    run(args.source, args.new_directory, args.matrix)
