"""A legacy count is neither an updated receipt nor a license to invent a block."""

import json
import logging
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
try:
    import native_unnamed_projection as proj
finally:
    sys.path.pop(0)


def stream():
    return [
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
        [(0, "BLOCK_RECORD"), (5, "2"), (2, ""), (340, "0"), (70, 0)],
        [(0, "ENDTAB")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "BLOCKS")],
        [(0, "BLOCK"), (5, "11"), (330, "1"), (2, "*Model_Space")],
        [(0, "ENDBLK"), (5, "12"), (330, "1")],
        [(0, "BLOCK"), (5, "21"), (330, "2"), (2, ""), (3, ""), (70, 0)],
        [(0, "LINE"), (5, "31"), (330, "2"), (10, 1), (20, 2), (11, 3), (21, 4), (31, 0)],
        [(0, "TEXT"), (5, "32"), (330, "2"), (10, 3), (20, 2), (40, 3), (1, "hidden")],
        [(0, "ENDBLK"), (5, "22"), (330, "2")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "ENTITIES")],
        [(0, "POINT"), (5, "41"), (330, "1")],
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
            (331, "41"),
            (5, "0"),
        ],
        [(0, "ENDSEC")],
        [(0, "EOF")],
    ]


def rows(data, kind):
    return [r for r in data if r[0] == (0, kind)]


def inventories():
    old = {
        "layouts": 1,
        "block_records": 2,
        "layers": 1,
        "styles": 1,
        "types": {"POINT": 1},
        "entities": 1,
        "labels": 0,
    }
    new = dict(
        old,
        types={"POINT": 1, "LINE": 1, "TEXT": 1},
        entities=3,
        labels=1,
        block_index={
            "scope": "unnamed_definition",
            "members": 2,
            "types": {"LINE": 1, "TEXT": 1},
            "review_only": True,
            "write_authorized": False,
            "complete_database": False,
        },
    )
    return old, new


def test_receipts_are_compared_with_their_exact_historical_basis():
    source = stream()
    data = proj._physical(source)
    assert data.blank == "2" and "" not in data.graph.idx.names
    assert data.graph.idx.records["2"] == ""
    old, new = inventories()
    frozen = deepcopy((old, new))
    assert proj._reconcile(data, old, new, old) == "unprojected"
    assert proj._reconcile(data, old, new, new) == "projected"
    assert (old, new) == frozen
    assert source == stream()
    with pytest.raises(ValueError):
        proj.sorts._read(source)


@pytest.mark.parametrize(
    ("kind", "position", "item"),
    [
        ("BLOCK_RECORD", 2, (2, " ")),
        ("BLOCK_RECORD", 2, (2, "renamed")),
        ("BLOCK_RECORD", 3, (340, "A")),
        ("BLOCK_RECORD", 4, (70, 1)),
        ("BLOCK", 3, (2, "replacement")),
        ("BLOCK", 4, (3, "replacement")),
        ("BLOCK", 5, (70, 1)),
        ("BLOCK", 5, (70, 4)),
        ("BLOCK", 2, (330, "1")),
        ("ENDBLK", 2, (330, "1")),
        ("LINE", 2, (330, "1")),
        ("LINE", 1, (5, "32")),
        ("TEXT", 0, (0, "ATTRIB")),
        ("LINE", 0, (0, "HATCH")),
        ("POINT", 2, (330, "2")),
        ("SORTENTSTABLE", 8, (331, "31")),
        ("SORTENTSTABLE", 7, (330, "2")),
        ("DICTIONARY", 2, (330, "2")),
        ("LAYOUT", -1, (330, "2")),
    ],
)
def test_unproven_name_boundaries_or_ownership_are_not_reconstructed(kind, position, item):
    source = stream()
    rows(source, kind)[-1][position] = item
    with pytest.raises(ValueError):
        proj._physical(source)


@pytest.mark.parametrize(
    ("kind", "item"),
    [
        ("BLOCK_RECORD", [(102, "{BLKREFS"), (331, "41"), (102, "}")]),
        ("BLOCK_RECORD", [(102, "{ACAD_XDICTIONARY"), (360, "D"), (102, "}")]),
        ("BLOCK", [(1, "external")]),
        ("LINE", [(67, 1)]),
        ("LINE", [(330, "2")]),
        ("LINE", [(66, 1)]),
        ("LINE", [(5, "33")]),
    ],
)
def test_conflicting_extra_fields_refused(kind, item):
    source = stream()
    rows(source, kind)[-1].extend(item)
    with pytest.raises(ValueError):
        proj._physical(source)


def test_missing_body_duplicate_blank_or_truncated_export_refused():
    duplicate = stream()
    duplicate.insert(8, [(0, "BLOCK_RECORD"), (5, "3"), (2, ""), (340, "0"), (70, 0)])
    for source in (
        stream()[:-1],
        stream() + [[(0, "EOF")]],
        duplicate,
        [r for r in stream() if r[0][1] not in ("LINE", "TEXT")],
    ):
        with pytest.raises(ValueError):
            proj._physical(source)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda a, b: dict(a, entities=3),
        lambda a, b: dict(a, labels=1),
        lambda a, b: dict(a, types={"LINE": 1}),
        lambda a, b: dict(a, block_index={}),
        lambda a, b: dict(a, extra=1),
        lambda a, b: dict(b, entities=1),
        lambda a, b: dict(b, block_index=dict(b["block_index"], write_authorized=True)),
        lambda a, b: dict(b, block_index=dict(b["block_index"], members=1)),
        lambda a, b: dict(b, block_index=dict(b["block_index"], review_only=False)),
        lambda a, b: dict(b, block_index=dict(b["block_index"], types={"LINE": 2})),
        lambda a, b: {k: v for k, v in b.items() if k != "block_index"},
    ],
)
def test_count_or_metadata_replacement_never_rebases_old_receipts(mutation):
    old, new = inventories()
    with pytest.raises(ValueError):
        proj._reconcile(proj._physical(stream()), old, new, mutation(old, new))


def test_both_measurements_are_required_even_when_the_recorded_counts_match():
    old, new = inventories()
    data = proj._physical(stream())
    with pytest.raises(ValueError):
        proj._reconcile(data, old, dict(new, entities=4), old)
    with pytest.raises(ValueError):
        proj._reconcile(data, dict(old, types={"POINT": 2}), new, new)


def test_pair_comparison_reports_basis_difference_and_detects_substitutions():
    a = proj.Snapshot(proj._physical(stream()), "unprojected", 1, 1, 3, 1)
    b = proj.Snapshot(proj._physical(stream()), "projected", 3, 1, 3, 1)
    result = proj._compare(a, b)
    assert result["status"] == "same_projection_scope" and not result["matching_receipt_basis"]
    assert result["left"]["recorded_delta_to_projection"] == 2
    assert result["right"]["recorded_delta_to_projection"] == 0
    assert "hidden" not in json.dumps(result)
    assert not any(
        result[k]
        for k in (
            "receipt_replaced",
            "block_name_inferred",
            "engineering_verified",
            "source_btr_state_verified",
            "complete_database",
            "write_authorized",
            "ok",
            "retry",
        )
    )
    b.physical.body["32"][-1] = (1, "altered")
    result = proj._compare(a, b)
    assert result["status"] == "differences" and not result["same_unnamed_member_fields"]


class Block(list):
    def __init__(self, owner, name, members):
        super().__init__(members)
        self.name = name
        self.block_record_handle = owner
        self.block = SimpleNamespace(dxf=SimpleNamespace(handle=owner + "1"))
        self.endblk = SimpleNamespace(dxf=SimpleNamespace(handle=owner + "2"))


def document(projected):
    def entity(h, owner, kind, **attrs):
        return SimpleNamespace(
            dxftype=lambda: kind, dxf=SimpleNamespace(handle=h, owner=owner, **attrs)
        )

    point = entity("41", "1", "POINT")
    line = entity("31", "2", "LINE", start=(1, 2, 0), end=(3, 4, 0))
    text = entity("32", "2", "TEXT", insert=(3, 2, 0), height=3, text="hidden")
    return SimpleNamespace(
        blocks=[
            Block("1", "*Model_Space", [point]),
            Block("2", "", [line, text] if projected else []),
        ],
        entitydb={"41": point, "31": line, "32": text},
        layouts=[1],
        layers=[1],
        styles=[1],
    )


@pytest.mark.parametrize("projected", [False, True])
def test_entitydb_members_and_ordered_layout_are_distinct(monkeypatch, projected):
    # The existing graph module exercises sort tables separately.
    monkeypatch.setattr(proj.sorts, "_decoded", lambda *_: None)
    data = proj._physical(stream())
    doc = document(projected)
    proj._membership(data, doc, projected)
    if not projected:
        assert proj._bare_inventory(doc) == inventories()[0]
    with pytest.raises(ValueError):
        proj._membership(data, doc, not projected)
    doc.entitydb["31"].dxf.end = (0, 0, 0)
    with pytest.raises(ValueError):
        proj._membership(data, doc, projected)


@pytest.mark.parametrize(
    "fault",
    [
        lambda doc: doc.blocks[1].reverse(),
        lambda doc: setattr(doc.blocks[1], "name", "fallback"),
        lambda doc: setattr(doc.blocks[1].block.dxf, "handle", "33"),
        lambda doc: setattr(doc.entitydb["32"].dxf, "text", "substituted"),
        lambda doc: setattr(doc.entitydb["32"].dxf, "owner", "1"),
    ],
)
def test_loaded_renaming_reordering_and_boundary_substitution_refused(monkeypatch, fault):
    monkeypatch.setattr(proj.sorts, "_decoded", lambda *_: None)
    doc = document(True)
    fault(doc)
    with pytest.raises(ValueError):
        proj._membership(proj._physical(stream()), doc, True)


@pytest.mark.parametrize("kind", ["DIMENSION", "INSERT"])
def test_references_out_of_the_unnamed_body_need_their_own_evidence(kind):
    data = stream()
    target = "*D7" if kind == "DIMENSION" else "named"
    record = [(0, "BLOCK_RECORD"), (5, "3"), (2, target), (340, "0")]
    if kind == "INSERT":
        record.extend([(102, "{BLKREFS"), (331, "33"), (102, "}")])
    data.insert(data.index(rows(data, "ENDTAB")[0]), record)
    last = data.index(rows(data, "ENDBLK")[-1])
    member = [(0, kind), (5, "33"), (330, "2"), (2, target), (10, 5), (20, 4)]
    data.insert(last, member)
    definition = [(0, "BLOCK"), (5, "34"), (330, "3"), (2, target), (70, int(kind == "DIMENSION"))]
    data[last + 2 : last + 2] = [definition, [(0, "ENDBLK"), (5, "35"), (330, "3")]]
    physical = proj._physical(data)
    links = physical.dimensions if kind == "DIMENSION" else physical.graph.idx.reverse
    assert links["33"] == "3"
    member[3] = (2, "")
    with pytest.raises(ValueError):
        proj._physical(data)
    member[3] = (2, target)
    if kind == "DIMENSION":
        definition[-1] = (70, 0)
    else:
        record[-2] = (331, "31")
    with pytest.raises(ValueError):
        proj._physical(data)


@pytest.mark.parametrize("tag", [(11, float("inf")), (40, 0.0), (10, 3.0)])
def test_invalid_unnamed_measurements_are_rejected(tag):
    data = stream()
    text = rows(data, "TEXT")[0]
    if tag[0] == 40:
        text[-2] = tag
    else:
        text.append(tag)
    with pytest.raises(ValueError):
        proj._physical(data)


def test_redacted_cli_exit_restores_logging(capsys):
    before = logging.root.manager.disable
    assert proj.main(["../secret", "other"]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"status": "unverified"}
    assert not captured.err and logging.root.manager.disable == before
