"""Synthetic binary controls for read-only layer roles and prefix ambiguity."""

import hashlib
import struct

import pytest
from test_native_dimstyle import REFUSED, SCOPE, _entity, _row, _snapshot, _table

from cader_mcp import native_layer_roles as roles


def _binary(rows):
    data = bytearray(b"AutoCAD Binary DXF\r\n\x1a\x00")
    for row in rows:
        for code, value in row:
            data.extend(struct.pack("<H", code))
            if code in (62, 66, 70, 71, 280, 281, 370, 1070):
                data.extend(struct.pack("<h", value))
            elif code in (90, 1071):
                data.extend(struct.pack("<i", value))
            elif code == 290:
                data.extend(struct.pack("<B", value))
            elif code in (10, 20, 30, 11, 21, 31, 40, 41, 42, 43, 50):
                data.extend(struct.pack("<d", value))
            else:
                data.extend(value.encode("ascii") + b"\x00")
    return bytes(data)


def _read(rows):
    pytest.importorskip("ezdxf")
    data = _binary(rows)
    return roles.inspect(data, sha256=hashlib.sha256(data).hexdigest())


def _owned(kind, key, parent, *payload):
    return [
        (0, kind),
        (5, key),
        (102, "{ACAD_REACTORS"),
        (330, parent),
        (102, "}"),
        (330, parent),
        *payload,
    ]


def _objects():
    d = (100, "AcDbDictionary")
    x = (100, "AcDbXrecord")
    return [
        [
            (0, "DICTIONARY"),
            (5, "800"),
            (330, "0"),
            d,
            (281, 1),
            (3, "ACAD_PLOTSTYLENAME"),
            (350, "801"),
            (3, "ACAD_MATERIAL"),
            (350, "802"),
        ],
        _owned(
            "ACDBDICTIONARYWDFLT",
            "801",
            "800",
            d,
            (281, 1),
            (3, "Normal"),
            (350, "803"),
            (100, "AcDbDictionaryWithDefault"),
            (340, "803"),
        ),
        _owned("DICTIONARY", "802", "800", d, (281, 1), (3, "PrivateMaterial"), (350, "804")),
        _owned("ACDBPLACEHOLDER", "803", "801"),
        _owned("MATERIAL", "804", "802", (100, "AcDbMaterial"), (1, "PrivateMaterial")),
        [
            (0, "DICTIONARY"),
            (5, "510"),
            (330, "1"),
            d,
            (280, 1),
            (281, 1),
            (3, "Header"),
            (360, "512"),
        ],
        _owned("DICTIONARY", "512", "510", d, (280, 1), (281, 1)),
        [
            (0, "DICTIONARY"),
            (5, "511"),
            (330, "12"),
            d,
            (280, 1),
            (281, 1),
            (3, "First"),
            (360, "513"),
            (3, "Second"),
            (360, "514"),
        ],
        _owned("XRECORD", "513", "511", x, (280, 1), (290, 1)),
        _owned("XRECORD", "514", "511", x, (280, 1), (1, "A"), (2, "B"), (3, "C")),
    ]


def _fixture(*, interrupted=True):
    rows = _snapshot(incomplete=interrupted)
    symbol = (100, "AcDbSymbolTableRecord")
    types = _table(
        "LTYPE",
        "6",
        [
            [
                (0, "LTYPE"),
                (5, key),
                (330, "6"),
                symbol,
                (100, "AcDbLinetypeTableRecord"),
                (2, name),
                (70, 0),
            ]
            for key, name in zip(
                ("61", "62", "63"), ("ByBlock", "ByLayer", "Continuous"), strict=True
            )
        ],
    )
    types[0][-1] = (70, 1)
    apps = _table(
        "APPID",
        "7",
        [
            [
                (0, "APPID"),
                (5, key),
                (330, "7"),
                symbol,
                (100, "AcDbRegAppTableRecord"),
                (2, name),
                (70, 0),
            ]
            for key, name in (("71", "Test"), ("72", "Echo"), ("73", "Plain"))
        ],
    )
    i = rows.index(_row(rows, "TABLE", "DIMSTYLE"))
    rows[i:i] = apps
    head = _row(rows, "TABLE", "LAYER")
    head[-1] = (70, 2)
    head[3:3] = [(102, "{ACAD_XDICTIONARY"), (360, "510"), (102, "}")]
    rows[rows.index(head) : rows.index(head)] = types
    layer = _row(rows, "LAYER")
    props = [(70, 0), (62, 7), (6, "Continuous"), (370, 18), (390, "803"), (347, "804"), (348, "0")]
    layer.extend([*props, (1001, "Plain"), (1071, 2)])
    other = [
        (0, "LAYER"),
        (5, "12"),
        (102, "{ACAD_XDICTIONARY"),
        (360, "511"),
        (102, "}"),
        (330, "1"),
        symbol,
        (100, "AcDbLayerTableRecord"),
        (2, "PrivateLayer"),
        *props,
    ]
    if interrupted:
        other.extend(
            [
                (1001, "Echo"),
                (1000, "First"),
                (1070, 2),
                (1070, 3),
                (1000, "Last"),
                (1071, 18),
                (1071, 29),
                (1005, "803"),
                (1000, "End"),
            ]
        )
    rows.insert(rows.index(layer) + 1, other)

    first = _row(rows, "INSERT")
    first.append((30, 0))
    for target, key in (("D", "103"), ("D", "104"), ("E", "102")):
        record = _row(rows, "BLOCK_RECORD", target)
        name = dict(record)[2]
        if (102, "{BLKREFS") in record:
            record.insert(record.index((102, "}")), (331, key))
        else:
            record[-3:-3] = [(102, "{BLKREFS"), (331, key), (102, "}")]
        nested = key == "104"
        item = _entity(
            "INSERT",
            key,
            "E" if nested else "A",
            "AcDbBlockReference",
            (2, name),
            (10, 5),
            (20, 6),
            (30, 0),
        )
        i = rows.index(_row(rows, "ENDBLK", "E3")) if nested else rows.index(first)
        rows.insert(i, item)
    if not interrupted:
        rows[-2:-2] = _objects()
    return rows


@pytest.mark.parametrize("interrupted", [True, False])
def test_aggregates_only_no_link_inference(interrupted):
    result = _read(_fixture(interrupted=interrupted))
    expected = {
        **SCOPE,
        "status": "counted",
        "scope": "layer_roles",
        "incomplete": interrupted,
        "layers": 2,
        "plotstyle_values": 1,
        "material_values": 1,
        "layer_extension_dicts": 1,
        "layer_1005": int(interrupted),
        "layer_1005_apps": int(interrupted),
        "unresolved_layer_values": 3 if interrupted else 0,
        "owner_layer_groups": 1,
        "owner_layer_ambiguous": 1,
    }
    if interrupted:
        # Three peers (two + one) and one excluded nested reference to the first definition.
        expected.update(prefix_peers=3, peer_targets=2, peer_pairs=3, different_target_pairs=2)
    else:
        expected["layer_xrecords"] = 2
    assert result == expected


def test_binding_and_limits_before_optional_decoder(monkeypatch):
    def unexpected(_):
        pytest.fail("decoder invoked")

    monkeypatch.setattr(roles.base.raw, "_rows", unexpected)
    data = _binary(_fixture())
    digest = hashlib.sha256(data).hexdigest()
    for bad in (None, "0" * 64, digest.upper(), digest.encode()):
        assert roles.inspect(data, sha256=bad) == REFUSED
    for wrong in (None, "drawing.dxf", data + b" ", data[:-1], bytearray(data), memoryview(data)):
        assert roles.inspect(wrong, sha256=digest) == REFUSED
    monkeypatch.setattr(roles.base, "_LIMIT", len(data) - 1)
    assert roles.inspect(data, sha256=digest) == REFUSED


def test_missing_decoder_is_redacted(monkeypatch):
    def missing(_):
        raise ImportError("private file names")

    monkeypatch.setattr(roles.base.raw, "_rows", missing)
    data = _binary(_fixture())
    assert roles.inspect(data, sha256=hashlib.sha256(data).hexdigest()) == REFUSED


def test_prefix_and_owner_group_have_different_denominators():
    rows = _fixture()
    item = _row(rows, "INSERT", "102")
    item.insert(5, (62, 1))
    result = _read(rows)
    assert result["owner_layer_ambiguous"] == 1
    assert result["prefix_peers"] == 2 and result["peer_targets"] == 1
    assert result["peer_pairs"] == 1 and result["different_target_pairs"] == 0
    assert not result["target_block_verified"]
    item[4] = (8, "PrivateLayer")
    other = _read(rows)
    assert other["owner_layer_groups"] == 2 and other["owner_layer_ambiguous"] == 0
    rows[-1][4] = (8, "PrivateLayer")
    none = _read(rows)
    assert none["prefix_peers"] == none["peer_pairs"] == none["peer_targets"] == 0
    assert not none["target_block_verified"]


def test_second_echo_shape_and_distinct_plot_values():
    rows = _fixture()
    layer = _row(rows, "LAYER", "12")
    layer.insert(layer.index((1071, 18)), (1070, 3))
    layer.extend([(1001, "Plain"), (1071, 7)])
    for c in (390, 1005):
        layer[layer.index((c, "803"))] = (c, "805")
    result = _read(rows)
    assert result["layer_1005"] == result["layer_1005_apps"] == 1
    assert result["plotstyle_values"] == 2 and result["unresolved_layer_values"] == 4


def test_attribute_sequence_is_bound_but_its_xdata_is_not_layer_evidence():
    rows = _fixture(interrupted=False)
    item = _row(rows, "INSERT", "102")
    item.insert(6, (66, 1))
    item.extend([(1001, "Test"), (1002, "{"), (1005, "102"), (1002, "}")])
    attr = _entity("ATTRIB", "201", "102", "AcDbText", (100, "AcDbAttribute"))
    end = [(0, "SEQEND"), (5, "202"), (330, "102"), (100, "AcDbEntity"), (8, "0")]
    i = rows.index(item) + 1
    rows[i:i] = [attr, end]
    assert _read(rows)["layer_1005"] == 0
    for child in (attr, end):
        child[2] = (330, "100")
        assert _read(rows) == REFUSED
        child[2] = (330, "102")
    rows.remove(end)
    assert _read(rows) == REFUSED


def test_owned_material_extension_is_separate_from_layer_dictionary():
    rows = _fixture(interrupted=False)
    mat = _row(rows, "MATERIAL")
    mat[2:2] = [(102, "{ACAD_XDICTIONARY"), (360, "515"), (102, "}")]
    ext = _row(rows, "DICTIONARY", "510").copy()
    ext[1:3] = [(5, "515"), (330, "804")]
    ext[-1] = (360, "516")
    rows[-2:-2] = [ext, _owned("XRECORD", "516", "515", (100, "AcDbXrecord"), (280, 1))]
    assert _read(rows)["layer_extension_dicts"] == 1
    ext[2] = (330, "12")
    assert _read(rows) == REFUSED


@pytest.mark.parametrize(
    ("kind", "key", "old", "changed"),
    [
        ("TABLE", "LAYER", (70, 2), (70, 1)),
        ("TABLE", "LAYER", (360, "510"), (360, "511")),
        ("TABLE", "LAYER", (102, "{ACAD_XDICTIONARY"), (102, "{ACAD_REACTORS")),
        ("TABLE", "APPID", (330, "0"), (330, "12")),
        ("TABLE", "LTYPE", (70, 1), (70, 3)),
        ("APPID", "72", (2, "Echo"), (2, "echo")),
        ("APPID", "72", (2, "Echo"), (2, "Plain")),
        ("APPID", "72", (330, "7"), (330, "1")),
        ("APPID", "72", (100, "AcDbRegAppTableRecord"), (100, "AcDbLayerTableRecord")),
        ("LAYER", "12", (330, "1"), (330, "7")),
        ("LAYER", "12", (2, "PrivateLayer"), (2, "0")),
        ("LAYER", "12", (6, "Continuous"), (6, "Unknown")),
        ("LAYER", "12", (100, "AcDbLayerTableRecord"), (100, "AcDbRegAppTableRecord")),
        ("LAYER", "12", (102, "{ACAD_XDICTIONARY"), (102, "{ACAD_REACTORS")),
        ("LAYER", "12", (360, "511"), (360, "804")),
        ("LAYER", "12", (360, "511"), (360, "D")),
        ("LAYER", "12", (360, "511"), (360, "101")),
        ("LAYER", "12", (347, "804"), (347, "D")),
        ("LAYER", "12", (347, "804"), (347, "803")),
        ("LAYER", "12", (347, "804"), (347, "0")),
        ("LAYER", "12", (347, "804"), (347, "0F")),
        ("LAYER", "12", (347, "804"), (347, "ff")),
        ("LAYER", "12", (347, "804"), (347, "500")),
        ("LAYER", "12", (348, "0"), (348, "D")),
        ("LAYER", "12", (390, "803"), (390, "805")),
        ("LAYER", "12", (370, 18), (370, 20)),
        ("LAYER", "12", (1071, 18), (1071, 29)),
        ("LAYER", "12", (1005, "803"), (1005, "101")),
        ("LAYER", "12", (1005, "803"), (1005, "804")),
        ("LAYER", "12", (1005, "803"), (1005, "D")),
        ("LAYER", "12", (1005, "803"), (1005, "805")),
        ("LAYER", "12", (1001, "Echo"), (1001, "Unknown")),
        ("LAYER", "12", (1001, "Echo"), (1001, "Plain")),
        ("LAYER", "12", (1001, "Echo"), (1001, "Test")),
        ("BLOCK_RECORD", "E", (331, "102"), (331, "101")),
        ("BLOCK_RECORD", "E", (331, "102"), (331, "100")),
        ("BLOCK_RECORD", "E", (331, "102"), (331, "803")),
        ("BLOCK_RECORD", "E", (102, "{BLKREFS"), (102, "{ACAD_REACTORS")),
        ("INSERT", "104", (330, "E"), (330, "A")),
        ("INSERT", "103", (8, "0"), (8, "Missing")),
        ("INSERT", "102", (2, "PrivateOther"), (2, "PrivateShared")),
        ("INSERT", "102", (30, 0), (30, float("nan"))),
        ("INSERT", "102", (30, 0), (20, 0)),
        ("INSERT", "101", (8, "0"), (8, "Missing")),
        ("INSERT", "101", (5, "101"), (5, "AA")),
        ("INSERT", "101", (330, "A"), (330, "B")),
        ("INSERT", "101", (330, "A"), (330, "E")),
        ("INSERT", "101", (5, "101"), (5, "103")),
        ("INSERT", "101", (100, "AcDbEntity"), (100, "AcDbLine")),
    ],
)
def test_prefix_and_layer_mutations_rejected_with_current_digest(kind, key, old, changed):
    rows = _fixture()
    row = _row(rows, kind, key)
    row[row.index(old)] = changed
    assert _read(rows) == REFUSED


@pytest.mark.parametrize(
    "change",
    [
        "extra_prefix",
        "extra_tail",
        "unexpected_entity",
        "reg_duplicate",
        "alias_app",
        "double_match",
        "hidden_in_header",
        "missing_group",
        "missing_dictionary",
        "layer_alias",
        "spoof_reactor",
        "no_matched_position",
        "zero_scale",
        "orphan_attr",
        "unexpected_target",
        "wrong_suffix",
        "truncated",
        "dangling_66",
        "late_layer",
        "reversed",
    ],
)
def test_refuse_structural_ambiguity(change):
    rows = _fixture()
    layer = _row(rows, "LAYER", "12")
    insert = _row(rows, "INSERT", "102")
    if change == "extra_prefix":
        rows[-1].insert(5, (62, 1))
    elif change == "extra_tail":
        rows[-1].append((2, "PrivateOther"))
    elif change == "unexpected_entity":
        rows[-1][0] = (0, "LINE")
    elif change == "reg_duplicate":
        layer.extend([(1001, "Echo"), (1071, 1)])
    elif change == "alias_app":
        _row(rows, "DIMSTYLE").extend([(1001, "Echo"), (1070, 1)])
    elif change == "double_match":
        layer.append((1005, "803"))
    elif change == "hidden_in_header":
        rows[0].extend([(9, "$TEST"), (390, "803")])
    elif change == "missing_group":
        layer.remove((1071, 29))
    elif change == "missing_dictionary":
        del layer[2:5]
    elif change == "layer_alias":
        _row(rows, "LAYER", "11")[2:2] = layer[2:5]
    elif change == "spoof_reactor":
        insert[2:2] = [(102, "{ACAD_REACTORS"), (330, "D"), (102, "}")]
    elif change == "no_matched_position":
        layer[-4], layer[-3] = layer[-3], layer[-4]
    elif change == "zero_scale":
        insert.append((42, 0))
    elif change == "orphan_attr":
        rows.insert(-1, _entity("ATTRIB", "201", "102", "AcDbText"))
    elif change == "unexpected_target":
        _row(rows, "DIMSTYLE").extend([(1001, "Plain"), (1005, "101")])
    elif change == "wrong_suffix":
        insert.extend([(1001, "Plain"), (1002, "{"), (1005, "100"), (1002, "}")])
    elif change == "truncated":
        rows[-1].pop()
    elif change == "dangling_66":
        insert.insert(6, (66, 1))
    elif change == "late_layer":
        insert.append((8, "0"))
    else:
        insert[5], insert[6] = insert[6], insert[5]
    assert _read(rows) == REFUSED


@pytest.mark.parametrize(
    ("kind", "key", "old", "changed"),
    [
        ("DICTIONARY", "800", (330, "0"), (330, "A")),
        ("DICTIONARY", "800", (350, "801"), (350, "802")),
        ("DICTIONARY", "800", (3, "ACAD_MATERIAL"), (3, "ACAD_PLOTSTYLENAME")),
        ("ACDBPLACEHOLDER", "803", (330, "801"), (330, "802")),
        ("ACDBPLACEHOLDER", "803", (0, "ACDBPLACEHOLDER"), (0, "MATERIAL")),
        ("ACDBDICTIONARYWDFLT", "801", (340, "803"), (340, "D")),
        ("ACDBDICTIONARYWDFLT", "801", (350, "803"), (350, "D")),
        ("ACDBDICTIONARYWDFLT", "801", (330, "800"), (330, "802")),
        ("DICTIONARY", "802", (350, "804"), (360, "804")),
        ("DICTIONARY", "512", (330, "510"), (330, "511")),
        ("DICTIONARY", "510", (360, "512"), (360, "802")),
        ("MATERIAL", "804", (100, "AcDbMaterial"), (100, "AcDbDictionary")),
        ("MATERIAL", "804", (102, "{ACAD_REACTORS"), (102, "{ACAD_XDICTIONARY")),
        ("DICTIONARY", "511", (330, "12"), (330, "11")),
        ("DICTIONARY", "511", (360, "513"), (360, "514")),
        ("DICTIONARY", "511", (360, "513"), (360, "D")),
        ("DICTIONARY", "511", (360, "513"), (350, "513")),
        ("DICTIONARY", "511", (3, "Second"), (3, "FIRST")),
        ("XRECORD", "513", (330, "511"), (330, "510")),
        ("XRECORD", "514", (2, "B"), (331, "C")),
        ("XRECORD", "514", (2, "B"), (330, "511")),
        ("XRECORD", "514", (100, "AcDbXrecord"), (100, "AcDbLine")),
    ],
)
def test_full_snapshot_requires_role_chains(kind, key, old, changed):
    rows = _fixture(interrupted=False)
    row = _row(rows, kind, key)
    row[row.index(old)] = changed
    assert _read(rows) == REFUSED


@pytest.mark.parametrize("change", ["swapped", "extra_parent", "owner", "xrecord", "drop"])
def test_full_snapshot_excludes_object_aliases(change):
    rows = _fixture(interrupted=False)
    if change == "swapped":
        r = _row(rows, "DICTIONARY", "800")
        r[-1], r[-3] = r[-3], r[-1]
    elif change == "extra_parent":
        _row(rows, "DICTIONARY", "512").extend([(3, "Duplicate"), (350, "803")])
    elif change == "owner":
        _row(rows, "XRECORD", "513")[5] = (330, "12")
    elif change == "xrecord":
        _row(rows, "XRECORD", "513").extend([(1001, "Test"), (1005, "D")])
    else:
        rows.remove(_row(rows, "MATERIAL"))
    assert _read(rows) == REFUSED


@pytest.mark.parametrize(
    ("kind", "extra"),
    [
        ("LINE", [(105, "803")]),
        ("LINE", [(1001, "echo"), (1071, 1)]),
        ("LINE", [(1001, "Test"), (1005, "511")]),
        ("SECTION", [(9, "$HANDSEED"), (5, "804")]),
        ("DIMSTYLE", [(5, "803")]),
    ],
)
def test_pointer_aliases_outside_layer_rows_do_not_count(kind, extra):
    rows = _fixture()
    _row(rows, kind).extend(extra)
    assert _read(rows) == REFUSED


def test_only_the_primary_own_handle_is_ignored_for_matching():
    rows = _fixture()
    # More references to the same definition do not improve evidence for the cut INSERT.
    base = _row(rows, "INSERT", "100")
    record = _row(rows, "BLOCK_RECORD", "D")
    additional = 125
    group = []
    for n in range(additional):
        item = base.copy()
        key = f"{n + 0xA000:X}"
        record.insert(record.index((331, "100")), (331, key))
        item[1] = (5, key)
        group.append(item)
    rows[-1:-1] = group
    result = _read(rows)
    count = additional + 3
    assert result["prefix_peers"] == count and result["peer_targets"] == 2
    assert result["peer_pairs"] == count * (count - 1) // 2
    assert result["different_target_pairs"] == count - 1
    assert result["target_block_verified"] is result["complete_database"] is False
