"""Bound repeated symbol and connection lookups on one parsed sheet.

One budget is charged for each repeated traversal in a single pass. A cached
definition still costs a visit for each placed instance. No cached results or
geometric witnesses are shared across inputs.
"""

from collections import Counter

import walrus_sheet as sheet
from walrus_sheet import require

_LIMIT = 8192


def _small(doc, page):
    largest = max((len(s.findall("pin")) for s in doc.iter("symbol")), default=0)
    return len(page.findall("instances/instance")) * largest <= _LIMIT


def _scan(doc, page, *, connections):
    instances = page.findall("instances/instance")
    rows = doc.findall("parts/part")
    require(0 < len(rows) <= len(instances) <= _LIMIT, "placement limit")
    parts = sheet.index(rows)
    libraries = sheet.library_index(doc)
    seen, groups, pins, cost = set(), {}, {}, Counter()

    def charge(stage, n):
        cost[stage] += n
        require(cost[stage] <= _LIMIT, "placement limit")

    def lookup(parent, name, item):
        # Bound both levels of the same XPath traversals used by ports().
        # Include non-matching siblings, even when the selected table is tiny.
        key = (parent, name)
        if key not in groups:
            require(len(parent) <= _LIMIT, "placement limit")
            visits = len(parent) + sum(len(child) for child in parent.findall(name))
            require(visits <= _LIMIT, "placement limit")
            matches = parent.findall(name + "/" + item)
            if item == "connect":
                table = Counter()
                for row in matches:
                    table[row.attrib["gate"]] += len(row.attrib["pad"].split())
            else:
                table = sheet.index(matches)
            groups[key] = (visits, table)
        visits, table = groups[key]
        charge(name, visits)
        return table

    for node in instances:
        part_name, gate_name = node.attrib["part"], node.attrib["gate"]
        key = (part_name, gate_name)
        require(key not in seen, "duplicate placement")
        seen.add(key)
        part = parts[part_name]
        lib = sheet.resolve_library(libraries, part)
        model = lookup(lib, "devicesets", "deviceset")[part.attrib["deviceset"]]
        if connections:
            variant = lookup(model, "devices", "device")[part.attrib["device"]]
            charge("pads", lookup(variant, "connects", "connect")[gate_name])
        else:
            gate = lookup(model, "gates", "gate")[gate_name]
            symbol = lookup(lib, "symbols", "symbol")[gate.attrib["symbol"]]
            charge("symbol_children", len(symbol))
            if symbol not in pins:
                pins[symbol] = len(symbol.findall("pin"))
            charge("pins", pins[symbol])
    require({name for name, _ in seen} == parts.keys(), "missing placement")
    return cost


def geometry(doc, page, *, staged):
    """The legacy upper bound remains exclusive to the original entry."""
    if staged is False:
        return _small(doc, page)
    require(staged is True, "unknown placement policy")
    _scan(doc, page, connections=False)
    return True


def connections(doc, page):
    """Only after a unique geometric intersection, before any pad expansion."""
    _scan(doc, page, connections=True)
