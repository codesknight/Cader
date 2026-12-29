"""Physical ATTDEF / ATTRIB order within the reviewed AC1032 subset.

Keep instance flags distinct from defaults. Attribute length, handle order
and a definition on a layout do not identify an INSERT's target.
"""

from collections import Counter, defaultdict

from .native_dimstyle import _one, _require

# Group 70, separate from the two group 280 values in the same subclass.
_INVISIBLE = 1
_PRESET = 8


def _codes(tags):
    return tuple(k for k, _ in tags)


def _attribute(row, registry):
    definition = row[0][1] == "ATTDEF"
    marker = "AcDbAttributeDefinition" if definition else "AcDbAttribute"
    i = row.index((100, "AcDbText"))
    j = row.index((100, marker))
    _require(_codes(row[:5]) == (0, 5, 330, 100, 8))
    _require(row[4][1] in registry["LAYER"])
    _require(_codes(row[5:i]) in ((), (6,), (62,), (6, 62), (370,)))
    text = row[i:j]
    _require(_codes(text[:6]) == (100, 10, 20, 30, 40, 1) and text[4][1] > 0)
    fields = _codes(text[6:])
    # Optional alignment point is all three coordinates, in order.
    if fields[-3:] == (11, 21, 31):
        fields = fields[:-3]
        if fields[-1:] == (72,):
            _require(0 <= _one(text, 72) <= 5)
            fields = fields[:-1]
    _require(fields in ((), (7,), (41,), (41, 7), (50, 7)))
    for code, v in row[5:j]:
        if code == 6:
            _require(v.casefold() in registry["LTYPE"])
        elif code == 7:
            _require(v in registry["STYLE"])
        elif code == 41:
            _require(v > 0)

    tail = row[j + 1 :]
    if len(tail) >= 4 and tail[-4][0] == 1001:
        app, start, item, end = tail[-4:]
        _require(definition and app[1] in registry["APPID"])
        _require(start == (1002, "{") and item[0] == 1000 and end == (1002, "}"))
        tail = tail[:-4]
    prefix = (280, 3, 2, 70) if definition else (280, 2, 70)
    _require(_codes(tail) in (prefix + (280,), prefix + (74, 280)))
    _require(tail[0][1] == 0 and tail[-1][1] in (0, 1))
    tag, flags = (_one(tail, k) for k in (2, 70))
    _require(0 < len(tag) <= 255 and tag.isprintable() and not any(c.isspace() for c in tag))
    # Constant, verification and multiline attributes need separate rules.
    _require(flags in (0, _INVISIBLE, _PRESET, _PRESET | _INVISIBLE))
    vertical = _one(tail, 74) if len(tail) == len(prefix) + 2 else None
    _require(vertical is None or 0 <= vertical <= 3)
    return (tag, flags & _PRESET, vertical, tail[-1][1]), bool(flags & _INVISIBLE)


def _terminator(row, registry):
    _require(_codes(row) in ((0, 5, 330, 100, 8), (0, 5, 330, 100, 8, 370)))
    _require(row[4][1] in registry["LAYER"])


def attributes(tables, sections, links, children, tail, spaces):
    """Use only already checked direct names and their unique named reverse links."""
    registry = {
        k: {_one(r, 2) for r in tables[k][1:]} for k in ("LAYER", "STYLE", "LTYPE", "APPID")
    }
    registry["LTYPE"] = {v.casefold() for v in registry["LTYPE"]}
    declarations = defaultdict(list)
    by_handle = {}
    loose = 0
    for section in ("BLOCKS", "ENTITIES"):
        for row in sections[section]:
            key = row[1][1]
            kind = row[0][1]
            if kind == "ATTDEF":
                value = _attribute(row, registry)
                if section == "BLOCKS" and _one(row, 330) not in spaces:
                    declarations[_one(row, 330)].append(value)
                else:
                    # Free-standing ATTDEF on a layout isn't part of a symbol.
                    loose += 1
            elif kind == "ATTRIB":
                by_handle[key] = _attribute(row, registry)
            elif kind == "SEQEND":
                _terminator(row, registry)
    for entries in declarations.values():
        _require(len(entries) == len({meta[0].casefold() for meta, _ in entries}))

    lengths = defaultdict(set)
    frequency = Counter()
    different = set()
    matched = defaults = instances = added = removed = changed = after = 0
    for section in ("BLOCKS", "ENTITIES"):
        for row in sections[section]:
            if row[0][1] != "INSERT" or row is tail:
                continue
            key = row[1][1]
            target = links[key]
            _require((target in declarations) == (key in children))
            if key not in children:
                continue
            # No inference from a neighbouring chain or from a matching length.
            items = children[key]
            count = len(items) - 1
            _require(len(declarations[target]) == count)
            lengths[count].add(target)
            frequency[count] += 1
            mismatch = False
            end = int(items[-1], 16)
            for i, (expected, hidden) in enumerate(declarations[target]):
                actual, flag = by_handle[items[i]]
                _require(actual == expected)
                matched += 1
                defaults += hidden
                instances += flag
                added += flag and not hidden
                removed += hidden and not flag
                mismatch |= hidden != flag
                after += int(items[i], 16) > end
            if mismatch:
                changed += 1
                different.add(target)

    _require(matched == len(by_handle) and frequency.total() == len(children))
    shared = {n for n, targets in lengths.items() if len(targets) > 1}
    return {
        "block_attdefs": sum(map(len, declarations.values())),
        "layout_attdefs": loose,
        "referenced_definitions": sum(map(len, lengths.values())),
        "chains": len(children),
        "linked_attributes": matched,
        "max_attributes": max(lengths, default=0),
        "default_hidden": defaults,
        "instance_hidden": instances,
        "instance_only_hidden": added,
        "default_only_hidden": removed,
        "different_flags_chains": changed,
        "different_flags_definitions": len(different),
        "shared_lengths": len(shared),
        "shared_lengths_with_mixed_overrides": sum(
            bool(lengths[n] & different) and bool(lengths[n] - different) for n in shared
        ),
        "shared_length_definitions": sum(len(lengths[n]) for n in shared),
        "shared_length_chains": sum(frequency[n] for n in shared),
        "after_terminator_by_numeric_order": after,
    }
