"""Bound the four axial extensions suggested by a damaged supply sheet.

Only inspect is public. A canonical decimal spelling is a reversible local
choice, not evidence of the lost spelling, a distinct junction identity,
a board connection or authority to edit a drawing.
"""

import re

import eagle_ground_probe as probe
import walrus_sheet as sheet
from walrus_sheet import require

__all__ = ["inspect"]

_WIRE = re.compile(rb"<wire(?=[ \t\r\n/>])")
_WORD = re.compile(r"-?(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{0,8}[1-9])?")


def _word(value):
    require(_WORD.fullmatch(value) and value != "-0", "unsupported decimal")
    return value


def _plan(site, rows):
    # Left/right change x, bottom/top change y. Take the replacement from
    # both ends of both perpendicular arms, never from a junction record.
    edits = {}
    for axis, key in enumerate("xy"):
        others = site.heads[2:] if not axis else site.heads[:2]
        (target,) = {
            _word(rows[i].attrib[key + end]) for i, _ in others for end in "12"
        }
        require(sheet.D(target) == site.center[axis], "different intersection")
        for i, side in site.heads[2 * axis : 2 * axis + 2]:
            field = key + str(side + 1)
            old = _word(rows[i].attrib[field])
            require(i not in edits and old != target, "repeated lead")
            edits[i] = field, old, target
    require(len(edits) == 4, "incomplete extension")
    return edits


def _offsets(raw):
    # _discover has already rejected comments, embedded DTDs and non-UTF8
    # input. Align every start tag before filtering out symbol graphics.
    doc = sheet.ET.fromstring(raw)
    rows = []
    for token, node in zip(_WIRE.finditer(raw), doc.iter("wire"), strict=True):
        if node.get("layer") != "91":
            continue
        fields = " ".join(f'{k}="{v}"' for k, v in node.attrib.items())
        wire = f"<wire {fields}/>".encode()
        start = token.start()
        require(raw.startswith(wire, start), "nonliteral wire")
        rows.append((wire, start))
    return rows


def _apply(raw, changes, count):
    require(type(changes) is dict and len(changes) == 4, "expected four changes")
    for i, value in changes.items():
        require(
            type(i) is int
            and 0 <= i < count
            and type(value) is tuple
            and len(value) == 3
            and all(type(s) is str for s in value)
            and value[0] in {"x1", "x2", "y1", "y2"}
            and _word(value[1]) != _word(value[2]),
            "invalid change",
        )
    rows = _offsets(raw)
    require(len(rows) == count, "unbound wire")
    out = []
    cursor = 0
    for i, (field, old, new) in sorted(changes.items()):
        wire, offset = rows[i]
        prefix = f' {field}="'.encode()
        expected = prefix + old.encode() + b'"'
        require(wire.count(expected) == 1, "different old value")
        pos = offset + wire.index(expected) + len(prefix)
        require(pos >= cursor, "overlapping words")
        out.extend((raw[cursor:pos], new.encode()))
        cursor = pos + len(old)
    out.append(raw[cursor:])
    result = b"".join(out)
    require(len(result) < 2**21, "oversized result")
    return result


def _confirm(damaged, candidate, edits):
    # Independently rebind prior wire ordinals, sides, old lexemes and targets.
    evidence = probe.inspect(damaged)
    site, before, _, rows, *_ = probe._discover(damaged)
    expected = _plan(site, rows)
    require(
        type(edits) is dict
        and edits == expected
        and type(candidate) is bytes
        and candidate == _apply(damaged, edits, len(before)),
        "unbound proposal",
    )
    inverse = {i: (field, b, a) for i, (field, a, b) in expected.items()}
    require(
        _apply(candidate, inverse, len(before)) == damaged
        and probe.duplicates.JUNCTION.findall(candidate)
        == probe.duplicates.JUNCTION.findall(damaged),
        "non-reversible proposal",
    )
    devices, pads = probe.boards.predict(damaged)
    require(probe.boards.predict(candidate) == (devices, pads), "pin mapping changed")
    proof, after, *_ = sheet.inspect_sheet(candidate, devices, pads)
    require(
        not any(proof[key] for key in ("missing", "unexpected", "faults"))
        and len(before) == len(after)
        and all(
            after[i][side] == (site.center if (i, side) in site.heads else pt)
            for i, line in enumerate(before)
            for side, pt in enumerate(line)
        ),
        "different endpoint graph",
    )
    return {
        **evidence,
        "changed_endpoints": len(expected),
        "untouched_endpoints": 2 * len(before) - len(expected),
        "unchanged_wires": len(before) - len(expected),
        "changed_markers": 0,
        "inverse_byte_match": True,
        "schematic_pairs_after": proof["matched_pairs"],
        "original_bytes_verified": False,
        "board_verified": False,
        "repair_authorized": False,
        "engineering_verified": False,
    }


def _scope(damaged):
    with probe.supply.tree._validation():
        site, _, _, rows, *_ = probe._discover(damaged)
        edits = _plan(site, rows)
        candidate = _apply(damaged, edits, len(rows))
        return candidate, edits, _confirm(damaged, candidate, edits)


def inspect(damaged: bytes) -> dict:
    """Report aggregate observations. Never return the private trial or edits."""
    try:
        return _scope(damaged)[2]
    except ValueError:
        raise ValueError("unverified supply scope") from None
