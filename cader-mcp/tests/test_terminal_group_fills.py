"""An exact round SOLID at a multi-line far end remains only a drawing cue."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_steps import _anchor, _new_field, _read, _sample, _settings  # noqa: E402

from cader_mcp import engineering, terminal_group_fills  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402

CENTER = (0, -6)


def _disk(model, center=CENTER, radius=0.25):
    mark = model.add_hatch(dxfattribs={"layer": "dots"})
    mark.paths.add_edge_path().add_arc(center, radius, 0, 360, True)
    return mark


def _diagram():
    doc, _, step = _sample()
    doc.layers.add("dots")
    model = doc.modelspace()
    right = _settings(model.add_line(CENTER, (4, -6)))
    down = _new_field(doc, model.add_line((0.01, -10), CENTER))
    mark = _disk(model)
    return doc, step, right, down, mark


def _save(tmp_path, doc, fmt):
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path, fmt=fmt)
    return path


def _no_fill(report):
    (item,) = report["grouped_terminal_ends"]
    end = item["continuation"]["far_end"]
    assert "round_fill" not in end and not end["electrical_verified"]
    followup = multi_stem_followup(report)
    assert "group_round_fills" not in followup
    assert "compare_group_fill_legend" not in followup["tasks"]
    assert "check_group_far_ends" in followup["tasks"]
    assert report["unresolved"] == [dict(reason="group_terminal_review", count=1)]
    assert not followup["write_authorized"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("arms", [3, 4])
def test_circle_edge_center_not_elevation_or_seed(tmp_path, fmt, arms):
    doc, step, _, _, mark = _diagram()
    if arms == 4:
        _settings(doc.modelspace().add_line((-5, -6), CENTER))
        step.dxf.start, step.dxf.end = step.dxf.end, step.dxf.start
        mark.set_seed_points([(7, 4)])
        mark.paths[0].path_type_flags = 0
    path = tmp_path / "test.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    receipt = engineering.build(path, tmp_path, sha, terminal_plan=True)
    sheet = tmp_path / "sheet-1"
    report = json.loads((sheet / "terminal-review.json").read_bytes())
    plan = json.loads((sheet / "terminal-plan.json").read_bytes())
    (item,) = report["grouped_terminal_ends"]
    end = item["continuation"]["far_end"]
    assert end["side"] == ("start" if arms == 4 else "end")
    assert end["kind"] == "multiple" and end["line_count"] == arms - 1
    assert end["round_fill"] == dict(
        scope="solid_hatch_center",
        hatch=mark.dxf.handle,
        arms=arms,
        other_layer=True,
        grouped=False,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    followup = multi_stem_followup(report)
    assert followup == receipt["sheets"][0]["route"]["terminal_followup"]
    assert followup["group_round_fills"] == followup["group_far_ends"]["multiple"] == 1
    assert followup["tasks"][3:5] == ["check_group_far_ends", "compare_group_fill_legend"]
    assert not followup["electrical_verified"] and plan["tasks"] == followup["tasks"]
    assert plan["status"] == "needs_evidence" and not plan["write_authorized"]
    assert plan["blockers"]["group_terminal_review"] == 1
    assert not (sheet / "terminal-edits.json").exists() and engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("shared", [False, True])
def test_a_round_fill_cannot_be_counted_for_two_steps(tmp_path, fmt, shared):
    doc, _, _, down, mark = _diagram()
    model = doc.modelspace()
    other = (0, -6 if shared else -18)
    lead = -10 if shared else -14
    _anchor(doc, -12, lead, "B2")
    _settings(model.add_line((0, lead), other))
    if shared:
        model.delete_entity(down)
    else:
        _settings(model.add_line(other, (4, -18)))
        _settings(model.add_line(other, (0, -21)))
        second = _disk(model, other)
    report = _read(_save(tmp_path, doc, fmt))
    followup = multi_stem_followup(report)
    ends = [item["continuation"]["far_end"] for item in report["grouped_terminal_ends"]]
    assert len(ends) == followup["group_far_ends"]["multiple"] == 2
    if shared:
        assert "group_round_fills" not in followup
        assert all("round_fill" not in end for end in ends)
    else:
        assert followup["group_round_fills"] == 2
        assert {end["round_fill"]["hatch"] for end in ends} == {mark.dxf.handle, second.dxf.handle}
    assert not followup["electrical_verified"] and not followup["write_authorized"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "adjacent_center",
        "adjacent_endpoint",
        "collinear",
        "near_parallel",
        "interior",
        "inside_disk",
        "touching_boundary",
        "point_in_disk",
        "short_arm",
        "two_arms",
        "five_arms",
        "hidden_line",
        "arm_on_other_layer",
        "missing_arm_profile",
        "group_arm",
        "group_mark",
        "invisible",
        "layer_off",
        "frozen",
        "unplotted",
        "same_layer",
        "fillmode",
        "solid_only_in_name",
        "gradient",
        "associative",
        "transparency",
        "tilted",
        "raised",
        "seed_only",
        "small",
        "arc",
        "clockwise",
        "two_edges",
        "two_boundaries",
        "duplicate",
        "overlap",
        "paper",
        "circle",
        "budget",
    ],
)
def test_unproven_shape_or_arms_keep_previous_stop(tmp_path, monkeypatch, fmt, fault):
    doc, _, right, down, mark = _diagram()
    model = doc.modelspace()
    edge = mark.paths[0].edges[0]
    layer = doc.layers.get("dots")
    if fault == "adjacent_center":
        edge.center = (0, nextafter(-6, -inf))
    elif fault == "adjacent_endpoint":
        down.dxf.end = (0, nextafter(-6, -inf))
    elif fault == "collinear":
        down.dxf.start = (5, -6)
    elif fault == "near_parallel":
        down.dxf.start = (5, -6.000000001)
    elif fault == "interior":
        right.dxf.start = (-1, -6)
    elif fault == "inside_disk":
        _settings(model.add_line((-1, -6.2), (1, -6.2)))
    elif fault == "touching_boundary":
        _settings(model.add_line((-1, -6.25), (1, -6.25)))
    elif fault == "point_in_disk":
        model.add_point((0.1, -6))
    elif fault == "short_arm":
        right.dxf.end = (0.25, -6)
    elif fault == "two_arms":
        model.delete_entity(down)
    elif fault == "five_arms":
        _settings(model.add_line((-1, -6), CENTER))
        _settings(model.add_line((-1, -7), CENTER))
    elif fault == "hidden_line":
        right.dxf.invisible = 1
    elif fault == "arm_on_other_layer":
        right.dxf.layer = "body"
    elif fault == "missing_arm_profile":
        down.discard_xdata("EXTRA_SETTING")
    elif fault == "group_arm":
        doc.groups.new().set_data([down])
    elif fault == "group_mark":
        doc.groups.new().set_data([mark])
    elif fault == "invisible":
        mark.dxf.invisible = 1
    elif fault == "layer_off":
        layer.off()
    elif fault == "frozen":
        layer.freeze()
    elif fault == "unplotted":
        layer.dxf.plot = 0
    elif fault == "same_layer":
        mark.dxf.layer = "0"
    elif fault == "fillmode":
        doc.header["$FILLMODE"] = 0
    elif fault == "solid_only_in_name":
        mark.set_pattern_fill("ANSI31")
        mark.dxf.pattern_name = "SOLID"
    elif fault == "gradient":
        mark.set_gradient()
    elif fault == "associative":
        mark.dxf.associative = 1
    elif fault == "transparency":
        mark.transparency = 1.0
    elif fault == "tilted":
        mark.dxf.extrusion = (0, 0, -1)
    elif fault == "raised":
        mark.dxf.elevation = (0, 0, 1)
    elif fault == "seed_only":
        mark.set_seed_points([CENTER])
        edge.center = (10, -6)
    elif fault == "small":
        edge.radius = 1e-10
    elif fault == "arc":
        edge.end_angle = 359.99
    elif fault == "clockwise":
        edge.ccw = False
    elif fault == "two_edges":
        edge.end_angle = 180
        mark.paths[0].add_arc(CENTER, 0.25, 180, 360, True)
    elif fault == "two_boundaries":
        mark.paths.add_edge_path().add_arc(CENTER, 0.1, 0, 360, True)
    elif fault == "duplicate":
        _disk(model)
    elif fault == "overlap":
        _disk(model, (0.4, -6))
    elif fault == "paper":
        model.move_to_layout(mark, doc.layout())
    elif fault == "circle":
        model.delete_entity(mark)
        model.add_circle(CENTER, 0.25, dxfattribs={"layer": "dots"})
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_fills, "_MAX_COMPARISONS", 1)
    _no_fill(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize(
    "fault",
    [
        "owner",
        "raw_layer",
        "raw_layer_owner",
        "plot_flag",
        "wrong_center",
        "false_turn",
        "duplicate_radius",
        "duplicate_path",
        "extra_tag",
        "gradient_on",
        "wrong_seed",
        "visibility",
        "raw_fillmode",
    ],
)
def test_loaded_hatch_does_not_override_raw_source(tmp_path, fault):
    doc, _, _, _, mark = _diagram()
    mark.set_seed_points([(3, 2)])
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    raw = path.read_text(encoding="utf8")
    h = mark.dxf.handle
    if fault in ("plot_flag", "raw_layer_owner"):
        h = doc.layers.get("dots").dxf.handle
    start = raw.index(f"  5\n{h}\n")
    end = raw.index("  0\n", start)
    tags = raw[start:end].splitlines()
    if fault in ("owner", "raw_layer_owner"):
        tags[tags.index("330") + 1] = doc.rootdict.dxf.handle
    elif fault == "raw_layer":
        tags[tags.index("  8") + 1] = "0"
    elif fault == "plot_flag":
        tags.extend(["290", "0"])
    elif fault == "wrong_center":
        tags[tags.index(" 72") + 5] = "-6.000000000000001"
    elif fault == "false_turn":
        tags[tags.index(" 51") + 1] = "720.0"
    elif fault == "duplicate_radius":
        i = tags.index(" 40")
        tags[i:i] = [" 40", "1.0"]
    elif fault == "duplicate_path":
        tags[tags.index(" 91") + 1] = "2"
    elif fault == "extra_tag":
        tags.extend(["1001", "OTHER"])
    elif fault == "gradient_on":
        tags.extend(["450", "1"])
    elif fault == "wrong_seed":
        tags[-1] = "5"
    elif fault == "visibility":
        tags.extend([" 60", "1"])
    elif fault == "raw_fillmode":
        raw = raw.replace("$FILLMODE\n 70\n1\n", "$FILLMODE\n 70\n0\n")
    changed = raw[:start] + "\n".join(tags) + "\n" + raw[end:]
    assert changed != path.read_text(encoding="utf8")
    path.write_text(changed, encoding="utf8")
    _no_fill(_read(path, loaded))
