"""Strict input for selected, independently specified native fields.

The caller pins an external UTF-8 JSON document, never a projection derived
here from an export. The schema has exactly schema, basis, source_sha256 and
records. Basis describes a claim only. Each record binds an identity, owner,
section, zero-based position, owner_count, kind, layer and all kind-specific
fields below. Positions follow physical order, excluding BLOCK and ENDBLK.
A scoped owner need not list unrelated direct members; its count still covers
them. An attributed INSERT requires the complete child and declaration lists.
"""

import json
import re
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
from math import isfinite

from .native_dimstyle import _handle, _require

_SCHEMA = "cader.native-expected-fields.v1"
_COMMON = {"handle", "kind", "section", "owner", "position", "owner_count", "layer"}
_ATTR = {"tag", "flags", "text", "lock"}
_EXTRA = {
    "LINE": {"start", "end"},
    "ATTDEF": _ATTR,
    "INSERT": {"target", "name", "point", "attributes"},
    "ATTRIB": _ATTR | {"declaration"},
    "SEQEND": set(),
}
_MAX_RECORDS = 4096


def _unique(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs))
    return obj


def _number(n, stop):
    _require(type(n) is int and 0 <= n < stop)


def _string(value, *, text=False):
    _require(type(value) is str and value.isprintable())
    if text:
        _require(len(value) <= 4096)
    else:
        _require(0 < len(value) <= 255 and value == value.strip())


def _binary64(literal):
    value = float(literal)
    _require(isfinite(value) and (value != 0 or Decimal(literal).is_zero()))
    return value


def _point(values):
    # Require binary64 JSON numbers, including a decimal point or exponent.
    # The hex representation preserves the exact bit pattern of signed zero.
    _require(type(values) is list and len(values) in (2, 3))
    _require(all(type(x) is float and isfinite(x) for x in values))
    return tuple(x.hex() for x in values)


def _record(r):
    kind = r["kind"]
    _require(r.keys() == _COMMON | _EXTRA[kind])
    _require(_handle(r["handle"]) != _handle(r["owner"]))
    _require(r["section"] in ("BLOCKS", "ENTITIES"))
    _number(r["owner_count"], 50001)
    _number(r["position"], r["owner_count"])
    _string(r["layer"])
    if kind == "LINE":
        r["start"], r["end"] = _point(r["start"]), _point(r["end"])
        _require(len(r["start"]) == len(r["end"]))
    if kind == "INSERT":
        _string(r["name"])
        _require(_handle(r["target"]) not in (r["handle"], r["owner"]))
        r["point"] = _point(r["point"])
        _require(len(r["point"]) == 3)
        _number(r["attributes"], _MAX_RECORDS)
    if kind in ("ATTRIB", "SEQEND"):
        _require(r["section"] == "ENTITIES")
    if kind in ("ATTDEF", "ATTRIB"):
        if kind == "ATTDEF":
            _require(r["section"] == "BLOCKS")
        else:
            _handle(r["declaration"])
        _string(r["text"], text=True)
        _string(r["tag"])
        _require(not any(c.isspace() for c in r["tag"]))
        _number(r["lock"], 2)
        _number(r["flags"], 10)
        _require(r["flags"] in (0, 1, 8, 9))


def _links(by_id):
    """Reject internally contradictory positions, targets and attribute claims."""
    sizes, names, targets = {}, {}, {}
    occupied, layouts = set(), set()
    children = defaultdict(dict)
    declarations = defaultdict(list)
    for r in by_id.values():
        owner, pos = r["owner"], r["position"]
        _require(sizes.setdefault(owner, r["owner_count"]) == r["owner_count"])
        _require((owner, pos) not in occupied)
        occupied.add((owner, pos))
        kind = r["kind"]
        if kind in ("ATTRIB", "SEQEND"):
            _require(by_id[owner]["kind"] == "INSERT")
            children[owner][pos] = r
            continue
        _require(owner not in by_id)
        if r["section"] == "ENTITIES":
            layouts.add(owner)
        if kind == "ATTDEF":
            declarations[owner].append(r)
        if kind == "INSERT":
            name, target = r["name"], r["target"]
            _require(target not in by_id)
            _require(names.setdefault(target, name) == name)
            _require(targets.setdefault(name.casefold(), target) == target)
    _require(layouts.isdisjoint(names))
    for group in declarations.values():
        group.sort(key=lambda item: item["position"])
        _require(len({r["tag"].casefold() for r in group}) == len(group))
    for h, r in by_id.items():
        if r["kind"] != "INSERT":
            continue
        count = r["attributes"]
        defs = declarations[r["target"]]
        chain = children[h]
        _require(len(defs) == count and len(chain) == (count + 1 if count else 0))
        if count:
            _require(r["section"] == "ENTITIES" and sizes[h] == count + 1)
            _require(chain[count]["kind"] == "SEQEND")
        for i, expected in enumerate(defs):
            actual = chain[i]
            _require(actual["kind"] == "ATTRIB" and actual["declaration"] == expected["handle"])
            _require(actual["tag"] == expected["tag"] and actual["lock"] == expected["lock"])
            _require((actual["flags"] ^ expected["flags"]) in (0, 1))


def _expected(data, pin, left_source, right_source, left_hash, right_hash):
    _require(type(data) is bytes and 0 < len(data) <= 1 << 20)
    _require(type(pin) is str and sha256(data).hexdigest() == pin)
    _require(type(left_source) is type(right_source) is str)
    _require(left_source == right_source and re.fullmatch("[a-f0-9]{64}", left_source))
    # Source and witness identities are external inputs, never export hashes.
    _require(left_source not in (pin, left_hash, right_hash))
    obj = json.loads(data.decode("utf8"), object_pairs_hook=_unique, parse_float=_binary64)
    _require(obj.keys() == {"schema", "basis", "source_sha256", "records"})
    _require(obj["schema"] == _SCHEMA and obj["source_sha256"] == left_source)
    _require(obj["basis"] in ("synthetic_fixture", "independent_pre_export"))
    items = obj["records"]
    _require(type(items) is list and 0 < len(items) <= _MAX_RECORDS)
    by_id = {}
    for r in items:
        _record(r)
        _require(r["handle"] not in by_id)
        by_id[r["handle"]] = r
    _links(by_id)
    return by_id
