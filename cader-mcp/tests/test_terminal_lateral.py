"""A repeated side motif may be observed without assigning a device or a net."""

import pytest

from cader_mcp.terminal_review import review

ezdxf = pytest.importorskip("ezdxf")

from cader_mcp import terminal_lateral  # noqa: E402
from cader_mcp.terminal_plan import review_blockers  # noqa: E402


def _symbol_row(*, side=1, reverse=False, diameter=True, fault=None):
    doc = ezdxf.new()
    model = doc.modelspace()
    doc.layers.add("OTHER")
    expected = {}
    for i in range(4):
        x = 50 * i
        first = len(model)
        marker = model.add_circle((x, 0), 5)
        model.add_text(str(i + 1), dxfattribs={"height": 2, "insert": (x, 0)})
        if fault == "coincident":
            model.add_circle((x, 0), 5)
        if fault == "center":
            model.add_line((x, 0), (x + 12, 0))
        pole = None
        if diameter and (fault != "mixed" or i < 2):
            pole = model.add_line((x, -5), (x, 5))
            if fault == "double":
                model.add_line((x, 5), (x, -5))
            elif fault == "chord":
                pole.dxf.end = (x + 3, 4)
            elif fault == "pole_layer":
                pole.dxf.layer = "OTHER"
        paths = []
        for sign in (-1, 1):
            model.add_line((x, sign * 5), (x, sign * 20))
            if fault == "missing" and sign < 0:
                continue
            direction = -side if fault == "opposite" and sign > 0 else side
            height = sign * 3
            start = (x + 4 * direction, height)
            end = (x + 15 * direction, height)
            tip = (end[0], sign * (10 + (i if fault == "no_repeat" else 0)))
            line = model.add_line(end, start) if reverse else model.add_line(start, end)
            turn = model.add_line(tip, end)
            paths.append([line.dxf.handle, turn.dxf.handle])
            if sign < 0:
                continue
            if fault == "hidden":
                line.dxf.invisible = 1
            elif fault == "tilt":
                line.dxf.start = (*start, 1)
            elif fault == "layer":
                turn.dxf.layer = "OTHER"
            elif fault == "extra":
                model.add_line((x + 3, 4), (x + 7, 4))
            elif fault == "branch":
                model.add_line(end, (x + 18, 15))
            elif fault == "cross":
                model.add_line((x + 8, 1), (x + 8, 4))
            elif fault == "overlap":
                model.add_line((x + 8, 3), (x + 10, 3))
            elif fault == "tap":
                model.add_line((x + 8, 3), (x + 8, 4))
        if fault == "split_layers" and i >= 2:
            for entity in list(model)[first:]:
                entity.dxf.layer = "OTHER"
        expected[marker.dxf.handle] = (pole.dxf.handle if pole else None, paths)
    return doc, expected


@pytest.mark.parametrize("side,reverse,diameter", [(1, False, True), (-1, True, False)])
def test_only_the_new_evidence_changes(monkeypatch, side, reverse, diameter):
    doc, expected = _symbol_row(side=side, reverse=reverse, diameter=diameter)
    report = review(doc, "a" * 64, "b" * 64)
    monkeypatch.setattr(terminal_lateral, "_MAX_NEIGHBORS", 0)
    baseline = review(doc, "a" * 64, "b" * 64)
    assert review_blockers(report, []) == review_blockers(baseline, [])
    assert not report["candidates"] and not report["write_authorized"]
    assert len(report["multi_stem_paths"]) == 4
    for item in report["multi_stem_paths"]:
        pole, paths = expected[item["marker"]]
        pair = item.pop("lateral_pair")
        assert pair["side"] == ("left" if side < 0 else "right") and pair["peer_count"] == 3
        assert not pair["device_identity_verified"] and not pair["electrical_verified"]
        assert not pair["write_authorized"] and pair["scope"] == "repeated_lateral_geometry"
        assert pair.get("diameter_line") == pole
        assert pair["line_context"] == {
            "scope": "visible_planar_model_lines",
            "vertical_lines": [s["lines"][0] for s in item["paths"]],
            "status": "observed",
            "events": [],
            "write_authorized": False,
        }
        assert [path["lines"] for path in pair["paths"]] == paths
        for path in pair["paths"]:
            assert path["line"] == path["lines"][0] and path["radial_error_ratio"] == 0
            assert path["side"] == ("end" if reverse else "start")
    assert report == baseline


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "opposite",
        "no_repeat",
        "hidden",
        "tilt",
        "layer",
        "split_layers",
        "extra",
        "branch",
        "cross",
        "overlap",
        "tap",
        "mixed",
        "double",
        "chord",
        "pole_layer",
        "center",
        "coincident",
    ],
)
def test_uncertain_or_ambiguous_strokes_do_not_create_pairs(fault):
    doc, _ = _symbol_row(fault=fault)
    report = review(doc, "a" * 64, "b" * 64)
    assert all("lateral_pair" not in item for item in report["multi_stem_paths"])
    assert not report["write_authorized"] and review_blockers(report, [])
    if fault != "coincident":
        assert len(report["multi_stem_paths"]) == 4


@pytest.mark.parametrize(
    "a,b,relation,diameter_relation",
    [
        ((-7, 0), (7, 0), "crosses_disk", "interior_crossing"),
        ((-1, 7), (-1, 2), "enters_disk", None),
        ((0, 1), (2, 1), "inside_disk", "other_endpoint_inside"),
        ((0, 1), (0, -1), "inside_disk", "collinear_overlap"),
        ((-5, -2), (-5, 2), "rim_touch", None),
        ((-2, 5), (2, 5), "rim_touch", "stem_endpoint_inside"),
    ],
)
def test_disk_and_diameter_checked_even_with_both_endpoints_outside(
    a, b, relation, diameter_relation
):
    doc, _ = _symbol_row()
    extra = doc.modelspace().add_line(a, b, dxfattribs={"layer": "OTHER"})
    result = review(doc, "a" * 64, "b" * 64)
    assert not result["candidates"] and review_blockers(result, [])["multiple_stems"] == 4
    first, *rest = [item["lateral_pair"] for item in result["multi_stem_paths"]]
    assert all(item["line_context"]["status"] == "observed" for item in rest)
    context = first["line_context"]
    assert context["status"] == "review" and not context["write_authorized"]
    assert context["events"][0] == dict(
        part="circle", line=extra.dxf.handle, same_layer=False, relation=relation
    )
    diameter = [event for event in context["events"] if event["part"] == "diameter"]
    if diameter_relation:
        assert diameter == [
            dict(
                part="diameter",
                line=first["diameter_line"],
                other=extra.dxf.handle,
                same_layer=False,
                relation=diameter_relation,
            )
        ]
    else:
        assert not diameter


@pytest.mark.parametrize(
    "kind",
    [
        "branch",
        "layer_change",
        "limit",
        "loop",
        "overlap",
        "other_endpoint_inside",
        "interior_crossing",
        "collinear_overlap",
        "stem_endpoint_inside",
    ],
)
def test_vertical_context_identifies_the_actual_stop_segment(kind):
    doc, _ = _symbol_row(diameter=False)
    m = doc.modelspace()
    if kind == "branch":
        m.add_line((0, 20), (4, 24))
        m.add_line((0, 20), (-4, 24))
    elif kind == "layer_change":
        m.add_line((0, 20), (4, 20), dxfattribs={"layer": "OTHER"})
    elif kind == "limit":
        for i in range(16):
            m.add_line((0, 20 + i), (0, 21 + i))
    elif kind == "loop":
        m.add_line((0, 20), (-9, 4))
        m.add_line((-9, 4), (0, 5))
    elif kind == "overlap":
        m.add_line((0, 20), (0, 5))
    else:
        m.add_line((0, 20), (0, 30))
        a, b = {
            "other_endpoint_inside": ((0, 25), (2, 25)),
            "interior_crossing": ((-3, 25), (2, 25)),
            "collinear_overlap": ((0, 23), (0, 26)),
            "stem_endpoint_inside": ((-2, 30), (2, 30)),
        }[kind]
        extra = m.add_line(a, b)
    report = review(doc, "a" * 64, "b" * 64)
    item = report["multi_stem_paths"][0]
    if kind in {"loop", "overlap"}:
        # These return to the circle at an additional line endpoint. The
        # original side-pair filter withholds the whole pair before context.
        assert "lateral_pair" not in item
        return
    context = item["lateral_pair"]["line_context"]
    assert context["status"] == "review" and not context["write_authorized"]
    vertical = item["paths"][1]
    (event,) = context["events"]
    assert event["line"] == vertical["lines"][-1]
    assert event["part"] == "vertical" and event["relation"] == kind
    if vertical["stop"] == "contact_review":
        assert event["other"] == extra.dxf.handle and event["same_layer"]
        assert len(vertical["lines"]) == 2
    else:
        assert vertical["stop"] == kind and "other" not in event


@pytest.mark.parametrize("fault", ["inspection_limit", "event_limit", "hidden", "off_plane"])
def test_context_limits_never_report_an_incomplete_scan_as_observed(monkeypatch, fault):
    from cader_mcp import terminal_line_context

    doc, _ = _symbol_row()
    if fault == "inspection_limit":
        base = terminal_lateral.StemContacts

        def small_budget(segments, marks):
            inspector = base(segments, marks)
            inspector.remaining = 9 * len(segments)
            return inspector

        monkeypatch.setattr(terminal_lateral, "StemContacts", small_budget)
    else:
        if fault == "event_limit":
            monkeypatch.setattr(terminal_line_context, "_MAX_EVENTS", 1)
        z = int(fault == "off_plane")
        stroke = doc.modelspace().add_line((-7, 0, z), (7, 0, z))
        stroke.dxf.invisible = int(fault == "hidden")
    result = review(doc, "a" * 64, "b" * 64)
    first = result["multi_stem_paths"][0]
    if fault in {"inspection_limit", "event_limit"}:
        assert "lateral_pair" not in first
    else:
        assert first["lateral_pair"]["line_context"]["status"] == "observed"
    assert not result["write_authorized"] and review_blockers(result, [])
