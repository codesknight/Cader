"""Lead projections and competing line interiors are separate review hints."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_steps import _anchor, _new_field, _read, _settings  # noqa: E402
from test_terminal_group_text import _drawing, _ends, _save, _text  # noqa: E402

from cader_mcp import engineering, terminal_group_text_context  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402


def _lead():
    doc, lead, step, text = _drawing()
    text.dxf.insert = (0.3, -1)
    text.dxf.height = 1.5
    return doc, lead, step, text


def _second(doc, x, y, end):
    model = doc.modelspace()
    ids = {e.dxf.handle for e in model}
    lead = _anchor(doc, y, end, "B" + str(len(doc.groups)))
    for obj in model:
        if obj.dxf.handle in ids:
            continue
        if obj.dxftype() == "LINE" and obj is not lead:
            obj.dxf.start, obj.dxf.end = (-0.75, y), (0.75, y)
        obj.translate(x, 0, 0)
    return lead


def _interior(x=1.5):
    doc, _, _, text = _drawing()
    model = doc.modelspace()
    _second(doc, x, -15, -13)
    _settings(model.add_line((x, -13), (x, -10)))
    middle = _new_field(doc, model.add_line((x, -10), (x, -4)))
    middle.dxf.color = 1
    opposite = _settings(model.add_line((x, -4), (x, -2)))
    return doc, text, middle, opposite


def _without_context(report):
    assert all("lead_text" not in end and "interior_line" not in end for end in _ends(report))
    followup = multi_stem_followup(report)
    assert (
        not {
            "group_text_interiors",
            "group_lead_text_ends",
            "group_repeated_lead_text_ends",
        }
        & followup.keys()
    )
    assert "check_group_text_context" not in followup["tasks"]
    assert "check_group_far_ends" in followup["tasks"]
    assert not followup["electrical_verified"] and not followup["write_authorized"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("horizontal", [True, False])
@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("aligned", [True, False])
def test_first_lead_side_text_is_not_a_nearby_end_label(
    tmp_path, fmt, horizontal, reverse, aligned
):
    doc, lead, step, text = _lead()
    if horizontal:

        def rotate(p):
            return -p.y, p.x

        for obj in doc.modelspace():
            d = obj.dxf
            if obj.dxftype() == "POINT":
                d.location = rotate(d.location)
            elif obj.dxftype() == "TEXT":
                d.insert = rotate(d.insert)
            else:
                d.start, d.end = rotate(d.start), rotate(d.end)
        text.dxf.rotation = 90
    if reverse:
        for obj in (lead, step):
            obj.dxf.start, obj.dxf.end = obj.dxf.end, obj.dxf.start
    if aligned:
        text.dxf.halign, text.dxf.align_point = 1, text.dxf.insert
        text.dxf.insert = (30, 40)
        _text(doc.modelspace(), (50, 50))
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    receipt = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    (end,) = _ends(report)
    assert end["kind"] == "no_line" and "nearby_text" not in end and "interior_line" not in end
    assert end["lead_text"] == dict(
        scope="group_lead_text",
        text=text.dxf.handle,
        anchor="align" if aligned else "insert",
        line_direction="right" if horizontal else "down",
        rotation=90 if horizontal else 0,
        literal_occurrences=2 if aligned else 1,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    assert text.dxf.text not in json.dumps(end)
    followup = multi_stem_followup(report)
    assert followup == receipt["sheets"][0]["route"]["terminal_followup"]
    assert followup["group_lead_text_ends"] == 1
    assert followup["group_repeated_lead_text_ends"] == int(aligned)
    assert "group_text_ends" not in followup and "group_text_interiors" not in followup
    assert plan["tasks"] == followup["tasks"] and "check_group_text_context" in plan["tasks"]
    assert plan["status"] == "needs_evidence" and plan["blockers"]["group_terminal_review"] == 1
    assert not plan["write_authorized"] and not (folder / "terminal-edits.json").exists()
    assert engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["bin", "asc"])
@pytest.mark.parametrize("reverse", [True, False])
def test_interior_refers_only_to_another_existing_middle(tmp_path, fmt, reverse):
    doc, text, middle, _ = _interior()
    if reverse:
        middle.dxf.start, middle.dxf.end = middle.dxf.end, middle.dxf.start
    report = _read(_save(tmp_path, doc, fmt))
    near, other = _ends(report)
    assert near["nearby_text"]["text"] == text.dxf.handle
    assert near["interior_line"] == other["profile_span"]["middle"] == middle.dxf.handle
    assert "lead_text" not in near and not near["electrical_verified"]
    followup = multi_stem_followup(report)
    assert followup["group_text_interiors"] == followup["group_text_anchors"] == 1
    assert "group_lead_text_ends" not in followup
    assert followup["tasks"][5:7] == ["check_group_text_anchors", "check_group_text_context"]
    assert not followup["write_authorized"] and not followup["electrical_verified"]


@pytest.mark.parametrize("fmt", ["bin", "asc"])
@pytest.mark.parametrize(
    "fault",
    [
        "closer",
        "equal",
        "just_outside",
        "hidden_competitor",
        "unproven_middle",
        "unregistered",
        "two_references",
        "shared",
        "budget",
    ],
)
def test_unverified_interior_does_not_erase_text_evidence(tmp_path, monkeypatch, fmt, fault):
    x = {"closer": 0.5, "equal": 1, "just_outside": nextafter(2, inf)}.get(fault, 1.5)
    doc, _, _, opposite = _interior(x)
    model = doc.modelspace()
    if fault == "hidden_competitor":
        model.add_line((-1, -10), (-1, -4)).dxf.invisible = 1
    elif fault == "unproven_middle":
        model.delete_entity(opposite)
    elif fault == "unregistered":
        doc.appids.remove("EXTRA_SETTING")
    elif fault in ("two_references", "shared"):
        x = 3 if fault == "two_references" else 0
        _second(doc, x, -13, -11)
        _settings(model.add_line((x, -11), (x, -8)))
        if x:
            _text(model, (x, -7))
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_text_context, "_MAX_COMPARISONS", 1)
    report = _read(_save(tmp_path, doc, fmt))
    _without_context(report)
    summary = multi_stem_followup(report)
    assert summary["group_text_ends"] == (2 if fault in ("two_references", "shared") else 1)
    if fault in ("two_references", "shared"):
        assert summary["group_profile_spans"] == 1
        assert summary["group_shared_text_ends"] == (2 if fault == "shared" else 0)


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "on_lead",
        "too_far",
        "at_terminal",
        "near_terminal",
        "at_step",
        "stroke_closer",
        "step_outside",
        "other_line",
        "hidden_line",
        "two_texts",
        "hidden_label",
        "far_candidate",
        "elbow",
        "same_layer",
        "parallel",
        "aligned_away",
        "grouped",
        "paper",
        "hidden",
        "mirrored",
        "style",
        "quick_text",
        "budget",
    ],
)
def test_ambiguous_lead_neighbourhood_has_no_text_context(tmp_path, fmt, fault, monkeypatch):
    doc, _, step, text = _lead()
    model = doc.modelspace()
    d = text.dxf
    if fault == "on_lead":
        d.insert = (0, -1)
    elif fault == "too_far":
        d.insert = (1.6, -1)
    elif fault == "at_terminal":
        d.insert = (0.3, 0)
    elif fault == "near_terminal":
        d.insert = (0.3, -1e-10)
    elif fault == "at_step":
        d.insert = (0.3, -2)
    elif fault == "stroke_closer":
        d.insert = (0.6, -0.55)
    elif fault == "step_outside":
        d.insert = (0.3, -0.5)
    elif fault in ("other_line", "hidden_line"):
        other = model.add_line((1, -5), (1, -0.1))
        other.dxf.invisible = int(fault == "hidden_line")
    elif fault in ("two_texts", "hidden_label"):
        other = _text(model, (-0.4, -1))
        other.dxf.invisible = int(fault == "hidden_label")
    elif fault == "far_candidate":
        _text(model, (0, -7))
    elif fault == "elbow":
        step.dxf.end = (5, -2)
    elif fault == "same_layer":
        d.layer = "0"
    elif fault == "parallel":
        d.rotation = 90
    elif fault == "aligned_away":
        d.halign, d.align_point = 1, (30, 30)
    elif fault == "grouped":
        doc.groups.new().set_data([text])
    elif fault == "paper":
        model.move_to_layout(text, doc.layout())
    elif fault == "hidden":
        d.invisible = 1
    elif fault == "mirrored":
        d.text_generation_flag = 2
    elif fault == "style":
        doc.styles.get("Standard").dxf.flags = 4
    elif fault == "quick_text":
        doc.header["$QTEXTMODE"] = 1
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_text_context, "_MAX_COMPARISONS", 1)
    report = _read(_save(tmp_path, doc, fmt))
    _without_context(report)
    if fault == "far_candidate":
        assert "nearby_text" in _ends(report)[0]
