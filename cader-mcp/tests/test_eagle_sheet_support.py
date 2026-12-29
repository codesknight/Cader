"""In-memory support tables and layout controls. No CAD, printer or project input."""

import importlib
from copy import deepcopy
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def api():
    pytest.importorskip("ezdxf")
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
        yield importlib.import_module("eagle_sheet_support")


def _pick(rows, kind, name=None):
    return next(r for r in rows if r[0][1] == kind and (name is None or (2, name) in r))


def _example(api, count):
    import ezdxf

    from cader_mcp.native_truncation import _rows

    doc = ezdxf.new("R2018", units=4)
    for name, color, weight in (
        ("WIRE", 4, 25),
        ("PINS", 7, 13),
        ("DEVICE", 7, 18),
        ("REF", 2, 18),
        ("NET", 3, 15),
        ("NOTES", 7, 13),
    ):
        doc.layers.new(name, dxfattribs={"color": color, "lineweight": weight})
    links = {}
    for i in range(count):
        block = doc.blocks.new(f"Example_{i}")
        block.add_line((0, 0), (1, 0))
        ref = doc.modelspace().add_blockref(block.name, (i * 5, 0), dxfattribs={"layer": "DEVICE"})
        ref.add_attrib("REF", f"Note{i}", (i * 5, 0), dxfattribs={"layer": "REF", "flags": 1})
        links[block.name] = ref.dxf.handle

    doc.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "WIRE"})
    text, binary = StringIO(), BytesIO()
    doc.write(text)
    doc.write(binary, fmt="bin")
    source = list(api.chain._text_rows(text.getvalue().encode()))
    native = list(_rows(binary.getvalue()))

    # Reproduce only the measured export conventions needed by this reader.
    _pick(native, "TABLE", "LTYPE")[-1] = (70, 1)
    _pick(native, "TABLE", "DIMSTYLE")[7:] = [(71, 0)]
    _pick(native, "TABLE", "BLOCK_RECORD")[5] = (70, count)
    table = _pick(native, "TABLE", "LAYER")
    table[3:3] = [(102, "{ACAD_XDICTIONARY"), (360, "F0001"), (102, "}")]
    native[-2:-2] = [
        [
            (0, "DICTIONARY"),
            (5, "F0001"),
            (330, table[2][1]),
            (100, "AcDbDictionary"),
            (280, 1),
            (281, 1),
            (3, "ACAD_LAYERSTATES"),
            (360, "F0002"),
        ],
        [
            (0, "DICTIONARY"),
            (5, "F0002"),
            (102, "{ACAD_REACTORS"),
            (330, "F0001"),
            (102, "}"),
            (330, "F0001"),
            (100, "AcDbDictionary"),
            (281, 1),
        ],
    ]
    native[-1:-1] = [[(0, "SECTION"), (2, "ACDSDATA"), (70, 2), (71, 8)], [(0, "ENDSEC")]]
    paper = dict(_pick(native, "BLOCK_RECORD", "*Paper_Space"))[5]
    view = dict(_pick(native, "VPORT"))[5]
    positions = []
    for i, row in enumerate(native):
        kind = row[0][1]
        if kind == "LAYER":
            row.append((348, "0"))
        elif kind == "BLOCK_RECORD" and dict(row)[2] in links:
            row[7:7] = [(102, "{BLKREFS"), (331, links[dict(row)[2]]), (102, "}")]
        elif kind in ("BLOCK", "ENDBLK") and dict(row)[330] == paper:
            row.insert(4, (67, 1))
        elif kind == "DICTIONARY" and (3, "Model") in row:
            row[5:] = row[7:] + row[5:7]
        elif kind == "LAYOUT":
            positions.append(i)
            row.insert(5, (2, "Microsoft Print to PDF"))
            row.remove((147, 1.0))
            row.insert(row.index((76, 0)), (147, 1.0))
            if (1, "Model") in row:
                row.append((331, view))
            else:
                row[-2] = (76, 0)
        elif kind == "INSERT":
            parent = dict(row)[5]
        elif kind in ("ATTRIB", "SEQEND"):
            row[2] = (330, parent)
            if kind == "ATTRIB":
                row[12:] = [(280, 0), row[12], row[13], (280, 0)]
    i, j = positions
    native[i], native[j] = native[j], native[i]
    return source, native


@pytest.fixture(scope="module")
def panel(api):
    return _example(api, 6)


def _pack(rows):
    from ezdxf.lldxf import types

    from cader_mcp.native_snapshot_bytes import _encoded

    source, native = rows
    a = "".join(f"{k:3d}\n{v}\n" for r in source for k, v in r).encode()
    b = b"AutoCAD Binary DXF\r\n\x1a\0" + b"".join(_encoded(r, types) for r in native)
    return a, b


def _check(api, pair, *, reject=False):
    a, b = _pack(pair)
    kwargs = {"source_sha256": sha256(a).hexdigest(), "native_sha256": sha256(b).hexdigest()}
    if reject:
        with pytest.raises(ValueError, match="^unverified sheet support records$"):
            api.inspect(a, b, **kwargs)
    else:
        return api.inspect(a, b, **kwargs)


@pytest.mark.parametrize("count", [6, 176])
def test_support_profiles(api, count):
    assert _check(api, _example(api, count)) == {
        "header_variables": 9,
        "layers": 8,
        "linetypes": 3,
        "styles": 1,
        "layouts": 2,
        "block_definitions": count,
        "references": count,
        "paper_markers": 2,
        "null_layer_pointers": 8,
        "review_only": True,
        "complete_database": False,
        "engineering_verified": False,
        "write_authorized": False,
    }


def test_raw_binding_and_complete_stream(api, panel):
    a, b = _pack(panel)
    x, y = sha256(a).hexdigest(), sha256(b).hexdigest()
    for u, v, h, k in (
        (a, b, x, "0" * 64),
        (a, b, "0" * 64, y),
        (bytearray(a), b, x, y),
        (a, bytearray(b), x, y),
        (a + b"  0\nEOF\n", b, None, y),
        (a, b[:-6], x, None),
        (a, b + b"\0", x, None),
    ):
        with pytest.raises(ValueError, match="^unverified sheet support records$"):
            api.inspect(
                u,
                v,
                source_sha256=h or sha256(u).hexdigest(),
                native_sha256=k or sha256(v).hexdigest(),
            )


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize(
    "name",
    [
        "ATTMODE",
        "QTEXTMODE",
        "FILLMODE",
        "MIRRTEXT",
        "PDMODE",
        "PDSIZE",
        "LTSCALE",
        "LWDISPLAY",
        "INSBASE",
    ],
)
def test_nine_explicit_headers(api, panel, side, name):
    pair = deepcopy(panel)
    row = pair[side][0]
    i = row.index((9, "$" + name)) + (3 if name == "INSBASE" else 1)
    k, v = row[i]
    row[i] = (k, 1 - int(float(v)))
    _check(api, pair, reject=True)


@pytest.mark.parametrize("count", [5, 7, 175, 177])
def test_only_registered_cardinalities(api, count):
    _check(api, _example(api, count), reject=True)


@pytest.mark.parametrize(
    "case", ["duplicate", "omit", "case", "signed_zero", "axis", "extra_field"]
)
def test_raw_header_shape(api, panel, case):
    pair = deepcopy(panel)
    head = pair[1][0]
    if case == "duplicate":
        head.extend([(9, "$ATTMODE"), (70, 1)])
    elif case == "omit":
        i = head.index((9, "$ATTMODE"))
        del head[i : i + 2]
    elif case == "case":
        head.extend([(9, "$attmode"), (70, 1)])
    else:
        i = head.index((9, "$INSBASE")) + 1
        if case == "axis":
            head[i], head[i + 1] = head[i + 1], head[i]
        elif case == "signed_zero":
            head[i] = (10, -0.0)
        else:
            head.insert(i, (10, 0.0))
    # Python compares signed zeros equal, but the serialized coordinates differ.
    assert _pack(pair) != _pack(panel)
    _check(api, pair, reject=True)


@pytest.mark.parametrize(
    ("kind", "name", "slot", "replacement"),
    [
        ("TABLE", "LAYER", 4, (360, "F0002")),
        ("TABLE", "LTYPE", 5, (70, 3)),
        ("LAYER", "REF", 6, (70, 1)),
        ("LAYER", "REF", 7, (62, 3)),
        ("LAYER", "REF", 9, (370, 35)),
        ("STYLE", None, -2, (3, "PRIVATE")),
        ("LTYPE", "Continuous", -1, (40, 1.0)),
        ("VPORT", None, 4, (100, "AcDbTextStyleTableRecord")),
        ("VPORT", None, 5, (2, "*Inactive")),
        ("BLOCK", "*Paper_Space", 4, (67, 0)),
        ("BLOCK", "Example_0", 1, (5, "F0003")),
        ("BLOCK", "Example_0", 8, (10, 0.001)),
        ("BLOCK", "Example_0", -2, (3, "Example_1")),
        ("LINE", None, 1, (5, "F0003")),
        ("INSERT", "Example_0", 7, (2, "Example_1")),
        ("BLOCK_RECORD", "Example_0", 8, (331, "F0003")),
        ("BLOCK_RECORD", "Example_0", -1, (281, 1)),
    ],
)
def test_record_substitutions(api, panel, kind, name, slot, replacement):
    pair = deepcopy(panel)
    row = _pick(pair[1], kind, name)
    assert row[slot][0] == replacement[0] and row[slot] != replacement
    row[slot] = replacement
    _check(api, pair, reject=True)


@pytest.mark.parametrize(
    "case",
    ["type", "subclass", "owner", "alias", "placeholder", "key", "state", "null", "omit", "repeat"],
)
def test_material_and_plot_dependencies(api, panel, case):
    pair = deepcopy(panel)
    rows = pair[1]
    layer = _pick(rows, "LAYER", "REF")
    material = next(r for r in rows if r[0][1] == "MATERIAL" and (1, "Global") in r)
    if case == "type":
        material[0] = (0, "XRECORD")
    elif case == "subclass":
        material.append((100, "AcDbDictionary"))
    elif case == "owner":
        material[5] = (330, dict(layer)[5])
    elif case == "alias":
        layer[-2] = (347, dict(_pick(rows, "MATERIAL"))[5])
    elif case == "placeholder":
        layer[-3] = (390, dict(layer)[347])
    elif case == "key":
        next(r for r in rows if (3, "Global") in r)[-2] = (3, "Changed")
    elif case == "state":
        next(r for r in rows if (5, "F0002") in r)[5] = (330, "0")
    elif case == "null":
        layer[-1] = (348, dict(layer)[347])
    elif case == "omit":
        layer.pop()
    else:
        layer.append((348, "0"))
    _check(api, pair, reject=True)


@pytest.mark.parametrize(
    "case",
    [
        "opacity",
        "plot",
        "order",
        "source_null",
        "source_paper",
        "end",
        "model",
        "duplicate",
        "owner",
        "member",
        "wire_both",
        "top_owner",
        "top_id",
        "top_layout",
    ],
)
def test_layer_and_space_markers(api, panel, case):
    pair = deepcopy(panel)
    source, rows = pair
    layer = _pick(rows, "LAYER", "REF")
    paper = _pick(rows, "BLOCK", "*Paper_Space")
    if case == "opacity":
        layer.extend([(1001, "AcCmTransparency"), (1071, 1)])
    elif case == "plot":
        _pick(rows, "LAYER", "Defpoints").remove((290, 0))
    elif case == "order":
        i, j = rows.index(layer), rows.index(_pick(rows, "LAYER", "NET"))
        rows[i], rows[j] = rows[j], rows[i]
    elif case == "source_null":
        _pick(source, "LAYER", "WIRE").append((348, "0"))
    elif case == "source_paper":
        _pick(source, "BLOCK", "*Paper_Space").insert(4, (67, "1"))
    elif case == "end":
        next(r for r in rows if r[0][1] == "ENDBLK" and (67, 1) in r).remove((67, 1))
    elif case == "model":
        _pick(rows, "BLOCK", "*Model_Space").insert(4, (67, 1))
    elif case == "duplicate":
        paper.insert(4, (67, 1))
    elif case == "owner":
        _pick(rows, "BLOCK", "Example_0")[2] = (330, dict(paper)[330])
    elif case == "member":
        _pick(rows, "LINE").insert(4, (67, 1))
    elif case.startswith("top_"):
        line = next(r for r in rows if r[0][1] == "LINE" and (8, "WIRE") in r)
        if case == "top_owner":
            line[2] = (330, dict(paper)[330])
        elif case == "top_id":
            line[1] = (5, "F0003")
        else:
            line.append((410, "Layout1"))
    else:
        for side in pair:
            _pick(side, "LAYER", "WIRE")[9] = (370, 35)
    _check(api, pair, reject=True)


@pytest.mark.parametrize(
    "case", ["order", "name", "block", "viewport", "paper_code", "plot_code", "plot_order", "scale"]
)
def test_layout_groups_are_separate(api, panel, case):
    pair = deepcopy(panel)
    rows = pair[1]
    paper, model = [r for r in rows if r[0][1] == "LAYOUT"]
    if case == "order":
        i, j = rows.index(paper), rows.index(model)
        rows[i], rows[j] = rows[j], rows[i]
    elif case == "name":
        model[model.index((1, "Model"))] = (1, "Other")
    elif case == "block":
        paper[-1] = model[-2]
    elif case == "viewport":
        model[-1] = (331, dict(_pick(rows, "BLOCK", "*Paper_Space"))[5])
    elif case == "paper_code":
        paper[-2] = (76, 1)
    elif case == "plot_code":
        paper[paper.index((76, 0))] = (76, 1)
    elif case == "plot_order":
        paper.remove((147, 1.0))
        paper.insert(paper.index((148, 0.0)), (147, 1.0))
    else:
        model[model.index((147, 1.0))] = (147, 1.01)
    _check(api, pair, reject=True)
