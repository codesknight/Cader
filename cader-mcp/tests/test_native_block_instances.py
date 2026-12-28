"""Deterministic INSERT correspondence. No live CAD or corpus required."""

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
try:
    import native_block_instances as inst
finally:
    sys.path.pop(0)


def drawing(change=""):
    parent = "private-fixture"
    child = "leaf"
    targets = ["42", "41"] if change in ("reverse", "both") else ["41", "42"]
    nested = ["31"]
    if change == "cycle":
        targets.append("31")
        nested = []
    if change == "dangling":
        targets.append("ABC")
    if change == "absent":
        nested = []
    if change == "conflict":
        targets.append("31")

    def section(key, body):
        return [(0, "SECTION"), (2, key), *body, (0, "ENDSEC")]

    def entity(kind, key, owner):
        return [(0, kind), (5, key), (330, owner), (100, "AcDbEntity"), (8, "0")]

    table = [(0, "TABLE"), (2, "BLOCK_RECORD")]
    blocks = []
    for h, name, links in (("1", "*Model_Space", []), ("2", parent, targets), ("3", child, nested)):
        table += [(0, "BLOCK_RECORD"), (5, h), (2, name)]
        if h == "1":
            table += [(340, "10")]
        if links:
            table += [(102, "{BLKREFS"), *((331, k) for k in links), (102, "}")]
        x = 2 if change in ("base", "both") else 1
        blocks += [
            (0, "BLOCK"),
            (5, h + "A"),
            (330, h),
            (2, name),
            (70, 4 if h == "2" and change == "external" else 0),
            (10, x if h == "2" else 0),
            (20, int(h == "2")),
        ]
        if h == "2":
            blocks += entity("INSERT", "31", h) + [
                (100, "AcDbBlockReference"),
                (2, parent if change in ("cycle", "mismatch") else child),
                (10, 4),
                (20, 3),
                (41, 2),
                (42, 1),
                (50, 180 if change == "angle" else 90),
            ]
        if h == "3":
            line = entity("LINE", "34", "1" if change == "owner" else h) + [
                (100, "AcDbLine"),
                (10, 0),
                (20, 0),
                (11, 2 if change == "endpoint" else 1),
                (21, 0),
            ]
            if change == "style":
                line.append((6, "new"))
            extra = entity("POINT", "35", h) + [(100, "AcDbPoint"), (10, 3), (20, 0)]
            if change in ("order", "with_point"):
                blocks += extra + line if change == "order" else line + extra
            else:
                blocks += line
            if change == "unsupported":
                blocks += entity("UNLISTED", "36", h)
        blocks += [(0, "ENDBLK"), (5, h + "B"), (330, h)]
    table += [(0, "ENDTAB")]
    roots = []
    for h in ("41", "42"):
        roots += entity("INSERT", h, "1") + [
            (100, "AcDbBlockReference"),
            (2, parent),
            (10, 10),
            (20, 20),
            (41, -2),
            (42, 3),
        ]
    rows = [
        *section("HEADER", [(9, "$ACADVER"), (1, "AC1021")]),
        *section("CLASSES", []),
        *section("TABLES", table),
        *section("BLOCKS", blocks),
        *section("ENTITIES", roots),
        *section("OBJECTS", []),
        (0, "EOF"),
    ]
    return "".join(f"{k}\n{v}\n" for k, v in rows).encode("ascii")


def frame(data):
    return inst.Frame(inst.exports._index(data)).build(data)


def test_nested_base_rotation_reflection_and_coverage():
    left = frame(drawing())
    checks = inst._compare(left, frame(drawing()))
    assert checks["status"] == "consistent_within_scope"
    assert checks["compared_point_sets"] == 6
    for root in ("41", "42"):
        start, end = left.nodes[(root, "31", "34")].points
        assert start == pytest.approx((4, 26, 0))
        assert end == pytest.approx((4, 32, 0))
    stats = left.coverage()
    assert stats["distinct_reached_members"] == stats["distinct_checked_members"] == 2
    assert stats["expanded_insert_instances"] == 4
    assert stats["expanded_leaf_instances"] == 2
    assert stats["checked_by_type"] == {"LINE": 2}
    assert stats["max_insert_depth"] == 2
    assert stats["insert_transforms"] == {
        "mirrored_xy": 2,
        "nonuniform_xy": 4,
        "offset_base": 2,
        "rotated": 2,
        "scaled": 4,
    }
    assert "private-fixture" not in json.dumps([stats, checks])


@pytest.mark.parametrize(
    ("change", "sets", "fields"),
    [("base", 6, 0), ("angle", 4, 1), ("endpoint", 2, 1), ("style", 0, 1), ("both", 6, 0)],
)
def test_same_names_handles_and_targets_do_not_establish_equality(change, sets, fields):
    result = inst._compare(frame(drawing()), frame(drawing(change)))
    assert result["status"] == "differences"
    assert result["changed_point_sets"] == sets
    assert result["changed_member_or_insert_fields"] == fields
    assert result["reverse_order_only_definitions"] == 0


def test_permuting_reverse_links_is_distinct_from_reordering_members():
    result = inst._compare(frame(drawing()), frame(drawing("reverse")))
    assert result["status"] == "consistent_except_reverse_order"
    assert result["reverse_order_only_definitions"] == 1
    assert result["reverse_order_changed_positions"] == 2
    assert result["changed_member_sequence_or_set"] == 0
    result = inst._compare(frame(drawing("with_point")), frame(drawing("order")))
    assert result["status"] == "differences"
    assert result["changed_member_sequence_or_set"] == 1
    assert result["changed_point_sets"] == 0
    result = inst._compare(frame(drawing("with_point")), frame(drawing()))
    assert result["status"] == "differences"
    assert result["missing_instance_paths"] == 2


def test_unrecognized_members_have_no_geometry_claim_or_raw_labels():
    left = frame(drawing("unsupported"))
    checks = inst._compare(left, frame(drawing("unsupported")))
    assert checks["status"] == "partial"
    assert checks["unsupported_common_paths"] == 2
    assert checks["compared_point_sets"] == 6
    assert left.coverage()["distinct_unsupported_members"] == 1
    assert "UNLISTED" not in json.dumps([checks, left.coverage()])


@pytest.mark.parametrize(
    "change", ["owner", "cycle", "dangling", "absent", "conflict", "mismatch", "external"]
)
def test_graph_ambiguities_rejected(change):
    with pytest.raises(ValueError):
        frame(drawing(change))


@pytest.mark.parametrize(
    "suffix",
    [
        b"330\n3\n",
        b"210\n0\n",
        b"210\n0\n220\n0\n230\n-1\n",
        b"71\n2\n",
        b"66\n1\n",
        b"43\n0\n",
        b"50\n30\n",
        b"39\n1\n",
        b"43\nnan\n",
        b"5\n44\n",
    ],
)
def test_unhandled_or_malformed_transforms_rejected(suffix):
    with pytest.raises(ValueError):
        frame(drawing().replace(b"50\n90\n", b"50\n90\n" + suffix))


@pytest.mark.parametrize("constant", ["MAX_TAGS", "MAX_NODES", "MAX_DEPTH", "MAX_EXPANDED_TAGS"])
def test_expansion_bounds(monkeypatch, constant):
    monkeypatch.setattr(inst, constant, 1)
    with pytest.raises(ValueError):
        frame(drawing())


def test_anchor_sets_are_not_a_renderer():
    center = [(10, 3), (20, 2)]
    assert inst._shape([(0, "POINT"), *center]) == ((3, 2, 0),)
    assert inst._shape([(0, "TEXT"), *center, (11, 9), (21, 0)]) == ((3, 2, 0), (9, 0, 0))
    assert inst._shape([(0, "CIRCLE"), *center, (40, 5)]) == ((3, 2, 0), (8, 2, 0), (3, 7, 0))
    arc = inst._shape([(0, "ARC"), *center, (40, 5), (50, 90), (51, 180)])
    assert arc[-2] == pytest.approx((3, 7, 0))
    assert arc[-1] == pytest.approx((-2, 2, 0))
    assert inst._shape([(0, "POINT"), *center, (39, 1)]) == ()
    with pytest.raises(ValueError):
        inst._shape([(0, "CIRCLE"), *center, (40, -5)])
    with pytest.raises(ValueError):
        inst._shape([(0, "LINE"), *center, (11, 4)])


def test_independent_matrix_or_owner_disagreement_rejected():
    def insert(owner, target, transform):
        return SimpleNamespace(
            dxftype=lambda: "INSERT",
            dxf=SimpleNamespace(owner=owner),
            block=lambda: SimpleNamespace(block_record_handle=target),
            matrix44=lambda: SimpleNamespace(transform=transform),
        )

    root = insert("1", "2", lambda p: (12 - 2 * p[0], 17 + 3 * p[1], p[2]))
    nested = insert("2", "3", lambda p: (4 - p[1], 3 + 2 * p[0], p[2]))
    line = SimpleNamespace(
        dxftype=lambda: "LINE", dxf=SimpleNamespace(owner="3", start=(0, 0, 0), end=(1, 0, 0))
    )
    doc = SimpleNamespace(entitydb={"41": root, "42": root, "31": nested, "34": line})
    left = frame(drawing())
    assert inst._independent(left, doc) == 6
    line.dxf.owner = "2"
    with pytest.raises(ValueError):
        inst._independent(left, doc)
    line.dxf.owner = "3"
    line.dxf.end = (1, 0.001, 0)
    with pytest.raises(ValueError):
        inst._independent(left, doc)


@pytest.mark.parametrize("args", [[], ["../private-fixture", "other"], ["private-fixture"] * 2])
def test_cli_refusal_is_redacted_and_restores_logging(args, capsys):
    before = logging.root.manager.disable
    assert inst.main(args) == 1
    capture = capsys.readouterr()
    assert json.loads(capture.out) == {"status": "unverified"}
    assert capture.err == ""
    assert logging.root.manager.disable == before
