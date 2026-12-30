"""Single-sheet review of overlapping conductors and unanchored segments.

All findings concern XML centre lines and declared schematic terminals.
No board, candidate, repair, inferred connection or electrical conclusion.
"""

from collections import Counter, defaultdict
from fractions import Fraction

import eagle_holdout as boards
import eagle_supply_cross as supply
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]


def _line(a, b):
    """Group collinear segments by exact supporting line, including oblique ones."""
    require(a != b, "zero length")
    if a[0] == b[0]:
        return None, a[0]
    slope = Fraction(b[1] - a[1]) / Fraction(b[0] - a[0])
    return slope, Fraction(a[1]) - slope * Fraction(a[0])


def _overlaps(wires, nets, witnesses):
    # Lexicographic order is monotone on any one straight line. Ends equal
    # to a new start only touch at a point. Count wire pairs, not sites.
    groups = defaultdict(list)
    for i, (a, b) in enumerate(wires):
        groups[_line(a, b)].append((min(a, b), max(a, b), i))
    counts = Counter()
    examined = 0
    for group in groups.values():
        active = []
        for a, b, i in sorted(group):
            active = [span for span in active if span[1] > a]
            examined += len(active)
            require(examined <= 65536, "overlap budget")
            for c, d, j in active:
                if nets[i] == nets[j]:
                    continue
                left = any(c < p < d and p in witnesses[i] for p in (a, b))
                right = any(a < p < b and p in witnesses[j] for p in (c, d))
                counts[int(left) + int(right)] += 1
            active.append((a, b, i))
    return counts


def _floating(wires, nets, segments, reserved):
    """A bare one-wire net with one different external wire end at each tip."""
    per_net = Counter(name for name, *_ in segments)
    endpoints = defaultdict(list)
    for i, wire in enumerate(wires):
        for p in wire:
            endpoints[p].append(i)
    # Bound the repeated interior tests even with many labels on other nets.
    protected = reserved | set(endpoints)
    remaining = 262144
    found = 0
    for name, ids, pins, entries, marks in segments:
        if len(ids) != 1 or per_net[name] != 1 or pins or entries or marks:
            continue
        (i,) = ids
        if any(p in reserved or len(endpoints[p]) != 2 for p in wires[i]):
            continue
        peers = {nets[k] for p in wires[i] for k in endpoints[p] if k != i}
        if len(peers) != 2 or name in peers:
            continue
        remaining -= len(protected)
        require(remaining >= 0, "span budget")
        if any(sheet.contains(wires[i], p) for p in protected if p not in wires[i]):
            continue
        if not any(sheet.contains(w, p) for p in wires[i] for w in wires if p not in w):
            found += 1
    return found


def _unique(rows):
    table = sheet.index(rows)
    require(len({k.casefold() for k in table}) == len(table), "aliased terminal")
    return table


def _land(node):
    require(not len(node) and not (node.text or "").strip(), "nested pad")
    sheet.xy(node)
    if node.tag == "smd":
        require(
            node.get("layer") in ("1", "16")
            and all(sheet.D(node.attrib[k]) > 0 for k in ("dx", "dy")),
            "invalid surface pad",
        )
    else:
        drill = sheet.D(node.attrib["drill"])
        require(drill > 0 and node.get("layer") is None, "invalid hole")
        if "diameter" in node.attrib:
            require(sheet.D(node.attrib["diameter"]) > drill, "invalid pad ring")


def _check_pads(doc, devices, pads):
    # Bind each witness to a real pad definition in the schematic library.
    # Index each library and package once, independent of the number of pins.
    parts = sheet.index(doc.findall("parts/part"))
    libraries = sheet.library_index(doc)
    packages, available = {}, {}
    models, variants, assignments = {}, {}, {}
    symbols, gates, pins = {}, {}, {}
    for name, pad in pads:
        library = sheet.resolve_library(libraries, parts[name])
        if library not in packages:
            symbols[library] = sheet.index(library.findall("symbols/symbol"))
            models[library] = sheet.index(library.findall("devicesets/deviceset"))
            packages[library] = sheet.index(library.findall("packages/package"))
        part = parts[name]
        model = models[library][part.attrib["deviceset"]]
        if model not in variants:
            gates[model] = _unique(model.findall("gates/gate"))
            variants[model] = sheet.index(model.findall("devices/device"))
        device = variants[model][part.attrib["device"]]
        if device not in assignments:
            # Include links declared on gates that are not placed.
            links = defaultdict(list)
            for row in device.findall("connects/connect"):
                for key in row.attrib["pad"].split():
                    links[key.casefold()].append(row)
            assignments[device] = links
        (link,) = assignments[device][pad.casefold()]
        gate = gates[model][link.attrib["gate"]]
        symbol = symbols[library][gate.attrib["symbol"]]
        if symbol not in pins:
            pins[symbol] = _unique(symbol.findall("pin"))
        pin = pins[symbol][link.attrib["pin"]]
        require(
            pin.get("direction", "io")
            in {"nc", "in", "out", "io", "oc", "hiz", "pas", "pwr"},
            "unsupported terminal direction",
        )
        package = packages[library][devices[name]["Package"]]
        if package not in available:
            available[package] = _unique(n for n in package if n.tag in {"pad", "smd"})
        _land(available[package][pad])


def _review(raw):
    doc, page, nodes = supply._schematic(raw, staged=True)
    supply.budget.connections(doc, page)
    for tags in (page.findall("nets/net"), doc.findall("parts/part")):
        names = [node.attrib["name"].casefold() for node in tags]
        require(len(set(names)) == len(names), "ambiguous name")
    devices, pads = boards.predict(raw)
    require(len(pads) <= 512, "pad limit")
    _check_pads(doc, devices, pads)
    # Only reconstruct raw segment membership. Supply-path hints can require
    # many repeated scans and play no role in conductor overlap.
    disagreements = []
    wires, segments, points = sheet.collect(
        doc, devices, pads, disagreements=disagreements
    )
    require(not disagreements, "different pin assignment")
    require(len(nodes) == len(segments), "different segment inventory")
    locations, _, _ = sheet.ports(doc, page, devices)
    owners = Counter(locations.values())
    nets = [None] * len(wires)
    witnesses = {}
    reserved = points.copy()
    for name, ids, pins, entries, marks in segments:
        reserved.update(entries | marks)
        # A witness needs a unique placed pin and exactly one declared pad
        # in this same segment. Labels and supply symbols do not qualify.
        unique = {p for p, n in Counter(pins.values()).items() if owners[p] == n == 1}
        for i in ids:
            nets[i] = name
            witnesses[i] = unique
    counts = _overlaps(wires, nets, witnesses)
    return {
        "wires": len(wires),
        "overlapping_pairs": sum(counts.values()),
        "two_sided_pairs": counts[2],
        "one_sided_pairs": counts[1],
        "unwitnessed_pairs": counts[0],
        "bare_spans_between_nets": _floating(wires, nets, segments, reserved),
        "review_only": True,
        "board_verified": False,
        "physical_continuity_verified": False,
        "engineering_verified": False,
        "repair_authorized": False,
        "write_authorized": False,
    }


def inspect(schematic: bytes) -> dict:
    """Count declared cross-net risks without identifying or changing the drawing."""
    try:
        with supply.tree._validation():
            return _review(schematic)
    except ValueError:
        raise ValueError("unverified cross-net review") from None
