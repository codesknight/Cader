"""A change and return of drawing attributes does not assign a wire number."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_steps import (  # noqa: E402
    SETTINGS,
    _anchor,
    _new_field,
    _read,
    _sample,
    _settings,
)

from cader_mcp import engineering, terminal_group_spans  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402


def _diagram():
    doc, _, step = _sample()
    model = doc.modelspace()
    middle = _new_field(doc, model.add_line((0, -6), (0, -10)))
    middle.dxf.color = 1
    opposite = _settings(model.add_line((0, -10), (0, -14)))
    return doc, step, middle, opposite


def _arms(doc):
    model = doc.modelspace()
    return (
        _settings(model.add_line((-3, -8), (0, -8))),
        _settings(model.add_line((0, -8), (3, -8))),
    )


def _save(tmp_path, doc, fmt):
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path, fmt=fmt)
    return path


def _no_span(report, count=1):
    followup = multi_stem_followup(report)
    assert "group_profile_spans" not in followup and "group_transverse_spans" not in followup
    assert "check_group_profile_spans" not in followup["tasks"]
    assert "check_group_far_ends" in followup["tasks"]
    assert not followup["electrical_verified"] and not followup["write_authorized"]
    assert report["unresolved"] == [dict(reason="group_terminal_review", count=count)]
    ends = [
        item["continuation"]["far_end"]
        for item in report["grouped_terminal_ends"]
        if "continuation" in item
    ]
    assert ends and all("profile_span" not in end for end in ends)


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("horizontal", [True, False])
@pytest.mark.parametrize("transverse", [True, False])
def test_profile_span_is_only_local_review_evidence(tmp_path, fmt, reverse, horizontal, transverse):
    doc, step, middle, opposite = _diagram()
    arms = _arms(doc) if transverse else ()
    for entity in (step, middle, opposite, *arms):
        d = entity.dxf
        if horizontal:
            d.start, d.end = (-d.start.y - 2, d.start.x - 2), (-d.end.y - 2, d.end.x - 2)
        if reverse:
            d.start, d.end = d.end, d.start
    # A matching nearby label and a repeated integer still give no wire identity.
    model = doc.modelspace()
    model.add_text("7", dxfattribs={"insert": middle.dxf.start, "height": 0.5})
    model.add_line((20, 20), (21, 21)).set_xdata("EXTRA_SETTING", [(1070, 7)])
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    receipt = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    (entry,) = report["grouped_terminal_ends"]
    end = entry["continuation"]["far_end"]
    assert end["kind"] == "profile_change" and end["line_count"] == 1
    assert end["profile_span"] == dict(
        scope="group_profile_span",
        middle=middle.dxf.handle,
        opposite=opposite.dxf.handle,
        transverse_arms=2 if transverse else 0,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    followup = multi_stem_followup(report)
    assert followup == receipt["sheets"][0]["route"]["terminal_followup"]
    assert followup["group_profile_spans"] == followup["group_far_ends"]["profile_change"] == 1
    assert followup["group_transverse_spans"] == int(transverse)
    assert followup["tasks"][3:5] == ["check_group_far_ends", "check_group_profile_spans"]
    assert plan["status"] == "needs_evidence" and plan["tasks"] == followup["tasks"]
    assert plan["blockers"]["group_terminal_review"] == 1 and not plan["write_authorized"]
    assert not (folder / "terminal-edits.json").exists() and engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "adjacent_start",
        "adjacent_end",
        "overlap",
        "perpendicular",
        "bent",
        "competing",
        "hidden_competitor",
        "point",
        "point_on_exit",
        "interior_crossing",
        "parallel_near",
        "other_layer",
        "hidden",
        "elevated",
        "thickness",
        "group",
        "missing_setting",
        "changed_setting",
        "style",
        "middle_same_style",
        "middle_same_fields",
        "pointer",
        "budget",
    ],
)
def test_unproven_profile_pair_preserves_the_lead(tmp_path, fmt, fault, monkeypatch):
    doc, _, middle, opposite = _diagram()
    model = doc.modelspace()
    if fault == "missing":
        model.delete_entity(opposite)
    elif fault == "adjacent_start":
        middle.dxf.start = (0, nextafter(-6, -inf))
    elif fault == "adjacent_end":
        opposite.dxf.start = (0, nextafter(-10, -inf))
    elif fault == "overlap":
        opposite.dxf.end = (0, -9)
    elif fault == "perpendicular":
        opposite.dxf.end = (3, -10)
    elif fault == "bent":
        opposite.dxf.end = (1e-12, -14)
    elif fault in ("competing", "hidden_competitor"):
        other = _settings(model.add_line((0, -10), (1, -11)))
        other.dxf.invisible = int(fault == "hidden_competitor")
    elif fault == "point":
        model.add_point((0, -8)).dxf.invisible = 1
    elif fault == "point_on_exit":
        model.add_point((0, -10))
    elif fault == "interior_crossing":
        _settings(model.add_line((-3, -8), (3, -8)))
    elif fault == "parallel_near":
        model.add_line((1e-8, -7), (1e-8, -9))
    elif fault == "other_layer":
        opposite.dxf.layer = "body"
    elif fault == "hidden":
        opposite.dxf.invisible = 1
    elif fault == "elevated":
        opposite.dxf.end = (0, -14, 1)
    elif fault == "thickness":
        opposite.dxf.thickness = 1
    elif fault == "group":
        doc.groups.new().set_data([opposite])
    elif fault == "missing_setting":
        opposite.discard_xdata(SETTINGS[0])
    elif fault == "changed_setting":
        opposite.set_xdata(SETTINGS[0], [(1070, 9)])
    elif fault == "style":
        opposite.dxf.color = 1
    elif fault == "middle_same_style":
        middle.dxf.color = 256
    elif fault == "middle_same_fields":
        middle.discard_xdata("EXTRA_SETTING")
        _settings(middle).set_xdata(SETTINGS[0], [(1070, 9)])
    elif fault == "pointer":
        doc.appids.add("via_wd_wnptr")
        middle.discard_xdata("EXTRA_SETTING")
        middle.set_xdata("via_wd_wnptr", [(1070, 9)])
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_spans, "_MAX_COMPARISONS", 1)
    _no_span(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "single",
        "third",
        "arm_gap",
        "arm_shift",
        "different_sites",
        "same_side",
        "oblique",
        "interior",
        "hidden",
        "group",
        "elevated",
        "other_layer",
        "other_style",
        "other_profile",
        "near_endpoint",
    ],
)
def test_ambiguous_transverse_lines_suppress_the_span(tmp_path, fmt, fault):
    doc, _, _, _ = _diagram()
    model = doc.modelspace()
    left, right = _arms(doc)
    if fault == "single":
        model.delete_entity(right)
    elif fault == "third":
        model.add_line((0, -9), (3, -9)).dxf.invisible = 1
    elif fault == "arm_gap":
        right.dxf.start = (1e-12, -8)
    elif fault == "arm_shift":
        right.translate(0, nextafter(-8, -inf) + 8, 0)
    elif fault == "different_sites":
        left.translate(0, 1, 0)
    elif fault == "same_side":
        right.dxf.end = (-5, -8)
    elif fault == "oblique":
        right.dxf.end = (3, -8.01)
    elif fault == "interior":
        right.dxf.start = (-1, -8)
    elif fault == "hidden":
        left.dxf.invisible = 1
    elif fault == "group":
        doc.groups.new().set_data([right])
    elif fault == "elevated":
        left.dxf.start = (-3, -8, 1)
    elif fault == "other_layer":
        left.dxf.layer = "body"
    elif fault == "other_style":
        right.dxf.color = 1
    elif fault == "other_profile":
        left.discard_xdata(SETTINGS[1])
    elif fault == "near_endpoint":
        for line in (left, right):
            line.translate(0, -2 + 1e-8, 0)
    _no_span(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("role", ["lead", "step", "shared_opposite"])
def test_shared_roles_are_not_consumed_by_either_span(tmp_path, fmt, role):
    doc, _, _, opposite = _diagram()
    model = doc.modelspace()
    model.delete_entity(opposite)
    if role == "lead":
        _anchor(doc, -14, -10, "B2")
    elif role == "step":
        _anchor(doc, -16, -14, "B2")
        _settings(model.add_line((0, -14), (0, -10)))
    else:
        _anchor(doc, -28, -26, "B2")
        _settings(model.add_line((0, -26), (0, -22)))
        changed = model.add_line((0, -22), (0, -18), dxfattribs={"color": 1})
        changed.set_xdata("EXTRA_SETTING", [(1070, 7)])
        _settings(model.add_line((0, -18), (0, -10)))
    report = _read(_save(tmp_path, doc, fmt))
    _no_span(report, 2)
    assert multi_stem_followup(report)["group_far_ends"]["profile_change"] == (
        1 if role == "lead" else 2
    )


@pytest.mark.parametrize("fmt", ["asc", "bin"])
def test_transverse_arm_can_still_be_an_independent_terminal_lead(tmp_path, fmt):
    doc, _, middle, opposite = _diagram()
    arm = _anchor(doc, -8, -12, "B2")
    _, group = list(doc.groups)[-1]
    for obj in group:
        if obj.dxftype() == "LINE":
            obj.dxf.start, obj.dxf.end = (-6, -4), (-6, -12)
        else:
            obj.translate(-6, 0, 0)
    arm.dxf.start, arm.dxf.end = (-6, -8), (0, -8)
    _settings(doc.modelspace().add_line((0, -8), (3, -8)))
    report = _read(_save(tmp_path, doc, fmt))
    main, other = report["grouped_terminal_ends"]
    assert other["line"] == arm.dxf.handle and "continuation" not in other
    span = main["continuation"]["far_end"]["profile_span"]
    assert span["transverse_arms"] == 2 and not span["electrical_verified"]
    assert span["middle"] == middle.dxf.handle and span["opposite"] == opposite.dxf.handle
    followup = multi_stem_followup(report)
    assert followup["grouped_terminal_ends"] == followup["terminal_device_groups"] == 2
    assert followup["group_transverse_spans"] == followup["group_profile_spans"] == 1


@pytest.mark.parametrize("fault", ["none", "hidden", "budget"])
def test_local_ambiguity_and_exhausted_batch_budget(tmp_path, monkeypatch, fault):
    doc, _, _, _ = _diagram()
    model = doc.modelspace()
    _anchor(doc, -22, -24, "B2")
    _settings(model.add_line((0, -24), (0, -28)))
    middle = model.add_line((0, -28), (0, -32), dxfattribs={"color": 1})
    middle.set_xdata("EXTRA_SETTING", [(1070, 7)])
    _settings(model.add_line((0, -32), (0, -36)))
    if fault == "hidden":
        model.add_line((0, -30), (4, -30)).dxf.invisible = 1
    elif fault == "budget":
        one = 2 * len(model.query("LINE")) + len(model.query("POINT"))
        monkeypatch.setattr(terminal_group_spans, "_MAX_COMPARISONS", one)
    report = _read(_save(tmp_path, doc, "asc"))
    followup = multi_stem_followup(report)
    assert followup["group_far_ends"]["profile_change"] == 2
    if fault == "budget":
        _no_span(report, 2)
    else:
        assert followup["group_profile_spans"] == (1 if fault == "hidden" else 2)
        assert followup["group_transverse_spans"] == 0
        ends = [entry["continuation"]["far_end"] for entry in report["grouped_terminal_ends"]]
        assert "profile_span" in ends[0] and ("profile_span" in ends[1]) == (fault != "hidden")


@pytest.mark.parametrize("fault", ["color", "duplicate_setting", "wrong_value", "arm_style"])
def test_loaded_line_profile_alone_is_not_evidence(tmp_path, fault):
    doc, _, middle, opposite = _diagram()
    left, _ = _arms(doc)
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    raw = path.read_text(encoding="utf8")
    target = middle if fault == "color" else left if fault == "arm_style" else opposite
    start = raw.index(f"  5\n{target.dxf.handle}\n")
    end = raw.index("  0\n", start)
    tags = raw[start:end].splitlines()
    if fault == "color":
        tags[tags.index(" 62") + 1] = "2"
    elif fault == "arm_style":
        i = tags.index("AcDbLine") - 1
        tags[i:i] = [" 62", "3"]
    elif fault == "duplicate_setting":
        tags.extend(tags[-4:])
    elif fault == "wrong_value":
        tags[-1] = "15"
    path.write_text(raw[:start] + "\n".join(tags) + "\n" + raw[end:], encoding="utf8")
    _no_span(_read(path, loaded))
