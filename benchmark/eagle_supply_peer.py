"""Read-only diagnosis of a remote supply crossing on a double-tee cross.

The two crossing trees each terminate at one physical pad. Their supply
symbols and nets are distinct, but their pads belong to the same component.
Geometric evidence alone does not establish electrical isolation.
"""

import eagle_supply_cross as base
import walrus_sheet as sheet
from eagle_supply_review import _intersection
from walrus_sheet import require

__all__ = ["inspect"]


def _single_contact(state):
    _, _, segments, _ = state.snapshot
    # Unpacking exactly one row also exhausts the foreign annotation checks.
    ((first, second, other),) = base._contacts(state.snapshot, state.remote)
    target, _, pins, _, _ = segments[state.remote]
    name, _, adjacent, entries, marks = segments[other]
    require(
        name.casefold() != target.casefold()
        and len(adjacent) == len(entries.supplies) == 1
        and not entries.label_count
        and not marks,
        "expected another single-pad supply path",
    )
    (left,) = pins
    (right,) = adjacent
    require(
        left[0] == right[0] and left[1].casefold() != right[1].casefold(),
        "expected two distinct pads on one component",
    )
    lands = base.tree._lands(state.doc, "parts/part", state.devices, (left, right))
    require(
        len({(sheet.D(f["x"]), sheet.D(f["y"])) for _, f in lands.values()}) == 2,
        "coincident land centers",
    )
    return first, second, other


def _signal(state, other):
    """Account for the *whole* other supply, including remaining segments."""
    _, _, segments, _ = state.snapshot
    name = segments[other][0]
    target = segments[state.remote][0]
    page = state.doc.find("sheets/sheet")
    parts = state.doc.findall("parts/part")
    indices = [i for i, g in enumerate(segments) if g[0] == name]
    require(
        sum(
            n.get("name").casefold() == name.casefold()
            for n in page.findall("nets/net")
        )
        == 1
        and len({p.get("name").casefold() for p in parts}) == len(parts)
        and len(indices) <= 64
        and sum(len(segments[i][1]) for i in indices) <= 256,
        "ambiguous or unsupported signal",
    )
    locations, _, supplies = sheet.ports(state.doc, page, state.devices)
    declared = sheet.supply_names(state.doc, supplies)
    refs = [k for k, v in declared.items() if v.casefold() == name.casefold()]
    original = {k[0].casefold() for k, v in declared.items() if v == target}
    symbols = {k[0].casefold() for k in refs}
    require(
        len(indices) == len(refs) == len(symbols) == len({locations[k] for k in refs})
        and not original & symbols
        and all(k[0] not in state.devices and declared[k] == name for k in refs),
        "aliased supply symbols",
    )
    ports = set()
    terminals = set()
    for i in indices:
        _, _, pins, entries, _ = segments[i]
        require(
            pins
            and len(entries.supplies) == 1
            and not entries.label_count
            and not entries.supplies & ports
            and not terminals & pins.keys(),
            "ambiguous signal segment",
        )
        base._tree(state.snapshot, i, state.owners)
        ports.update(entries.supplies)
        terminals.update(pins)
    require(
        ports == {locations[k] for k in refs}
        and terminals == {k for k, v in state.pads.items() if v == name}
        and len({(a.casefold(), b.casefold()) for a, b in terminals}) == len(terminals),
        "incomplete network",
    )
    base._check_lands(state.doc, state.devices, terminals)
    return indices, terminals


def _intersections(state, contact, indices):
    _, wires, segments, pins = state.snapshot
    first, second, other = contact
    reserved = pins.union(*(g[3] | g[4] for g in segments))
    seen = set()
    primary = 0
    for i in indices:
        for a, b, j in base._contacts(state.snapshot, i):
            if i == other:
                require(
                    (a, b, j) == (second, first, state.remote),
                    "additional peer contact",
                )
                primary += 1
            else:
                require(
                    j not in indices and j not in (state.selected, state.remote),
                    "additional target contact",
                )
            point = _intersection(wires[a], wires[b], pins, reserved)
            require(
                len(seen) < 128
                and point not in seen
                and {k for k, w in enumerate(wires) if sheet.contains(w, point)}
                == {a, b},
                "repeated or multiwire crossing",
            )
            seen.add(point)
    require(primary == 1, "missing reciprocal crossing")
    return len(seen) - primary


def _probe(damaged):
    with base.tree._validation():
        state = base._local(damaged)
        contact = _single_contact(state)
        indices, terminals = _signal(state, contact[2])
        others = _intersections(state, contact, indices)
        report, selected, remote, edits, masks = base._report(state)
        _, edges, pins, ports, _ = state.snapshot[2][contact[2]]
        return (
            {
                **report,
                "remote_crossings": 1,
                "crossing_pads": len(pins),
                "crossing_edges": len(edges),
                "crossing_supplies": len(ports.supplies),
                "crossing_unmarked": True,
                "crossing_same_device": True,
                "crossing_signal_segments": len(indices),
                "crossing_signal_pads": len(terminals),
                "crossing_signal_other_crossings": others,
                "isolation_verified": False,
            },
            selected,
            remote,
            edits,
            masks,
        )


def inspect(damaged: bytes) -> dict:
    """Return aggregate observations from damaged schematic bytes only.

    Only the two intersecting segments have exactly one mutual crossing.
    Other segments of the second supply can cross unrelated networks at
    separate unmarked interior points. Counts do not attest connectivity.
    Unsupported inputs raise ValueError without drawing content.
    """
    try:
        return _probe(damaged)[0]
    except ValueError:
        raise ValueError("unverified peer crossing") from None
