"""Local declaration checks on synthetic binary snapshots, including interrupted ones."""

import hashlib
import struct

import pytest

from cader_mcp import native_dimstyle as styles

SCOPE = {
    "review_only": True,
    "source_authenticated": False,
    "write_authorized": False,
    "retry": False,
    "source_btr_state_verified": False,
    "target_block_verified": False,
    "complete_database": False,
    "engineering_verified": False,
}
REFUSED = {**SCOPE, "status": "refused"}


def _binary(rows):
    data = bytearray(b"AutoCAD Binary DXF\r\n\x1a\0")
    for row in rows:
        for code, value in row:
            data.extend(struct.pack("<H", code))
            if code in (70, 71, 280, 281, 1070):
                data.extend(struct.pack("<h", value))
            elif code == 90:
                data.extend(struct.pack("<i", value))
            elif code in (10, 20, 30, 11, 21, 31, 40):
                data.extend(struct.pack("<d", value))
            else:
                data.extend(value.encode("ascii") + b"\0")
    return bytes(data)


def _table(name, key, rows, extra=()):
    count = len(rows) - (2 if name == "BLOCK_RECORD" else 0)
    return [
        [
            (0, "TABLE"),
            (2, name),
            (5, key),
            (330, "0"),
            (100, "AcDbSymbolTable"),
            (70, count),
            *extra,
        ],
        *rows,
        [(0, "ENDTAB")],
    ]


def _entity(kind, key, owner, cls, *tags):
    return [(0, kind), (5, key), (330, owner), (100, "AcDbEntity"), (8, "0"), (100, cls), *tags]


def _snapshot(*, incomplete=False, pointers=((341, "C"), (342, "C"), (343, "D"), (344, "C"))):
    names = {
        "A": "*Model_Space",
        "B": "*Paper_Space",
        "C": "PrivateArrow",
        "D": "PrivateShared",
        "E": "PrivateOther",
    }
    blocks, records = [], []
    layouts = {"A": "AA", "B": "BB"}
    symbol = (100, "AcDbSymbolTableRecord")
    for h, name in names.items():
        link = [(102, "{BLKREFS"), (331, "100"), (102, "}")] if h == "D" else []
        ext = [(102, "{ACAD_XDICTIONARY"), (360, "500"), (102, "}")] if h == "C" else []
        records.append(
            [
                (0, "BLOCK_RECORD"),
                (5, h),
                *ext,
                (330, "4"),
                symbol,
                (100, "AcDbBlockTableRecord"),
                (2, name),
                (340, layouts.get(h, "0")),
                *link,
                (70, 0),
                (280, 1),
                (281, 0),
            ]
        )
        blocks.append(
            _entity(
                "BLOCK",
                h + "1",
                h,
                "AcDbBlockBegin",
                (2, name),
                (70, 0),
                (10, 0),
                (20, 0),
                (30, 0),
                (3, name),
                (1, ""),
            )
        )
        if h not in layouts:
            blocks.append(
                _entity("LINE", h + "2", h, "AcDbLine", (10, 0), (20, 0), (11, 1), (21, 1))
            )
        blocks.append(_entity("ENDBLK", h + "3", h, "AcDbBlockEnd"))
    text = [
        (0, "STYLE"),
        (5, "21"),
        (330, "2"),
        symbol,
        (100, "AcDbTextStyleTableRecord"),
        (2, "Text"),
    ]
    style = [
        (0, "DIMSTYLE"),
        (105, "31"),
        (102, "{ACAD_REACTORS"),
        (330, "990"),
        (102, "}"),
        (330, "3"),
        symbol,
        (100, "AcDbDimStyleTableRecord"),
        (2, "PrivateStyle"),
        (70, 0),
        (40, 1),
        (340, "21"),
        *pointers,
        (1001, "Test"),
        (1070, 7),
    ]
    rows = [
        [(0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1032")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "CLASSES")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "TABLES")],
        *_table(
            "LAYER",
            "1",
            [
                [
                    (0, "LAYER"),
                    (5, "11"),
                    (330, "1"),
                    symbol,
                    (100, "AcDbLayerTableRecord"),
                    (2, "0"),
                ]
            ],
        ),
        *_table("STYLE", "2", [text]),
        *_table("DIMSTYLE", "3", [style], [(100, "AcDbDimStyleTable"), (71, 1), (340, "31")]),
        *_table("BLOCK_RECORD", "4", records),
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "BLOCKS")],
        *blocks,
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "ENTITIES")],
        _entity("INSERT", "100", "A", "AcDbBlockReference", (2, names["D"]), (10, 0), (20, 0)),
    ]
    if incomplete:
        rows.append(_entity("INSERT", "101", "A", "AcDbBlockReference"))
    else:
        rows.extend(
            [
                [(0, "ENDSEC")],
                [(0, "SECTION"), (2, "OBJECTS")],
                [(0, "LAYOUT"), (5, "AA"), (330, "777"), (100, "AcDbLayout"), (330, "A")],
                [(0, "LAYOUT"), (5, "BB"), (330, "777"), (100, "AcDbLayout"), (330, "B")],
                # Extra 5 is a sort key, the 331 is a member, neither is a style link.
                [
                    (0, "SORTENTSTABLE"),
                    (5, "FA"),
                    (330, "500"),
                    (100, "AcDbSortentsTable"),
                    (330, "C"),
                    (331, "C2"),
                    (5, "31"),
                ],
                [(0, "ENDSEC")],
                [(0, "EOF")],
            ]
        )
    return rows


def _inspect(rows):
    pytest.importorskip("ezdxf")
    raw = _binary(rows)
    return styles.inspect(raw, sha256=hashlib.sha256(raw).hexdigest())


def _row(rows, kind, key=None):
    return next(r for r in rows if r[0] == (0, kind) and (key is None or r[1][1] == key))


@pytest.mark.parametrize("incomplete", [False, True])
def test_counts_distinguish_dependencies_and_link_roles(incomplete):
    assert _inspect(_snapshot(incomplete=incomplete)) == {
        **SCOPE,
        "status": "counted",
        "scope": "tables_blocks",
        "incomplete": incomplete,
        "block_records": 5,
        "nonlayout_records": 3,
        "named_reverse": 1,
        "dimstyles": 1,
        "dimstyle_341": 1,
        "dimstyle_342": 1,
        "dimstyle_343": 1,
        "dimstyle_344": 1,
        "dimstyle_targets": 2,
        "zero_reverse_nonlayouts": 2,
        "dimstyle_zero_reverse": 1,
        "zero_reverse_without_observed_dimstyle": 1,
    }


def test_only_registered_pointer_roles_count():
    result = _inspect(_snapshot(pointers=()))
    assert result["dimstyle_targets"] == result["dimstyle_zero_reverse"] == 0
    assert result["zero_reverse_without_observed_dimstyle"] == 2
    assert not any("unused" in k for k in result)


@pytest.mark.parametrize("declared", [0, 1, 2, 3, 2147483647])
def test_native_style_member_requires_complete_polyline(declared):
    rows = _snapshot()
    item = _row(rows, "LINE", "C2")
    item[:] = _entity(
        "LWPOLYLINE",
        "C2",
        "C",
        "AcDbPolyline",
        (90, declared),
        (70, 0),
        (10, 0),
        (20, 0),
        (10, 1),
        (20, 1),
    )
    result = _inspect(rows)
    if declared == 2:
        assert result["dimstyle_zero_reverse"] == 1
    else:
        assert result == REFUSED


def test_physical_unnamed_definition_counted_without_assigning_it_a_name():
    rows = _snapshot()
    for row in (_row(rows, "BLOCK_RECORD", "E"), _row(rows, "BLOCK", "E1")):
        row[row.index((2, "PrivateOther"))] = (2, "")
    block = _row(rows, "BLOCK", "E1")
    block[block.index((3, "PrivateOther"))] = (3, "")
    result = _inspect(rows)
    assert result["nonlayout_records"] == 3
    assert result["zero_reverse_without_observed_dimstyle"] == 1
    style = _row(rows, "DIMSTYLE")
    style[style.index((342, "C"))] = (342, "E")
    assert _inspect(rows) == REFUSED


def test_unobserved_target_in_prefix_is_only_a_declared_reverse_link():
    rows = _snapshot(incomplete=True)
    record = _row(rows, "BLOCK_RECORD", "D")
    idx = record.index((331, "100"))
    record.insert(idx, (331, "DEF"))
    result = _inspect(rows)
    assert result["incomplete"] and result["named_reverse"] == 2
    assert not result["source_btr_state_verified"]
    record[idx] = (331, "AA")
    assert _inspect(rows) == REFUSED


def test_decoder_failure_does_not_return_embedded_details(monkeypatch):
    def unavailable(_):
        raise ImportError("private decoder details")

    monkeypatch.setattr(styles.raw, "_rows", unavailable)
    data = _binary(_snapshot())
    assert styles.inspect(data, sha256=hashlib.sha256(data).hexdigest()) == REFUSED


def test_byte_binding_precedes_decoding(monkeypatch):
    raw = _binary(_snapshot())
    digest = hashlib.sha256(raw).hexdigest()

    def fail(*_):
        pytest.fail("unexpected decode")

    monkeypatch.setattr(styles.raw, "_rows", fail)
    for data in (raw + b" ", raw[:-1], bytearray(raw), memoryview(raw), "source.dxf", None):
        assert styles.inspect(data, sha256=digest) == REFUSED
    for wrong in (None, "0" * 64, digest.upper(), digest.encode()):
        assert styles.inspect(raw, sha256=wrong) == REFUSED
    monkeypatch.setattr(styles, "_LIMIT", len(raw) - 1)
    assert styles.inspect(raw, sha256=digest) == REFUSED


@pytest.mark.parametrize(
    "target",
    ["0", "0C", "c", "ABC", "A", "B", "AA", "21", "31", "3", "C1", "C2", "C3", "100", "FA", "500"],
)
def test_style_pointer_must_resolve_to_a_nonlayout_definition(target):
    assert _inspect(_snapshot(pointers=[(342, target)])) == REFUSED


@pytest.mark.parametrize(
    ("kind", "key", "old", "new"),
    [
        ("TABLE", "DIMSTYLE", (71, 1), (71, 2)),
        ("TABLE", "DIMSTYLE", (340, "31"), (340, "C")),
        ("TABLE", "BLOCK_RECORD", (330, "0"), (330, "3")),
        ("TABLE", "DIMSTYLE", (70, 1), (70, 2)),
        ("DIMSTYLE", None, (105, "31"), (5, "31")),
        ("DIMSTYLE", None, (105, "31"), (105, "C1")),
        ("DIMSTYLE", None, (330, "3"), (330, "4")),
        ("DIMSTYLE", None, (100, "AcDbDimStyleTableRecord"), (100, "AcDbBlockTableRecord")),
        ("DIMSTYLE", None, (340, "21"), (340, "C")),
        ("DIMSTYLE", None, (342, "C"), (341, "C")),
        ("DIMSTYLE", None, (342, "C"), (345, "C")),
        ("DIMSTYLE", None, (40, 1), (5, "C")),
        ("DIMSTYLE", None, (1070, 7), (342, "C")),
        ("BLOCK_RECORD", "C", (330, "4"), (330, "3")),
        ("BLOCK_RECORD", "C", (2, "PrivateArrow"), (2, "privateshared")),
        ("BLOCK_RECORD", "C", (340, "0"), (340, "BB")),
        ("BLOCK_RECORD", "A", (340, "AA"), (340, "0")),
        ("BLOCK_RECORD", "D", (102, "{BLKREFS"), (102, "{OTHER")),
        ("BLOCK_RECORD", "D", (331, "100"), (331, "C2")),
        ("BLOCK_RECORD", "D", (331, "100"), (330, "100")),
        ("BLOCK_RECORD", "D", (331, "100"), (331, "BB")),
        ("BLOCK", "C1", (330, "C"), (330, "D")),
        ("BLOCK", "C1", (2, "PrivateArrow"), (2, "PrivateOther")),
        ("BLOCK", "C1", (3, "PrivateArrow"), (3, "PrivateOther")),
        ("BLOCK", "C1", (70, 0), (70, 4)),
        ("BLOCK", "C1", (1, ""), (1, "not-local")),
        ("LINE", "C2", (330, "C"), (330, "D")),
        ("LINE", "C2", (100, "AcDbLine"), (100, "OtherClass")),
        ("ENDBLK", "C3", (330, "C"), (330, "D")),
        ("INSERT", "100", (2, "PrivateShared"), (2, "PrivateArrow")),
        ("LAYOUT", "AA", (330, "A"), (330, "C")),
        ("SORTENTSTABLE", "FA", (5, "FA"), (5, "31")),
    ],
)
def test_changed_identity_or_owner_rejected_even_with_current_digest(kind, key, old, new):
    rows = _snapshot()
    row = _row(rows, kind, key)
    row[row.index(old)] = new
    assert _inspect(rows) == REFUSED


@pytest.mark.parametrize(
    "change",
    [
        "missing_member",
        "out_of_table",
        "wrong_class",
        "in_reactors",
        "misplaced_block",
        "dup_style",
        "dup_link",
        "dup_owner",
        "bad_eof",
        "extra_end",
    ],
)
def test_reject_structural_ambiguity(change):
    rows = _snapshot()
    item = _row(rows, "DIMSTYLE")
    if change == "missing_member":
        rows.remove(_row(rows, "LINE", "C2"))
    elif change == "out_of_table":
        rows.remove(item)
        rows.insert(rows.index(_row(rows, "STYLE")), item)
    elif change in ("wrong_class", "in_reactors"):
        item.remove((342, "C"))
        item.insert(6 if change == "wrong_class" else 3, (342, "C"))
    elif change == "misplaced_block":
        rows.insert(rows.index(_row(rows, "INSERT")), _row(rows, "BLOCK", "C1"))
    elif change == "dup_style":
        rows.insert(rows.index(item), item)
    elif change == "dup_link":
        row = _row(rows, "BLOCK_RECORD", "D")
        row.insert(row.index((331, "100")), (331, "100"))
    elif change == "dup_owner":
        _row(rows, "BLOCK", "C1").append((330, "D"))
    elif change == "bad_eof":
        rows.insert(-2, [(0, "EOF")])
    else:
        rows.append([(0, "EOF")])
    assert _inspect(rows) == REFUSED


@pytest.mark.parametrize(
    "change", ["layer", "owner", "tail_link", "middle", "early", "before_end", "extra"]
)
def test_prefix_requires_strict_interruption_after_complete_blocks(change):
    rows = _snapshot(incomplete=True)
    if change == "layer":
        rows[-1][4] = (8, "Missing")
    elif change == "owner":
        rows[-1][2] = (330, "B")
    elif change == "tail_link":
        row = _row(rows, "BLOCK_RECORD", "D")
        row.insert(row.index((331, "100")), (331, "101"))
    elif change == "middle":
        rows.insert(-1, [(0, "ENDSEC")])
    elif change == "early":
        rows = rows[: rows.index(_row(rows, "ENDBLK", "C3"))] + [rows[-1]]
    elif change == "before_end":
        rows[-1].pop()
    else:
        rows[-1].append((2, "forbidden"))
    assert _inspect(rows) == REFUSED
