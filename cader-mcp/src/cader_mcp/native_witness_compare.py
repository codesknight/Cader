"""Read-only comparison of two complete exports with external field expectations.

All inputs are in memory. No document loading, fixture generation or CAD.
Neither a matching digest nor a matching field establishes who supplied it.
"""

from collections import Counter, defaultdict

from . import native_member_order as members
from . import native_snapshot_coverage as coverage
from .native_dimstyle import _one, _records, _require, _tables
from .native_witness_fields import _expected, _point

_LIMITS = {
    **members._LIMITS,
    "witness_independence_verified": False,
    "precommit_verified": False,
    "lossless_verified": False,
}
_CATEGORIES = {
    "membership": ("section", "owner", "position", "owner_count"),
    "layer": ("layer",),
    "coordinates": ("start", "end", "point"),
    "block_reference": ("target", "name"),
    "attachment": ("attributes", "declaration"),
    "tag": ("tag",),
    "flags": ("flags", "lock"),
    "text": ("text",),
}


def _line(row):
    # Limit this profile to unambiguous endpoints in the AcDbLine subclass.
    # Never fill omitted Z values or take a coordinate from another subclass.
    _require([v for c, v in row if c == 100] == ["AcDbEntity", "AcDbLine"])
    i = row.index((100, "AcDbLine"))
    layer = row.index((100, "AcDbEntity")) + 1
    _require(row[layer] == (8, _one(row, 8)))
    style = tuple(c for c, _ in row[layer + 1 : i])
    _require(style == tuple(c for c in (6, 62, 370) if c in style))
    coords = row[i + 1 :]
    _require(tuple(c for c, _ in coords) in ((10, 20, 11, 21), (10, 20, 30, 11, 21, 31)))
    k = len(coords) // 2
    return _point([v for _, v in coords[:k]]), _point([v for _, v in coords[k:]])


def _observed(data, digest, expected):
    summary = members.inspect(data, sha256=digest)
    _require(summary["status"] == "counted" and not summary["incomplete"])
    sections, _ = members._members(data)
    tables = _tables(sections["TABLES"])
    _, _, links = _records(tables)
    layers = {_one(row, 2) for row in tables["LAYER"][1:]}
    direct, children = members._drawing_groups(sections, {})
    slots = {
        h: (owner, i, len(group))
        for groups in (direct, children)
        for owner, group in groups.items()
        for i, h in enumerate(group)
    }
    declarations = defaultdict(list)
    found = {}
    for section in ("BLOCKS", "ENTITIES"):
        for row in sections[section]:
            h, kind = row[1][1], row[0][1]
            if section == "BLOCKS" and kind == "ATTDEF":
                declarations[slots[h][0]].append(h)
            if h not in expected:
                continue
            record = found[h] = {"kind": kind}
            if kind != expected[h]["kind"]:
                continue
            owner, pos, count = slots[h]
            layer = _one(row, 8)
            _require(layer in layers)
            record.update(
                section=section, owner=owner, position=pos, owner_count=count, layer=layer
            )
            if kind == "LINE":
                record["start"], record["end"] = _line(row)
            elif kind == "INSERT":
                # The member profile checks the forward name against the named
                # BLKREFS entry. The INSERT's group 330 is its container.
                record.update(
                    target=links[h],
                    name=_one(row, 2),
                    point=_point([_one(row, c) for c in (10, 20, 30)]),
                    attributes=len(children[h]) - 1 if h in children else 0,
                )
            elif kind in ("ATTDEF", "ATTRIB"):
                version, lock = (v for c, v in row if c == 280)
                _require(version == 0)
                record.update(tag=_one(row, 2), flags=_one(row, 70), text=_one(row, 1), lock=lock)
                if kind == "ATTRIB":
                    record["declaration"] = declarations[links[owner]][pos]
    return found


def _differences(expected, observed):
    missing = expected.keys() - observed.keys()
    wrong = set()
    errors = {}
    checked = changed = 0
    for h, actual in observed.items():
        wanted = expected[h]
        if actual["kind"] != wanted["kind"]:
            wrong.add(h)
            continue
        _require(actual.keys() == wanted.keys() - {"handle"})
        before = len(errors)
        for field, value in actual.items():
            if field != "kind":
                checked += 1
                if wanted[field] != value:
                    errors[h, field] = value
        changed += len(errors) > before
    counts = Counter(field for _, field in errors)
    summary = {
        "missing_records": len(missing),
        "wrong_kind_records": len(wrong),
        "changed_records": changed,
        "matching_records": len(observed) - len(wrong) - changed,
        "checked_fields": checked,
        "changed_fields": len(errors),
        "changes": {k: sum(counts[f] for f in fields) for k, fields in _CATEGORIES.items()},
    }
    _require(sum(summary["changes"].values()) == len(errors))
    return summary, missing, wrong, errors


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
    """Report aggregate differences only, including errors common to both exports.

    Bind each export separately and require both externally supplied source
    identities to match the witness. Caller-supplied pins cannot establish
    independence, timing or authenticity. Only complete AC1032 snapshots in
    the member profile are eligible. Invalid inputs yield a fixed refusal.

    Missing identities and wrong record kinds are counted separately. Each
    remaining field counts once, including a point as a unit. Pair status
    reports the independent full-snapshot comparison. It can refuse when
    both sets of scoped fields match or accept when both have the same loss.
    """
    try:
        _require(not coverage.wire.bind(left, left_sha256))
        _require(not coverage.wire.bind(right, right_sha256))
        expected = _expected(
            witness,
            pinned_witness_sha256,
            left_source_sha256,
            right_source_sha256,
            left_sha256,
            right_sha256,
        )
        a, am, ak, ae = _differences(expected, _observed(left, left_sha256, expected))
        b, bm, bk, be = _differences(expected, _observed(right, right_sha256, expected))
        common = ae.keys() & be.keys()
        pair = coverage.compare(left, right, left_sha256=left_sha256, right_sha256=right_sha256)
        return {
            **_LIMITS,
            "status": "compared",
            "scope": "expected_fields",
            "snapshot_pair_status": pair["status"],
            "expected_records": len(expected),
            "expected_fields": sum(len(r) - 2 for r in expected.values()),
            "left": a,
            "right": b,
            "both_missing_records": len(am & bm),
            "both_wrong_kind_records": len(ak & bk),
            "both_changed_fields": len(common),
            "same_wrong_values": sum(ae[key] == be[key] for key in common),
        }
    except Exception:  # noqa: BLE001 - parser errors may contain sensitive fields.
        return {**_LIMITS, "status": "refused"}
