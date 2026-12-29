"""Independent geometry and typed endpoint tests, with no project or CAD dependency."""

import importlib
import math
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    pytest.importorskip("ezdxf")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_sheet_pair")


def _record(kind, fields, layer="0", handle="22"):
    marker = {
        "LINE": "Line",
        "LWPOLYLINE": "Polyline",
        "SOLID": "Trace",
        "POINT": "Point",
        "CIRCLE": "Circle",
    }[kind]
    return [
        (0, kind),
        (5, handle),
        (330, "1F"),
        (100, "AcDbEntity"),
        (8, layer),
        (100, "AcDb" + marker),
        *fields,
    ]


def _ascii(row):
    return [(k, str(v)) for k, v in row]


def _entity(kind="LINE", layer="0"):
    point = [(10, 1.0), (20, -2.0), (30, 0.0)]
    if kind == "CIRCLE":
        return _record(kind, [*point, (40, 1.2)])
    if kind == "POINT":
        return _record(kind, point)
    return _record(kind, [*point, (11, 3.0), (21, 4.0), (31, 0.0)], layer)


def _bulge():
    return _record(
        "LWPOLYLINE",
        [
            (90, 2),
            (70, 0),
            (10, 1.0),
            (20, 2.0),
            (42, math.nextafter(-1.0, 0)),
            (10, 3.0),
            (20, 4.0),
        ],
    )


def _cad_poly():
    item = _bulge()
    item[10] = (42, -1.0)
    item.insert(8, (43, 0.0))
    return item


def _one(api, row, native, block=True):
    return api._geometry_row(_ascii(row), native, block=block, conversions={})


def test_near_half_turn_has_one_explicit_zero_width_and_no_vertex_swap(api):
    (change,) = _one(api, _bulge(), _cad_poly())
    assert change == (10, math.nextafter(-1.0, 0).hex(), (-1.0).hex())


@pytest.mark.parametrize(
    "fault",
    [
        "absent",
        "extra",
        "negative",
        "width",
        "reverse",
        "steps",
        "near_zero",
        "sign",
        "copied",
        "flag",
        "vertex",
        "domain",
    ],
)
def test_zero_width_and_bulge_are_separate_physical_fields(api, fault):
    left, right = _bulge(), _cad_poly()
    match fault:
        case "absent":
            right.pop(8)
        case "extra":
            right.insert(8, (43, 0.0))
        case "negative":
            right[8] = (43, -0.0)
        case "width":
            right[8] = (43, 0.01)
        case "reverse":
            left[10], right[11] = right[11], left[10]
        case "steps":
            left[10] = (42, math.nextafter(left[10][1], 0))
        case "near_zero":
            left[10] = (42, 0.0)
            right[11] = (42, math.nextafter(0.0, 1))
        case "sign":
            right[11] = (42, 1.0)
        case "copied":
            right[12:] = right[9:11]
        case "flag":
            right[7] = (70, 1)
        case "vertex":
            right[9] = (10, math.nextafter(1.0, 0))
        case "domain":
            pass
    with pytest.raises(ValueError):
        _one(api, left, right, fault != "domain")


def test_same_block_coordinate_must_map_to_one_value(api):
    row = _entity()
    shifted = row.copy()
    shifted[6] = (10, math.nextafter(1.0, 0))
    conversions = {}
    for item in (shifted, shifted):
        changes = api._geometry_row(_ascii(row), item, block=True, conversions=conversions)
        assert [x[0] for x in changes] == [6]
    with pytest.raises(ValueError):
        api._geometry_row(_ascii(row), row, block=True, conversions=conversions)


@pytest.mark.parametrize("kind", ["LINE", "CIRCLE", "POINT"])
@pytest.mark.parametrize(
    "target",
    [
        "sign",
        "elevation",
        "owner",
        "layer",
        "role",
        "handle",
        "up",
        "two_steps",
        "extra",
        "infinite",
    ],
)
def test_one_step_is_never_general_geometric_tolerance(api, kind, target):
    original = _entity(kind)
    revised = original.copy()
    match target:
        case "sign":
            revised[8] = (30, -0.0)
        case "elevation":
            revised[8] = (30, math.nextafter(0.0, 1.0))
        case "owner":
            revised[2] = (330, "10")
        case "layer":
            revised[4] = (8, "NET")
        case "role":
            revised[5] = (100, "AcDbText")
        case "handle":
            revised[1] = (5, "FE")
        case "up":
            revised[6] = (10, math.nextafter(1.0, 2.0))
        case "two_steps":
            revised[6] = (10, math.nextafter(math.nextafter(1.0, 0), 0))
        case "extra":
            revised.append((10, 1.0))
        case "infinite":
            revised[6] = (10, math.inf)
    with pytest.raises(ValueError):
        _one(api, original, revised)


def test_solid_preserves_order_and_permitted_axis(api):
    row = _record(
        "SOLID",
        [
            (10, 1.0),
            (20, 2.0),
            (30, 0.0),
            (11, 3.0),
            (21, 4.0),
            (31, 0.0),
            (12, 5.0),
            (22, 6.0),
            (32, 0.0),
            (13, 7.0),
            (23, 8.0),
            (33, 0.0),
        ],
    )
    for index, (code, value) in enumerate(row[6:], 6):
        changed = row.copy()
        changed[index] = (code, math.nextafter(value, 0) if value else -0.0)
        if code in (10, 12, 20, 21):
            assert len(_one(api, row, changed)) == 1
        else:
            with pytest.raises(ValueError):
                _one(api, row, changed)
    changed = row.copy()
    changed[6], changed[9] = (10, 3.0), (11, 1.0)
    with pytest.raises(ValueError):
        _one(api, row, changed)


@pytest.mark.parametrize("block,layer", [(True, "WIRE"), (False, "WIRE"), (False, "0")])
def test_direct_or_wire_endpoint_rounding_is_out_of_scope(api, block, layer):
    original = _entity(layer=layer)
    changed = original.copy()
    changed[6] = (10, math.nextafter(1.0, 0))
    with pytest.raises(ValueError):
        _one(api, original, changed, block)


def _rows(api, ascii_stage):
    first = {"TABLES": [], "BLOCKS": [_entity("POINT")], "ENTITIES": []}
    other = deepcopy(first)
    moves = []
    for i in range(5):
        row = _entity(layer="WIRE")
        h = str(30 + i)
        row[1] = (5, h)
        staged = row.copy()
        if i < 4:
            side, axis = divmod(i, 2)
            points = ((1.0, -2.0, 0.0), (3.0, 4.0, 0.0))
            target = [list(x) for x in points]
            target[side][axis] += 0.4
            stage = 6 + 3 * side + axis
            staged[stage] = (row[stage][0], target[side][axis])
            moves.append(api.delta._Move(h, points, tuple(map(tuple, target)), side, axis))
        first["ENTITIES"].append(_ascii(row) if ascii_stage else row)
        other["ENTITIES"].append(_ascii(staged) if ascii_stage else staged)
    return first, other, moves


@pytest.mark.parametrize("ascii_stage", [True, False])
def test_changes_match_exact_xml_endpoints_in_both_directions(api, ascii_stage):
    a, b, moves = _rows(api, ascii_stage)
    api._changes(a, b, moves)
    api._changes(b, a, [m.reverse() for m in moves])


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "extra",
        "reorder",
        "copy",
        "wrong_side",
        "point",
        "stale",
        "duplicate",
        "truncate",
        "str",
        "negative_zero",
        "table",
    ],
)
def test_reject_unplanned_differences_even_when_all_four_wires_are_present(api, fault):
    a, b, moves = _rows(api, False)
    x, y = a["ENTITIES"], b["ENTITIES"]
    match fault:
        case "missing":
            y[0] = x[0]
        case "extra":
            y[-1][6] = (10, 1.1)
        case "reorder":
            y.reverse()
        case "copy":
            y[2] = y[1]
        case "wrong_side":
            moves[0] = replace(moves[0], side=1)
        case "point":
            b["BLOCKS"][0][6] = (10, 1.1)
        case "stale":
            moves[0] = moves[0].reverse()
        case "duplicate":
            moves[-1] = moves[0]
        case "truncate":
            y.pop()
        case "str":
            y[1][7] = (20, str(y[1][7][1]))
        case "negative_zero":
            y[-1][8] = (30, -0.0)
        case "table":
            b["TABLES"].append([(0, "ENDTAB")])
    with pytest.raises((ValueError, KeyError)):
        api._changes(a, b, moves)


def test_unknown_source_does_not_disclose_a_record_or_authorize_writes(api):
    with pytest.raises(ValueError, match="^unverified six-terminal sheet pair$") as caught:
        api.inspect(b"PRIVATE", b"BOARD", None, None, a=None, b=None, font=b"", font_sha256="")
    assert caught.value.__suppress_context__
