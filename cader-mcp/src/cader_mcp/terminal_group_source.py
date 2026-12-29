"""Verify GROUP membership and literal terminal XDATA against a staged DXF."""

import re
from collections import Counter

from .native_block_index import _object_id, _one, _rows
from .terminal_device_source import _geometry, _key, _require, _scan, _snapshot
from .terminal_group_steps import STEP_APPS, step_profile

DEVICE = "元件编号"
TITLE = "元件编号文字"
PORT = "元件端子号"
SLOT = "位置"
SYMBOL_SIDE = "端子左右"
_APPS = {DEVICE, TITLE, PORT, SLOT}
_HANDLE = re.compile(r"[1-9A-Fa-f][0-9A-Fa-f]{0,15}")
_MAX_RECORDS = 300_000


def _owner(row, obj, expected):
    """The 330 inside the reactor list is not the entity's physical owner."""
    reactors = ()
    if any(c == 102 for c, _ in row):
        _require(row[2] == (102, "{ACAD_REACTORS") and row[4] == (102, "}"))
        _require(row[3][0] == 330 and not any(c == 102 for c, _ in row[5:]))
        reactors = (row[3][1],)
        row = row[5:]
    _require(_one(row, 330) == obj.dxf.owner == expected)
    _require(tuple(obj.get_reactors()) == reactors)
    return reactors[0] if reactors else None


def _fields(row, obj, apps):
    values = {}
    for i, (code, name) in enumerate(row):
        if code != 1001 or name not in apps:
            continue
        _require(name not in values and row[i + 1][0] == 1000)
        _require(i + 2 == len(row) or row[i + 2][0] == 1001)
        value = row[i + 1][1]
        _require(len(value) <= 64 and list(obj.get_xdata(name)) == [(1000, value)])
        values[name] = value
    _require(values.keys() == {k for k in apps if obj.has_xdata(k)})
    return values


def _dictionary(row):
    entries = {}
    for i, (code, name) in enumerate(row):
        if code == 3:
            _require(name not in entries and row[i + 1][0] == 350)
            entries[name] = row[i + 1][1]
    return entries


def _tables(doc, model, apps):
    wanted = {}

    def table(head, entries):
        h = head.dxf.handle
        wanted[_key(h)] = (head, "0", "TABLES", None)
        for e in entries:
            _require(e.dxf.owner == h and _key(e.dxf.handle) not in wanted)
            wanted[_key(e.dxf.handle)] = (e, h, "TABLES", h)

    table(doc.appids.head, (doc.appids.get(k) for k in apps))
    record = doc.modelspace().block_record
    table(doc.block_records.head, [record])
    for boundary in (record.block, record.endblk):
        wanted[_key(boundary.dxf.handle)] = (
            boundary,
            record.dxf.handle,
            "BLOCKS",
            record.block.dxf.handle,
        )
    names = {e.dxf.layer for e in model.values() if e.dxftype() in ("POINT", "LINE", "TEXT")}
    table(doc.layers.head, (doc.layers.get(n) for n in names))
    return wanted


def _registered_steps(doc, registrations, path, names=STEP_APPS):
    if any(registrations[k.casefold()] != 1 for k in names):
        return False
    table = doc.appids.head.dxf.handle
    wanted = {}
    try:
        for name in names:
            app = doc.appids.get(name)
            _require(app.dxf.owner == table and app.dxf.name == name)
            _require(_key(app.dxf.handle) not in wanted)
            wanted[_key(app.dxf.handle)] = (app, table, "TABLES", table)
        _scan(path, wanted, {})
    except (KeyError, ValueError, AttributeError, IndexError):
        return False
    return True


def group_records(doc, source_path, expected, *, profiles=None, symbol_only=False):
    """Read every competing model LINE/POINT/TEXT, including hidden members."""
    path = _snapshot(doc, source_path, expected)
    apps = {SYMBOL_SIDE} if symbol_only else _APPS
    model = {e.dxf.handle: e for e in doc.modelspace()}
    _require(len(model) == len(doc.modelspace()))
    owner = doc.modelspace().block_record_handle
    root = doc.rootdict.dxf.handle
    directory = doc.groups.object_dict.dxf.handle
    groups = {name: g.dxf.handle for name, g in doc.groups}
    _require(len(groups) == len(set(groups.values())) and len(groups) <= _MAX_RECORDS)
    objects = {root, directory, *groups.values()}
    members = {}
    for _, group in doc.groups:
        for e in group:
            h = e.dxf.handle
            _require(h not in members and model.get(h) is e)
            members[h] = group.dxf.handle
    expected_entities = members.keys() | {
        h for h, e in model.items() if e.dxftype() in ("LINE", "POINT", "TEXT")
    }
    _require(all(_HANDLE.fullmatch(h) for h in objects | expected_entities))
    _scan(path, _tables(doc, model, apps), {})
    seen = set()
    registrations = set()
    step_apps = Counter()
    found = set()
    fields = {}
    section = None
    for index, row in enumerate(_rows(path)):
        _require(index < _MAX_RECORDS)
        kind = row[0][1]
        if kind == "SECTION":
            section = row[1][1]
        elif kind == "ENDSEC":
            section = None
        if section not in ("ENTITIES", "OBJECTS", "BLOCKS", "TABLES"):
            continue
        data = dict(row)
        code = 105 if kind == "DIMSTYLE" else 5
        if code in data:
            key = _key(_object_id(row, code))
            _require(key not in seen)
            seen.add(key)
        h = data.get(5)
        if kind == "APPID" and 2 in data:
            step_apps[data[2].casefold()] += 1
        if kind == "APPID" and data.get(2) in apps:
            name = _one(row, 2)
            _require(section == "TABLES" and name not in registrations)
            registrations.add(name)
        if section == "OBJECTS" and (kind == "GROUP" or h in objects):
            _require(h in objects and h not in found)
            obj = doc.entitydb[h]
            _require(obj.dxftype() == kind)
            found.add(h)
            if h == root:
                _owner(row, obj, "0")
                _require(_dictionary(row)["ACAD_GROUP"] == directory)
            elif h == directory:
                _owner(row, obj, root)
                _require(_dictionary(row) == groups)
            else:
                _require(kind == "GROUP" and _owner(row, obj, directory) == directory)
                _require(int(_one(row, 71)) == obj.dxf.selectable)
                handles = [v for c, v in row if c == 340]
                # GROUP exposes a set. Reject repeated raw members explicitly.
                _require(len(handles) == len(set(handles)))
                _require(set(handles) == {e.dxf.handle for e in obj})
        if section != "ENTITIES":
            continue
        if h not in expected_entities:
            if kind in ("LINE", "POINT", "TEXT"):
                _require(int(_one(row, 67)) == 1 and data.get(330) != owner)
            continue
        obj = model[h]
        _require(doc.entitydb.get(h) is obj and obj.dxftype() == kind)
        _require(_owner(row, obj, owner) == members.get(h))
        found.add(h)
        if kind in ("POINT", "LINE", "TEXT"):
            _geometry(row, obj, None, include_hidden=True)
            fields[h] = _fields(row, obj, apps)
            if kind == "LINE" and profiles is not None and h not in members:
                if profile := step_profile(row, obj):
                    profiles[h] = profile
    _require(found == expected_entities | objects and registrations == apps)
    if profiles and not _registered_steps(doc, step_apps, path):
        profiles.clear()
    if profiles:
        # A different integer field may explain why a trace stopped. Its
        # registration must not establish or invalidate the preceding step.
        other = {h: next(iter(v[2])) for h, v in profiles.items() if len(v[2]) == 1}
        if other and not _registered_steps(doc, step_apps, path, set(other.values())):
            for h in other:
                profiles.pop(h)
    return fields, members
