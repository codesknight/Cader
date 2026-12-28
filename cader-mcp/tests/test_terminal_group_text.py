"""TEXT observations can be shared or repeated without identifying a wire."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_steps import _anchor, _read, _sample, _settings  # noqa: E402

from cader_mcp import engineering, terminal_group_text  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402


def _text(layout, where, value="TAG_A"):
    return layout.add_text(value, dxfattribs={"layer": "labels", "height": 1, "insert": where})


def _drawing():
    doc, lead, step = _sample()
    doc.layers.add("labels")
    mark = _text(doc.modelspace(), (0, -7))
    return doc, lead, step, mark


def _save(tmp_path, doc, fmt):
    path = tmp_path / "sheet-1" / "drawing.dxf"
    path.parent.mkdir()
    doc.saveas(path, fmt=fmt)
    return path


def _ends(report):
    return [item["continuation"]["far_end"] for item in report["grouped_terminal_ends"]]


def _absent(report):
    ends = _ends(report)
    assert ends and all("nearby_text" not in end for end in ends)
    followup = multi_stem_followup(report)
    assert (
        not {
            "group_text_ends",
            "group_text_anchors",
            "group_repeated_text_ends",
            "group_shared_text_ends",
        }
        & followup.keys()
    )
    assert "check_group_text_anchors" not in followup["tasks"]
    assert "check_group_far_ends" in followup["tasks"]
    assert not followup["write_authorized"] and not followup["electrical_verified"]
    assert report["unresolved"] == [dict(reason="group_terminal_review", count=len(ends))]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    ("direction", "rotation"),
    [("up", 0), ("down", 180), ("left", 90), ("right", 270)],
)
@pytest.mark.parametrize("align", [(0, 0), (1, 0), (0, 2), (2, 3)])
def test_physical_10_or_11_anchor_and_line_direction(tmp_path, fmt, direction, rotation, align):
    doc, lead, step, text = _drawing()
    if direction == "up":
        lead.dxf.end = (0, 2)
        step.dxf.start, step.dxf.end = (0, 2), (0, 6)
        text.dxf.insert = (0, 7)
    if direction in ("left", "right"):
        sign = 1 if direction == "right" else -1
        step.dxf.end = (4 * sign, -2)
        text.dxf.insert = (5 * sign, -2)
    if rotation in (180, 270):
        step.dxf.start, step.dxf.end = step.dxf.end, step.dxf.start
    text.dxf.rotation = rotation
    text.dxf.halign, text.dxf.valign = align
    if any(align):
        text.dxf.align_point = text.dxf.insert
        text.dxf.insert = (50, 50)
    else:
        # A stray alignment point is not the actual baseline-left anchor.
        text.dxf.align_point = (50, 50)
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    receipt = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    (end,) = _ends(report)
    assert end["kind"] == "no_line" and not end["line_count"]
    assert end["nearby_text"] == dict(
        scope="group_text_anchor",
        text=text.dxf.handle,
        anchor="align" if any(align) else "insert",
        line_direction=direction,
        rotation=rotation,
        literal_occurrences=1,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    assert text.dxf.text not in json.dumps(end)
    summary = multi_stem_followup(report)
    assert summary == receipt["sheets"][0]["route"]["terminal_followup"]
    assert summary["group_text_ends"] == summary["group_text_anchors"] == 1
    assert summary["group_shared_text_ends"] == summary["group_repeated_text_ends"] == 0
    assert summary["tasks"][3:5] == ["check_group_far_ends", "check_group_text_anchors"]
    assert plan["status"] == "needs_evidence" and plan["tasks"] == summary["tasks"]
    assert plan["blockers"]["group_terminal_review"] == 1 and not plan["write_authorized"]
    assert not summary["electrical_verified"] and not (folder / "terminal-edits.json").exists()
    assert engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("duplicate", [True, False])
def test_opposing_ends_share_one_text_independently_of_literal_repetition(tmp_path, fmt, duplicate):
    doc, _, _, mark = _drawing()
    model = doc.modelspace()
    _anchor(doc, -14, -12, "B2")
    _settings(model.add_line((0, -12), (0, -8)))
    if duplicate:
        _text(model, (30, 30))
        _text(model, (40, 30)).dxf.invisible = 1
    _text(doc.layout(), (0, -7))
    _text(model, (50, 30), "tag_a")
    report = _read(_save(tmp_path, doc, fmt))
    first, second = [end["nearby_text"] for end in _ends(report)]
    assert first == {**second, "line_direction": "down"} and second["line_direction"] == "up"
    assert first["text"] == mark.dxf.handle
    assert first["literal_occurrences"] == (3 if duplicate else 1)
    followup = multi_stem_followup(report)
    assert followup["group_text_anchors"] == 1
    assert followup["group_shared_text_ends"] == followup["group_text_ends"] == 2
    assert followup["group_repeated_text_ends"] == (2 if duplicate else 0)
    assert not followup["write_authorized"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
def test_identical_literals_are_not_the_same_text_handle(tmp_path, fmt):
    doc, _, _, _ = _drawing()
    model = doc.modelspace()
    _anchor(doc, -20, -22, "B2")
    _settings(model.add_line((0, -22), (0, -26)))
    _text(model, (0, -27))
    report = _read(_save(tmp_path, doc, fmt))
    followup = multi_stem_followup(report)
    assert followup["group_repeated_text_ends"] == followup["group_text_anchors"] == 2
    assert followup["group_shared_text_ends"] == 0
    assert len({end["nearby_text"]["text"] for end in _ends(report)}) == 2


@pytest.mark.parametrize(
    "fault",
    [
        "behind",
        "side",
        "nearly_side",
        "too_far",
        "alignment_far",
        "rotation",
        "nearly_perpendicular",
        "mirrored",
        "upside_down",
        "oblique",
        "scaled",
        "style_mirror",
        "style_vertical",
        "quick_text",
        "unicode_format",
        "field",
        "trim",
        "blank",
        "hidden",
        "ungrouped_xdata",
        "grouped",
        "same_layer",
        "nonplot",
        "tilt",
        "elevated",
        "thick",
        "paper",
        "two_labels",
        "hidden_competitor",
        "aligned_competitor",
        "extra_line_end",
        "hidden_end",
        "unrelated_shared",
        "line_stop",
        "budget",
    ],
)
@pytest.mark.parametrize("fmt", ["asc", "bin"])
def test_unverified_or_competing_anchors_cannot_assign_labels(tmp_path, monkeypatch, fmt, fault):
    doc, _, _, mark = _drawing()
    model = doc.modelspace()
    d = mark.dxf
    if fault == "behind":
        d.insert = (0, -5)
    elif fault == "side":
        d.insert = (1, -6)
    elif fault == "nearly_side":
        d.insert = (1, nextafter(-6, -inf))
    elif fault == "too_far":
        d.insert = (0, nextafter(-8, -inf))
    elif fault == "alignment_far":
        d.halign, d.align_point = 1, (20, 20)
    elif fault == "rotation":
        d.rotation = 90
    elif fault == "nearly_perpendicular":
        d.rotation = 179.999999999
    elif fault == "mirrored":
        d.text_generation_flag = 2
    elif fault == "upside_down":
        d.text_generation_flag = 4
    elif fault == "oblique":
        d.oblique = 10
    elif fault == "scaled":
        d.width = 0.5
    elif fault == "style_mirror":
        doc.styles.get("Standard").dxf.generation_flags = 2
    elif fault == "style_vertical":
        doc.styles.get("Standard").dxf.flags = 4
    elif fault == "quick_text":
        doc.header["$QTEXTMODE"] = 1
    elif fault == "unicode_format":
        d.text = "AX%%d"
    elif fault == "field":
        d.text = "%<field>%"
    elif fault == "trim":
        d.text = " TAG_A "
    elif fault == "blank":
        d.text = ""
    elif fault == "hidden":
        d.invisible = 1
    elif fault == "ungrouped_xdata":
        doc.appids.add("NOTE")
        mark.set_xdata("NOTE", [(1000, "X")])
    elif fault == "grouped":
        doc.groups.new().set_data([mark])
    elif fault == "same_layer":
        d.layer = "0"
    elif fault == "nonplot":
        doc.layers.get("labels").dxf.plot = 0
    elif fault == "tilt":
        d.extrusion = (0, 0, -1)
    elif fault == "elevated":
        d.insert = (0, -7, 1)
    elif fault == "thick":
        d.thickness = 1
    elif fault == "paper":
        model.move_to_layout(mark, doc.layout())
    elif fault in ("two_labels", "hidden_competitor", "aligned_competitor"):
        other = _text(model, (0.5, -7), "OTHER")
        if fault == "hidden_competitor":
            other.dxf.invisible = 1
        elif fault == "aligned_competitor":
            other.dxf.halign = 2
            other.dxf.align_point = (0.5, -7)
            other.dxf.insert = (90, 90)
    elif fault in ("extra_line_end", "hidden_end"):
        other = model.add_line((1, -8), (5, -8))
        other.dxf.invisible = int(fault == "hidden_end")
    elif fault == "unrelated_shared":
        _anchor(doc, -14, -12, "B2")
        _settings(model.add_line((0, -12), (0, -8)))
        _text(model, (0, -9), "OTHER")
    elif fault == "line_stop":
        model.add_line((0, -6), (4, -6))
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_text, "_MAX_COMPARISONS", 1)
    _absent(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize(
    "fault",
    [
        "insert",
        "align",
        "justification",
        "duplicate11",
        "orientation",
        "raw_mirror",
        "raw_style",
        "raw_style_owner",
        "raw_style_vertical",
        "raw_alignment_subclass",
        "raw_insert_subclass",
        "raw_header_duplicate",
        "raw_quick",
        "raw_width",
        "raw_transparency",
        "raw_literal",
        "wrong_owner",
    ],
)
def test_raw_record_mismatch_is_not_repaired_by_the_loaded_anchor(tmp_path, fault):
    doc, _, _, text = _drawing()
    text.dxf.halign, text.dxf.align_point = 1, text.dxf.insert
    text.dxf.insert = (50, 50)
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    raw = path.read_text(encoding="utf8")
    target = doc.styles.get("Standard") if fault.startswith("raw_style_") else text
    start = raw.index(f"  5\n{target.dxf.handle}\n")
    end = raw.index("  0\n", start)
    tags = raw[start:end].splitlines()
    if fault == "insert":
        tags[tags.index(" 10") + 1] = "20"
    elif fault == "align":
        tags[tags.index(" 11") + 1] = "100"
    elif fault == "justification":
        tags[tags.index(" 72") + 1] = "0"
    elif fault == "duplicate11":
        tags.extend([" 11", "0", " 21", "-8", " 31", "0"])
    elif fault == "orientation":
        tags.extend([" 50", "180"])
    elif fault == "raw_mirror":
        tags.extend([" 71", "4"])
    elif fault == "raw_style":
        tags.extend(["  7", "OTHER"])
    elif fault in ("raw_style_owner", "wrong_owner"):
        tags[tags.index("330") + 1] = doc.rootdict.dxf.handle
    elif fault == "raw_style_vertical":
        tags[tags.index(" 70") + 1] = "4"
    elif fault == "raw_alignment_subclass":
        i = tags.index(" 72")
        tags.extend(tags[i : i + 2])
        del tags[i : i + 2]
    elif fault == "raw_insert_subclass":
        i = tags.index(" 10")
        point = tags[i : i + 6]
        del tags[i : i + 6]
        tags[i - 2 : i - 2] = point
    elif fault == "raw_quick":
        raw = raw.replace("$QTEXTMODE\n 70\n0\n", "$QTEXTMODE\n 70\n1\n")
    elif fault == "raw_width":
        tags.extend([" 41", "0.5"])
    elif fault == "raw_transparency":
        tags.extend(["440", "33554432"])
    elif fault == "raw_literal":
        tags[tags.index("  1") + 1] = "DIFFERENT"
    changed = raw[:start] + "\n".join(tags) + "\n" + raw[end:]
    if fault == "raw_header_duplicate":
        changed = changed.replace("$QTEXTMODE\n 70\n0\n", "$QTEXTMODE\n 70\n0\n 70\n1\n")
    assert changed != path.read_text(encoding="utf8")
    path.write_text(changed, encoding="utf8")
    report = _read(path, loaded)
    if fault.startswith("raw_") and fault != "raw_literal":
        _absent(report)
    else:
        assert "grouped_terminal_ends" not in report
        assert report["unresolved"] == [{"reason": "group_terminal_unverified"}]
        assert multi_stem_followup(report)["tasks"][0] == "check_device_source"
