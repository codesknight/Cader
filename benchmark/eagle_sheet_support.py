"""Bound ASCII -> first AC1032 DXFOUT support records for two EAGLE profiles.

The caller registers the six-reference panels or the 176-reference projection.
Check raw records before a drawing reader supplies defaults. No geometry, glyph,
complete database, printer output or host authentication follows from this check.
"""

from hashlib import sha256

import eagle_native_chain as chain
from cader_mcp.native_dimstyle import _handle, _one, _require

_HEADERS = {
    "$ATTMODE": [(70, 1)],
    "$QTEXTMODE": [(70, 0)],
    "$FILLMODE": [(70, 1)],
    "$MIRRTEXT": [(70, 1)],
    "$PDMODE": [(70, 0)],
    "$PDSIZE": [(40, 0.0)],
    "$LTSCALE": [(40, 1.0)],
    "$LWDISPLAY": [(290, 0)],
    "$INSBASE": [(10, 0.0), (20, 0.0), (30, 0.0)],
}
_LAYERS = {
    "0": (7, -3),
    "Defpoints": (7, -3),
    "WIRE": (4, 25),
    "PINS": (7, 13),
    "DEVICE": (7, 18),
    "REF": (2, 18),
    "NET": (3, 15),
    "NOTES": (7, 13),
}
_SPACES = {"*Model_Space": "Model", "*Paper_Space": "Layout1"}


def _exact(row, expected):
    # The local ASCII writer uses canonical decimal strings. Preserve signed zero,
    # multiplicity and order even when the native stream uses typed numbers.
    _require(len(row) == len(expected))
    for (k, value), (code, target) in zip(row, expected, strict=True):
        _require(k == code and str(value) == str(target))


def _header(row):
    fields = {}
    # Both bounded readers already require the first named field to be ACADVER.
    for code, value in row[2:]:
        if code == 9:
            _require(
                value.startswith("$")
                and value == value.upper().strip()
                and value not in fields
            )
            fields[value] = current = []
        else:
            current.append((code, value))
    for key, expected in _HEADERS.items():
        _exact(fields[key], expected)


def _items(rows, kind):
    return [r for r in rows if r[0] == (0, kind)]


def _owned(row, kind, owner):
    handle = _one(row, 5)
    _exact(row[:3], [(0, kind), (5, handle), (330, owner)])
    return handle


def _reactor(row, kind, owner, subclass):
    _exact(row[:2], [(0, kind), (5, _one(row, 5))])
    _exact(row[2:6], [(102, "{ACAD_REACTORS"), (330, owner), (102, "}"), (330, owner)])
    _require(row[6] == (100, subclass))


def _dictionary(row, parent):
    _owned(row, "DICTIONARY", parent)
    _exact(row[3:5], [(100, "AcDbDictionary"), (281, 1)])
    entries = {}
    for (k, name), (code, h) in zip(row[5::2], row[6::2], strict=True):
        _require((k, code) == (3, 350) and name.strip() == name and name)
        entries[name] = _handle(h)
    _require(
        len({k.upper() for k in entries})
        == len(set(entries.values()))
        == (len(row) - 5) // 2
    )
    return entries


def _objects(rows, native):
    objects = {_one(r, 5): r for r in rows}
    root = _one(rows[0], 5)
    top = _dictionary(rows[0], "0")
    _require(set(top.values()) <= objects.keys())
    layout, material, plot = (
        top[k] for k in ("ACAD_LAYOUT", "ACAD_MATERIAL", "ACAD_PLOTSTYLENAME")
    )
    layouts = _dictionary(objects[layout], root)
    _require(
        list(layouts) == (["Layout1", "Model"] if native else ["Model", "Layout1"])
    )
    materials = _dictionary(objects[material], root)
    _require(list(materials) == ["ByBlock", "ByLayer", "Global"])
    _require(
        len(_items(rows, "MATERIAL")) == 3 and len(_items(rows, "ACDBPLACEHOLDER")) == 1
    )
    for name, h in materials.items():
        r = objects[h]
        _reactor(r, "MATERIAL", material, "AcDbMaterial")
        _require(r[7] == (1, name))
        # The material payload varies by writer. Only its identity and type are bound.
        _require(all(c not in (1, 5, 100, 102, 105, 330) for c, _ in r[8:]))
    normal = _one(objects[plot], 350)
    _owned(objects[plot], "ACDBDICTIONARYWDFLT", root)
    _exact(
        objects[plot][3:7],
        [(100, "AcDbDictionary"), (281, 1), (3, "Normal"), (350, normal)],
    )
    _exact(objects[plot][7:], [(100, "AcDbDictionaryWithDefault"), (340, normal)])
    _owned(objects[normal], "ACDBPLACEHOLDER", plot)
    _require(len(objects[normal]) == 3)
    return objects, (root, layout, material, plot), layouts, materials, normal


def _layer_extension(key, owner, objects):
    entry = objects[key]
    child = _one(entry, 360)
    _owned(entry, "DICTIONARY", owner)
    _exact(entry[3:6], [(100, "AcDbDictionary"), (280, 1), (281, 1)])
    _exact(entry[6:], [(3, "ACAD_LAYERSTATES"), (360, child)])
    _reactor(objects[child], "DICTIONARY", key, "AcDbDictionary")
    _exact(objects[child][7:], [(281, 1)])


def _tables(rows, objects, native):
    keys = {}
    selected = ("VPORT", "LTYPE", "LAYER", "STYLE", "BLOCK_RECORD")
    for row in _items(rows, "TABLE"):
        name = _one(row, 2)
        if name not in selected:
            continue
        key = keys[name] = _one(row, 5)
        count = len(_items(rows, name))
        extension = []
        if native and name in ("LTYPE", "BLOCK_RECORD"):
            count -= 2
        if native and name == "LAYER":
            target = _one(row, 360)
            _layer_extension(target, key, objects)
            extension = [(102, "{ACAD_XDICTIONARY"), (360, target), (102, "}")]
        head = [(0, "TABLE"), (2, name), (5, key), *extension]
        _exact(row, head + [(330, "0"), (100, "AcDbSymbolTable"), (70, count)])
    _require(tuple(keys) == selected)
    return keys


def _symbol(row, owner, cls):
    key = _owned(row, row[0][1], owner)
    _exact(
        row[3:5], [(100, "AcDbSymbolTableRecord"), (100, "AcDb" + cls + "TableRecord")]
    )
    return key


def _styles(rows, keys, material, normal, native):
    (view,) = _items(rows, "VPORT")
    viewport = _symbol(view, keys["VPORT"], "Viewport")
    _exact(view[5:7], [(2, "*Active"), (70, 0)])
    _require(all(k not in (2, 5, 70, 100, 102, 330) for k, _ in view[7:]))
    (record,) = _items(rows, "STYLE")
    style = _symbol(record, keys["STYLE"], "TextStyle")
    _exact(record[5:10], [(2, "Standard"), (70, 0), (40, 0.0), (41, 1.0), (50, 0.0)])
    _exact(record[10:], [(71, 0), (42, 2.5), (3, "txt"), (4, "")])
    line_ids = []
    for row, name in zip(
        _items(rows, "LTYPE"), ("ByBlock", "ByLayer", "Continuous"), strict=True
    ):
        line_ids.append(_symbol(row, keys["LTYPE"], "Linetype"))
        _exact(row[5:], [(2, name), (70, 0), (3, ""), (72, 65), (73, 0), (40, 0.0)])
    layers = []
    for row in _items(rows, "LAYER"):
        name = _one(row, 2)
        layers.append((name, _symbol(row, keys["LAYER"], "Layer")))
        color, width = _LAYERS[name]
        flags = [(290, 0)] if name == "Defpoints" else []
        tail = [(348, "0")] if native else []
        prefix = [(2, name), (70, 0), (62, color), (6, "Continuous"), *flags]
        _exact(row[5:], prefix + [(370, width), (390, normal), (347, material), *tail])
    _require(len(layers) == len(_LAYERS) and dict(layers).keys() == _LAYERS.keys())
    return viewport, style, line_ids, layers


def _layout(row, parent, name, block, viewport, native):
    model = name == "Model"
    # AcDbPlotSettings and AcDbLayout both have 1, 70 and 76. The paper
    # orthographic type changes only in the latter. DXFOUT moves scale 147.
    plot = [(100, "AcDbPlotSettings"), (1, "")]
    if native:
        # Observed in this batch only. No printer is selected or queried.
        plot.append((2, "Microsoft Print to PDF"))
    plot += [(4, "A3"), (6, ""), (40, 7.5), (41, 20.0), (42, 7.5), (43, 20.0)]
    plot += [(44, 420.0), (45, 297.0), (46, 0.0), (47, 0.0), (48, 0.0), (49, 0.0)]
    plot += [(140, 0.0), (141, 0.0), (142, 1.0), (143, 1.0)]
    plot += [(70, 1024 if model else 0), (72, 1), (73, 0), (74, 5), (7, ""), (75, 16)]
    plot += [(76, 0), (77, 2), (78, 300)]
    plot.insert(len(plot) - 3 if native else len(plot), (147, 1.0))
    plot += [(148, 0.0), (149, 0.0)]

    layout = [(100, "AcDbLayout"), (1, name), (70, 1), (71, int(not model))]
    layout += [(10, 0.0), (20, 0.0), (11, 420.0), (21, 297.0)]
    layout += [(12, 0.0), (22, 0.0), (32, 0.0)]
    layout += [
        (14, 1e20),
        (24, 1e20),
        (34, 1e20),
        (15, -1e20),
        (25, -1e20),
        (35, -1e20),
    ]
    layout += [(146, 0.0), (13, 0.0), (23, 0.0), (33, 0.0)]
    layout += [(16, 1.0), (26, 0.0), (36, 0.0), (17, 0.0), (27, 1.0), (37, 0.0)]
    layout += [(76, int(model or not native)), (330, block)]
    if native and model:
        layout.append((331, viewport))
    _owned(row, "LAYOUT", parent)
    _exact(row[3:], plot + layout)


def _blocks(sections, native, table, layouts):
    model, names, reverse = chain._index(sections, native)
    n = len(names)
    _require(
        n in (6, 176)
        and all(s and s.isprintable() and not s.startswith("*") for s in names)
    )
    refs, top = {}, []
    for r in sections["ENTITIES"]:
        kind = r[0][1]
        _require(all(k not in (67, 410) for k, _ in r))
        if kind in ("ATTRIB", "SEQEND"):
            # Their physical parent conventions belong to the chain check.
            continue
        _require(kind in ("LINE", "CIRCLE", "TEXT", "INSERT"))
        _require(_one(r, 330) == model)
        handle = _one(r, 5)
        top.append((handle, kind))
        if kind == "INSERT":
            name = _one(r, 2)
            _require(_one(r, 8) == "DEVICE" and name in names and name not in refs)
            refs[name] = handle
    _require(list(refs) == list(names))
    _require(
        reverse == ({h: names[name] for name, h in refs.items()} if native else {})
    )

    records = _items(sections["TABLES"], "BLOCK_RECORD")
    boundaries = []
    body = iter(sections["BLOCKS"])
    for r, name in zip(records, [*_SPACES, *names], strict=True):
        key = _symbol(r, table, "Block")
        layout = layouts[_SPACES[name]] if name in _SPACES else "0"
        link = (
            [(102, "{BLKREFS"), (331, refs[name]), (102, "}")]
            if native and name in refs
            else []
        )
        _exact(r[5:], [(2, name), (340, layout), *link, (70, 0), (280, 1), (281, 0)])

        begin = next(body)
        members = []
        end = next(body)
        while end[0] != (0, "ENDBLK"):
            _require(all(k not in (67, 410) for k, _ in end))
            _require(
                end[0][1] in ("LINE", "CIRCLE", "SOLID", "POINT", "TEXT", "LWPOLYLINE")
            )
            members.append((_one(end, 5), end[0][1]))
            end = next(body)
        _require(bool(members) == (name in names))
        markers = [(67, 1)] if native and name == "*Paper_Space" else []
        for row, kind in ((begin, "BLOCK"), (end, "ENDBLK")):
            _owned(row, kind, key)
            expected = [(100, "AcDbEntity"), *markers, (8, "0")]
            if kind == "BLOCK":
                expected += [(100, "AcDbBlockBegin"), (2, name), (70, 0)]
                expected += [(10, 0.0), (20, 0.0), (30, 0.0), (3, name), (1, "")]
            else:
                expected += [(100, "AcDbBlockEnd")]
            _exact(row[3:], expected)
        boundaries.append((key, name, _one(begin, 5), members, _one(end, 5)))
    _require(next(body, None) is None)
    return boundaries, refs, top


def _capture(sections, native):
    objects, owners, layouts, materials, normal = _objects(sections["OBJECTS"], native)
    rows = sections["TABLES"]
    keys = _tables(rows, objects, native)
    styles = _styles(rows, keys, materials["Global"], normal, native)
    blocks, refs, top = _blocks(sections, native, keys["BLOCK_RECORD"], layouts)
    _require(
        [_one(r, 5) for r in _items(sections["OBJECTS"], "LAYOUT")]
        == list(layouts.values())
    )
    for block, name in zip(blocks[:2], _SPACES.values(), strict=True):
        _layout(objects[layouts[name]], owners[1], name, block[0], styles[0], native)
    return len(refs), (
        keys,
        styles,
        owners,
        layouts,
        materials,
        normal,
        blocks,
        refs,
        top,
    )


def inspect(
    source: bytes, native: bytes, *, source_sha256: str, native_sha256: str
) -> dict:
    """Check one host-bound pair. Return anonymous observation counts only."""
    try:
        _require(type(source) is bytes and 0 < len(source) <= chain.base._LIMIT)
        _require(
            type(source_sha256) is str and sha256(source).hexdigest() == source_sha256
        )
        left = chain._ascii_sections(source)
        right = chain._binary_sections(native, native_sha256)
        _header(next(chain._text_rows(source)))
        _header(next(chain.wire.checked_rows(native, None)))
        count, before = _capture(left, False)
        actual, after = _capture(right, True)
        _require(count == actual and before == after)
        return {
            "header_variables": len(_HEADERS),
            "layers": len(_LAYERS),
            "styles": 1,
            "linetypes": 3,
            "layouts": len(_SPACES),
            "block_definitions": count,
            "references": count,
            "paper_markers": 2,
            "null_layer_pointers": len(_LAYERS),
            "review_only": True,
            "complete_database": False,
            "engineering_verified": False,
            "write_authorized": False,
        }
    except Exception:  # noqa: BLE001 - raw parser errors can include private drawing text
        raise ValueError("unverified sheet support records") from None
