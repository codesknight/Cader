"""Independent, synthetic binary captures. No project, edit target or CAD session."""

import importlib
import math
import struct
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest
from test_eagle_sheet_support import _example, _pack, _pick


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_native_contacts")


def _run(api, data):
    return api.extract(data, native_sha256=sha256(data).hexdigest())


def test_invalid_envelope_rejected_before_decoder(api, monkeypatch):
    def early(*args):
        pytest.fail("unbound native data reached the decoder")

    monkeypatch.setattr(api.chain.wire, "checked_rows", early)
    magic = api.chain.wire._MAGIC
    sample = magic + b"\0\0EOF\0"
    for data in (
        b"",
        b"not a drawing",
        bytearray(sample),
        sample + b"\0",
        magic + api.chain.base.raw._END,
    ):
        with pytest.raises(ValueError, match="^unverified native contact geometry$"):
            _run(api, data)
    with pytest.raises(ValueError, match="^unverified native contact geometry$"):
        api.extract(sample, native_sha256="0" * 64)


def _wire(rows):
    return next(r for r in rows if r[0] == (0, "LINE") and (8, "WIRE") in r)


def _circle(handle, owner, layer):
    return [
        (0, "CIRCLE"),
        (5, handle),
        (330, owner),
        (100, "AcDbEntity"),
        (8, layer),
        (100, "AcDbCircle"),
        (10, -3.25),
        (20, 0.125),
        (30, 0.0),
        (40, 0.4),
    ]


@pytest.fixture
def rows(api):
    pytest.importorskip("ezdxf")
    _, rows = _example(api.support, 2)
    member = _pick(rows, "LINE")
    duplicate = member.copy()
    duplicate[1] = (5, "E01")
    i = rows.index(member)
    rows[i:i] = [duplicate, _circle("E02", dict(member)[330], "0")]
    wire = _wire(rows)
    owner = dict(wire)[330]
    other, flag, frame = (wire.copy() for _ in range(3))
    for item, key, layer in ((other, "E04", "WIRE"), (flag, "E05", "NET"), (frame, "E06", "NOTES")):
        item[1], item[4] = (5, key), (8, layer)
    other[6], other[9] = (10, 13.5), (11, -1.0)
    i = rows.index(wire)
    rows[i:i] = [other, _circle("E07", owner, "NET"), flag, frame, _circle("E03", owner, "NET")]
    return rows


def _bytes(rows):
    return _pack(([], rows))[1]


def test_raw_direction_order_annotations_and_multiplicity(api, rows):
    wires, tips, centers = _run(api, _bytes(rows))
    assert wires == (((13.5, 0.0), (-1.0, 0.0)), ((0.0, 0.0), (10.0, 0.0)))
    assert tips == ((0.0, 0.0), (1.0, 0.0)) * 2 + ((5.0, 0.0), (6.0, 0.0))
    assert centers == ((-3.25, 0.125),) * 2
    assert all(type(group) is tuple for group in (wires, *wires, tips, centers))
    for p in (*wires[0], *wires[1], *tips, *centers):
        assert type(p) is tuple and all(type(v) is float for v in p)


@pytest.mark.parametrize("angle", [0.0, 90.0, 180.0, 270.0])
@pytest.mark.parametrize("mirror", [True, False])
def test_expanded_device_coordinates_match_independent_loader(api, rows, angle, mirror):
    from ezdxf.disassemble import recursive_decompose
    from ezdxf.document import Drawing
    from ezdxf.lldxf.tagger import binary_tags_loader

    insert = _pick(rows, "INSERT")
    insert[8:10] = [(10, -0.125), (20, 2.0)]
    line = _pick(rows, "LINE")
    line[6:8] = [(10, 7.125), (20, -4.75)]
    if mirror:
        insert.append((41, -1.0))
    if angle:
        insert.append((50, angle))
    data = _bytes(rows)
    _, tips, _ = _run(api, data)
    doc = Drawing.load(binary_tags_loader(data, errors="strict"))
    expected = []
    for entity in doc.modelspace():
        if entity.dxftype() == "INSERT":
            for item in recursive_decompose([entity]):
                if item.dxftype() == "LINE":
                    expected.extend((p.x.hex(), p.y.hex()) for p in (item.dxf.start, item.dxf.end))
    assert [(x.hex(), y.hex()) for x, y in tips] == expected


@pytest.mark.parametrize(
    ("kind", "slot", "replacement"),
    [
        ("device", 2, (330, "FFF")),
        ("device", 4, (8, "WIRE")),
        ("device", 5, (100, "AcDbPoint")),
        ("device", 9, (11, 0.0)),
        ("device", 11, (31, 0.25)),
        ("wire", 4, (8, "DEVICE")),
        ("wire", 5, (100, "AcDbText")),
        ("wire", 8, (30, 1.0)),
        ("wire", 11, (20, 0.0)),
        ("marker", 4, (8, "WIRE")),
        ("marker", 5, (100, "AcDbLine")),
        ("marker", 8, (30, -1.0)),
        ("marker", 9, (40, math.nextafter(0.4, 1.0))),
        ("marker", 9, (40, 0.0)),
        ("INSERT", 4, (8, "NOTES")),
        ("INSERT", 7, (2, "Example_1")),
        ("INSERT", 10, (30, 1.0)),
        ("ATTRIB", 2, (330, "0")),
        ("SEQEND", 4, (8, "WIRE")),
    ],
)
def test_rehashed_wrong_class_ownership_plane_or_radius(api, rows, kind, slot, replacement):
    if kind == "device":
        row = _pick(rows, "LINE")
    elif kind == "wire":
        row = _wire(rows)
    elif kind == "marker":
        row = next(r for r in rows if r[0][1] == "CIRCLE" and (8, "NET") in r)
    else:
        row = _pick(rows, kind)
    assert row[slot] != replacement
    row[slot] = replacement
    with pytest.raises(ValueError, match="^unverified native contact geometry$"):
        _run(api, _bytes(rows))


@pytest.mark.parametrize(
    "field",
    [(41, 0.0), (41, 2.0), (42, -1.0), (50, 45.0), (70, 2), (210, 0.0), (67, 1), (410, "Model")],
)
def test_no_default_or_approximate_insert_transforms(api, rows, field):
    _pick(rows, "INSERT").append(field)
    with pytest.raises(ValueError):
        _run(api, _bytes(rows))


@pytest.mark.parametrize(
    "change",
    ["base", "layer", "paper", "attribute", "extra", "duplicate", "unit", "nonfinite", "limit"],
)
def test_no_partial_answer_or_private_diagnostics(api, rows, monkeypatch, change):
    if change == "base":
        _pick(rows, "BLOCK", "Example_0")[8] = (10, 1.0)
    elif change == "layer":
        _pick(rows, "LAYER", "WIRE")[6] = (70, 1)
    elif change == "paper":
        _wire(rows)[2] = _pick(rows, "BLOCK", "*Paper_Space")[2]
    elif change == "attribute":
        rows.remove(_pick(rows, "ATTRIB"))
    elif change == "extra":
        _wire(rows).append((1, "PRIVATE"))
    elif change == "duplicate":
        rows.insert(rows.index(_wire(rows)), deepcopy(_wire(rows)))
    elif change == "unit":
        i = rows[0].index((9, "$INSUNITS"))
        rows[0][i + 1] = (70, 1)
    elif change == "limit":
        monkeypatch.setattr(api, "_MAX_ENDS", 5)
    data = _bytes(rows)
    if change == "nonfinite":
        old = struct.pack("<Hd", 10, 13.5)
        assert data.count(old) == 1
        data = data.replace(old, struct.pack("<Hd", 10, math.inf))
    with pytest.raises(ValueError, match="^unverified native contact geometry$"):
        _run(api, data)
