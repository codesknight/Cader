"""Synthetic tag controls for the measured DXFOUT profiles. No project files."""

import importlib
from copy import deepcopy
from hashlib import sha256
from math import nextafter
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def api():
    pytest.importorskip("ezdxf")
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
        yield importlib.import_module("eagle_sheet_reexport")


def _header(seed, unique, step, timer):
    row = [(0, "SECTION"), (2, "HEADER")]
    for i in range(279):
        row.extend([(9, f"$EXAMPLE{i}"), (70, 0)])
    utc = 2461404 * 86400 + 3600 + step
    for at, key, k, v in [
        (2, "ACADVER", 1, "AC1032"),
        (250, "TDUPDATE", 40, (utc + 28800) / 86400),
        (252, "TDUUPDATE", 40, utc / 86400),
        (254, "TDINDWG", 40, timer / 86400),
        (256, "TDUSRTIMER", 40, timer / 86400),
        (276, "HANDSEED", 5, f"{seed:X}"),
        (466, "FINGERPRINTGUID", 2, "{00000000-0000-4000-8000-00000000000" + str(unique) + "}"),
        (468, "VERSIONGUID", 2, "{00000001-0000-D000-8000-00000000000" + str(step) + "}"),
    ]:
        row[at : at + 2] = [(9, "$" + key), (k, v)]
    return row


def _objects(api, seed, unique):
    from ezdxf.lldxf import types

    def h(index):
        tail = {16: seed - 1, 79: seed - 3, 80: seed - 2}
        return f"{tail.get(index, 100 + index):X}"

    def tags(codes):
        return [
            (k, 0.0 if k in types.DOUBLE else 0 if k in types.INT16 | types.INT32 else "")
            for k in codes
        ]

    def dictionary(i, parent):
        return [(0, "DICTIONARY"), (5, h(i)), (330, parent), (100, "AcDbDictionary")]

    rows = [
        [(0, "XRECORD"), (5, h(i)), (330, h(0)), (100, "AcDbXrecord"), (280, 1), (40, 0.0)]
        for i in range(81)
    ]
    rows[0] = dictionary(0, "0") + [(281, 1)]
    for i in range(1, 18):
        key, target = {
            13: ("ACAD_TABLESTYLE", 14),
            15: ("ACDB_RECOMPOSE_DATA", 16),
            17: ("EZDXF_META", 18),
        }.get(i, (f"OTHER_{i}", i + 20))
        rows[0].extend([(3, key), (350, h(target))])
    rows[14] = dictionary(14, h(0)) + [(281, 1), (3, "Standard"), (350, h(47))]
    rows[16] = [
        (0, "XRECORD"),
        (5, h(16)),
        (102, "{ACAD_REACTORS"),
        (330, h(0)),
        (102, "}"),
        (330, h(0)),
        (100, "AcDbXrecord"),
        (280, 1),
        (90, 1),
        (330, h(47)),
    ]
    rows[18] = dictionary(18, h(0)) + [
        (280, 1),
        (281, 1),
        (3, "CREATED_BY_EZDXF"),
        (360, h(77)),
        (3, "WRITTEN_BY_EZDXF"),
        (360, h(78)),
    ]
    for i in (77, 78):
        stamp = f"1.4.4 @ 2026-01-01T00:00:0{unique}.0000{i}+00:00"
        rows[i] = [
            (0, "DICTIONARYVAR"),
            (5, h(i)),
            (330, h(18)),
            (100, "DictionaryVariables"),
            (280, 0),
            (1, stamp),
        ]
    rows[47] = [
        (0, "TABLESTYLE"),
        (5, h(47)),
        (102, "{ACAD_XDICTIONARY"),
        (360, h(79)),
        (102, "}"),
        (102, "{ACAD_REACTORS"),
        (330, h(14)),
        (102, "}"),
        (330, h(14)),
        (100, "AcDbTableStyle"),
        (280, 0),
        (3, "Standard"),
        *tags((70, 71, 40, 41, 280, 281) + api._STYLE * 3),
    ]
    rows[79] = dictionary(79, h(47)) + [
        (280, 1),
        (281, 1),
        (3, "ACAD_ROUNDTRIP_2008_TABLESTYLE_CELLSTYLEMAP"),
        (360, h(80)),
    ]
    rows[80] = [
        (0, "CELLSTYLEMAP"),
        (5, h(80)),
        (102, "{ACAD_REACTORS"),
        (330, h(79)),
        (102, "}"),
        (330, h(79)),
        (100, "AcDbCellStyleMap"),
        (90, 3),
    ]
    for name in ("_TITLE", "_HEADER", "_DATA"):
        part = tags(api._CELL)
        part[0] = (300, "CELLSTYLE")
        part[-2:] = [(300, name), (309, "CELLSTYLE_END")]
        for j, (k, _) in enumerate(part):
            if k == 340:
                part[j] = (340, "1" if j == 19 else "0")
        rows[80].extend(part)
    return rows


def _lines(repaired):
    a = 0.0 if repaired else 0.4
    b = 0.0 if repaired else 0.254
    c = 0.0 if repaired else -0.4
    d = 0.0 if repaired else -0.254
    for i, (x, y, u, v) in enumerate(
        [(a, 0, 1, 0), (-1, 0, c, 0), (0, b, 0, 1), (0, -1, 0, d)] + [(2, 0, 3, 0)] * 321
    ):
        yield [
            (0, "LINE"),
            (5, f"{512 + i:X}"),
            (330, "2"),
            (100, "AcDbEntity"),
            (8, "WIRE"),
            (100, "AcDbLine"),
            (10, x),
            (20, y),
            (30, 0.0),
            (11, u),
            (21, v),
            (31, 0.0),
        ]


def _sample(api, stage):
    step = {"damaged": 1, "clean": 2, "fixed": 3, "undo": 4, "repeat": 1}[stage]
    seed = 4096 + {"fixed": 11, "undo": 22}.get(stage, 0)
    unique = 2 if stage == "clean" else 1
    tables = [
        [(0, "STYLE"), (5, "1"), (2, "Standard")],
        [(0, "BLOCK_RECORD"), (5, "2"), (2, "*Model_Space")],
    ]
    rows = [_header(seed, unique, step, step if stage != "repeat" else 5), [(0, "ENDSEC")]]
    for section, items in [
        ("CLASSES", [[(0, "CLASS"), (1, "Example")]]),
        ("TABLES", tables),
        ("BLOCKS", []),
        ("ENTITIES", list(_lines(stage in ("clean", "fixed")))),
        ("OBJECTS", _objects(api, seed, unique)),
    ]:
        rows.extend([[(0, "SECTION"), (2, section)], *items, [(0, "ENDSEC")]])
    return [
        *rows,
        [(0, "SECTION"), (2, "ACDSDATA"), (70, 2), (71, 8)],
        [(0, "ENDSEC")],
        [(0, "EOF")],
    ]


@pytest.fixture(scope="module")
def cases(api):
    return {name: _sample(api, name) for name in ("damaged", "clean", "fixed", "undo", "repeat")}


def _pack(rows):
    from ezdxf.lldxf import types

    from cader_mcp.native_snapshot_bytes import _encoded

    return b"AutoCAD Binary DXF\r\n\x1a\0" + b"".join(_encoded(r, types) for r in rows)


def _compare(api, ref, actual, mode):
    a, b = _pack(ref), _pack(actual)
    x, y = sha256(a).hexdigest(), sha256(b).hexdigest()
    if mode == "lineage":
        return api.check_lineage(a, b, damaged_sha256=x, fixed_sha256=y)
    return api.inspect(a, b, reference_sha256=x, actual_sha256=y, mode=mode)


@pytest.mark.parametrize(
    ("src", "dst", "mode", "shift"),
    [
        ("damaged", "repeat", "repeat", 0),
        ("clean", "fixed", "fixed", 11),
        ("damaged", "undo", "undo", 22),
        ("damaged", "fixed", "lineage", 11),
    ],
)
def test_directions(api, cases, src, dst, mode, shift):
    result = _compare(api, cases[src], cases[dst], mode)
    if mode == "lineage":
        assert result.pop("changed_endpoints") == 4
    assert result == {
        "mode": mode,
        "changed_timers": 2,
        "seed_shift": shift,
        "changed_identities": 3 if shift else 0,
        "changed_pointers": 5 if shift else 0,
        "changed_guids": 2 if mode == "fixed" else int(bool(shift)),
        "changed_variables": 2 if mode == "fixed" else 0,
        "changed_timestamps": 2 if shift else 0,
        "review_only": True,
        "complete_database": False,
        "engineering_verified": False,
        "write_authorized": False,
    }
    if shift:
        with pytest.raises(ValueError):
            _compare(api, cases[dst], cases[src], mode)


def test_raw_bindings(api, cases):
    data = _pack(cases["damaged"])
    digest = sha256(data).hexdigest()
    assert _compare(api, cases["damaged"], cases["damaged"], "repeat")["changed_timers"] == 0
    for changed, expected, mode in [
        (data, "0" * 64, "repeat"),
        (data, None, "lineage"),
        (data[:-6], None, "repeat"),
        (data + b"\0", None, "repeat"),
        (bytearray(data), None, "repeat"),
    ]:
        with pytest.raises(ValueError, match="^unverified sheet re-export$"):
            api.inspect(
                data,
                changed,
                reference_sha256=digest,
                actual_sha256=expected or sha256(changed).hexdigest(),
                mode=mode,
            )


@pytest.mark.parametrize(
    "case",
    [
        "timer_half",
        "timer_negative",
        "timer_signed",
        "timer_fraction",
        "timezone",
        "timestamp",
        "timer_name",
        "seed",
        "fp",
        "version",
        "duplicate",
        "guid_slot",
        "same_fp",
        "swap",
        "stale",
    ],
)
def test_headers(api, cases, case):
    left = cases["clean"]
    right = deepcopy(cases["fixed"])
    row = right[0]
    if case == "timer_half":
        row[255] = (40, 0.0)
    elif case in ("timer_negative", "timer_signed", "timer_fraction"):
        row[255] = row[257] = (
            40,
            {"timer_negative": -1.0, "timer_signed": -0.0, "timer_fraction": 1e-14}[case],
        )
    elif case == "timezone":
        row[251] = row[253]
    elif case == "timestamp":
        row[251] = (40, nextafter(row[251][1], 0))
    elif case == "timer_name":
        row[254] = (9, "$REMOVED")
    elif case == "seed":
        row[277] = (5, "100A")
    elif case == "fp":
        row[467] = (2, "not a GUID")
    elif case == "version":
        row[469] = left[0][469]
    elif case == "duplicate":
        row[14] = (9, "$tdindwg")
    elif case == "guid_slot":
        row[467] = (2, row[467][1].replace("4000", "1000"))
    elif case == "same_fp":
        row[467] = left[0][467]
    elif case == "swap":
        row[467], row[469] = row[469], row[467]
    else:
        row[251:254] = left[0][251:254]
    with pytest.raises(ValueError, match="^unverified sheet re-export$"):
        _compare(api, left, right, "fixed")


def _objects_of(rows):
    offset = rows.index([(0, "SECTION"), (2, "OBJECTS")]) + 1
    return rows[offset : offset + 81]


@pytest.mark.parametrize(
    ("row", "slot"),
    [
        (0, 34),
        (16, 1),
        (47, 3),
        (79, 1),
        (79, 7),
        (80, 1),
        (80, 3),
        (80, 5),
    ],
)
def test_each_definition_and_incoming_pointer(api, cases, row, slot):
    changed = deepcopy(cases["fixed"])
    member = _objects_of(changed)[row]
    old = _objects_of(cases["clean"])[row]
    assert member[slot] != old[slot]
    member[slot] = old[slot]
    with pytest.raises(ValueError, match="^unverified sheet re-export$"):
        _compare(api, cases["clean"], changed, "fixed")


@pytest.mark.parametrize(
    "case",
    [
        "root_alias",
        "extra_reference",
        "same_type",
        "style_owner",
        "reactor",
        "variable_owner",
        "var_swap",
        "role_swap",
        "owner_only",
        "meta_name",
        "title",
        "style_pointer",
        "cell_count",
        "omitted",
        "duplicate",
        "extra",
        "placement",
        "opaque",
        "other_timer",
        "class",
        "stable_flip",
    ],
)
def test_adjacency_roles_and_preserved_records(api, cases, case):
    data = deepcopy(cases["fixed"])
    obj = _objects_of(data)
    root, table, xrec, meta, style, var, dictionary, cells = (
        obj[i] for i in (0, 14, 16, 18, 47, 77, 79, 80)
    )
    if case == "root_alias":
        root[34] = root[6]
    elif case == "extra_reference":
        obj[2].append((330, xrec[1][1]))
    elif case == "same_type":
        root[6], root[34] = root[34], root[6]
    elif case == "style_owner":
        style[6] = (330, root[1][1])
    elif case == "reactor":
        cells[3] = (330, style[1][1])
    elif case == "variable_owner":
        var[2] = (330, table[1][1])
    elif case == "var_swap":
        meta[7], meta[9] = meta[9], meta[7]
    elif case == "role_swap":
        cells[111], cells[216] = cells[216], cells[111]
    elif case == "owner_only":
        dictionary[2] = (330, root[1][1])
    elif case == "meta_name":
        meta[6] = (3, "OTHER_MARKER")
    elif case == "title":
        table[5] = (3, "OTHER")
    elif case == "style_pointer":
        cells[27] = (340, "2")
    elif case == "cell_count":
        cells[7] = (90, 2)
    elif case == "omitted":
        cells.pop(20)
    elif case == "duplicate":
        cells.insert(27, cells[27])
    elif case == "extra":
        style.append((40, 0.0))
    elif case == "placement":
        cells[27], cells[28] = cells[28], cells[27]
    elif case == "opaque":
        cells[26] = (62, 5)
    elif case == "other_timer":
        obj[1][-1] = (40, 1 / 86400)
    elif case == "class":
        data[3][1] = (1, "Different")
    else:
        obj[1][-1] = (40, -0.0)
    # Even equal-record re-exports must keep the three names and all eight bindings.
    if case not in {"opaque", "other_timer", "class", "stable_flip"}:
        with pytest.raises(ValueError):
            _compare(api, data, data, "repeat")
    with pytest.raises(ValueError):
        _compare(api, cases["clean"], data, "fixed")


@pytest.mark.parametrize(
    "case", ["version", "calendar", "offset", "inverted", "unchanged", "lineage"]
)
def test_datetime_values_are_bound_to_the_two_dictionary_roles(api, cases, case):
    data = deepcopy(cases["fixed"])
    obj = _objects_of(data)
    created = obj[77]
    if case == "version":
        created[-1] = (1, created[-1][1].replace("1.4.4", "1.4.5"))
    elif case == "calendar":
        created[-1] = (1, created[-1][1].replace("2026-01-01", "2026-02-30"))
    elif case == "offset":
        created[-1] = (1, created[-1][1].replace("+00:00", "+08:00"))
    elif case == "inverted":
        created[-1], obj[78][-1] = obj[78][-1], created[-1]
    elif case == "unchanged":
        obj[78][-1] = _objects_of(cases["clean"])[78][-1]
    else:
        created[-1] = (1, created[-1][1].replace("000077", "000075"))
        with pytest.raises(ValueError):
            _compare(api, cases["damaged"], data, "lineage")
        return
    with pytest.raises(ValueError):
        _compare(api, cases["clean"], data, "fixed")


@pytest.mark.parametrize(
    "case", ["stale", "shift", "line_order", "extra_tip", "wrong_side", "metadata", "class", "zero"]
)
def test_lineage_checks_the_full_change(api, cases, case):
    src = deepcopy(cases["damaged"])
    dst = deepcopy(cases["fixed"])
    old = [r for r in src if r[0][1] == "LINE"]
    new = [r for r in dst if r[0][1] == "LINE"]
    if case == "stale":
        old[0][6] = (10, nextafter(0.4, 1.0))
    elif case == "shift":
        new[0][6] = (10, 1e-12)
    elif case == "line_order":
        new[0][1], new[1][1] = new[1][1], new[0][1]
    elif case == "extra_tip":
        new[-1][6] = (10, 1.9)
    elif case == "wrong_side":
        new[2][7], new[2][10] = (20, 0.254), (21, 0.0)
    elif case == "metadata":
        dst[0][467] = cases["clean"][0][467]
    elif case == "class":
        new[0][5] = (100, "AcDbPoint")
    else:
        new[2][6] = (10, -0.0)
    with pytest.raises(ValueError, match="^unverified sheet lineage$"):
        _compare(api, src, dst, "lineage")
