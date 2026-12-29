"""Synthetic declaration, sequence and owner controls without drawing files."""

import pytest
from test_native_dimstyle import _entity, _row
from test_native_snapshot_coverage import BOUNDARY, _digest, _packed, _snapshot

from cader_mcp import native_member_order as api

LIMITS = {**BOUNDARY, "visibility_verified": False}
REFUSAL = {**LIMITS, "status": "refused"}


def _attr(kind, key, parent, tag, flag):
    definition = kind == "ATTDEF"
    return _entity(
        kind,
        key,
        parent,
        "AcDbText",
        (10, 0),
        (20, 0),
        (30, 0),
        (40, 1),
        (1, "Value"),
        (100, "AcDbAttributeDefinition" if definition else "AcDbAttribute"),
        (280, 0),
        *([(3, "Prompt")] if definition else []),
        (2, tag),
        (70, flag),
        (280, 0),
    )


def _fixture():
    rows = _snapshot()
    rows.remove(_row(rows, "ACAD_PROXY_OBJECT"))
    _row(rows, "DICTIONARY", "500").extend([(3, "ACAD_SORTENTS"), (350, "FA")])
    rows.remove(_row(rows, "INSERT", "104"))
    _row(rows, "BLOCK_RECORD", "D").remove((331, "104"))
    style = _row(rows, "DIMSTYLE", "31")
    style[style.index((343, "D"))] = (343, "C")
    defs = {"D": (("First", 0), ("Second", 9)), "E": (("Other", 1), ("Final", 0))}
    for p, fields in defs.items():
        i = rows.index(_row(rows, "ENDBLK", p + "3"))
        rows[i:i] = [
            _attr("ATTDEF", p + str(k), p, tag, flag) for k, (tag, flag) in enumerate(fields, 4)
        ]
    for h, p, keys, flags in [
        ("100", "D", ("2A0", "2A2", "2A1"), (1, 9)),
        ("103", "D", ("270", "271", "272"), (0, 8)),
        ("102", "E", ("290", "291", "292"), (1, 0)),
    ]:
        parent = _row(rows, "INSERT", h)
        parent.insert(parent.index((100, "AcDbBlockReference")) + 1, (66, 1))
        i = rows.index(parent) + 1
        rows[i:i] = [
            _attr("ATTRIB", key, h, tag, flag)
            for key, (tag, _), flag in zip(keys[:2], defs[p], flags, strict=True)
        ] + [[(0, "SEQEND"), (5, keys[2]), (330, h), (100, "AcDbEntity"), (8, "0")]]
    return rows


def _inspect(rows):
    pytest.importorskip("ezdxf")
    data = _packed(rows)
    return api.inspect(data, sha256=_digest(data))


def _replace(row, old, new):
    row[row.index(old)] = new


def test_refused_without_optional_decoder_or_disclosure():
    assert api.inspect(b"Private", sha256=_digest(b"Private")) == REFUSAL
    assert api.inspect(_packed(_fixture()), sha256="0" * 64) == REFUSAL


def test_physical_order_counts_equal_lengths_and_both_flag_directions():
    assert _inspect(_fixture()) == {
        **LIMITS,
        "status": "counted",
        "scope": "member_order",
        "incomplete": False,
        "partial_direct": 0,
        "unaddressed": 32,
        "roles": {"table_root": 0, "table_entry": 7, "boundaries": 10, "direct": 6, "children": 9},
        "attributes": {
            "block_attdefs": 4,
            "layout_attdefs": 0,
            "referenced_definitions": 2,
            "chains": 3,
            "linked_attributes": 6,
            "max_attributes": 2,
            "default_hidden": 3,
            "instance_hidden": 3,
            "instance_only_hidden": 1,
            "default_only_hidden": 1,
            "different_flags_chains": 2,
            "different_flags_definitions": 1,
            "shared_lengths": 1,
            "shared_lengths_with_mixed_overrides": 1,
            "shared_length_definitions": 2,
            "shared_length_chains": 3,
            "after_terminator_by_numeric_order": 1,
        },
        "table_non_numeric_groups": 0,
        "table_non_numeric_positions": 0,
        "direct_non_numeric_groups": 0,
        "direct_non_numeric_positions": 0,
        "child_non_numeric_groups": 1,
        "child_non_numeric_positions": 2,
    }


def test_incomplete_tail_counted_once_without_target():
    result = _inspect(_snapshot(True))
    assert result.items() >= LIMITS.items()
    assert result["incomplete"] is True and result["partial_direct"] == 1
    assert result["roles"]["direct"] == 4
    assert sum(result["roles"].values()) == result["unaddressed"] == 22
    assert not any(result["attributes"].values())


def test_layout_definitions_never_used_as_symbol_declarations():
    rows = _fixture()
    for before, key in [(_row(rows, "ENDBLK", "A3"), "401"), (_row(rows, "INSERT", "100"), "402")]:
        rows.insert(rows.index(before), _attr("ATTDEF", key, "A", "First", 1))
    stats = _inspect(rows)["attributes"]
    assert stats["layout_attdefs"] == 2 and stats["block_attdefs"] == 4
    assert stats["linked_attributes"] == 6 and stats["default_hidden"] == 3


def test_preserve_table_and_direct_order_without_reordering_tags():
    rows = _fixture()
    for kind, a, b in [("APPID", "71", "72"), ("LINE", "D2", "D4")]:
        i = rows.index(_row(rows, kind, a))
        j = rows.index(_row(rows, "ATTDEF" if b == "D4" else kind, b))
        rows[i], rows[j] = rows[j], rows[i]
    result = _inspect(rows)
    assert result["table_non_numeric_groups"] == result["direct_non_numeric_groups"] == 1
    assert result["table_non_numeric_positions"] == result["direct_non_numeric_positions"] == 2


def test_hidden_flags_counted_even_when_coverage_unchanged():
    rows = _fixture()
    before = _inspect(rows)
    d = _packed(rows)
    _replace(_row(rows, "ATTRIB", "290"), (70, 1), (70, 0))
    updated = _packed(rows)
    assert api.coverage.inspect(d, sha256=_digest(d)) == api.coverage.inspect(
        updated, sha256=_digest(updated)
    )
    a, b = before["attributes"], _inspect(rows)["attributes"]
    assert a["default_hidden"] == b["default_hidden"]
    assert a["instance_hidden"] - b["instance_hidden"] == 1
    assert b["different_flags_definitions"] == 2 and not b["shared_lengths_with_mixed_overrides"]


@pytest.mark.parametrize(
    "kind,a,b", [("ATTDEF", "D4", "D5"), ("ATTRIB", "270", "271"), ("ATTRIB", "270", "290")]
)
def test_permuted_positions_refused_with_fresh_digest(kind, a, b):
    rows = _fixture()
    i, j = [rows.index(_row(rows, kind, key)) for key in (a, b)]
    rows[i], rows[j] = rows[j], rows[i]
    assert _inspect(rows) == REFUSAL


@pytest.mark.parametrize(
    "kind,key,old,new",
    [
        ("ATTRIB", "270", (2, "First"), (2, "FIRST")),
        ("ATTRIB", "270", (2, "First"), (2, "Other")),
        ("ATTDEF", "D4", (2, "First"), (2, "second")),
        ("ATTDEF", "D4", (2, "First"), (2, "")),
        ("ATTRIB", "270", (330, "103"), (330, "100")),
        ("SEQEND", "272", (330, "103"), (330, "A")),
        ("SEQEND", "272", (8, "0"), (8, "Missing")),
        ("ATTDEF", "D4", (40, 1), (40, 0)),
        ("ATTRIB", "270", (100, "AcDbAttribute"), (100, "AcDbAttributeDefinition")),
        ("ATTDEF", "D4", (280, 0), (280, 1)),
        ("LTYPE", "61", (330, "6"), (330, "7")),
        ("TABLE", "LTYPE", (330, "0"), (330, "6")),
        ("ATTDEF", "D4", (70, 0), (70, 2)),
        ("ATTRIB", "270", (70, 0), (70, 4)),
        ("ATTRIB", "270", (70, 0), (70, 8)),
        ("ATTRIB", "270", (70, 0), (70, -1)),
    ],
)
def test_wrong_metadata_refused(kind, key, old, new):
    rows = _fixture()
    _replace(_row(rows, kind, key), old, new)
    assert _inspect(rows) == REFUSAL


@pytest.mark.parametrize("tag", [(2, "First"), (70, 0), (280, 0), (330, "103"), (8, "0")])
def test_unexpected_fields_even_if_duplicates(tag):
    rows = _fixture()
    _row(rows, "ATTRIB", "270").append(tag)
    assert _inspect(rows) == REFUSAL


@pytest.mark.parametrize("kind,key", [("ATTRIB", "270"), ("SEQEND", "272"), ("ATTDEF", "D4")])
def test_missing_members_refused(kind, key):
    rows = _fixture()
    rows.remove(_row(rows, kind, key))
    assert _inspect(rows) == REFUSAL


def test_refuse_opaque_unaddressed_object_and_pointer_to_child():
    assert _inspect(_snapshot()) == REFUSAL
    rows = _fixture()
    _row(rows, "DICTIONARY", "500").extend([(3, "Extra"), (350, "270")])
    assert _inspect(rows) == REFUSAL


def test_lock_cannot_be_explained_by_invisible_bit():
    rows = _fixture()
    _row(rows, "ATTRIB", "270")[-1] = (280, 1)
    assert _inspect(rows) == REFUSAL


def test_swapping_complete_links_between_equal_lengths_still_checks_the_declarations():
    rows = _fixture()
    before = _packed(rows)
    direct = [_row(rows, "INSERT", key) for key in ("100", "102")]
    names = [dict(r)[2] for r in direct]
    for i, row in enumerate(direct):
        _replace(row, (2, names[i]), (2, names[1 - i]))
    _replace(_row(rows, "BLOCK_RECORD", "D"), (331, "100"), (331, "102"))
    _replace(_row(rows, "BLOCK_RECORD", "E"), (331, "102"), (331, "100"))
    after = _packed(rows)
    assert _inspect(rows) == REFUSAL
    x = api.coverage.inspect(before, sha256=_digest(before))
    assert x["status"] == "counted" and x == api.coverage.inspect(after, sha256=_digest(after))


def test_linetype_may_vary_in_case_but_must_exist():
    rows = _fixture()
    definition = _row(rows, "ATTDEF", "D4")
    definition.insert(5, (6, "CONTINUOUS"))
    assert _inspect(rows)["status"] == "counted"
    definition[5] = (6, "Missing")
    assert _inspect(rows) == REFUSAL


def test_duplicate_declarations_refused_even_if_instances_agree():
    rows = _fixture()
    for k, h in [("ATTDEF", "D4"), ("ATTRIB", "270"), ("ATTRIB", "2A0")]:
        _replace(_row(rows, k, h), (2, "First"), (2, "SECOND"))
    assert _inspect(rows) == REFUSAL


def test_child_set_is_required_even_if_flag_and_all_children_disappear_together():
    rows = _fixture()
    parent = _row(rows, "INSERT", "100")
    parent.remove((66, 1))
    i = rows.index(parent) + 1
    del rows[i : i + 3]
    assert _inspect(rows) == REFUSAL
