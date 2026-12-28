"""Allow complete literal comparisons, never an inferred wire or terminal identity."""

import json

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_steps import _data, _read, _settings  # noqa: E402
from test_terminal_group_text import _save, _text  # noqa: E402
from test_terminal_group_text_context import _lead, _second  # noqa: E402

from cader_mcp import engineering, terminal_group_repeats  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402


def _drawing():
    doc, _, _, seed = _lead()
    model = doc.modelspace()
    _second(doc, 0, -16, -18)
    _settings(model.add_line((0, -18), (0, -22)))
    mark = _text(model, (0.3, -17))
    mark.dxf.height = 1.5
    nearby = _text(model, (0, -23), "END_TEXT")
    return doc, seed, mark, nearby


def _absent(report):
    assert "group_text_repeats" not in report
    followup = multi_stem_followup(report)
    assert (
        not {
            "group_text_repeats",
            "group_additional_lead_texts",
            "group_unmatched_texts",
        }
        & followup.keys()
    )
    assert "compare_group_text_repeats" not in followup["tasks"]
    assert "check_group_text_context" in followup["tasks"]
    assert not followup["electrical_verified"] and not followup["write_authorized"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("justified", [True, False])
@pytest.mark.parametrize("unmatched", [True, False])
def test_independent_lead_and_far_anchor_do_not_replace_each_other(
    tmp_path, fmt, justified, unmatched
):
    doc, seed, mark, nearby = _drawing()
    model = doc.modelspace()
    if justified:
        mark.dxf.halign, mark.dxf.align_point = 1, mark.dxf.insert
        mark.dxf.insert, mark.dxf.rotation = (30, 30), 180
    outside = [_text(model, (20, 20)).dxf.handle] if unmatched else []
    _text(doc.layout(), (0.3, -17))
    _text(model, (31, 31), "tag_a")
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    receipt = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    first, second = report["grouped_terminal_ends"]
    assert first["group"] != second["group"]
    original = first["continuation"]["far_end"]["lead_text"]
    assert original["literal_occurrences"] == 2 + int(unmatched)
    end = second["continuation"]["far_end"]
    assert end["nearby_text"]["text"] == nearby.dxf.handle and "lead_text" not in end
    (row,) = report["group_text_repeats"]
    assert row == dict(
        scope="group_text_repeat",
        anchors=[seed.dxf.handle],
        additional=[
            dict(
                point=second["point"],
                text=mark.dxf.handle,
                anchor="align" if justified else "insert",
                line_direction="down",
                rotation=180 if justified else 0,
            )
        ],
        unmatched=outside,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    assert seed.dxf.text not in json.dumps(row) and nearby.dxf.text not in json.dumps(row)
    followup = multi_stem_followup(report)
    assert followup == receipt["sheets"][0]["route"]["terminal_followup"]
    assert followup["group_text_repeats"] == followup["group_additional_lead_texts"] == 1
    assert followup["group_unmatched_texts"] == int(unmatched)
    assert followup["group_lead_text_ends"] == followup["group_text_ends"] == 1
    assert plan["tasks"] == followup["tasks"]
    assert plan["tasks"][-4:-2] == ["check_group_text_context", "compare_group_text_repeats"]
    assert report["unresolved"] == [dict(reason="group_terminal_review", count=2)]
    assert plan["status"] == "needs_evidence" and plan["blockers"]["group_terminal_review"] == 1
    assert not plan["write_authorized"] and not (folder / "terminal-edits.json").exists()
    assert engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["asc", "bin"])
def test_same_literal_on_two_verified_leads_needs_no_additional_or_unmatched(tmp_path, fmt):
    doc, seed, mark, nearby = _drawing()
    doc.modelspace().delete_entity(nearby)
    report = _read(_save(tmp_path, doc, fmt))
    (row,) = report["group_text_repeats"]
    assert set(row["anchors"]) == {seed.dxf.handle, mark.dxf.handle}
    assert row["additional"] == row["unmatched"] == []
    followup = multi_stem_followup(report)
    assert followup["group_additional_lead_texts"] == followup["group_unmatched_texts"] == 0
    assert followup["group_text_repeats"] == 1


@pytest.mark.parametrize("fmt", ["asc", "bin"])
def test_distinct_points_in_one_group_cannot_establish_cross_group_evidence(tmp_path, fmt):
    doc, _, _, _ = _lead()
    model = doc.modelspace()
    point = _data(model.add_point((10, 0)), 元件编号="A1", 元件端子号="8", 位置="2")
    label = _data(
        model.add_text("8", dxfattribs={"height": 1, "insert": (10.5, 0.4)}),
        元件端子号="8",
        位置="2",
    )
    stroke = _data(model.add_line((6, 0), (14, 0), dxfattribs={"layer": "body"}), 元件编号="A1")
    next(iter(doc.groups))[1].extend([point, label, stroke])
    _settings(model.add_line((10, 0), (10, -2)))
    _settings(model.add_line((10, -2), (10, -6)))
    _text(model, (10.3, -1)).dxf.height = 1.5
    _text(model, (20, 20))
    report = _read(_save(tmp_path, doc, fmt))
    followup = multi_stem_followup(report)
    assert (
        followup["terminal_device_groups"] == 1 and followup["group_repeated_lead_text_ends"] == 2
    )
    _absent(report)


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "nearby_only",
        "not_exact",
        "text_behind",
        "outside_original_radius",
        "not_closest",
        "alignment",
        "wrong_direction",
        "same_layer",
        "hidden",
        "overlap",
        "other_line",
        "extra_xdata",
        "unmarked_group",
        "duplicate_terminal",
        "hidden_outside",
        "extra_role",
        "budget",
    ],
)
def test_unsafe_or_incomplete_comparison_keeps_prior_observations(
    tmp_path, monkeypatch, fmt, fault
):
    doc, _, mark, nearby = _drawing()
    model = doc.modelspace()
    if fault == "nearby_only":
        nearby.dxf.text = mark.dxf.text
        model.delete_entity(mark)
    elif fault == "not_exact":
        mark.dxf.text = "tag_a"
    elif fault == "text_behind":
        mark.dxf.insert = (0.3, -15)
    elif fault == "outside_original_radius":
        mark.dxf.height = 1.01
    elif fault == "not_closest":
        mark.dxf.insert = (0.7, -16.55)
    elif fault == "alignment":
        mark.dxf.halign, mark.dxf.align_point = 1, (20, 20)
    elif fault == "wrong_direction":
        mark.dxf.rotation = 90
    elif fault == "same_layer":
        mark.dxf.layer = "0"
    elif fault == "hidden":
        mark.dxf.invisible = 1
    elif fault == "overlap":
        _text(model, (-0.3, -17), "OTHER").dxf.invisible = 1
    elif fault == "other_line":
        model.add_line((0.8, -17), (2, -17)).dxf.invisible = 1
    elif fault == "extra_xdata":
        doc.appids.add("OTHER")
        mark.set_xdata("OTHER", [(1000, "X")])
    elif fault == "unmarked_group":
        doc.groups.new().set_data([_text(model, (50, 50))])
    elif fault == "duplicate_terminal":
        _, group = list(doc.groups)[-1]
        point = next(e for e in group if e.dxftype() == "POINT")
        duplicate = point.copy()
        duplicate.dxf.location = (30, 30)
        duplicate.set_xdata("位置", [(1000, "2")])
        model.add_entity(duplicate)
        group.extend([duplicate])
    elif fault == "hidden_outside":
        _text(model, (20, 20)).dxf.invisible = 1
    elif fault == "extra_role":
        nearby.dxf.text = mark.dxf.text
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_repeats, "_MAX_COMPARISONS", 1)
    report = _read(_save(tmp_path, doc, fmt))
    _absent(report)
    if fault != "duplicate_terminal":
        assert multi_stem_followup(report)["group_text_ends"] == 1
    else:
        assert len(report["grouped_terminal_ends"]) == 1


@pytest.mark.parametrize("fault", ["extra_mirror", "outside_mirror", "width", "raw_style"])
def test_unverified_raw_display_record_blocks_repeat_rows_only(tmp_path, fault):
    doc, _, mark, _ = _drawing()
    outside = _text(doc.modelspace(), (40, 40))
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    raw = path.read_text(encoding="utf8")
    h = outside.dxf.handle if fault == "outside_mirror" else mark.dxf.handle
    start = raw.index(f"  5\n{h}\n")
    boundary = raw.index("100\nAcDbText\n", start) + len("100\nAcDbText\n")
    value = {"width": " 41\n0.8\n", "raw_style": "  7\nMISSING\n"}.get(fault, " 71\n2\n")
    path.write_text(raw[:boundary] + value + raw[boundary:], encoding="utf8")
    report = _read(path, loaded)
    _absent(report)
    summary = multi_stem_followup(report)
    assert summary["group_repeated_lead_text_ends"] == summary["group_text_ends"] == 1
