"""Synthetic independent expectations with two independently encoded exports."""

import json
import math
from copy import deepcopy

import pytest
from test_native_member_order import LIMITS, _fixture, _replace, _row
from test_native_snapshot_coverage import _digest, _packed, _snapshot

from cader_mcp import native_witness_compare as api

BOUNDARY = {
    **LIMITS,
    "witness_independence_verified": False,
    "precommit_verified": False,
    "lossless_verified": False,
}
REFUSAL = {**BOUNDARY, "status": "refused"}
SOURCE = _digest(b"synthetic independent source revision")


def _witness():
    # These constants never inspect either export. The owner also contains
    # another INSERT outside the scope, which still counts for positions.
    records = []

    def add(kind, h, owner, pos, **extra):
        records.append(
            {
                "kind": kind,
                "handle": h,
                "owner": owner,
                "position": pos,
                "owner_count": 3,
                "layer": "0",
                "section": "BLOCKS" if owner == "D" else "ENTITIES",
                **extra,
            }
        )

    add("LINE", "D2", "D", 0, start=[0.0, 0.0], end=[1.0, 1.0])
    add("ATTDEF", "D4", "D", 1, tag="First", flags=0, text="Value", lock=0)
    add("ATTDEF", "D5", "D", 2, tag="Second", flags=9, text="Value", lock=0)
    for h, pos, point, ids, flags in [
        ("103", 0, [5.0, 6.0, 0.0], ("270", "271", "272"), (0, 8)),
        ("100", 2, [0.0, 0.0, 0.0], ("2A0", "2A2", "2A1"), (1, 9)),
    ]:
        add("INSERT", h, "A", pos, target="D", name="PrivateShared", point=point, attributes=2)
        add(
            "ATTRIB",
            ids[0],
            h,
            0,
            tag="First",
            flags=flags[0],
            text="Value",
            lock=0,
            declaration="D4",
        )
        add(
            "ATTRIB",
            ids[1],
            h,
            1,
            tag="Second",
            flags=flags[1],
            text="Value",
            lock=0,
            declaration="D5",
        )
        add("SEQEND", ids[2], h, 2)
    return {
        "schema": "cader.native-expected-fields.v1",
        "basis": "synthetic_fixture",
        "source_sha256": SOURCE,
        "records": records,
    }


def _encode(spec):
    return json.dumps(spec, ensure_ascii=False).encode()


def _pair(rows, other=None):
    second = deepcopy(rows if other is None else other)
    _replace(second[0], (40, 4.5), (40, 4.6))
    return _packed(rows), _packed(second)


def _read(left, right, witness, **changes):
    opts = {
        "witness": witness,
        "pinned_witness_sha256": _digest(witness),
        "left_source_sha256": SOURCE,
        "right_source_sha256": SOURCE,
        "left_sha256": _digest(left),
        "right_sha256": _digest(right),
    }
    return api.compare(left, right, **(opts | changes))


def _compare(rows, other=None, spec=None):
    pytest.importorskip("ezdxf")
    return _read(*_pair(rows, other), _encode(spec if spec is not None else _witness()))


def test_complete_scope_counts_only():
    spec = _witness()
    spec["records"].reverse()
    rows = _fixture()
    right = deepcopy(rows)
    record = _row(right, "BLOCK_RECORD", "D")
    i, j = record.index((331, "100")), record.index((331, "103"))
    record[i], record[j] = record[j], record[i]
    result = _compare(rows, right, spec)
    arm = {
        "missing_records": 0,
        "wrong_kind_records": 0,
        "changed_records": 0,
        "matching_records": 11,
        "checked_fields": 93,
        "changed_fields": 0,
        "changes": {
            "membership": 0,
            "layer": 0,
            "coordinates": 0,
            "block_reference": 0,
            "attachment": 0,
            "tag": 0,
            "flags": 0,
            "text": 0,
        },
    }
    assert result == {
        **BOUNDARY,
        "status": "compared",
        "scope": "expected_fields",
        "snapshot_pair_status": "compared",
        "expected_records": 11,
        "expected_fields": 93,
        "left": arm,
        "right": arm,
        "both_missing_records": 0,
        "both_wrong_kind_records": 0,
        "both_changed_fields": 0,
        "same_wrong_values": 0,
    }


def _change(rows, case):
    line = _row(rows, "LINE", "D2")
    if case == "drop":
        rows.remove(line)
    elif case == "end":
        _replace(line, (11, 1), (11, math.nextafter(1.0, 2.0)))
    elif case == "signed_zero":
        _replace(line, (10, 0), (10, -0.0))
    elif case == "rename":
        for kind, h in [("ATTDEF", "D4"), ("ATTRIB", "270"), ("ATTRIB", "2A0")]:
            _replace(_row(rows, kind, h), (2, "First"), (2, "Other"))
    elif case == "hidden":
        for h, v in [("270", 0), ("271", 8), ("2A0", 1), ("2A2", 9)]:
            _replace(_row(rows, "ATTRIB", h), (70, v), (70, v ^ 1))
    elif case == "lock":
        for kind, h in [("ATTDEF", "D4"), ("ATTRIB", "270"), ("ATTRIB", "2A0")]:
            _row(rows, kind, h)[-1] = (280, 1)
    elif case == "swap":
        a, b = rows.index(line), rows.index(_row(rows, "ATTDEF", "D4"))
        rows[a], rows[b] = rows[b], rows[a]
    elif case == "layer":
        _replace(line, (8, "0"), (8, "PrivateLayer"))
    elif case == "coordinates":
        _replace(_row(rows, "INSERT", "103"), (10, 5), (10, 6))
    elif case == "attribute_value":
        _replace(_row(rows, "ATTRIB", "270"), (1, "Value"), (1, "Changed"))
    elif case == "rekey_target":
        for row in rows:
            for i, (code, value) in enumerate(row):
                if value == "D" and code in (5, 330):
                    row[i] = (code, "EF")
    elif case == "extra":
        more = deepcopy(line)
        more[1] = (5, "D6")
        rows.insert(rows.index(_row(rows, "ENDBLK", "D3")), more)
    else:
        raise AssertionError


@pytest.mark.parametrize(
    "case,category,count",
    [
        ("end", "coordinates", 1),
        ("signed_zero", "coordinates", 1),
        ("rename", "tag", 3),
        ("hidden", "flags", 4),
        ("lock", "flags", 3),
        ("swap", "membership", 2),
        ("layer", "layer", 1),
        ("coordinates", "coordinates", 1),
        ("attribute_value", "text", 1),
        ("extra", "membership", 3),
    ],
)
def test_common_changes_despite_consistent_pair(case, category, count):
    rows = _fixture()
    _change(rows, case)
    result = _compare(rows)
    assert result["snapshot_pair_status"] == "compared"
    assert result["same_wrong_values"] == result["both_changed_fields"] == count
    assert result["left"] == result["right"]
    assert result["left"]["changes"][category] == result["left"]["changed_fields"] == count


def test_common_drop_despite_closed_pointers_and_consistent_pair():
    rows = _fixture()
    _change(rows, "drop")
    result = _compare(rows)
    assert result["snapshot_pair_status"] == "compared"
    assert result["both_missing_records"] == 1
    # Both later declarations have a new position and owner count.
    assert result["both_changed_fields"] == 4
    assert result["left"]["checked_fields"] == 86


def test_same_name_with_new_record_identity_and_valid_reverse_links():
    rows = _fixture()
    _change(rows, "rekey_target")
    result = _compare(rows)
    assert result["snapshot_pair_status"] == "compared"
    assert result["same_wrong_values"] == 5
    assert result["left"]["changes"]["membership"] == 3
    assert result["left"]["changes"]["block_reference"] == 2


def test_unilateral_difference_and_two_distinct_wrong_values():
    rows = _fixture()
    _change(rows, "end")
    other = _fixture()
    first = _compare(rows, other)
    assert first["snapshot_pair_status"] == "refused"
    assert first["left"]["changed_fields"] == 1
    assert first["right"]["changed_fields"] == first["both_changed_fields"] == 0
    _replace(_row(other, "LINE", "D2"), (11, 1), (11, 3))
    second = _compare(rows, other)
    assert second["both_changed_fields"] == 1 and second["same_wrong_values"] == 0


def test_unscoped_changes_do_not_grant_pair_approval():
    left, right = _fixture(), _fixture()
    _replace(_row(right, "LINE", "E2"), (11, 1), (11, 2))
    result = _compare(left, right)
    assert result["left"]["matching_records"] == result["right"]["matching_records"] == 11
    assert result["snapshot_pair_status"] == "refused"
    assert result.items() >= BOUNDARY.items()


def test_identity_reused_for_new_kind_is_not_missing():
    rows = _fixture()
    line = _row(rows, "LINE", "D2")
    line[0] = (0, "CIRCLE")
    line[5:] = [(100, "AcDbCircle"), (10, 0), (20, 0), (30, 0), (40, 2)]
    result = _compare(rows)
    assert result["both_wrong_kind_records"] == 1
    assert result["both_missing_records"] == result["both_changed_fields"] == 0
    assert result["left"]["checked_fields"] == 86


def test_link_to_definition_and_unrelated_owner_remain_distinct():
    rows = _fixture()
    _row(rows, "ATTDEF", "D4")[1] = (5, "D7")
    result = _compare(rows)
    assert result["both_missing_records"] == 1
    assert result["left"]["changes"]["attachment"] == 2
    assert result["left"]["changes"]["block_reference"] == 0


def test_sparse_3d_line_and_signed_z():
    rows = _fixture()
    line = _row(rows, "LINE", "D2")
    line.insert(line.index((11, 1)), (30, -0.0))
    line.append((31, 2))
    spec = _witness()
    spec["records"] = spec["records"][:1]
    record = spec["records"][0]
    record["start"].append(-0.0)
    record["end"].append(2.0)
    assert _compare(rows, spec=spec)["left"]["matching_records"] == 1
    record["start"][-1] = 0.0
    assert _compare(rows, spec=spec)["same_wrong_values"] == 1


def test_matching_synthetic_and_claimed_pre_export_are_both_unauthenticated():
    spec = _witness()
    spec["basis"] = "independent_pre_export"
    assert _compare(_fixture(), spec=spec) == _compare(_fixture())


def test_fields_modified_after_pinning_are_refused_without_disclosure():
    spec = _witness()
    before = _encode(spec)
    spec["records"][1]["text"] = "sensitive example"
    bad = _encode(spec)
    pair = _pair(_fixture())
    assert _read(*pair, bad, pinned_witness_sha256=_digest(before)) == REFUSAL
    pytest.importorskip("ezdxf")
    # Supplying a new hash only checks the newly supplied bytes.
    result = _read(*pair, bad)
    assert result["same_wrong_values"] == 1 and result.items() >= BOUNDARY.items()
    assert "sensitive" not in json.dumps(result)


@pytest.mark.parametrize(
    "options",
    [
        {"left_sha256": "0" * 64},
        {"right_sha256": "0" * 64},
        {"pinned_witness_sha256": "0" * 64},
        {"left_source_sha256": "0" * 64},
        {"right_source_sha256": "0" * 64},
        {"left_source_sha256": "0" * 64, "right_source_sha256": "0" * 64},
        {"left_source_sha256": None, "right_source_sha256": None},
    ],
)
def test_wrong_or_inconsistent_binding(options):
    assert _read(*_pair(_fixture()), _encode(_witness()), **options) == REFUSAL


@pytest.mark.parametrize("version", ["left", "right", "short", "uppercase"])
def test_source_cannot_be_the_export_or_a_malformed_digest(version):
    left, right = _pair(_fixture())
    spec = _witness()
    source = {
        "left": _digest(left),
        "right": _digest(right),
        "short": "bad",
        "uppercase": SOURCE.upper(),
    }[version]
    spec["source_sha256"] = source
    assert (
        _read(left, right, _encode(spec), left_source_sha256=source, right_source_sha256=source)
        == REFUSAL
    )


def test_interruptions_and_partial_pairs_refused_even_with_matching_digests():
    d = _packed(_snapshot(True))
    good = _packed(_fixture())
    spec = _encode(_witness())
    for a, b in (
        (d, d),
        (d, good),
        (good, d),
        (good[:-1], good),
        (b"", good),
        (b"Private", b"Private"),
    ):
        assert _read(a, b, spec) == REFUSAL


@pytest.mark.parametrize(
    "bad",
    [
        b"",
        b"\xff",
        b"{}",
        b"[]",
        b"null",
        b"[" * 1500 + b"]" * 1500,
        b" " * ((1 << 20) + 1),
        _encode(_witness()).replace(b'"schema":', b'"schema":"X","schema":', 1),
        _encode(_witness()).replace(b'"flags":', b'"flags":true,"flags":', 1),
        _encode(_witness()).replace(b'"start": [0.0', b'"start": [1e999', 1),
        _encode(_witness()).replace(b'"text": "Value"', b'"text": "\\udfff"', 1),
    ],
)
def test_bad_witness_format(bad):
    assert _read(*_pair(_fixture()), bad) == REFUSAL


@pytest.mark.parametrize(
    "update",
    [
        {"basis": "post_export"},
        {"schema": "new"},
        {"source_authenticated": True},
        {"records": []},
        {"records": None},
        {"records": [{}] * 4097},
    ],
)
def test_unreviewed_or_empty_expectations(update):
    assert _read(*_pair(_fixture()), _encode(_witness() | update)) == REFUSAL


@pytest.mark.parametrize(
    "index,field,value",
    [
        (0, "kind", "ARC"),
        (0, "handle", "0"),
        (0, "owner", "d"),
        (0, "handle", "D4"),
        (0, "handle", "D"),
        (0, "handle", "0D2"),
        (0, "layer", ""),
        (0, "section", "TABLES"),
        (0, "extra", "unknown"),
        (0, "position", True),
        (0, "position", 1),
        (0, "position", 3),
        (0, "position", -1),
        (0, "owner_count", 4),
        (0, "owner_count", 50001),
        (0, "owner_count", 3.0),
        (0, "start", [0, 0]),
        (0, "end", [True, 0.0]),
        (0, "end", [1.0, 1.0, 0.0]),
        (0, "start", [float("nan"), 0.0]),
        (0, "end", [float("inf"), 1.0]),
        (1, "tag", "bad name"),
        (1, "tag", "second"),
        (1, "lock", True),
        (1, "flags", 2),
        (1, "flags", 8),
        (1, "flags", -1),
        (1, "flags", 9.0),
        (1, "text", "x" * 4097),
        (1, "text", "\0"),
        (1, "section", "ENTITIES"),
        (3, "name", "Mismatch"),
        (3, "target", "A"),
        (3, "target", "D4"),
        (3, "point", [0.0, 0.0]),
        (3, "attributes", 0),
        (3, "attributes", True),
        (3, "section", "BLOCKS"),
        (4, "owner", "D"),
        (4, "owner", "100"),
        (4, "lock", 1),
        (4, "declaration", "D5"),
        (4, "tag", "FIRST"),
        (6, "position", 1),
        (6, "section", "BLOCKS"),
    ],
)
def test_invalid_or_contradictory_field_expectations(index, field, value):
    spec = _witness()
    spec["records"][index][field] = value
    assert _read(*_pair(_fixture()), _encode(spec)) == REFUSAL


@pytest.mark.parametrize("i", [1, 3, 4, 6])
def test_omitted_chain_member_in_witness_is_not_partial_success(i):
    spec = _witness()
    del spec["records"][i]
    assert _read(*_pair(_fixture()), _encode(spec)) == REFUSAL


@pytest.mark.parametrize(
    "case", ["duplicate", "subclass", "nonfinite", "unsupported", "layer", "order"]
)
def test_malformed_or_ambiguous_input_never_matches_subset_of_fields(case):
    rows = _fixture()
    line = _row(rows, "LINE", "D2")
    if case == "duplicate":
        line.insert(5, (10, 0))
    elif case == "subclass":
        line[5] = (100, "AcDbText")
    elif case == "nonfinite":
        line[-1] = (21, float("nan"))
    elif case == "unsupported":
        line.append((70, 0))
    elif case == "layer":
        line[4] = (8, "Missing")
    else:
        line[-2], line[-1] = line[-1], line[-2]
    assert _compare(rows) == REFUSAL
    assert _compare(_fixture(), rows) == REFUSAL


def test_nonzero_witness_coordinate_must_not_silently_underflow_to_zero():
    pytest.importorskip("ezdxf")
    raw = _encode(_witness()).replace(b'"start": [0.0', b'"start": [1e-500', 1)
    assert _read(*_pair(_fixture()), raw) == REFUSAL


def test_second_owner_before_line_coordinates_is_ambiguous():
    rows = _fixture()
    _row(rows, "LINE", "D2").insert(5, (330, "E"))
    assert _compare(rows) == REFUSAL


def test_a_named_definition_cannot_double_as_an_entities_container():
    spec = _witness()
    spec["records"][0]["section"] = "ENTITIES"
    assert _read(*_pair(_fixture()), _encode(spec)) == REFUSAL


def test_no_children_on_an_unattributed_insert():
    rows = _fixture()
    _row(rows, "INSERT", "102").remove((66, 1))
    for kind, h in [
        ("ATTDEF", "E4"),
        ("ATTDEF", "E5"),
        ("ATTRIB", "290"),
        ("ATTRIB", "291"),
        ("SEQEND", "292"),
    ]:
        rows.remove(_row(rows, kind, h))
    spec = _witness()
    spec["records"] = [
        {
            "kind": "INSERT",
            "handle": "102",
            "owner": "A",
            "section": "ENTITIES",
            "position": 1,
            "owner_count": 3,
            "layer": "0",
            "point": [5.0, 6.0, 0.0],
            "name": "PrivateOther",
            "target": "E",
            "attributes": 0,
        }
    ]
    assert _compare(rows, spec=spec)["left"]["matching_records"] == 1
    assert _compare(_fixture(), spec=spec)["left"]["changes"]["attachment"] == 1


def test_copied_after_the_fact_values_never_authenticate_a_source():
    pytest.importorskip("ezdxf")
    rows = _fixture()
    _change(rows, "hidden")
    spec = _witness()
    old = _digest(_encode(spec))
    for r in spec["records"]:
        if r["kind"] == "ATTRIB":
            r["flags"] ^= 1
    a, b = _pair(rows)
    assert _read(a, b, _encode(spec), pinned_witness_sha256=old) == REFUSAL
    result = _read(a, b, _encode(spec))
    assert result["left"]["matching_records"] == result["right"]["matching_records"] == 11
    assert result.items() >= BOUNDARY.items()


def test_shared_loss_outside_the_named_scope_can_remain_unseen():
    rows = _fixture()
    rows.remove(_row(rows, "LINE", "E2"))
    result = _compare(rows)
    assert result["snapshot_pair_status"] == "compared"
    assert result["left"]["matching_records"] == result["right"]["matching_records"] == 11
    assert result["database_completeness"] == "unknown" and not result["lossless_verified"]
