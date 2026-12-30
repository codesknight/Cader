"""Count layer pointer roles and counterexamples to INSERT target inference.

The interrupted record has no group 2. Only *other*, doubly linked INSERTs
can contribute known definitions. Their counts never identify the missing
target or constrain it to one of those definitions. A digest binds bytes,
not their origin. No file operations, document load, repair, retries or edits.
"""

from collections import Counter, defaultdict
from hashlib import sha256 as _digest
from itertools import chain
from math import comb, isfinite

from . import native_dimstyle as base
from .native_dimstyle import _handle, _name, _one, _require
from .native_layer_direct import mirrors
from .native_layer_objects import _layer_objects

_PLAIN = {
    (1001, 1000, 1000),
    (1001, 1071),
    (1001, 1070, 1070, 1070),
    (1001, 1000, 1070, 1070, 1000, 1000),
}
_MATCHED = {
    (1001, 1000, 1070, 1070, 1000, 1071, 1071, 1005, 1000),
    (1001, 1000, 1070, 1070, 1000, 1070, 1071, 1071, 1005, 1000),
}


def _table(tables, kind, offset=0):
    head, *rows = tables[kind]
    owner = _one(head, 5)
    extra = []
    if kind == "LAYER":
        extra = [(102, "{ACAD_XDICTIONARY"), (360, _handle(_one(head, 360))), (102, "}")]
    _require(
        head
        == [
            (0, "TABLE"),
            (2, kind),
            (5, owner),
            *extra,
            (330, "0"),
            (100, "AcDbSymbolTable"),
            (70, len(rows) - offset),
        ]
    )
    names = {_name(r) for r in rows}
    _require(names and "" not in names and len({n.casefold() for n in names}) == len(rows))
    return owner, rows, names


def _registries(tables):
    owner, rows, apps = _table(tables, "APPID")
    for r in rows:
        body = base._payload(r, owner, "AcDbRegAppTableRecord")
        _require(len(r) == 7 and body[1:] == [(70, 0)])
    # This export omits the two initial linetypes from the table count.
    owner, rows, types = _table(tables, "LTYPE", 2)
    _require([_name(r).casefold() for r in rows[:2]] == ["byblock", "bylayer"])
    for r in rows:
        base._payload(r, owner, "AcDbLinetypeTableRecord")
    return apps, types


def _xdata(tags, apps, plain, echoes, body, extension):
    used = set()
    i = 0
    while i < len(tags):
        code, app = tags[i]
        _require(code == 1001 and app in apps and app not in used)
        used.add(app)
        end = i + 1
        while end < len(tags) and tags[end][0] != 1001:
            end += 1
        shape = tuple(k for k, _ in tags[i:end])
        if shape in _PLAIN:
            plain.add(app)
        else:
            # Only an observed value match. No application semantics assumed.
            _require(shape in _MATCHED and extension and body[0][1] != "0")
            _require(tags[end - 2][1] == _one(body, 390) and tags[end - 4][1] == _one(body, 370))
            echoes[app] += 1
        i = end


def _layers(tables, apps, types):
    owner, rows, names = _table(tables, "LAYER")
    _require("0" in names)
    plots, materials, extensions = set(), set(), {}
    echoes, plain = Counter(), set()
    for r in rows:
        body = base._payload(r, owner, "AcDbLayerTableRecord", "{ACAD_XDICTIONARY")
        _require([k for k, _ in body[:4]] == [2, 70, 62, 6])
        _require(body[4:-4] in ([], [(290, 0)]) and len(body) in (8, 9))
        _require([k for k, _ in body[-4:]] == [370, 390, 347, 348] and body[-1][1] == "0")
        _require(0 <= body[1][1] <= 127 and 1 <= abs(body[2][1]) <= 255 and body[3][1] in types)
        _require(-3 <= _one(body, 370) <= 211)
        plots.add(_handle(_one(body, 390)))
        materials.add(_handle(_one(body, 347)))
        ext = r[2][0] == 102
        if ext:
            extensions[r[1][1]] = _one(r, 360)
        start = r.index(body[0]) + len(body)
        _xdata(r[start:], apps, plain, echoes, body, ext)
    _require(len(echoes) <= 1 and plain.isdisjoint(echoes))
    _require(
        len(plots | materials | set(extensions.values()))
        == len(plots) + len(materials) + len(extensions)
    )
    return names, plots, materials, extensions, echoes


def _insert(row, names, apps, mirrored):
    """Check the observed tag positions. Do not count a name in a different context."""
    layer = _one(row, 8)
    _require(layer in names and tuple(c for c, _ in row[:5]) == (0, 5, 330, 100, 8))
    marker = row.index((100, "AcDbBlockReference"))
    _require(marker == 5 or (marker == 6 and row[5][0] in (62, 370)))
    _require(marker + 1 < len(row))
    attributes = row[marker + 1] == (66, 1)
    i = marker + 1 + attributes
    _require([c for c, _ in row[i : i + 4]] == [2, 10, 20, 30])
    end = next((j for j, (c, _) in enumerate(row) if c >= 1000), len(row))
    codes = tuple(c for c, _ in row[i + 4 : end])
    if row[1][1] in mirrored:
        _require(attributes and codes in ((41,), (41, 50)) and end == len(row))
    else:
        _require(codes in ((), (42,), (50,), (41, 42), (41, 42, 43)))
    _require(all(isfinite(v) and (c not in (41, 42, 43) or v) for c, v in row[i + 1 : end]))
    used = set()
    for j in range(end, len(row), 4):
        group = row[j : j + 4]
        app = group[0][1]
        _require(len(group) == 4 and group[0][0] == 1001 and app in apps and app not in used)
        _require(group[1] == (1002, "{") and group[3] == (1002, "}"))
        _require(group[2][0] == 1000 or group[2] == (1005, row[1][1]))
        used.add(app)
    return layer, attributes


def _peers(sections, links, names, apps, incomplete, mirrored):
    groups = defaultdict(set)
    peers = Counter()
    tail = sections["ENTITIES"][-1] if incomplete else None
    for section in ("BLOCKS", "ENTITIES"):
        seq, attrs = None, 0
        for r in sections[section]:
            kind = r[0][1]
            if seq:
                _require(_one(r, 330) == base._owner(r) == seq)
                classes = [v for c, v in r if c == 100]
                if kind == "ATTRIB":
                    _require(classes == ["AcDbEntity", "AcDbText", "AcDbAttribute"])
                    attrs += 1
                else:
                    _require(kind == "SEQEND" and attrs and classes == ["AcDbEntity"])
                    seq = None
                continue
            _require(kind != "ATTRIB")
            if kind == "SEQEND":
                _require(base._owner(r) not in links)
            if kind != "INSERT" or r is tail:
                continue
            layer, has_attrs = _insert(r, names, apps, mirrored)
            if has_attrs:
                seq, attrs = r[1][1], 0
            if section == "BLOCKS":
                continue
            target = links[r[1][1]]
            groups[(r[2][1], layer)].add(target)
            # INSERT kind checked above. Ignore only its own handle at index 1.
            if tail and r[2 : len(tail)] == tail[2:]:
                _require(r[len(tail)][0] == 2)
                peers[target] += 1
        _require(seq is None)
    result = {
        "owner_layer_groups": len(groups),
        "owner_layer_ambiguous": sum(len(g) > 1 for g in groups.values()),
    }
    if tail:
        pairs = comb(peers.total(), 2)
        result.update(
            prefix_peers=peers.total(),
            peer_targets=len(peers),
            peer_pairs=pairs,
            different_target_pairs=pairs - sum(comb(n, 2) for n in peers.values()),
        )
    return result


def _visible(data, sections):
    # The bounded structural decoder drops the HEADER and CLASSES payloads.
    # Include these too when ruling out competing references in a prefix.
    for row in base.raw._rows(data):
        if row[:2] == [(0, "SECTION"), (2, "TABLES")]:
            break
        yield row
    yield from chain.from_iterable(sections.values())


def _check_roles(data, sections, watched, expected, other_apps, tail):
    seen = Counter()
    for row in _visible(data, sections):
        if row[0][1] == "LAYER":
            continue
        for i, (code, value) in enumerate(row):
            if code == 1001:
                _require(value in other_apps)
            if code == 105:
                _require(row[0][1] == "DIMSTYLE")
            if code == 5:
                _require(row[0][1] not in ("DIMSTYLE", "CLASS"))
                if row[0][1] == "SECTION":
                    _require(row[i - 1] == (9, "$HANDSEED") and value not in watched)
            if 320 <= code <= 369 or 390 <= code <= 399 or code in (480, 481, 1005):
                _require(value != tail and (value == "0" or _handle(value)))
                if value in watched:
                    seen[value] += 1
    _require(seen == expected)


def _count(data, incomplete):
    sections, identities = base._sections(data, incomplete)
    tables = base._tables(sections["TABLES"])
    _, edges = base._styles(tables)
    records, layouts, links = base._records(tables)
    targets = {h for _, h in edges}
    _require(targets <= records.keys() - set(layouts.values()) and layouts.keys().isdisjoint(links))
    _require(all(identities.get(h, "INSERT") == "INSERT" for h in links))
    _require(all(identities.get(h, "LAYOUT") == "LAYOUT" for h in layouts))
    base._geometry(sections, records, layouts, links, targets, incomplete)

    apps, types = _registries(tables)
    names, plots, materials, extensions, echoes = _layers(tables, apps, types)
    values = plots | materials | set(extensions.values())
    table = tables["LAYER"][0]
    header_dict = _one(table, 360)
    _require(header_dict not in values)
    mirrored = set()
    counts = {}
    other_apps = apps - echoes.keys()
    if incomplete:
        _require(values.isdisjoint(identities) and header_dict not in identities)
        _require(header_dict not in links and header_dict not in layouts)
        tail = _one(sections["ENTITIES"][-1], 5)
        _check_roles(data, sections, values, Counter(), other_apps, tail)
    else:
        counts["layer_xrecords"], expected, direct = _layer_objects(
            sections["OBJECTS"], table, plots, materials, extensions
        )
        if direct is not None:
            mirrored = mirrors(data, sections, direct, layouts, records, links, names)
        _check_roles(data, sections, expected, expected, other_apps, None)
    counts.update(_peers(sections, links, names, apps, incomplete, mirrored))
    return {
        **base._SCOPE,
        "status": "counted",
        "scope": "layer_roles",
        "incomplete": incomplete,
        "layers": len(names),
        "plotstyle_values": len(plots),
        "material_values": len(materials),
        "layer_extension_dicts": len(extensions),
        "layer_1005": echoes.total(),
        "layer_1005_apps": len(echoes),
        "unresolved_layer_values": len(values) if incomplete else 0,
        **counts,
    }


def inspect(dxf: bytes, *, sha256: str) -> dict:
    """Return bounded counts or a redacted refusal. The caller supplies immutable binary bytes."""
    try:
        _require(type(dxf) is bytes and 0 < len(dxf) <= base._LIMIT)
        _require(type(sha256) is str and _digest(dxf).hexdigest() == sha256)
        _require(dxf.startswith(b"AutoCAD Binary DXF\r\n\x1a\x00"))
        incomplete = dxf.endswith(base.raw._END)
        _require(incomplete or dxf.endswith(base._EOF))
        return _count(dxf, incomplete)
    except Exception:  # noqa: BLE001 - do not expose private record contents.
        return {**base._SCOPE, "status": "refused"}
