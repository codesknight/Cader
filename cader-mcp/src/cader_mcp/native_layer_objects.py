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
    row = objects[handle]
    _require(row[:2] == [(0, kind), (5, handle)])
    tags = row[2:]
    if tags[0] == (102, "{ACAD_XDICTIONARY"):
        _require(kind == "MATERIAL" and tags[1][0] == 360 and tags[2] == (102, "}"))
        tags = tags[3:]
    # The reactor and owner coincide here. Neither is a block definition.
    owner = _handle(tags[3][1])
    _require(tags[:4] == [(102, "{ACAD_REACTORS"), (330, owner), (102, "}"), (330, owner)])
    return owner, tags[4:]


def _other_extension(objects, row, kind, subclass):
    # A dictionary of the LAYER table or of the material is outside the
    # layer denominator. Check the first ownership edge without following a tree.
    folder = _handle(_one(row, 360))
    for target in _extension(objects, folder, _one(row, 5)):
        owner, body = _owned(objects, target, kind)
        _require(owner == folder and body[0] == (100, subclass))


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
    _require(body[0] == (100, "AcDbMaterial") and body[1][0] == 1 and body[1][1])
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


def _layer_objects(rows, table, plots, materials, extensions):
    """Return the count and the expected non-layer incoming pointer multiplicities."""
    (plot,) = plots
    (material,) = materials
    objects = {r[1][1]: r for r in rows if r[1][0] == 5}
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
    return len(records), expected
