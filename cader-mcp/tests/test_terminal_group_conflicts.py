"""Two physical POINTs with the same address must stay outside terminal mappings."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_repeats import _drawing  # noqa: E402
from test_terminal_group_steps import _data, _read, _settings  # noqa: E402
from test_terminal_group_text import _save, _text  # noqa: E402

from cader_mcp import engineering, terminal_group_conflicts  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup, review  # noqa: E402


def _collision():
    doc, _, _, _ = _drawing()
    model = doc.modelspace()
    group = next(iter(doc.groups))[1]
    stroke = next(e for e in group if e.dxftype() == "LINE")
    stroke.dxf.end = (24, 0)
    pair = []
    for slot, x in (("2", 10), ("3", 20)):
        point = _data(model.add_point((x, 0)), 元件编号="A1", 元件端子号="8", 位置=slot)
        label = _data(
            model.add_text("8", dxfattribs={"height": 1, "insert": (x + 0.5, 0.4), "width": 0.8}),
            元件端子号="8",
            位置=slot,
        )
        group.extend([point, label])
        line = _settings(model.add_line((x, 0), (x, -2)))
        step = _settings(model.add_line((x, -2), (x, -6)))
        pair.append((point, label, line, step))
    mark = _text(model, (10.3, -1))
    mark.dxf.height = 1.5
    return doc, group, stroke, pair, mark


def _additional(doc, pair):
    doc.appids.add("EXTRA")
    for i, (point, label, *_) in enumerate(pair):
        for obj in (point, label):
            _data(obj, EXTRA=f"SAMPLE_{i}")


def _absent(report):
    assert "group_point_conflicts" not in report
    follow = multi_stem_followup(report)
    assert "group_point_conflicts" not in follow
    assert "check_group_point_conflicts" not in follow["tasks"]
    assert not follow["electrical_verified"] and not follow["write_authorized"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("other_near", [False, True])
def test_one_unmatched_repeat_near_a_withheld_address(tmp_path, fmt, reverse, other_near):
    doc, group, stroke, pair, mark = _collision()
    if reverse:
        _additional(doc, pair)
    if reverse:
        for _, _, lead, step in pair:
            for obj in (lead, step):
                obj.dxf.start, obj.dxf.end = obj.dxf.end, obj.dxf.start
    if other_near:
        mark.dxf.insert = (20.3, -1)
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    manifest = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    assert report["group_text_repeats"][0]["unmatched"] == [mark.dxf.handle]
    (conflict,) = report["group_point_conflicts"]
    chosen = pair[int(other_near)]
    assert conflict == dict(
        scope="group_point_conflict",
        group=group.dxf.handle,
        text=mark.dxf.handle,
        near_point=chosen[0].dxf.handle,
        step_line=chosen[3].dxf.handle,
        positions=[
            dict(
                point=p.dxf.handle,
                terminal_text=t.dxf.handle,
                stroke=stroke.dxf.handle,
                line=lead.dxf.handle,
                side="end" if reverse else "start",
            )
            for p, t, lead, _ in pair
        ],
        device_identity_verified=False,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    assert mark.dxf.text not in json.dumps(conflict)
    assert "SAMPLE_" not in json.dumps(conflict)
    assert len(report["grouped_terminal_ends"]) == 2
    assert not {p.dxf.handle for p, *_ in pair} & {
        e["point"] for e in report["grouped_terminal_ends"]
    }
    assert report["unresolved"] == [dict(reason="group_terminal_review", count=2)]
    follow = multi_stem_followup(report)
    assert follow == manifest["sheets"][0]["route"]["terminal_followup"]
    assert follow["group_point_conflicts"] == follow["group_unmatched_texts"] == 1
    assert follow["grouped_terminal_ends"] == follow["group_line_steps"] == 2
    assert plan["tasks"] == follow["tasks"]
    assert plan["tasks"][-4:] == [
        "compare_group_text_repeats",
        "check_group_point_conflicts",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]
    assert plan["status"] == "needs_evidence" and plan["blockers"]["group_terminal_review"] == 1
    assert not plan["write_authorized"] and manifest["edits"] == 0
    assert not (folder / "terminal-edits.json").exists() and engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "same_slot",
        "slot_alias",
        "foreign_group",
        "foreign_label",
        "third",
        "third_hidden",
        "extra_label",
        "misplaced_label",
        "hidden_label",
        "mirror_label",
        "hidden_point",
        "wrong_title",
        "wrong_port",
        "unseen_stroke",
        "missing_line",
        "missing_step",
        "step_profile",
        "line_crossing",
        "step_near",
        "far_touch",
        "wrong_direction",
        "outside_radius",
        "literal_changed",
        "two_hits",
        "hidden_competitor",
        "budget",
    ],
)
def test_drop_unverified_pair_without_promoting_duplicate_addresses(
    tmp_path, monkeypatch, fmt, fault
):
    doc, group, stroke, pair, mark = _collision()
    model = doc.modelspace()
    point, label, line, step = pair[1]
    if fault in ("same_slot", "slot_alias"):
        for obj in (point, label):
            _data(obj, 位置="2" if fault == "same_slot" else "02")
    elif fault in ("foreign_group", "foreign_label"):
        member = point if fault == "foreign_group" else label
        group.set_data([obj for obj in group if obj is not member])
        doc.groups.new().set_data([member])
    elif fault in ("third", "third_hidden"):
        other = _data(model.add_point((42, 42)), 元件编号="A1", 元件端子号="8", 位置="4")
        other.dxf.invisible = int(fault == "third_hidden")
        group.extend([other])
    elif fault == "extra_label":
        group.extend([_data(_text(model, (50, 50), "8"), 元件端子号="8", 位置="9")])
    elif fault == "misplaced_label":
        label.dxf.insert = (40, 40)
    elif fault == "hidden_label":
        label.dxf.invisible = 1
    elif fault == "mirror_label":
        label.dxf.text_generation_flag = 2
    elif fault == "hidden_point":
        point.dxf.invisible = 1
    elif fault == "wrong_title":
        _data(label, 元件编号="B1")
    elif fault == "wrong_port":
        label.dxf.text = "9"
    elif fault == "unseen_stroke":
        stroke.dxf.end = (15, 0)
        group.extend(
            [_data(model.add_line((16, 0), (24, 0), dxfattribs={"layer": "body"}), 元件编号="A1")]
        )
    elif fault == "missing_line":
        model.delete_entity(line)
    elif fault == "missing_step":
        model.delete_entity(step)
    elif fault == "step_profile":
        step.discard_xdata("回路间距")
    elif fault == "line_crossing":
        model.add_line((19, -1), (21, -1)).dxf.invisible = 1
    elif fault == "step_near":
        step.dxf.start = (20, nextafter(-2, -inf))
    elif fault == "far_touch":
        model.add_line((10, -6), (11, -6))
    elif fault == "wrong_direction":
        mark.dxf.rotation = 90
    elif fault == "outside_radius":
        mark.dxf.height = 1.01
    elif fault == "literal_changed":
        mark.dxf.text = "tag_a"
    elif fault == "two_hits":
        _text(model, (20.3, -1)).dxf.height = 1.5
    elif fault == "hidden_competitor":
        _text(model, (10.2, -1), "OTHER").dxf.invisible = 1
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_conflicts, "_MAX_COMPARISONS", 1)
    report = _read(_save(tmp_path, doc, fmt))
    _absent(report)
    assert len(report["grouped_terminal_ends"]) == 2
    assert len(report["group_text_repeats"]) == 1
    if fault != "literal_changed":
        assert mark.dxf.handle in report["group_text_repeats"][0]["unmatched"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("fault", ["absent", "mismatch", "integer", "too_long", "hidden_stroke"])
def test_complete_group_metadata_comparison(tmp_path, fmt, fault):
    doc, _, stroke, pair, _ = _collision()
    _additional(doc, pair)
    point, label, *_ = pair[0]
    if fault == "absent":
        point.discard_xdata("EXTRA")
    elif fault == "mismatch":
        _data(label, EXTRA="SAMPLE_1")
    elif fault == "hidden_stroke":
        stroke.dxf.transparency = 0x02000000
    else:
        for obj in (point, label):
            obj.set_xdata("EXTRA", [(1070, 1)] if fault == "integer" else [(1000, "X" * 129)])
    report = _read(_save(tmp_path, doc, fmt))
    _absent(report)
    assert len(report["grouped_terminal_ends"]) == 2
    assert report["group_text_repeats"][0]["unmatched"]


@pytest.mark.parametrize(
    "fault", ["slot", "owner", "location", "mirror", "width", "wrong_digest", "raw_extra"]
)
def test_physical_source_must_agree_with_loaded_objects(tmp_path, fault):
    doc, _, _, pair, _ = _collision()
    if fault == "raw_extra":
        _additional(doc, pair)
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    sha = engineering.digest(path)
    if fault == "wrong_digest":
        report = review(loaded, sha, "0" * 64, source_path=path)
    else:
        point, label, *_ = pair[1]
        raw = path.read_text(encoding="utf8")
        h = label.dxf.handle if fault in ("mirror", "width") else point.dxf.handle
        start = raw.index(f"  5\n{h}\n")
        stop = raw.index("\n  0\n", start)
        record = raw[start:stop]
        before, after = {
            "slot": ("1000\n3", "1000\n2"),
            "owner": ("330\n" + point.dxf.owner, "330\n0"),
            "location": (" 10\n20.0", " 10\n21.0"),
            "mirror": ("100\nAcDbText\n", "100\nAcDbText\n 71\n2\n"),
            "width": (" 41\n0.8", " 41\n0.7"),
            "raw_extra": ("1000\nSAMPLE_1", "1000\nSAMPLE_2"),
        }[fault]
        assert before in record
        path.write_text(
            raw[:start] + record.replace(before, after, 1) + raw[stop:], encoding="utf8"
        )
        report = _read(path, loaded)
    _absent(report)
    if fault in ("mirror", "width", "raw_extra"):
        assert len(report["grouped_terminal_ends"]) == 2
        assert report["group_text_repeats"][0]["unmatched"]
    else:
        assert multi_stem_followup(report)["group_terminal_unverified"]
