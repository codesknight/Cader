"""Read-only comparison of two LAN-Bee editions at the same label positions.

Read each published word independently of the component inventory. Trace the
connections in the associated schematic and board, then test the consequence
of substituting the other edition's labels. Never use that substitution as a fix.
"""

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import eagle_blind as blind
import eagle_lands as lands
import eagle_net_flags as flags
import walrus_sheet as sheet
from walrus_sheet import require

EDITIONS = (flags.LAN, flags.LAN12)


@dataclass(frozen=True)
class Link:
    word: str
    rotation: str
    segments: tuple
    terminals: tuple


def _component(wires, origin):
    neighbors = defaultdict(set)
    for a, b in wires:
        require(a != b and a not in neighbors[b], "zero or duplicate line")
        neighbors[a].add(b)
        neighbors[b].add(a)
    require(len(neighbors[origin]) == 1, "unbound local flag")
    seen = set()
    todo = [origin]
    while todo:
        point = todo.pop()
        if point not in seen:
            seen.add(point)
            todo.extend(neighbors[point] - seen)
    require(
        len(seen) == len(neighbors) == len(wires) + 1, "expected one connected tree"
    )
    return seen


def _links(scheme, devices, pads):
    page = scheme.find("sheets/sheet")
    rows = flags.flags(page)
    points, physical, _ = sheet.ports(scheme, page, devices)
    by_tip = {}
    assigned = set()
    for net in page.findall("nets/net"):
        name = net.get("name")
        for segment in net.findall("segment"):
            label = segment.find("label")
            if label is None:
                continue
            origin = sheet.xy(label)
            wires = tuple(
                sorted(
                    tuple(sorted((sheet.xy(w, "1"), sheet.xy(w, "2"))))
                    for w in segment.findall("wire")
                )
            )
            component = _component(wires, origin)
            terminals = []
            for pin in segment.findall("pinref"):
                key = tuple(pin.attrib[k] for k in ("part", "gate", "pin"))
                require(
                    points.get(key) in component and physical.get(key),
                    "no local terminal",
                )
                for pad in physical[key]:
                    address = (key[0], pad)
                    require(
                        address not in assigned and pads.get(address) == name,
                        "unbound flag pad",
                    )
                    assigned.add(address)
                    terminals.append((address, points[key]))
            require(terminals and origin not in by_tip, "ambiguous flag endpoints")
            by_tip[origin] = Link(
                name, label.get("rot", "R0"), wires, tuple(sorted(terminals))
            )
    require(
        len(by_tip) == len(rows)
        and assigned == {a for a, n in pads.items() if n in {r.name for r in rows}},
        "incomplete paired terminals",
    )
    return by_tip


def _read(root, name):
    _, source, board = next(blind.boards._frozen_inputs(root, {name: blind.P378[name]}))
    verified = lands.audit(source, board)
    prediction = blind.boards.predict(source)
    devices, pads, _ = blind.boards._inventory(source, board)
    require(
        not any(blind.boards.compare_prediction(prediction, devices, pads).values()),
        "release inventory mismatch",
    )
    proof = sheet.inspect_sheet(source, devices, pads)[0]
    require(
        not any(proof[k] for k in ("faults", "missing", "unexpected")),
        "unverified reference",
    )
    published = flags.witness(root, name)
    scheme = sheet.ET.fromstring(source).find("drawing/schematic")
    links = _links(scheme, devices, pads)
    require(
        verified["connected_pads"] == len(pads)
        and published["matched_flags"] == len(links),
        "release coverage mismatch",
    )
    return source, board, links, pads


def _pairs(pads):
    groups = defaultdict(list)
    for address, name in pads.items():
        groups[name].append(address)
    return {p for group in groups.values() for p in combinations(sorted(group), 2)}


def compare(old, new, old_pads, new_pads):
    require(old.keys() == new.keys() and old, "different flag anchors")
    old_words = Counter(flag.word for flag in old.values())
    require(
        old_words == Counter(flag.word for flag in new.values())
        and all(n == 2 for n in old_words.values()),
        "different flag pairs",
    )
    changed = []
    for point, left in old.items():
        right = new[point]
        require(
            (left.rotation, left.segments, left.terminals)
            == (right.rotation, right.segments, right.terminals),
            "local geometry or terminal differs",
        )
        for address, _ in left.terminals:
            require(
                old_pads.get(address) == left.word
                and new_pads.get(address) == right.word,
                "label not corroborated by board",
            )
        if left.word != right.word:
            changed.append(point)
    require(
        len(changed) == 2
        and all(len(old[p].terminals) == 1 for p in changed)
        and old[changed[0]].word == new[changed[1]].word
        and old[changed[1]].word == new[changed[0]].word,
        "not a two-position exchange",
    )

    def substitute(links, pads):
        substituted = dict(pads)
        for left, right in (changed, changed[::-1]):
            ((addr, _),) = links[left].terminals
            substituted[addr] = links[right].word
        a, b = _pairs(pads), _pairs(substituted)
        return len(a - b), len(b - a)

    old_lost, old_extra = substitute(old, old_pads)
    require(
        (old_lost, old_extra) == substitute(new, new_pads)
        and min(old_lost, old_extra) > 0,
        "no symmetric pair counterexample",
    )
    old_set, new_set = _pairs(old_pads), _pairs(new_pads)
    return {
        "same_flag_locations": len(old),
        "paired_terminals": sum(len(f.terminals) for f in old.values()),
        "changed_labels": len(changed),
        "changed_pad_signals": sum(
            old_pads[k] != new_pads[k] for k in old_pads.keys() & new_pads.keys()
        ),
        "old_pairs": len(old_set),
        "new_pairs": len(new_set),
        "common_pairs": len(old_set & new_set),
        "substitution_lost": old_lost,
        "substitution_extra": old_extra,
        "review_only": True,
    }


def inspect(root):
    a, b = (_read(root, name) for name in EDITIONS)
    for left, right in ((a, b), (b, a)):
        try:
            lands.audit(left[0], right[1])
        except ValueError as exc:
            require(
                str(exc) in ("package mismatch", "connected device missing on board"),
                "unexpected cross-edition refusal",
            )
        else:
            raise ValueError("unrejected cross-edition board")
    return compare(a[2], b[2], a[3], b[3])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(inspect(parser.parse_args().root), indent=2))
