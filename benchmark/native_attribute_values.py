"""Selected synthetic DXF fields beyond attribute-chain membership.

A separate pre-export inventory pins all model and definition members, including
unreferenced lines. Record identities bind member order and attribute values.
The chain summary retains physical owners, parents and ATTRIB locks. Reverse
links, target identities, visibility and losslessness remain unverified.
"""

import json
from collections import Counter
from hashlib import sha256

from cader_mcp import native_dimstyle as base
from cader_mcp.native_dimstyle import _handle, _one, _require
from cader_mcp.native_witness_fields import _binary64, _point, _string, _unique

if __package__:
    from . import native_attribute_chain as chain
else:
    import native_attribute_chain as chain

_LIMITS = {**chain._BOUNDARY, "scope": "synthetic_attribute_values"}
_DIRECT = ("owner", "position", "layer")
_TEXT = ("tag", "text", "point", "hidden", "preset")
_FIELDS = {
    "BLOCK_RECORD": ("name", "base"),
    "LINE": (*_DIRECT, "start", "end"),
    "INSERT": (*_DIRECT, "name", "point"),
    "ATTDEF": (*_DIRECT, *_TEXT, "lock"),
    "ATTRIB": ("layer", *_TEXT),
}
_EXTRA = {
    "LINE": {"start", "end"},
    "INSERT": {"name", "point"},
    "ATTDEF": {"point", "tag", "text", "flags", "lock"},
    "ATTRIB": {"point", "tag", "text", "flags"},
}


def _xyz(values):
    _require(type(values) is list and len(values) == 3)
    return _point(values)


def _member(item, observed):
    kind = item["kind"]
    _require(item.keys() == {"handle", "kind", "layer"} | _EXTRA[kind])
    _string(item["layer"])
    fields = {"layer": item["layer"]}
    if kind == "LINE":
        fields.update(start=_xyz(item["start"]), end=_xyz(item["end"]))
    else:
        fields["point"] = _xyz(item["point"])
        if kind == "INSERT":
            _string(item["name"])
            fields["name"] = item["name"]
        else:
            tag, flags = item["tag"], item["flags"]
            _string(tag)
            _require(not any(c.isspace() for c in tag))
            _string(item["text"], text=True)
            _require(type(flags) is int and flags in (0, 1, 8, 9))
            fields.update(
                tag=tag, text=item["text"], hidden=flags & 1, preset=flags >> 3
            )
            if kind == "ATTDEF":
                lock = item["lock"]
                _require(
                    (observed and lock is None)
                    or (type(lock) is int and lock in (0, 1))
                )
                fields["lock"] = lock
    return fields


def _inventory(blocks, attributes, layout, *, observed):
    _require(type(blocks) is list and 2 <= len(blocks) <= 512)
    _require(type(attributes) is list and 0 < len(attributes) <= 2048)
    records = {}
    names = set()

    def add(h, kind, fields):
        _require(_handle(h) not in records and len(records) < 2048)
        _require(fields.keys() == set(_FIELDS[kind]))
        records[h] = kind, fields

    for block in blocks:
        _require(block.keys() == {"handle", "name", "base", "members"})
        owner, name = block["handle"], block["name"]
        _string(name)
        _require(name.casefold() not in names)
        names.add(name.casefold())
        _require((owner == layout) == (name == "*Model_Space"))
        add(owner, "BLOCK_RECORD", {"name": name, "base": _xyz(block["base"])})
        members = block["members"]
        _require(type(members) is list)
        if name.startswith("*") and owner != layout:
            _require(name == "*Paper_Space" and not members)
        allowed = ("INSERT", "LINE") if owner == layout else ("ATTDEF", "LINE")
        for pos, item in enumerate(members):
            _require(item["kind"] in allowed)
            fields = _member(item, observed)
            fields.update(owner=owner, position=pos)
            add(item["handle"], item["kind"], fields)
    _require(records[layout][0] == "BLOCK_RECORD" and "*paper_space" in names)
    for item in attributes:
        _require(item["kind"] == "ATTRIB")
        add(item["handle"], "ATTRIB", _member(item, observed))
    return records


def _expected(data, pin, source, chain_pin, prior):
    _require(type(data) is bytes and 0 < len(data) <= 256 << 10)
    _require(type(pin) is str and sha256(data).hexdigest() == pin and source != pin)
    spec = json.loads(
        data.decode("utf8"), object_pairs_hook=_unique, parse_float=_binary64
    )
    _require(
        spec.keys()
        == {"schema", "basis", "source_sha256", "chain_sha256", "blocks", "attributes"}
    )
    _require(spec["schema"] == "cader.synthetic-attribute-values.v1")
    _require(spec["basis"] == "synthetic_fixture")
    _require(spec["source_sha256"] == source and spec["chain_sha256"] == chain_pin)
    records = _inventory(
        spec["blocks"], spec["attributes"], prior.layout, observed=False
    )
    _require(
        {h for h, (k, _) in records.items() if k == "INSERT"} == prior.counts.keys()
    )
    attached = {h for h, child in prior.children.items() if child.kind == "ATTRIB"}
    _require({h for h, (k, _) in records.items() if k == "ATTRIB"} == attached)
    _require(records.keys() & prior.children.keys() == attached)
    # Check the internal consistency of the pinned fixture only. Keep forward
    # names as literal observations on export, without inferring target IDs.
    definitions = {}
    for block in spec["blocks"]:
        defs = [r for r in block["members"] if r["kind"] == "ATTDEF"]
        _require(len({r["tag"].casefold() for r in defs}) == len(defs))
        definitions[block["name"]] = defs
    for h in attached:
        child = prior.children[h]
        parent = child.sequence_parent
        defs = definitions[records[parent][1]["name"]]
        _require(len(defs) == prior.counts[parent])
        declaration = defs[child.position]
        fields = records[h][1]
        _require(fields["tag"] == declaration["tag"])
        _require(fields["preset"] == declaration["flags"] >> 3)
        _require(child.lock == declaration["lock"])
    return records


def _point_at(row, offset=0):
    return [_one(row, code + offset) for code in (10, 20, 30)]


def _item(row):
    kind = row[0][1]
    codes = chain._codes(row)
    _require(codes[:5] == chain._COMMON and row[3] == (100, "AcDbEntity"))
    item = {"kind": kind, "handle": _one(row, 5), "layer": _one(row, 8)}
    if kind == "LINE":
        _require(codes == (*chain._COMMON, 100, 10, 20, 30, 11, 21, 31))
        _require(row[5] == (100, "AcDbLine"))
        item.update(start=_point_at(row), end=_point_at(row, 1))
    elif kind == "INSERT":
        item.update(name=_one(row, 2), point=_point_at(row))
    else:
        # The chain gate already checked the ATTRIB subclass and order.
        _require(kind in ("ATTDEF", "ATTRIB"))
        if kind == "ATTDEF":
            head = (*chain._COMMON, 100, 10, 20, 30, 40, 1, 100, 3, 2, 70)
            _require(codes in ((*head, 71, 72), (*head, 280, 71, 72)))
            _require(
                row[5] == (100, "AcDbText")
                and row[11] == (100, "AcDbAttributeDefinition")
            )
            _require(row[-2:] == [(71, 1), (72, 0)])
            item["lock"] = _one(row, 280) if 280 in codes else None
        item.update(
            point=_point_at(row),
            tag=_one(row, 2),
            text=_one(row, 1),
            flags=_one(row, 70),
        )
    return item


def _observed(data):
    # Called only on the same immutable bytes accepted by the chain gate.
    sections, _ = base._sections(data, False)
    names = {
        _one(row, 5): _one(row, 2)
        for row in sections["TABLES"]
        if row[0][1] == "BLOCK_RECORD"
    }
    (model,) = (h for h, name in names.items() if name == "*Model_Space")
    blocks = {}
    active = None
    for row in sections["BLOCKS"]:
        kind, owner = row[0][1], _one(row, 330)
        if kind == "BLOCK":
            _require(active is None and owner not in blocks)
            _require(
                chain._codes(row) == (*chain._COMMON, 100, 2, 70, 10, 20, 30, 3, 1)
            )
            _require(
                row[3] == (100, "AcDbEntity") and row[5] == (100, "AcDbBlockBegin")
            )
            _require(names[owner] == _one(row, 2) == _one(row, 3))
            block_flags = _one(row, 70)
            active = owner
            blocks[owner] = {
                "name": names[owner],
                "handle": owner,
                "base": _point_at(row),
                "members": [],
            }
        elif kind == "ENDBLK":
            _require(active == owner and chain._codes(row) == (*chain._COMMON, 100))
            _require(row[3] == (100, "AcDbEntity") and row[5] == (100, "AcDbBlockEnd"))
            has_definitions = any(
                r["kind"] == "ATTDEF" for r in blocks[owner]["members"]
            )
            _require(block_flags == (2 if has_definitions else 0))
            active = None
        else:
            _require(active == owner and owner != model and kind in ("LINE", "ATTDEF"))
            blocks[owner]["members"].append(_item(row))
    _require(active is None and blocks.keys() == names.keys())
    attributes = []
    for row in sections["ENTITIES"]:
        if row[0][1] == "ATTRIB":
            attributes.append(_item(row))
        elif row[0][1] != "SEQEND":
            blocks[model]["members"].append(_item(row))
    return _inventory(list(blocks.values()), attributes, model, observed=True)


def _differences(data, expected):
    observed = _observed(data)
    missing = expected.keys() - observed.keys()
    extra = {(h, observed[h][0]) for h in observed.keys() - expected.keys()}
    errors, unknown = {}, set()
    checked = 0
    for h in expected.keys() & observed.keys():
        kind, prior = expected[h]
        actual_kind, actual = observed[h]
        _require(kind == actual_kind)
        for key, value in actual.items():
            if key == "lock" and value is None:
                unknown.add(h)
                continue
            checked += 1
            if value != prior[key]:
                errors[h, key] = value
    counts = Counter((expected[h][0], k) for h, k in errors)
    lost = Counter(expected[h][0] for h in missing)
    added = Counter(kind for _, kind in extra)
    summary = {
        "missing_records": len(missing),
        "extra_records": len(extra),
        "missing_by_kind": {kind: lost[kind] for kind in _FIELDS},
        "extra_by_kind": {kind: added[kind] for kind in _FIELDS},
        "missing_record_fields": sum(len(expected[h][1]) for h in missing),
        "absent_definition_locks": len(unknown),
        "absent_expected_set_locks": sum(expected[h][1]["lock"] for h in unknown),
        "checked_fields": checked,
        "changed_fields": len(errors),
        "changes": {
            k: {f: counts[k, f] for f in fields} for k, fields in _FIELDS.items()
        },
    }
    return summary, errors, missing, extra, unknown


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
    values: bytes,
    pinned_values_sha256: str,
) -> dict:
    """Compare two byte-bound synthetic exports with two pinned pre-export inventories.

    The chain witness has the schema used by native_attribute_chain.compare.
    The values witness lists block records with ordered direct members, and
    ATTRIB values by handle. It binds that same chain witness and source.
    Only aggregate differences leave the comparison. Lock absence is unknown.
    """
    try:
        _require(type(left_sha256) is type(right_sha256) is str)
        prior = chain._expected(
            witness,
            pinned_witness_sha256,
            left_source_sha256,
            right_source_sha256,
            left_sha256,
            right_sha256,
        )
        expected = _expected(
            values,
            pinned_values_sha256,
            left_source_sha256,
            pinned_witness_sha256,
            prior,
        )
        result = chain.compare(
            left,
            right,
            left_sha256=left_sha256,
            right_sha256=right_sha256,
            left_source_sha256=left_source_sha256,
            right_source_sha256=right_source_sha256,
            witness=witness,
            pinned_witness_sha256=pinned_witness_sha256,
        )
        _require(result["status"] == "compared")
        a, ae, am, ax, au = _differences(left, expected)
        b, be, bm, bx, bu = _differences(right, expected)
        common = ae.keys() & be.keys()
        return {
            **_LIMITS,
            "status": "compared",
            "chain": result,
            "expected_records": len(expected),
            "expected_fields": sum(len(v) for _, v in expected.values()),
            "left": a,
            "right": b,
            "both_missing_records": len(am & bm),
            "both_extra_records": len(ax & bx),
            "both_absent_definition_locks": len(au & bu),
            "both_absent_expected_set_locks": sum(
                expected[h][1]["lock"] for h in au & bu
            ),
            "both_changed_fields": len(common),
            "same_wrong_values": sum(ae[key] == be[key] for key in common),
        }
    except Exception:  # noqa: BLE001 - parser errors can contain private fields.
        return {**_LIMITS, "status": "refused"}
