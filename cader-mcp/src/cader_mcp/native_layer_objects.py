"""Closed OBJECTS checks for the layer roles observed in complete binary exports."""

from collections import Counter

from .native_dimstyle import _handle, _one, _require


def _pairs(tags, code):
    """Keep names and their adjacent pointers together. Reject aliases."""
    _require(tags and len(tags) % 2 == 0)
    pairs = {}
    for i in range(0, len(tags), 2):
        k, name = tags[i]
        ptr, value = tags[i + 1]
        _require(k == 3 and name and name.strip() == name and ptr == code)
        pairs[name] = _handle(value)
    _require(len({k.casefold() for k in pairs}) == len(set(pairs.values())) == len(tags) // 2)
    return pairs


def _extension(objects, handle, owner):
    row = objects[handle]
    _require(
        row[:6]
        == [
            (0, "DICTIONARY"),
            (5, handle),
            (330, owner),
            (100, "AcDbDictionary"),
            (280, 1),
            (281, 1),
        ]
    )
    return _pairs(row[6:], 360).values()


def _owned(objects, handle, kind):
    row = objects.get(handle)
    _require(row and len(row) >= 6 and row[:2] == [(0, kind), (5, handle)])
    tags = row[2:]
    if tags[0] == (102, "{ACAD_XDICTIONARY"):
        _require(kind == "MATERIAL" and tags[1][0] == 360 and tags[2] == (102, "}"))
        tags = tags[3:]
    # The reactor and owner coincide here. Neither is a block definition.
    _require(len(tags) >= 4)
    owner = _handle(tags[3][1])
    _require(tags[:4] == [(102, "{ACAD_REACTORS"), (330, owner), (102, "}"), (330, owner)])
    return owner, tags[4:]


def _other_extension(objects, row, kind, subclass):
    # A dictionary of the LAYER table or of the material is outside the
    # layer denominator. Check the first ownership edge without following a tree.
    folder = _handle(_one(row, 360))
    for target in _extension(objects, folder, _one(row, 5)):
        owner, body = _owned(objects, target, kind)
        _require(owner == folder and body[:1] == [(100, subclass)])


def _dictionary(objects, holder, target, *, default):
    kind = "ACDBDICTIONARYWDFLT" if default else "DICTIONARY"
    root, body = _owned(objects, holder, kind)
    _require(body[:2] == [(100, "AcDbDictionary"), (281, 1)])
    entries = body[2:]
    if default:
        _require(entries[-2:] == [(100, "AcDbDictionaryWithDefault"), (340, target)])
        entries = entries[:-2]
    children = _pairs(entries, 350).values()
    _require(target in children and (not default or len(children) == 1))
    return root


def _common_root(objects, plot, material):
    plot_parent, payload = _owned(objects, plot, "ACDBPLACEHOLDER")
    _require(not payload)
    mat_parent, body = _owned(objects, material, "MATERIAL")
    _require(len(body) >= 2 and body[0] == (100, "AcDbMaterial") and body[1][0] == 1 and body[1][1])
    # The material attributes have no other handle role in this profile.
    _require(all(1 <= k < 280 and k not in (5, 100, 102, 105) for k, _ in body[1:]))
    root = _dictionary(objects, plot_parent, plot, default=True)
    _require(root == _dictionary(objects, mat_parent, material, default=False))
    roots = [r for r in objects.values() if r[0] == (0, "DICTIONARY") and (330, "0") in r]
    (head,) = roots
    _require(
        head[:5] == [(0, "DICTIONARY"), (5, root), (330, "0"), (100, "AcDbDictionary"), (281, 1)]
    )
    children = _pairs(head[5:], 350)
    _require(
        children["ACAD_PLOTSTYLENAME"] == plot_parent and children["ACAD_MATERIAL"] == mat_parent
    )


def _direct_dictionary(objects, key, root):
    row = objects[key]
    _require(
        row[:5] == [(0, "DICTIONARY"), (5, key), (330, root), (100, "AcDbDictionary"), (281, 1)]
    )
    return _pairs(row[5:], 350)


def _direct_root(objects, plot, material, table):
    """Bind the observed direct plot owner through both keyed dictionary paths."""
    root = next(iter(objects))
    roots = [k for k, r in objects.items() if r[0] == (0, "DICTIONARY") and (330, "0") in r]
    _require(roots == [root])
    top = _direct_dictionary(objects, root, "0")
    _require(len(top) == 17 and list(top) == sorted(top))
    _require([k for k in objects if k in top.values()] == list(top.values()))
    _require(
        [list(top)[i] for i in (4, 5, 9)] == ["ACAD_LAYOUT", "ACAD_MATERIAL", "ACAD_PLOTSTYLENAME"]
    )
    # The remaining top-level folders have a fixed mix of physical headers.
    # An XRECORD payload can itself contain a pointer; it is not the owner.
    for i, key in enumerate(top.values()):
        row = objects[key]
        if i in (0, 2, 11, 14, 15):
            kind = "XRECORD" if i in (0, 14) else "DICTIONARY"
            owner, body = _owned(objects, key, kind)
            marker = "AcDbXrecord" if kind == "XRECORD" else "AcDbDictionary"
            _require(owner == root and body[:1] == [(100, marker)])
            _require(not any(k == 102 for k, _ in body))
            _require(sum(k == 330 for k, _ in body) <= int(i == 14))
        elif i != 9:
            _require(row[:4] == [(0, "DICTIONARY"), (5, key), (330, root), (100, "AcDbDictionary")])
            _require(not any(k in (330, 102) for k, _ in row[4:]))

    style = top["ACAD_PLOTSTYLENAME"]
    _require(
        objects[style]
        == [
            (0, "ACDBDICTIONARYWDFLT"),
            (5, style),
            (330, root),
            (100, "AcDbDictionary"),
            (281, 1),
            (3, "Normal"),
            (350, plot),
            (100, "AcDbDictionaryWithDefault"),
            (340, plot),
        ]
    )
    _require(objects[plot] == [(0, "ACDBPLACEHOLDER"), (5, plot), (330, style)])
    folder = top["ACAD_MATERIAL"]
    materials = _direct_dictionary(objects, folder, root)
    _require(
        list(materials) == ["ByBlock", "ByLayer", "Global"] and materials["Global"] == material
    )
    for name, key in materials.items():
        owner, body = _owned(objects, key, "MATERIAL")
        _require(owner == folder and objects[key][2] == (102, "{ACAD_REACTORS"))
        _require(body[:2] == [(100, "AcDbMaterial"), (1, name)])
        _require(all(1 < k < 280 and k not in (5, 100, 102, 105) for k, _ in body[2:]))

    layout_dict = top["ACAD_LAYOUT"]
    layouts = _direct_dictionary(objects, layout_dict, root)
    _require(list(layouts) == ["Layout1", "Model"])
    for name, key in layouts.items():
        row = objects[key]
        _require(
            row[:4] == [(0, "LAYOUT"), (5, key), (330, layout_dict), (100, "AcDbPlotSettings")]
        )
        _require([v for k, v in row if k in (100, 102)] == ["AcDbPlotSettings", "AcDbLayout"])
        start = row.index((100, "AcDbLayout"))
        _require(
            _one(row[:start], 330) == layout_dict
            and _one(row[start:], 1) == name
            and row[start + 1 : start + 2] == [(1, name)]
        )
        _require(_one(row[start:], 71) == int(name == "Layout1"))
    roles = ("LAYOUT", "MATERIAL", "ACDBPLACEHOLDER", "ACDBDICTIONARYWDFLT")
    _require(
        [key for key, row in objects.items() if row[0][1] in roles]
        == [style, *layouts.values(), *materials.values(), plot]
    )
    # A child cannot be an alias of another dictionary's entry. Group 340
    # is the independently checked default, not a second dictionary key.
    children = {*layouts.values(), *materials.values(), *top.values(), plot}
    incoming = Counter(
        v for row in objects.values() for k, v in row if k in (350, 360) and v in children
    )
    _require(incoming == Counter(children))
    header = _one(table, 360)
    (child,) = _extension(objects, header, _one(table, 5))
    _require(objects[header][6:] == [(3, "ACAD_LAYERSTATES"), (360, child)])
    _require(_owned(objects, child, "DICTIONARY") == (header, [(100, "AcDbDictionary"), (281, 1)]))
    return layouts


def _layer_objects(rows, table, plots, materials, extensions):
    """Return record count, expected multiplicities and any direct profile layouts."""
    (plot,) = plots
    (material,) = materials
    objects = {r[1][1]: r for r in rows if len(r) > 1 and r[1][0] == 5}
    _require(plot in objects and material in objects)
    direct = None
    if len(objects[plot]) == 3 and objects[plot][2][0] == 330:
        _require(not extensions and len(objects) == len(rows))
        direct = _direct_root(objects, plot, material, table)
    else:
        _common_root(objects, plot, material)
        _other_extension(objects, table, "DICTIONARY", "AcDbDictionary")
    expected = Counter({plot: 2, material: 1})
    if (102, "{ACAD_XDICTIONARY") in objects[material]:
        _other_extension(objects, objects[material], "XRECORD", "AcDbXrecord")
        expected[material] += 1
    records = set()
    for layer, folder in extensions.items():
        for target in _extension(objects, folder, layer):
            _require(target not in records)
            records.add(target)
            owner, payload = _owned(objects, target, "XRECORD")
            _require(owner == folder and payload[:2] == [(100, "AcDbXrecord"), (280, 1)])
            # These are the two non-pointer payloads verified in the controls.
            tags = payload[2:]
            _require(tags == [(290, 1)] or [k for k, _ in tags] == [1, 2, 3])
            expected[folder] += 2
            expected[target] += 1
    return len(records), expected, direct
