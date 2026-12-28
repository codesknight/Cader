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
