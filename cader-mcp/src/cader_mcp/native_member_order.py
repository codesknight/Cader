"""Observe member order and attached attributes on a bound binary export.

Use the same strict AC1032 profile as snapshot coverage. The physical stream
is authoritative for this observation only. Numeric sorting is a negative
control, never a reconstruction method. No source, display or write claims.
"""

from collections import Counter, defaultdict

from . import native_dimstyle as base
from . import native_snapshot_coverage as coverage
from .native_dimstyle import _handle, _one, _require
from .native_member_attributes import attributes

_ROLES = ("table_root", "table_entry", "boundaries", "direct", "children")
_LIMITS = {**coverage._BOUNDARY, "visibility_verified": False}


def _members(data):
    # Coverage has already checked section framing, the special DIMSTYLE
    # identity, repeated sort keys, and the complete set of pointer roles.
    # Include header and auxiliary pointers in this denominator as well.
    section = None
    sections = defaultdict(list)
    candidates = set()
    pointed = set()
    for row in base.raw._rows(data):
        for code, value in row:
            if 320 <= code <= 369 or 390 <= code <= 399 or code in (480, 481, 1005):
                if value != "0":
                    pointed.add(value)
        kind = row[0][1]
        if kind == "SECTION":
            section = row[1][1]
        elif kind == "ENDSEC":
            section = None
        elif section in ("TABLES", "BLOCKS", "ENTITIES"):
            sections[section].append(row)
            if kind != "ENDTAB":
                candidates.add(row[2 if kind == "TABLE" else 1][1])
    return sections, candidates - pointed


def _table_owner(row, owner, header=False):
    # Locate the physical owner outside reactor and dictionary groups.
    start = 3 if header else 2
    end = next(i for i, tag in enumerate(row) if tag[0] == 100)
    marker = "AcDbSymbolTable" if header else "AcDbSymbolTableRecord"
    _require(row[end] == (100, marker) and row[end - 1] == (330, owner))
    group = row[start : end - 1]
    if group:
        _require(len(group) >= 3 and group[-1] == (102, "}"))
        if group[0] == (102, "{ACAD_XDICTIONARY"):
            _require(len(group) == 3 and group[1][0] == 360 and _handle(group[1][1]))
        else:
            _require(group[0] == (102, "{ACAD_REACTORS") and row[0] == (0, "DIMSTYLE"))
            _require(all(c == 330 and _handle(v) for c, v in group[1:-1]))
    _require(all(k != 330 for k, _ in row[end:]))


def _table_groups(tables, roles):
    groups = {}
    for head, *rows in tables.values():
        _table_owner(head, "0", True)
        parent = _one(head, 5)
        roles[parent] = "table_root"
        groups[parent] = []
        for row in rows:
            _table_owner(row, parent)
            key = row[1][1]
            roles[key] = "table_entry"
            groups[parent].append(key)
    return groups


def _drawing_groups(sections, roles):
    direct = defaultdict(list)
    children = defaultdict(list)
    for name in ("BLOCKS", "ENTITIES"):
        parent = None
        for row in sections[name]:
            kind = row[0][1]
            key = row[1][1]
            owner = base._owner(row)
            if parent:
                _require(kind in ("ATTRIB", "SEQEND") and _one(row, 330) == owner == parent)
                roles[key] = "children"
                children[parent].append(key)
                if kind == "SEQEND":
                    _require(len(children[parent]) >= 2)
                    parent = None
            else:
                _require(kind not in ("ATTRIB", "SEQEND"))
                if kind in ("BLOCK", "ENDBLK"):
                    roles[key] = "boundaries"
                else:
                    roles[key] = "direct"
                    direct[owner].append(key)
                    if kind == "INSERT" and (66, 1) in row:
                        _require(name == "ENTITIES")
                        parent = key
        _require(parent is None)
    return direct, children


def _differences(groups, unaddressed):
    moved = affected = 0
    for ordered in groups.values():
        local = [h for h in ordered if h in unaddressed]
        numeric = sorted(local, key=lambda h: int(h, 16))
        affected += local != numeric
        moved += sum(a != b for a, b in zip(local, numeric, strict=True))
    return affected, moved


def _inspect(data, summary):
    sections, unaddressed = _members(data)
    # Do not silently drop an unclassified OBJECTS record from the total.
    _require(len(unaddressed) == summary["no_incoming_explicit_pointer"])
    tables = base._tables(sections["TABLES"])
    _, layouts, links = base._records(tables)
    roles = {}
    groups = _table_groups(tables, roles)
    direct, children = _drawing_groups(sections, roles)
    counts = Counter(roles[h] for h in unaddressed)
    _require(counts["children"] == sum(map(len, children.values())))
    incomplete = summary["incomplete"]
    tail = sections["ENTITIES"][-1] if incomplete else None
    if tail:
        _require(tail[1][1] in unaddressed)
    result = {
        **_LIMITS,
        "status": "counted",
        "scope": "member_order",
        "incomplete": incomplete,
        # The interrupted INSERT counts as a visible ID, never a readable link.
        "partial_direct": int(incomplete),
        "unaddressed": len(unaddressed),
        "roles": {role: counts[role] for role in _ROLES},
        "attributes": attributes(tables, sections, links, children, tail, set(layouts.values())),
    }
    for key, batches in (("table", groups), ("direct", direct), ("child", children)):
        changed, positions = _differences(batches, unaddressed)
        result[key + "_non_numeric_groups"] = changed
        result[key + "_non_numeric_positions"] = positions
    return result


def inspect(dxf: bytes, *, sha256: str) -> dict:
    """Count only reviewed records from a hash-bound binary DXFOUT snapshot.

    Roles and order differences cover identities with no incoming explicit
    pointer in the received bytes. Positions are local to each owner after
    filtering. An interrupted INSERT may have an identity but no known target.

    Attribute totals cover all observed chains, including repeated uses of
    one definition. Hidden defaults are counted once per instance slot.
    An override is a difference in group 70 bit 0, with no rendering claim.
    A mixed shared length has both a definition with an observed override
    and another without one. This does not tie either to a missing INSERT.
    """
    try:
        summary = coverage.inspect(dxf, sha256=sha256)
        _require(summary["status"] == "counted")
        return _inspect(dxf, summary)
    except Exception:  # noqa: BLE001 - parser errors can include drawing values.
        return {**_LIMITS, "status": "refused"}
