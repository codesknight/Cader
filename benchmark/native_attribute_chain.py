"""Offline comparison of synthetic AC1032 model-space attribute chains only.

The witness names a model block record and lists all attributed INSERTs. Each
ordered child list has one or more ATTRIBs and a final SEQEND. Its enclosing
INSERT identifies the sequence parent. Each child also has an independent
physical_owner (raw 330). The fixture writer uses the model record for
ATTRIBs and the INSERT for SEQEND. A loader may change both.

This benchmark uses raw bytes. It never loads drawings, resolves targets,
repairs records or substitutes for native snapshot or witness validation.
"""

import json
import re
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256

from cader_mcp import native_dimstyle as base
from cader_mcp import native_snapshot_bytes as wire
from cader_mcp import native_snapshot_coverage as coverage
from cader_mcp.native_dimstyle import _handle, _one, _require
from cader_mcp.native_witness_compare import _LIMITS
from cader_mcp.native_witness_fields import _string, _unique

_BOUNDARY = {
    **_LIMITS,
    "scope": "synthetic_attribute_chain",
    "native_snapshot_verified": False,
    "export_independence_verified": False,
}
_COMMON = (0, 5, 330, 100, 8)
_ATTRIB = (*_COMMON, 100, 10, 20, 30, 40, 1, 100, 2, 70)
_FIELDS = ("physical_owner", "sequence_parent", "position", "lock")
_MAX_CHAINS = 128
_MAX_ATTRIBUTES = 64


@dataclass(frozen=True)
class _Child:
    kind: str
    physical_owner: str
    sequence_parent: str
    position: int
    lock: int | None


@dataclass(frozen=True)
class _Inventory:
    layout: str
    counts: dict[str, int]
    children: dict[str, _Child]


def _expected(data, pin, source, other, left, right):
    _require(type(data) is bytes and 0 < len(data) <= 65536)
    _require(type(pin) is str and sha256(data).hexdigest() == pin)
    _require(type(source) is type(other) is str and source == other)
    _require(re.fullmatch("[0-9a-f]{64}", source) and source not in (left, right, pin))
    spec = json.loads(data.decode("utf8"), object_pairs_hook=_unique)
    _require(spec.keys() == {"schema", "basis", "source_sha256", "layout", "chains"})
    _require(spec["schema"] == "cader.synthetic-attribute-chain.v1")
    _require(spec["basis"] == "synthetic_fixture" and spec["source_sha256"] == source)
    layout = _handle(spec["layout"])
    chains = spec["chains"]
    _require(type(chains) is list and 1 <= len(chains) <= _MAX_CHAINS)
    counts, expected = {}, {}
    seen = {layout}
    for chain in chains:
        _require(chain.keys() == {"insert", "children"})
        parent = _handle(chain["insert"])
        _require(parent not in seen)
        seen.add(parent)
        children = chain["children"]
        _require(type(children) is list and 2 <= len(children) <= _MAX_ATTRIBUTES + 1)
        counts[parent] = len(children) - 1
        for pos, child in enumerate(children):
            h = _handle(child["handle"])
            _require(h not in seen)
            seen.add(h)
            end = pos == counts[parent]
            _require(child["kind"] == ("SEQEND" if end else "ATTRIB"))
            keys = {"kind", "handle", "physical_owner"}
            _require(child.keys() == (keys if end else keys | {"lock"}))
            owner = _handle(child["physical_owner"])
            _require(owner == (parent if end else layout))
            lock = None if end else child["lock"]
            _require(end or (type(lock) is int and lock in (0, 1)))
            expected[h] = _Child(child["kind"], owner, parent, pos, lock)
    return _Inventory(layout, counts, expected)


def _codes(row):
    return tuple(k for k, _ in row)


def _entities(data):
    # Byte coverage and section/identity checks are shared with the native
    # reader. This writer has its own BLOCK_RECORD count and no BLKREFS.
    tags = 0
    for i, row in enumerate(wire.checked_rows(data, None)):
        tags += len(row)
        _require(i < 2048 and tags <= 32768)
        kind = row[0][1]
        if kind == "CLASS":
            _require(_codes(row) == coverage._CLASS_CODES)
        elif kind == "ENDTAB":
            _require(len(row) == 1)
        _require(all(c != (5 if kind == "DIMSTYLE" else 105) for c, _ in row))
    sections, _ = base._sections(data, False)
    _require("ACDSDATA" not in sections)
    _require(
        all(
            r[0][1] in {"BLOCK", "LINE", "ATTDEF", "ENDBLK"} for r in sections["BLOCKS"]
        )
    )
    tables = {}
    active = None
    for row in sections["TABLES"]:
        kind = row[0][1]
        if kind == "TABLE":
            name = _one(row, 2)
            _require(not active and name in base.raw._TABLES and name not in tables)
            active = name
            tables[name] = [row]
        elif kind == "ENDTAB":
            _require(active)
            active = None
        else:
            _require(kind == active)
            tables[active].append(row)
    block = tables["BLOCK_RECORD"]
    _require(not active and _one(block[0], 70) == len(block) - 1)
    _require(_codes(block[0]) == (0, 2, 5, 330, 100, 70))
    _require(block[0][3:5] == [(330, "0"), (100, "AcDbSymbolTable")])
    records, layouts, links = base._records(tables)
    _require(not links)
    (model,) = (h for h, (_, role) in records.items() if role == "model_space")
    found = {}
    for row in sections["OBJECTS"]:
        _require(row[0][1] in coverage._KINDS["OBJECTS"])
        if row[0][1] == "LAYOUT":
            _require(row.count((100, "AcDbLayout")) == 1)
            start = row.index((100, "AcDbLayout")) + 1
            found[_one(row, 5)] = _one(row[start:], 330)
    _require(found == layouts)
    return model, sections["ENTITIES"]


def _lock(row):
    codes = _codes(row)
    _require(codes in ((*_ATTRIB, 71, 72), (*_ATTRIB, 280, 71, 72)))
    _require(row[5] == (100, "AcDbText") and row[11] == (100, "AcDbAttribute"))
    _require(row[-2:] == [(71, 1), (72, 0)] and _one(row, 70) in (0, 1, 8, 9))
    tag = _one(row, 2)
    _string(tag)
    _require(not any(c.isspace() for c in tag))
    if 280 not in codes:
        return None
    value = _one(row, 280)
    _require(value in (0, 1))
    return value


def _observed(data):
    """Read the stream without consulting the witness for chain boundaries."""
    layout, rows = _entities(data)
    parent = None
    pos = 0
    counts = {}
    children = {}
    for row in rows:
        kind, h, owner = row[0][1], _one(row, 5), _one(row, 330)
        _require(_codes(row)[:5] == _COMMON and row[3] == (100, "AcDbEntity"))
        if parent is None:
            _require(owner == layout)
            if kind == "LINE":
                _require(_codes(row) == (*_COMMON, 100, 10, 20, 30, 11, 21, 31))
                _require(row[5] == (100, "AcDbLine"))
                continue
            _require(kind == "INSERT" and h not in counts and len(counts) < _MAX_CHAINS)
            _require(_codes(row) == (*_COMMON, 100, 66, 2, 10, 20, 30))
            _require(row[5:7] == [(100, "AcDbBlockReference"), (66, 1)])
            _string(_one(row, 2))
            parent, pos = h, 0
            continue

        # Only adjacency determines the sequence parent. A 330 pointing
        # elsewhere cannot start, join, or terminate a different chain.
        _require(owner in (layout, parent))
        if kind == "SEQEND":
            _require(pos > 0 and _codes(row) == _COMMON)
            children[h] = _Child(kind, owner, parent, pos, None)
            counts[parent] = pos
            parent = None
        else:
            _require(kind == "ATTRIB" and pos < _MAX_ATTRIBUTES)
            children[h] = _Child(kind, owner, parent, pos, _lock(row))
            pos += 1
    _require(parent is None and counts)
    return _Inventory(layout, counts, children)


def _differences(data, prior):
    actual = _observed(data)
    _require(actual.layout == prior.layout and actual.counts == prior.counts)
    _require(actual.children.keys() == prior.children.keys())
    errors = {}
    missing = set()
    for h, child in actual.children.items():
        expected = prior.children[h]
        _require(child.kind == expected.kind)
        # A missing lock on an attribute is unknown. A SEQEND has no lock.
        for field in _FIELDS:
            new = getattr(child, field)
            if field == "lock" and child.kind == "ATTRIB" and new is None:
                missing.add(h)
            elif new != getattr(expected, field):
                errors[h, field] = new
    changes = Counter(field for _, field in errors)
    return (
        {
            "changes": {key: changes[key] for key in _FIELDS},
            "absent_locks": len(missing),
            "absent_expected_set_locks": sum(
                prior.children[h].lock == 1 for h in missing
            ),
        },
        errors,
        missing,
    )


def compare(
    left: bytes,
    right: bytes,
    *,
    left_sha256: str,
    right_sha256: str,
    left_source_sha256: str,
    right_source_sha256: str,
    witness: bytes,
    pinned_witness_sha256: str,
) -> dict:
    """Check two exports against a separately pinned synthetic chain inventory.

    Only child owners, sequence parents, ordinal positions and explicit locks
    are compared. A missing or contradictory chain refuses the whole pair.
    Pins bind supplied data, never provenance or timing. Report counts only.
    """
    try:
        for data, digest in ((left, left_sha256), (right, right_sha256)):
            _require(type(data) is bytes and len(data) <= 256 << 10)
            _require(not wire.bind(data, digest))
        prior = _expected(
            witness,
            pinned_witness_sha256,
            left_source_sha256,
            right_source_sha256,
            left_sha256,
            right_sha256,
        )
        a, ae, am = _differences(left, prior)
        b, be, bm = _differences(right, prior)
        common = ae.keys() & be.keys()
        return {
            **_BOUNDARY,
            "status": "compared",
            "byte_identical": left == right,
            "chains": len(prior.counts),
            "attributes": sum(prior.counts.values()),
            "left": a,
            "right": b,
            "both_changed_fields": len(common),
            "same_wrong_values": sum(ae[key] == be[key] for key in common),
            "both_absent_locks": len(am & bm),
            "both_absent_expected_set_locks": sum(
                prior.children[h].lock == 1 for h in am & bm
            ),
        }
    except Exception:  # noqa: BLE001 - decoder errors can contain drawing values.
        return {**_BOUNDARY, "status": "refused"}
