"""No live drawings or document loader needed by these fixtures."""

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
try:
    import native_attribute_chains as ac
finally:
    sys.path.pop(0)


def fixture():
    rows = [
        [
            (0, "SECTION"),
            (2, "HEADER"),
            (9, "$ACADVER"),
            (1, "AC1032"),
            (9, "$TDINDWG"),
            (40, 1.0),
            (9, "$TDUSRTIMER"),
            (40, 2.0),
        ],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "CLASSES")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "TABLES")],
        [(0, "TABLE"), (2, "BLOCK_RECORD")],
        [(0, "BLOCK_RECORD"), (5, "1"), (2, "*Model_Space"), (340, "A")],
        [
            (0, "BLOCK_RECORD"),
            (5, "2"),
            (2, "private"),
            (102, "{BLKREFS"),
            (331, "41"),
            (331, "42"),
            (102, "}"),
        ],
        [(0, "ENDTAB")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "BLOCKS")],
    ]
    for key, name in (("1", "*Model_Space"), ("2", "private")):
        rows.extend(
            [
                [(0, "BLOCK"), (5, key + "1"), (330, key), (2, name), (70, 0)],
                [(0, "ENDBLK"), (5, key + "2"), (330, key)],
            ]
        )
    rows.extend([[(0, "ENDSEC")], [(0, "SECTION"), (2, "ENTITIES")]])
    for i in ("1", "2"):
        parent = "4" + i
        common = [(330, parent), (100, "AcDbEntity"), (8, "0")]
        rows.extend(
            [
                [
                    (0, "INSERT"),
                    (5, parent),
                    (330, "1"),
                    (100, "AcDbEntity"),
                    (8, "0"),
                    (100, "AcDbBlockReference"),
                    (66, 1),
                    (2, "private"),
                    (10, 0.0),
                    (20, 0.0),
                    (30, 0.0),
                ],
                [
                    (0, "ATTRIB"),
                    (5, "5" + i),
                    *common,
                    (100, "AcDbText"),
                    (10, 1.0),
                    (20, 2.0),
                    (30, 0.0),
                    (40, 1.0),
                    (1, "hidden"),
                    (100, "AcDbAttribute"),
                    (280, 0),
                    (2, "tag"),
                    (70, 1),
                    (280, 0),
                ],
                [(0, "SEQEND"), (5, "6" + i), *common],
            ]
        )
    rows.extend(
        [
            [(0, "ENDSEC")],
            [(0, "SECTION"), (2, "OBJECTS")],
            [(0, "LAYOUT"), (5, "A"), (330, "9"), (100, "AcDbLayout"), (71, 0), (330, "1")],
            [(0, "ENDSEC")],
            ac.HEADER.copy(),
            *ac._schemas(),
            [
                (0, "ACDSRECORD"),
                (90, 0),
                (2, "AcDbDs::ID"),
                (280, 10),
                (320, "A"),
                (2, "Thumbnail_Data"),
                (280, 15),
                (94, 129),
                (310, b"a" * 127),
                (310, b"bc"),
            ],
            [(0, "ENDSEC")],
            [(0, "EOF")],
        ]
    )
    return rows


def row(rows, kind, n=0):
    return [r for r in rows if r[0] == (0, kind)][n]


def loaded(evidence):
    items = {}
    for h, (_, attr, end) in evidence.attached.items():
        value = SimpleNamespace(
            dxftype=lambda: "ATTRIB",
            dxf=SimpleNamespace(
                handle=ac.one(attr, 5), owner=h, tag="tag", text="hidden", flags=1, insert=(1, 2, 0)
            ),
        )
        seq = SimpleNamespace(
            dxf=SimpleNamespace(handle=ac.one(end, 5), owner="1"), dxftype=lambda: "SEQEND"
        )
        items[h] = SimpleNamespace(
            dxftype=lambda: "INSERT",
            dxf=SimpleNamespace(handle=h, owner="1", name="private"),
            block=lambda: SimpleNamespace(block_record_handle="2"),
            attribs=[value],
            seqend=seq,
        )
        items[ac.one(attr, 5)] = value
        items[ac.one(end, 5)] = seq
    entities = [SimpleNamespace(tags=tags) for tags in ac._schemas()]
    entities.append(
        SimpleNamespace(
            flags=(90, 0),
            dxftype=lambda: "ACDSRECORD",
            sections=[evidence.data[-1][2:5], evidence.data[-1][5:]],
        )
    )
    return SimpleNamespace(
        entitydb=items,
        modelspace=lambda: SimpleNamespace(block_record_handle="1"),
        acdsdata=SimpleNamespace(section_info=ac.HEADER.copy(), entities=entities),
    )


def test_physical_and_loaded_owners_are_measured_separately():
    evidence = ac._read(fixture())
    doc = loaded(evidence)
    ac._decoded(evidence, doc)
    result = ac._compare(evidence, evidence, True)
    assert result["left"]["physical_seqend_insert_owners"] == 2
    assert result["left"]["loader_seqend_model_owners"] == 2
    assert result["left"]["invisible_attributes"] == 2
    assert result["left"]["thumbnail_bytes"] == 129
    assert result["status"] == "identical_exports"
    doc.entitydb["61"].dxf.owner = "41"
    ac._decoded(evidence, doc)
    assert evidence.normalized == 1
    assert not any(
        result[k]
        for k in (
            "source_btr_state_verified",
            "thumbnail_content_interpreted",
            "write_authorized",
            "retry",
            "ok",
            "lossless_verified",
            "complete_database",
            "independent_producer_verified",
            "engineering_verified",
        )
    )
    assert not any(secret in json.dumps(result) for secret in ("private", "hidden", "aaaaaaaaaa"))


@pytest.mark.parametrize(
    "fault",
    [
        lambda d: setattr(d.entitydb["61"].dxf, "owner", "42"),
        lambda d: setattr(d.entitydb["51"].dxf, "owner", "1"),
        lambda d: setattr(d.entitydb["51"].dxf, "text", "substitute"),
        lambda d: setattr(d.entitydb["51"].dxf, "tag", "alternate"),
        lambda d: setattr(d.entitydb["41"], "seqend", d.entitydb["62"]),
        lambda d: d.entitydb["41"].attribs.append(d.entitydb["52"]),
        lambda d: d.acdsdata.entities[-1].sections[-1].pop(),
        lambda d: d.acdsdata.entities[1].tags.reverse(),
        lambda d: setattr(d.acdsdata.entities[-1], "flags", (90, 1)),
    ],
)
def test_loaded_document_cannot_supersede_physical_ownership_or_payload(fault):
    evidence = ac._read(fixture())
    doc = loaded(evidence)
    fault(doc)
    with pytest.raises(ValueError):
        ac._decoded(evidence, doc)


@pytest.mark.parametrize(
    ("kind", "index", "replacement"),
    [
        ("ATTRIB", 2, (330, "42")),
        ("SEQEND", 2, (330, "1")),
        ("SEQEND", 2, (330, "42")),
        ("INSERT", 6, (66, 0)),
        ("INSERT", 7, (2, "other")),
        ("ATTRIB", 13, (2, "")),
        ("ATTRIB", 9, (40, float("nan"))),
        ("ATTRIB", 14, (70, 9)),
        ("SEQEND", 1, (5, "41")),
        ("BLOCK_RECORD", 3, (340, "B")),
        ("LAYOUT", -1, (330, "2")),
        ("LAYOUT", -2, (71, 1)),
        ("ACDSSCHEMA", 1, (90, 7)),
        ("ACDSSCHEMA", 2, (1, "wrong-profile")),
        ("ACDSRECORD", 1, (90, 1)),
        ("ACDSRECORD", 4, (320, "41")),
        ("ACDSRECORD", 5, (2, "unsupported")),
        ("ACDSRECORD", 7, (94, 128)),
        ("ACDSRECORD", 8, (310, b"a" * 126)),
        ("ACDSRECORD", 9, (310, b"")),
        ("ACDSRECORD", 9, (310, "bc")),
        ("ACDSRECORD", 9, (311, b"bc")),
    ],
)
def test_invalid_chains_or_layout_thumbnail_fail_closed(kind, index, replacement):
    rows = fixture()
    row(rows, kind)[index] = replacement
    with pytest.raises(ValueError):
        ac._read(rows)


@pytest.mark.parametrize("kind", ["SEQEND", "INSERT", "ATTRIB", "ACDSSCHEMA", "ACDSRECORD", "EOF"])
def test_missing_or_duplicate_records_are_rejected(kind):
    for duplicate in (False, True):
        rows = fixture()
        r = row(rows, kind)
        if duplicate:
            rows.insert(rows.index(r), r.copy())
        else:
            rows.remove(r)
        with pytest.raises(ValueError):
            ac._read(rows)


@pytest.mark.parametrize(
    ("timer", "permutation", "status"),
    [
        (True, False, "header_timer_changes_only"),
        (False, True, "reverse_permutation_only"),
        (True, True, "header_timers_and_reverse_permutation"),
    ],
)
def test_only_designated_timer_and_verified_reverse_order_are_classified(
    timer, permutation, status
):
    left = ac._read(fixture())
    rows = fixture()
    if timer:
        rows[0][-1] = (40, 10.0)
    if permutation:
        btr = row(rows, "BLOCK_RECORD", 1)
        btr[4:6] = reversed(btr[4:6])
    result = ac._compare(left, ac._read(rows), False)
    assert result["status"] == status
    assert result["header_timers_changed"] == int(timer)
    assert result["reverse_positions_changed"] == 2 * int(permutation)
    row(rows, "ATTRIB")[10] = (1, "different")
    result = ac._compare(left, ac._read(rows), False)
    assert result["status"] == "differences"
    assert result["attribute_chain_fields_changed"] == 1


def test_changed_payload_not_hidden_by_same_length_or_timer():
    left = ac._read(fixture())
    rows = fixture()
    rows[0][-1] = (40, 10.0)
    row(rows, "ACDSRECORD")[-1] = (310, b"cb")
    result = ac._compare(left, ac._read(rows), False)
    assert result["status"] == "differences"
    assert not result["thumbnail_payload_equal"]


@pytest.mark.parametrize("kind", ["ACDSRECORD", "ACDSSCHEMA", "ATTRIB", "SEQEND"])
def test_misplaced_records_in_objects_are_rejected(kind):
    rows = fixture()
    rows.insert(rows.index(row(rows, "LAYOUT")), row(rows, kind).copy())
    with pytest.raises(ValueError):
        ac._read(rows)


def test_each_loaded_handle_is_bound_to_its_physical_slot():
    evidence = ac._read(fixture())
    for key in ("41", "51", "61"):
        doc = loaded(evidence)
        doc.entitydb[key].dxf.handle = "AA"
        with pytest.raises(ValueError):
            ac._decoded(evidence, doc)


def test_timer_aliasing_overflow_and_row_budget(monkeypatch):
    rows = fixture()
    rows[0].extend([(9, "$TDINDWG"), (40, 10.0)])
    with pytest.raises(ValueError):
        ac._read(rows)
    rows = fixture()
    rows[0][-1] = (40, float("inf"))
    with pytest.raises(ValueError):
        ac._read(rows)
    monkeypatch.setattr(ac, "MAX_CHAINS", 1)
    with pytest.raises(ValueError):
        ac._read(fixture())
    monkeypatch.setattr(ac, "MAX_CHAINS", 2)
    monkeypatch.setattr(ac, "MAX_PAYLOAD", 128)
    with pytest.raises(ValueError):
        ac._read(fixture())


@pytest.mark.parametrize("args", [[], ["../private", "other"], ["private", "private"]])
def test_refusal_is_redacted(args, capsys):
    before = logging.root.manager.disable
    assert ac.main(args) == 1
    output = capsys.readouterr()
    assert json.loads(output.out) == {"status": "unverified"}
    assert not output.err and logging.root.manager.disable == before
