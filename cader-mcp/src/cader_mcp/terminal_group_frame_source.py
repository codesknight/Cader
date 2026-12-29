"""Physical drawing records behind a blank frame label and its four strokes."""

from collections import Counter
from pathlib import PureWindowsPath

from .native_block_index import _one, _rows
from .terminal_device_source import _require
from .terminal_device_wires import _TOL
from .terminal_group_conflicts import _strings
from .terminal_group_source import _MAX_RECORDS, DEVICE, TITLE, _registered_steps
from .terminal_group_symbol_source import verify_symbols
from .terminal_group_text import _verify_display

FRAME_APP = "圆形多端"
DIRECTION_APP = "元件的方向"
_LINE_CODES = {0, 5, 102, 330, 100, 8, 62, 67, 60, 10, 20, 30, 11, 21, 31, 1001, 1000}


def _check_stroke(record, obj):
    _require({c for c, _ in record} <= _LINE_CODES)
    _require([v for c, v in record if c == 100] == ["AcDbEntity", "AcDbLine"])
    _require((int(_one(record, 62)) if 62 in dict(record) else 256) == obj.dxf.color)


def verify_frames(doc, path, frames, labels):
    """Never turn a blank string into a device identity or a shared title."""
    titles = {f["title"]: doc.entitydb[f["title"]] for f in frames}
    edges = {h for f in frames for h in f["edges"]}
    groups = {f["group"] for f in frames}
    children = [s for f in frames for s in f["symbols"]]
    verify_symbols(doc, path, children)
    _verify_display(doc, path, titles, grouped=True)
    if labels:
        _verify_display(doc, path, {h: doc.entitydb[h] for h in labels})
    styles = {doc.entitydb[h].dxf.style for h in labels}
    checked = set()
    anonymous = {s["group"] for s in children}
    recorded = {}
    registered = Counter()
    section = None
    for i, row in enumerate(_rows(path)):
        _require(i < _MAX_RECORDS)
        kind = row[0][1]
        if kind == "SECTION":
            section = row[1][1]
        elif kind == "ENDSEC":
            section = None
        elif section == "TABLES" and kind == "APPID":
            registered[_one(row, 2).casefold()] += 1
        elif section == "TABLES" and kind == "STYLE" and _one(row, 2) in styles:
            style = doc.styles.get(_one(row, 2)).dxf
            for code, value in ((3, style.font), (4, style.bigfont)):
                _require((_one(row, code) if code in dict(row) else "") == value)
                _require(
                    not value
                    or (
                        PureWindowsPath(value).name == value
                        and ":" not in value
                        and PureWindowsPath(value).suffix.lower() in (".shx", ".ttf", ".otf")
                    )
                )
            checked.add(style.name)
        elif section == "OBJECTS" and kind == "GROUP":
            h = _one(row, 5)
            if h in groups:
                _require(_one(row, 100) == "AcDbGroup")
                recorded[h] = _strings(row, doc.entitydb[h])
            if h in anonymous:
                _require(all(code < 1000 for code, _ in row))
        elif section == "ENTITIES" and kind in ("TEXT", "LINE"):
            h = _one(row, 5)
            if h in edges or h in titles:
                entity = doc.entitydb[h]
                if h in edges:
                    _check_stroke(row, entity)
                recorded[h] = _strings(row, entity)
    _require(recorded.keys() == groups | edges | titles.keys())
    _require(checked == styles)
    if labels:
        from ezdxf import bbox

        for h, x in labels.items():
            # Font metrics approximate a box. No assertion about actual glyph coverage.
            bounds = bbox.extents([doc.entitydb[h]], fast=False)
            _require(bounds.has_data and bounds.extmin.x > x + _TOL)
    apps = {DEVICE, TITLE, DIRECTION_APP, FRAME_APP}
    _require(_registered_steps(doc, registered, path, apps))
    for f in frames:
        attrs = recorded[f["group"]]
        _require(attrs.keys() == {FRAME_APP} and attrs[FRAME_APP].strip())
        title = titles[f["title"]]
        _require(title.dxf.text == " " and recorded[f["title"]] == {DEVICE: " ", TITLE: " "})
        values = [recorded[h] for h in f["edges"]]
        first = values[0]
        _require(first.keys() == {DEVICE, DIRECTION_APP} and first[DEVICE] == " ")
        code = first[DIRECTION_APP]
        _require(len(code) == 1 and code.isascii() and code.isdecimal())
        _require(all(value == first for value in values))
