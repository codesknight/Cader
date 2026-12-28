"""Directed centerline and width offsets, independent of native CAD."""

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
try:
    import native_polyline_instances as poly
finally:
    sys.path.pop(0)


def segment(bulge=0, ending=0, width=1):
    row = [
        (0, "LWPOLYLINE"),
        (5, "31"),
        (330, "2"),
        (100, "AcDbEntity"),
        (8, "private"),
        (100, "AcDbPolyline"),
        (90, 2),
        (70, 0),
    ]
    if width is None:
        return row + [(10, 0), (20, 0), (40, 0), (41, 2), (10, 2), (20, 0), (40, 9), (41, 8)]
    return row + [(43, width), (10, 0), (20, 0), (42, bulge), (10, 2), (20, 0), (42, ending)]


def drawing(member, scale=-2):
    def section(kind, body):
        return [(0, "SECTION"), (2, kind), *body, (0, "ENDSEC")]

    tables = [
        (0, "TABLE"),
        (2, "BLOCK_RECORD"),
        (0, "BLOCK_RECORD"),
        (5, "1"),
        (2, "*Model_Space"),
        (340, "10"),
        (0, "BLOCK_RECORD"),
        (5, "2"),
        (2, "fixture"),
        (102, "{BLKREFS"),
        (331, "41"),
        (102, "}"),
        (0, "ENDTAB"),
    ]
    blocks = []
    for owner, name in (("1", "*Model_Space"), ("2", "fixture")):
        blocks += [(0, "BLOCK"), (5, owner + "1"), (330, owner), (2, name), (10, 0), (20, 0)]
        if owner == "2":
            blocks += member
        blocks += [(0, "ENDBLK"), (5, owner + "2"), (330, owner)]
    roots = [
        (0, "INSERT"),
        (5, "41"),
        (330, "1"),
        (100, "AcDbEntity"),
        (8, "0"),
        (100, "AcDbBlockReference"),
        (2, "fixture"),
        (10, 0),
        (20, 0),
        (41, scale),
        (42, 3),
    ]
    rows = [
        *section("HEADER", [(9, "$ACADVER"), (1, "AC1021")]),
        *section("CLASSES", []),
        *section("TABLES", tables),
        *section("BLOCKS", blocks),
        *section("ENTITIES", roots),
        *section("OBJECTS", []),
        (0, "EOF"),
    ]
    return "".join(f"{k}\n{v}\n" for k, v in rows).encode("ascii")


def build(member, scale=-2):
    raw = drawing(member, scale)
    return poly.Frame(poly.exports._index(raw)).build(raw)


@pytest.mark.parametrize("bulge", [-2, -1, -0.5, 0, 0.5, 1, 2, 1e5])
def test_signed_sagitta_and_mirrored_half_widths(bulge):
    raw = poly._segment(segment(bulge))
    local = tuple(poly._local(raw))
    assert len(local) == 15
    assert local[0] == pytest.approx((0, 0, 0))
    assert local[-3] == pytest.approx((2, 0, 0), abs=1e-7)
    assert local[6] == pytest.approx((1, -bulge, 0), abs=1e-7)
    assert local[7] == pytest.approx((1, -bulge + 0.5, 0), abs=1e-7)
    assert local[8] == pytest.approx((1, -bulge - 0.5, 0), abs=1e-7)
    frame = build(segment(bulge))
    sample = frame.samples["41", "31"]
    assert sample.mirrored
    assert sample.points[6] == pytest.approx((-2, -3 * bulge, 0), abs=1e-7)
    assert frame.counts()["expanded_mirrored_arcs"] == int(bulge != 0)
    assert frame.counts()["distinct_major_arcs"] == int(abs(bulge) > 1)
    assert frame.counts()["distinct_minor_arcs"] == int(0 < abs(bulge) < 1)
    assert frame.counts()["distinct_negative_bulges"] == int(bulge < 0)


def test_taper_uses_only_the_first_outgoing_width_pair():
    sample = build(segment(width=None)).samples["41", "31"]
    assert sample.segment.terminal == (9, 8, 0)
    for i in range(5):
        center, left, right = sample.points[3 * i : 3 * i + 3]
        assert center == pytest.approx((-i, 0, 0))
        assert left == pytest.approx((-i, 0.75 * i, 0))
        assert right == pytest.approx((-i, -0.75 * i, 0))
    constant = [(k, v) for k, v in segment() if k != 42]
    assert build(constant).counts()["distinct_straights"] == 1


def test_padded_decimal_integer_tags_accept_spaces_only():
    row = segment(1)
    row[6:8] = [(90, "        2"), (70, "     0")]
    assert build(row).samples == build(segment(1)).samples
    for bad in ("2.0", "  02", "\t2", "2 ", "  20"):
        row[6] = (90, bad)
        with pytest.raises(ValueError):
            build(row)


def test_old_baseline_and_terminal_fields_remain_visible():
    left = build(segment(1, -2))
    right = build(segment(1, 3))
    assert left.samples["41", "31"].points == right.samples["41", "31"].points
    assert left.counts()["distinct_nonzero_terminal_fields"] == 1
    baseline = poly.blocks._compare(left, left)
    assert baseline["status"] == "partial" and baseline["unsupported_common_paths"] == 1
    result = poly.blocks._compare(left, right)
    assert result["changed_member_or_insert_fields"] == 1
    assert result["status"] == "differences"


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r[:-1],
        lambda r: r + [(330, "2")],
        lambda r: r + [(40, 1)],
        lambda r: r[:6] + [(90, 3)] + r[7:],
        lambda r: r[:7] + [(70, 1)] + r[8:],
        lambda r: r[:8] + [(38, 1)] + r[8:],
        lambda r: r[:9] + [(43, 1)] + r[9:],
        lambda r: r[:5] + [(100, "unknown")] + r[6:],
        lambda r: r[:12] + [(10, 0)] + r[13:],
        lambda r: r[:12] + [(20, 2), (10, 0)] + r[14:],
        lambda r: r[:12] + [(10, 2), (20, 0), (42, "nan")],
        lambda r: r[:8] + [(210, 0), (220, 0), (230, -1)] + r[8:],
        lambda r: segment(width=-2),
        lambda r: segment(width=0),
        lambda r: segment(bulge=1, width=2),
        lambda r: segment(bulge=1e-12),
        lambda r: segment(bulge=1e10),
        lambda r: segment(width=None)[:-1] + [(41, -1)],
    ],
)
def test_unsupported_or_ambiguous_vertex_stream_never_accepted(change):
    with pytest.raises(ValueError):
        build(change(segment(1)))


def test_budget_and_degenerate_world_rejected(monkeypatch):
    with pytest.raises(ValueError):
        poly._sample(poly._segment(segment()), poly.blocks.Transform(xx=0))
    monkeypatch.setattr(poly, "MAX_SEGMENTS", 0)
    with pytest.raises(ValueError):
        build(segment())


def test_bad_input_never_emits_source_details(capsys):
    before = logging.root.manager.disable
    assert poly.main(["../private", "candidate"]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"status": "unverified"}
    assert not captured.err and logging.root.manager.disable == before


def library_document(bulge, ending=0):
    pytest.importorskip("ezdxf")
    from ezdxf.entities import LWPolyline
    from ezdxf.math import Matrix44

    entity = LWPolyline.new(handle="31", owner="2", dxfattribs={"const_width": 1})
    entity.set_points([(0, 0, 0, 0, bulge), (2, 0, 0, 0, ending)], format="xyseb")
    insert = SimpleNamespace(
        dxf=SimpleNamespace(owner="1"),
        dxftype=lambda: "INSERT",
        block=lambda: SimpleNamespace(block_record_handle="2"),
        matrix44=lambda: Matrix44.scale(-2, 3, 1),
    )
    return SimpleNamespace(entitydb={"41": insert, "31": entity})


@pytest.mark.parametrize("bulge", [-2, -1, -0.5, 0, 0.5, 1, 2, 1e5])
def test_virtual_entities_and_graph_are_independent_controls(bulge):
    doc = library_document(bulge, 1)
    left = build(segment(bulge, 1))
    result = poly.study(left, build(segment(bulge, 1)), doc)
    assert result["status"] == "sampled_within_scope"
    assert result["reference_loader_segment_point_sets"] == 1
    assert result["base_checks"]["status"] == "partial"
    assert result["reference_segments"]["remaining_unsupported_paths"] == 0
    assert not any(
        result[k]
        for k in (
            "ok",
            "retry",
            "lossless_verified",
            "engineering_verified",
            "complete_database",
            "plot_verified",
            "write_authorized",
            "source_btr_state_verified",
            "independent_producer_verified",
            "geometry_verified",
        )
    )
    assert "private" not in json.dumps(result)
    right = build(segment(bulge, 1), scale=2)
    result = poly.study(left, right, doc)
    assert result["status"] == "differences"
    assert result["changed_handedness"] == result["changed_segment_samples"] == 1


def test_same_centerline_changed_stored_width_or_inert_field():
    doc = library_document(1, 1)
    left = build(segment(1, 1))
    result = poly.study(left, build(segment(1, 1, width=0.5)), doc)
    assert result["changed_segment_samples"] == 1
    result = poly.study(left, build(segment(1, 2)), doc)
    assert result["status"] == "differences"
    assert result["changed_segment_samples"] == 0
    with pytest.raises(ValueError):
        poly.study(left, left, library_document(1, 2))
    with pytest.raises(ValueError):
        poly.study(left, left, library_document(-1, 1))


def test_tolerance_does_not_hide_coordinate_rounding():
    doc = library_document(0)
    left = build(segment())
    row = segment()
    row[12] = (10, 2.000000001)
    result = poly.study(left, build(row), doc)
    assert result["nonidentical_points"] == 12
    assert 0 < result["points_over_1e_9"] <= 12
    assert result["points_outside_tolerance"] == result["changed_segment_samples"] == 0
    # The raw field gate is stricter than the world sample tolerance.
    assert result["status"] == "differences"


def test_unsupported_leaf_remains_unverified():
    row = [*segment(), (0, "PRIVATE_UNKNOWN"), (5, "32"), (330, "2")]
    result = poly.study(build(row), build(row), library_document_with_unknown())
    assert result["status"] == "partial"
    assert result["reference_segments"]["remaining_unsupported_paths"] == 1
    assert "PRIVATE_UNKNOWN" not in json.dumps(result)


def library_document_with_unknown():
    doc = library_document(0)
    doc.entitydb["32"] = SimpleNamespace(
        dxftype=lambda: "PRIVATE_UNKNOWN", dxf=SimpleNamespace(owner="2")
    )
    return doc
