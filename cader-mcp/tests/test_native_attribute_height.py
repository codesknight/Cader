"""The P3.103 height-only controls, plus independent placement and precision cases."""

import json
import math
import struct
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from test_native_attribute_values import BOUNDARY, SOURCE, _encode, _expect, _hash, _write

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
try:
    import native_attribute_height as api
finally:
    sys.path.pop(0)

LIMITS = {**BOUNDARY, "scope": "synthetic_attribute_height"}
REFUSED = {**LIMITS, "status": "refused"}
ONE = {
    "checked": 1,
    "left_changed": 0,
    "right_changed": 0,
    "both_changed": 0,
    "same_wrong_values": 0,
}


def _pins(doc, selected):
    pins = _expect(doc)
    heights = _encode(
        {
            "schema": "cader.synthetic-attribute-height.v1",
            "basis": "synthetic_fixture",
            "source_sha256": SOURCE,
            "values_sha256": pins["pinned_values_sha256"],
            "records": [
                {"kind": e.dxftype(), "handle": e.dxf.handle, "height": e.dxf.height}
                for e in selected
            ],
        }
    )
    return {**pins, "heights": heights, "pinned_heights_sha256": _hash(heights)}


def _first(doc, kind):
    if kind == "ATTDEF":
        return doc.blocks["PrivateFixture"][0]
    return doc.modelspace()[0].attribs[0]


@pytest.fixture(scope="module")
def source():
    doc = pytest.importorskip("ezdxf").new("R2018")
    block = doc.blocks.new("PrivateFixture")
    for i in range(2):
        block.add_attdef(f"T{i}", (0, i), height=1.0, dxfattribs={"lock_position": i})
    for x in range(2):
        ref = doc.modelspace().add_blockref("PrivateFixture", (x, 0))
        for i in range(2):
            ref.add_attrib(
                f"T{i}", "PrivateValue", (x, i), dxfattribs={"height": 1.0, "lock_position": i}
            )
    return doc


@pytest.fixture(scope="module")
def sample(source):
    pins = _pins(source, [_first(source, k) for k in ("ATTDEF", "ATTRIB")])
    return pins, _write(deepcopy(source)), _write(deepcopy(source))


def _run(a, b, pins, *, old=False, **changes):
    opts = {"left_sha256": _hash(a), "right_sha256": _hash(b), **pins, **changes}
    if old:
        del opts["heights"], opts["pinned_heights_sha256"]
        return api.fields.compare(a, b, **opts)
    return api.compare(a, b, **opts)


def _change(doc, kind, height):
    clone = deepcopy(doc)
    _first(clone, kind).dxf.height = height
    return _write(clone)


def test_pinned_synthetic_pair_returns_only_height_counts(sample):
    pins, a, b = sample
    assert a != b
    assert _run(a, b, pins) == {
        **LIMITS,
        "status": "compared",
        "by_kind": {"ATTDEF": ONE, "ATTRIB": ONE},
    }


@pytest.mark.parametrize("kind,value", [("ATTDEF", 2.75), ("ATTRIB", math.nextafter(1.0, 2.0))])
def test_prior_blind_spots_include_one_ulp(source, sample, kind, value):
    pins, clean, other = sample
    a, b = [_change(source, kind, value) for _ in range(2)]
    assert _run(a, b, pins, old=True) == _run(clean, other, pins, old=True)
    result = _run(a, b, pins)
    assert result["by_kind"][kind] == dict.fromkeys(ONE, 1)
    assert result["by_kind"]["ATTRIB" if kind == "ATTDEF" else "ATTDEF"] == ONE
    assert _run(a, clean, pins)["by_kind"][kind] == {**ONE, "left_changed": 1}


def test_distinct_neighbours_are_not_a_common_wrong_value(source, sample):
    pins, _, _ = sample
    a = _change(source, "ATTRIB", math.nextafter(1.0, 2.0))
    b = _change(source, "ATTRIB", math.nextafter(1.0, 0.0))
    assert _run(a, b, pins)["by_kind"]["ATTRIB"] == {
        **dict.fromkeys(ONE, 1),
        "same_wrong_values": 0,
    }


def test_unselected_same_kind_changes_do_not_enter_the_intersection(source):
    defs = source.blocks["PrivateFixture"]
    both = _pins(source, list(defs))
    first = _pins(source, [defs[0]])
    a, b = deepcopy(source), deepcopy(source)
    a.blocks["PrivateFixture"][0].dxf.height = 3.0
    b.blocks["PrivateFixture"][1].dxf.height = 3.0
    x, y = _write(a), _write(b)
    assert _run(x, y, both)["by_kind"]["ATTDEF"] == {
        **ONE,
        "checked": 2,
        "left_changed": 1,
        "right_changed": 1,
    }
    assert _run(x, y, first)["by_kind"] == {
        "ATTDEF": {**ONE, "left_changed": 1},
        "ATTRIB": dict.fromkeys(ONE, 0),
    }


@pytest.mark.parametrize("mode", ["parent", "owner", "position", "definition_order", "missing"])
def test_selected_identity_cannot_move_to_another_slot(source, sample, mode):
    pins, clean, _ = sample
    doc = deepcopy(source)
    a, b = doc.modelspace()
    if mode == "parent":
        a.attribs[0], b.attribs[0] = b.attribs[0], a.attribs[0]
    elif mode == "owner":
        a.attribs[0].dxf.owner = a.dxf.handle
    elif mode == "position":
        a.attribs.reverse()
    elif mode == "missing":
        block = doc.blocks["PrivateFixture"]
        block.delete_entity(block[0])
    else:
        block = doc.blocks["PrivateFixture"]
        first = block[0]
        block.unlink_entity(first)
        block.add_entity(first)
    data = _write(doc)
    assert _run(data, clean, pins, old=True)["status"] == "compared"
    assert _run(data, clean, pins) == REFUSED
    assert _run(clean, data, pins) == REFUSED


@pytest.mark.parametrize("kind", ["ATTDEF", "ATTRIB"])
def test_missing_duplicate_displaced_or_nonpositive_group_40_refuses(sample, kind):
    from ezdxf.lldxf import types

    pins, a, b = sample
    wire = api.fields.chain.wire
    rows = list(wire.checked_rows(a, None))
    i = next(i for i, row in enumerate(rows) if row[0] == (0, kind))
    row = rows[i]
    assert row[5] == (100, "AcDbText") and row[9] == (40, 1.0)
    for bad in (
        row[:9] + row[10:],
        row[:9] + [row[9]] + row[9:],
        row[:5] + [row[9]] + row[5:9] + row[10:],
        row[:9] + row[10:12] + [row[9]] + row[12:],
        row[:9] + [(40, 0.0)] + row[10:],
        row[:9] + [(40, -1.0)] + row[10:],
    ):
        altered = rows[:i] + [bad] + rows[i + 1 :]
        broken = wire._MAGIC + b"".join(wire._encoded(r, types) for r in altered)
        assert _run(broken, b, pins) == REFUSED
        assert _run(b, broken, pins) == REFUSED
    # The normal encoder cannot produce nonfinite fields. Corrupt just
    # the eight bytes of this synthetic height for the rejection checks.
    offset = a.index(wire._encoded(row, types)) + len(wire._encoded(row[:9], types)) + 2
    assert struct.unpack_from("<d", a, offset) == (1.0,)
    for value in (math.inf, math.nan):
        broken = a[:offset] + struct.pack("<d", value) + a[offset + 8 :]
        assert _run(broken, b, pins) == REFUSED


def test_typed_selection_must_exist_in_the_prior_and_export(sample):
    pins, a, b = sample
    for field, value in (("kind", "ATTRIB"), ("handle", "FFFFD")):
        obj = json.loads(pins["heights"])
        obj["records"][0][field] = value
        data = _encode(obj)
        assert _run(a, b, pins, heights=data, pinned_heights_sha256=_hash(data)) == REFUSED
    for key in (
        "left_sha256",
        "pinned_heights_sha256",
        "pinned_witness_sha256",
        "pinned_values_sha256",
    ):
        assert _run(a, b, pins, **{key: "0" * 64}) == REFUSED


def test_invalid_height_inputs_refuse_without_the_optional_reader(monkeypatch):
    monkeypatch.setattr(api.fields, "compare", lambda *args, **kw: pytest.fail("decoded"))
    pin = _hash(b"synthetic values")
    opts = {"left_source_sha256": SOURCE, "pinned_values_sha256": pin}
    row = {"kind": "ATTRIB", "handle": "A", "height": 1.0}
    base = {
        "schema": "cader.synthetic-attribute-height.v1",
        "basis": "synthetic_fixture",
        "source_sha256": SOURCE,
        "values_sha256": pin,
        "records": [row],
    }
    cases = [
        _encode({**base, "records": [{**row, "height": v}]})
        for v in (False, 1, "1.0", 0.0, -0.0, -1.0, math.inf, math.nan)
    ]
    cases.extend(
        _encode({**base, k: v})
        for k, v in (
            ("basis", "other"),
            ("source_sha256", pin),
            ("values_sha256", SOURCE),
            ("records", []),
            ("records", [row, row]),
        )
    )
    cases.extend(
        [
            _encode(base).replace(b"1.0", b"1e-999"),
            b'{"basis":"synthetic_fixture",' + _encode(base)[1:],
            b"x" * 65537,
        ]
    )
    for data in cases:
        assert _run(b"a", b"b", opts, heights=data, pinned_heights_sha256=_hash(data)) == REFUSED
