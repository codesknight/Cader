"""Offline ownership and redraw-key regression tests. No corpus required."""

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
try:
    import native_sort_tables as st
finally:
    sys.path.pop(0)


def drawing(pairs=(("41", "42"), ("42", "0")), child=False, thumbnail=False):
    rows = [
        [(0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1032")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "CLASSES")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "TABLES")],
        [(0, "TABLE"), (2, "BLOCK_RECORD")],
        [
            (0, "BLOCK_RECORD"),
            (5, "1"),
            (102, "{ACAD_XDICTIONARY"),
            (360, "D"),
            (102, "}"),
            (330, "B"),
            (100, "AcDbSymbolTableRecord"),
            (100, "AcDbBlockTableRecord"),
            (2, "*Model_Space"),
            (340, "A"),
        ],
        [(0, "BLOCK_RECORD"), (5, "2"), (2, "private"), (102, "{BLKREFS"), (331, "41"), (102, "}")],
        [(0, "ENDTAB")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "BLOCKS")],
        [(0, "BLOCK"), (5, "11"), (330, "1"), (2, "*Model_Space")],
        [(0, "ENDBLK"), (5, "12"), (330, "1")],
        [(0, "BLOCK"), (5, "21"), (330, "2"), (2, "private")],
        [(0, "POINT"), (5, "44"), (330, "2")],
        [(0, "ENDBLK"), (5, "22"), (330, "2")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "ENTITIES")],
        [
            (0, "INSERT"),
            (5, "41"),
            (330, "1"),
            (100, "AcDbEntity"),
            (2, "private"),
            (10, 0),
            (20, 0),
        ],
    ]
    if child:
        rows[-1].append((66, 1))
        rows.extend(
            [[(0, "ATTRIB"), (5, "51"), (330, "41")], [(0, "SEQEND"), (5, "52"), (330, "41")]]
        )
    rows.extend(
        [
            [(0, "LINE"), (5, "42"), (330, "1")],
            [(0, "ARC"), (5, "43"), (330, "1")],
            [(0, "ENDSEC")],
            [(0, "SECTION"), (2, "OBJECTS")],
            [(0, "LAYOUT"), (5, "A"), (330, "9"), (100, "AcDbLayout"), (71, 0), (330, "1")],
            [
                (0, "DICTIONARY"),
                (5, "D"),
                (330, "1"),
                (100, "AcDbDictionary"),
                (280, 1),
                (281, 1),
                (3, "ACAD_SORTENTS"),
                (360, "E"),
            ],
            [
                (0, "SORTENTSTABLE"),
                (5, "E"),
                (102, "{ACAD_REACTORS"),
                (330, "D"),
                (102, "}"),
                (330, "D"),
                (100, "AcDbSortentsTable"),
                (330, "1"),
                *(tag for h, k in pairs for tag in ((331, h), (5, k))),
            ],
            [(0, "ENDSEC")],
        ]
    )
    if thumbnail:
        rows.extend(
            [
                st.chains.HEADER.copy(),
                *st.chains._schemas(),
                [
                    (0, "ACDSRECORD"),
                    (90, 0),
                    (2, st.chains.ID),
                    (280, 10),
                    (320, "A"),
                    (2, "Thumbnail_Data"),
                    (280, 15),
                    (94, 2),
                    (310, b"ab"),
                ],
                [(0, "ENDSEC")],
            ]
        )
    return [*rows, [(0, "EOF")]]


def row(rows, kind, index=0):
    return [v for v in rows if v[0] == (0, kind)][index]


def test_table_key_is_distinct_from_identity_or_insert_target():
    graph = st._read(drawing())
    assert graph.tables["1"].handle == "E"
    assert graph.idx.reverse["41"] == "2"
    assert graph.orders["1"] == ("41", "43", "42")
    summary = graph.counts()
    assert summary["explicit_entries"] == 2
    assert summary["fallback_handles"] == 1
    assert summary["direct_members_in_table_owners"] == 3
    assert summary["keys_equal_to_defined_handles"] == summary["keys_without_defined_handle"] == 1
    assert summary["direct_positions_reordered"] == 2
    assert summary["insert_entries_with_independent_target"] == 1
    assert summary["keys_matching_insert_target_by_value"] == 0
    result = st._compare(graph, graph)
    assert result["status"] == "same_sort_scope"
    assert "private" not in json.dumps(result)
    assert not any(
        result[k]
        for k in (
            "independent_producer_verified",
            "lossless_verified",
            "display_order_verified",
            "source_btr_state_verified",
            "engineering_verified",
            "complete_database",
            "ok",
            "retry",
            "write_authorized",
        )
    )


def test_equal_keys_preserve_physical_order_and_unknown_keys_do_not_create_objects():
    graph = st._read(drawing((("42", "FF"), ("41", "FF"), ("43", "0"))))
    assert graph.orders["1"] == ("41", "42", "43")
    assert graph.counts()["duplicate_keys_within_tables"] == 1
    assert "FF" not in graph.idx.ids
    assert st._read(drawing(())).counts()["empty_tables"] == 1
    coincident = st._read(drawing((("41", "2"),)))
    assert coincident.counts()["keys_matching_insert_target_by_value"] == 1
    wrong = drawing((("41", "2"),))
    row(wrong, "BLOCK_RECORD", 1).pop(4)
    with pytest.raises(ValueError):
        st._read(wrong)


@pytest.mark.parametrize(
    "pairs",
    [
        (("41", "1"), ("41", "2")),
        (("44", "41"),),
        (("51", "41"),),
        (("52", "41"),),
        (("FF", "0"),),
        (("0", "41"),),
        (("E", "1"),),
        (("1", "41"),),
        (("41", "-1"),),
        (("41", ""),),
        (("42", "A" * 17),),
        (("43", "ZZ"),),
    ],
)
def test_only_distinct_direct_members_can_be_sorted(pairs):
    with pytest.raises(ValueError):
        st._read(drawing(pairs, child=True))


@pytest.mark.parametrize(
    ("kind", "pos", "tag"),
    [
        ("SORTENTSTABLE", 1, (5, "41")),
        ("SORTENTSTABLE", 2, (102, "{OTHER")),
        ("SORTENTSTABLE", 3, (330, "C")),
        ("SORTENTSTABLE", 5, (330, "C")),
        ("SORTENTSTABLE", 6, (100, "AcDbEntity")),
        ("SORTENTSTABLE", 7, (330, "2")),
        ("SORTENTSTABLE", 8, (330, "41")),
        ("SORTENTSTABLE", 9, (331, "42")),
        ("DICTIONARY", 2, (330, "2")),
        ("DICTIONARY", 6, (3, "other")),
        ("DICTIONARY", 7, (350, "E")),
        ("DICTIONARY", 7, (360, "F")),
        ("BLOCK_RECORD", 3, (360, "E")),
        ("BLOCK_RECORD", 2, (102, "{ACAD_REACTORS")),
        ("LAYOUT", 5, (330, "2")),
        ("INSERT", 4, (2, "other")),
        ("INSERT", 2, (330, "2")),
        ("ATTRIB", 2, (330, "1")),
        ("SEQEND", 2, (330, "1")),
        ("POINT", 2, (330, "1")),
    ],
)
def test_substitution_and_broken_backlinks_rejected(kind, pos, tag):
    rows = drawing(child=True)
    row(rows, kind)[pos] = tag
    with pytest.raises(ValueError):
        st._read(rows)


def test_attachment_chain_never_increases_member_count():
    graph = st._read(drawing(child=True))
    assert graph.counts()["subordinate_entities_excluded"] == 2
    assert graph.counts()["all_direct_entities"] == 4
    for kind in ("ATTRIB", "SEQEND", "EOF", "ENDTAB", "DICTIONARY", "SORTENTSTABLE", "ENDBLK"):
        rows = drawing(child=True)
        rows.remove(row(rows, kind))
        with pytest.raises(ValueError):
            st._read(rows)


def test_named_group_pair_and_payload_boundaries():
    assert st._read(drawing(thumbnail=True)).counts()["layout_thumbnail_records"] == 1
    rows = drawing(thumbnail=True)
    row(rows, "ACDSRECORD")[-1] = (310, b"c")
    with pytest.raises(ValueError):
        st._read(rows)
    rows = drawing()
    row(rows, "SORTENTSTABLE").pop()
    with pytest.raises(ValueError):
        st._read(rows)
    rows = drawing()
    row(rows, "DICTIONARY").extend([(3, "ACAD_SORTENTS"), (360, "F")])
    with pytest.raises(ValueError):
        st._read(rows)


def test_bounds_and_late_owner(monkeypatch):
    rows = drawing()
    row(rows, "INSERT").append((330, "1"))
    with pytest.raises(ValueError):
        st._read(rows)
    monkeypatch.setattr(st, "MAX_PAIRS", 1)
    with pytest.raises(ValueError):
        st._read(drawing())


def test_pair_sequence_changes_are_distinct_from_order_and_key_changes():
    graph = st._read(drawing())
    reverse = st._read(drawing((("42", "0"), ("41", "42"))))
    result = st._compare(graph, reverse)
    assert result["status"] == "differences"
    assert result["changed_pair_sequences"] == 1
    assert result["changed_loader_orders"] == result["changed_key_assignments"] == 0
    different = st._read(drawing((("41", "FF"), ("42", "0"))))
    result = st._compare(graph, different)
    assert result["changed_loader_orders"] == result["changed_key_assignments"] == 1


class Layout(list):
    def get_redraw_order(self):
        return self.pairs

    def entities_in_redraw_order(self):
        return self.order


class Dictionary(dict):
    pass


def loaded():
    def entity(handle, owner, kind):
        return SimpleNamespace(
            dxf=SimpleNamespace(handle=handle, owner=owner), dxftype=lambda: kind
        )

    insert = entity("41", "1", "INSERT")
    insert.dxf.name = "private"
    insert.block = lambda: SimpleNamespace(block_record_handle="2")
    line = entity("42", "1", "LINE")
    arc = entity("43", "1", "ARC")
    table = entity("E", "D", "SORTENTSTABLE")
    table.dxf.block_record_handle = "1"
    extension = Dictionary(ACAD_SORTENTS=table)
    extension.dictionary = entity("D", "1", "DICTIONARY")
    block = Layout([insert, line, arc])
    block.block_record = SimpleNamespace(has_extension_dict=True, extension_dict=extension)
    block.block_record_handle = "1"
    block.pairs = (("41", "42"), ("42", "0"))
    block.order = [insert, arc, line]
    db = {e.dxf.handle: e for e in (insert, line, arc, table, extension.dictionary)}
    return SimpleNamespace(entitydb=db, modelspace=lambda: block, blocks={"*Model_Space": block})


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.modelspace().reverse(),
        lambda d: d.modelspace().order.reverse(),
        lambda d: setattr(d.entitydb["42"].dxf, "owner", "2"),
        lambda d: setattr(d.entitydb["41"], "block", lambda: None),
        lambda d: setattr(d.entitydb["D"].dxf, "owner", "2"),
        lambda d: setattr(d.entitydb["E"].dxf, "block_record_handle", "2"),
        lambda d: setattr(d.modelspace(), "pairs", (("41", "42"),)),
        lambda d: setattr(d.modelspace().block_record, "has_extension_dict", False),
    ],
)
def test_cross_check_requires_physical_order_mapping_and_loaded_ownership(change):
    graph = st._read(drawing())
    doc = loaded()
    st._decoded(graph, doc)
    change(doc)
    with pytest.raises(ValueError):
        st._decoded(graph, doc)


def test_paths_never_reveal_drawing_content(capsys):
    before = logging.root.manager.disable
    assert st.main(["../private", "other"]) == 1
    text = capsys.readouterr()
    assert not text.err and json.loads(text.out) == {"status": "unverified"}
    assert logging.root.manager.disable == before
