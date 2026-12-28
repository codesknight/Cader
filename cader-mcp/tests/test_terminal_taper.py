"""A recurring tapered outline is a drawing observation, not a verified junction."""

from collections import Counter

import pytest

from cader_mcp import terminal_taper
from cader_mcp.terminal_review import multi_stem_followup, review

ezdxf = pytest.importorskip("ezdxf")


def _read(doc):
    return review(doc, "a" * 64, "b" * 64)


def _row(change=None, *, scale=1, count=4):
    doc = ezdxf.new("R2018")
    model = doc.modelspace()
    doc.layers.add("OTHER")
    expected = {}
    for i in range(count):
        x = 60 * i
        direction = 1 if i % 2 == 0 or change == "shared" else -1

        def point(dx, y, x=x, direction=direction):
            return ((x + direction * dx) * scale, y * scale)

        def marker(dx, y, top, bottom, i=i):
            circle = model.add_circle(point(dx, y), 2 * scale)
            model.add_text(str(i + 1), dxfattribs={"insert": point(dx, y), "height": scale})
            model.add_line(point(dx, y - 2), point(dx, bottom))
            model.add_line(point(dx, y + 2), point(dx, top))
            return circle.dxf.handle

        h = marker(0, 0, 12, -9)
        if change == "shared":
            marker(6, 180, 190, 20)
        line = model.add_line(point(0, 12), point(6, 20))
        tip = (1.5, 14) if change == "off_center" else (3, 16)
        far = (15, 7) if change == "perpendicular" else (15, tip[1])
        branch = (point(*tip), point(*far))
        side = "end" if i & 1 else "start"
        other = model.add_line(*(branch[::-1] if side == "end" else branch))
        if change == "cross_layer":
            other.dxf.layer = "OTHER"
        if change == "second_hit":
            model.add_line(point(1.5, 14), point(2.5, 14))
        if change == "no_overlay":
            continue
        start, end = point(*tip), point(9, tip[1])
        if change == "perpendicular":
            end = point(9, 11.5)
        if change == "off_axis":
            end = point(9, 16.001)
        if change == "too_long":
            end = point(15, 16)
        if change == "opposite":
            end = point(1, 16)
        width = (2 + (i / 2 if change == "mixed" else 0)) * scale
        if change == "constant":
            widths = (width, width)
        elif change == "wide_tip":
            widths = (width, 0)
        else:
            widths = (0, width)
        narrow = "end" if i & 2 else "start"
        if narrow == "end":
            start, end = end, start
            widths = widths[::-1]
        poly = model.add_lwpolyline([(*start, *widths), (*end, 0, 0)], format="xyse")
        if change == "competing":
            model.add_lwpolyline([start, end])
        if change == "duplicate":
            model.add_entity(poly.copy())
        if change == "layer":
            poly.dxf.layer = "OTHER"
        if change == "split" and i > 1:
            for e in list(model)[-7:]:
                e.dxf.layer = "OTHER"
        if change == "hidden":
            poly.dxf.invisible = 1
        if change == "raised":
            poly.dxf.elevation = 1
        if change == "tilted":
            poly.dxf.extrusion = (0, 1, 0)
        if change == "thick":
            line.dxf.thickness = 1
        if change == "constant_override":
            poly.dxf.const_width = 0.5
        if change == "arc":
            poly[0] = (*start, *widths, 0.2)
        if change == "closed":
            poly.closed = True
        if change == "multisegment":
            poly.append(point(12, 16))
        expected[h] = (line.dxf.handle, other.dxf.handle, poly.dxf.handle, side, narrow)
    return doc, expected


@pytest.mark.parametrize("scale", [0.25, 1, 1000])
def test_independent_line_directions_reflections_and_dxf_reload(tmp_path, monkeypatch, scale):
    from cader_mcp.terminal_plan import review_blockers

    doc, expected = _row(scale=scale)
    path = tmp_path / "row.dxf"
    doc.saveas(path, fmt="bin" if scale == 1000 else "asc")
    doc = ezdxf.readfile(path)
    actual = _read(doc)
    monkeypatch.setattr(terminal_taper, "_MAX_ENTITIES", 0)
    baseline = _read(doc)
    assert len(actual["stem_contacts"]) == len(actual["multi_stem_paths"]) == 4
    assert review_blockers(actual, []) == review_blockers(baseline, [])
    assert not actual["candidates"] and not actual["write_authorized"]
    followup = multi_stem_followup(actual)
    assert followup.pop("tapered_overlays") == 4
    assert followup == multi_stem_followup(baseline)
    for hit in actual["stem_contacts"]:
        assert hit["relation"] == "other_endpoint_inside" and hit["same_layer"]
        line, other, poly, side, narrow = expected[hit["marker"]]
        assert (hit["line"], hit["other"]) == (line, other)
        assert hit.pop("tapered_overlay") == {
            "scope": "coincident_taper_geometry",
            "polyline": poly,
            "other_side": side,
            "tip_side": narrow,
            "length_ratio": 0.5,
            "width_ratio": pytest.approx(1 / 3),
            "peer_count": 3,
            "device_identity_verified": False,
            "electrical_verified": False,
            "write_authorized": False,
        }
    assert actual == baseline


@pytest.mark.parametrize(
    "change",
    [
        "no_overlay",
        "off_center",
        "off_axis",
        "perpendicular",
        "too_long",
        "opposite",
        "cross_layer",
        "second_hit",
        "constant",
        "wide_tip",
        "competing",
        "duplicate",
        "layer",
        "split",
        "hidden",
        "raised",
        "tilted",
        "thick",
        "constant_override",
        "arc",
        "closed",
        "multisegment",
        "mixed",
    ],
)
def test_incomplete_or_conflicting_geometry_still_requires_review(change):
    doc, _ = _row(change)
    report = _read(doc)
    assert report["stem_contacts"] and len(report["multi_stem_paths"]) == 4
    assert not any("tapered_overlay" in hit for hit in report["stem_contacts"])
    followup = multi_stem_followup(report)
    assert "tapered_overlays" not in followup and not followup["write_authorized"]
    assert "inspect_lead_contacts" in followup["tasks"]


def test_shared_tip_between_two_rows_does_not_count_twice():
    doc, _ = _row("shared")
    report = _read(doc)
    assert len(report["rows"]) == 2 and len(report["multi_stem_paths"]) == 8
    hits = report["stem_contacts"]
    assert len(hits) == 8 and set(Counter(hit["other"] for hit in hits).values()) == {2}
    assert not any("tapered_overlay" in hit for hit in hits)


def test_only_repeated_shapes_count_and_contacts_remain_withheld():
    from cader_mcp.terminal_plan import review_blockers

    doc, _ = _row()
    polylines = list(doc.modelspace().query("LWPOLYLINE"))
    polylines[0].dxf.const_width = 1
    report = _read(doc)
    assert multi_stem_followup(report)["tapered_overlays"] == 3
    hits = report["stem_contacts"]
    assert len(hits) == 4
    assert sum(hit.get("tapered_overlay", {}).get("peer_count") == 2 for hit in hits) == 3
    polylines[1].dxf.const_width = 1
    fewer = _read(doc)
    assert "tapered_overlays" not in multi_stem_followup(fewer)
    assert review_blockers(report, []) == review_blockers(fewer, [])


@pytest.mark.parametrize("limit", ["_MAX_VERTICES", "_MAX_COMPARISONS"])
def test_limit_discards_earlier_partial_group(monkeypatch, limit):
    doc, _ = _row()
    assert multi_stem_followup(_read(doc))["tapered_overlays"] == 4
    monkeypatch.setattr(terminal_taper, limit, 3 if limit == "_MAX_COMPARISONS" else 6)
    report = _read(doc)
    assert len(report["stem_contacts"]) == 4
    assert "tapered_overlays" not in multi_stem_followup(report)
