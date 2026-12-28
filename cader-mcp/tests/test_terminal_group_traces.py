"""Never trace past an inexact corner or infer a wire from repeated profiles."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_conflicts import _collision  # noqa: E402
from test_terminal_group_steps import _read, _settings  # noqa: E402
from test_terminal_group_text import _save  # noqa: E402

from cader_mcp import engineering, terminal_group_traces  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402


def _other(doc, line):
    line.dxf.color = 1
    line.set_xdata("EXTRA_SETTING", [(1070, 7)])
    return line


def _diagram(n=3, swap=False):
    doc, _, _, pair, mark = _collision()
    model = doc.modelspace()
    doc.appids.add("EXTRA_SETTING")
    point, _, _, step = pair[int(not swap)]
    x, y = step.dxf.end.x, step.dxf.end.y
    if swap:
        mark.dxf.insert = (20.3, -1)
    spans = []
    for i in range(n):
        item = {}
        if i:
            item["bridge"] = _settings(model.add_line((x, y), (x, y - 2)))
            y -= 2
        item["middle"] = _other(doc, model.add_line((x, y), (x, y - 2)))
        item["opposite"] = _settings(model.add_line((x, y - 2), (x, y - 4)))
        spans.append(item)
        y -= 4
    near = _other(doc, model.add_line((x + 1e-9, y), (x + 3, y)))
    return doc, point, step, spans, near


def _withheld(report):
    (conflict,) = report["group_point_conflicts"]
    assert "other_trace" not in conflict
    follow = multi_stem_followup(report)
    assert follow["group_point_conflicts"] == follow["group_unmatched_texts"] == 1
    assert follow["group_line_steps"] == follow["grouped_terminal_ends"] == 2
    assert not {"group_conflict_traces", "group_conflict_spans"} & follow.keys()
    assert "check_group_trace_gaps" not in follow["tasks"]
    assert "check_group_point_conflicts" in follow["tasks"]
    assert not follow["electrical_verified"] and not follow["write_authorized"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("n", [1, 3, 8])
@pytest.mark.parametrize("swap", [False, True])
@pytest.mark.parametrize("horizontal", [False, True])
def test_exact_run_stops_at_nonzero_clearance(tmp_path, fmt, n, swap, horizontal):
    doc, point, step, spans, near = _diagram(n, swap)
    # Further geometry on the far side of the clearance is deliberately ignored.
    x, y, _ = near.dxf.end
    _settings(doc.modelspace().add_line((x, y), (x + 4, y)))
    if swap:
        for line in [step, near, *(e for span in spans for e in span.values())]:
            line.dxf.start, line.dxf.end = line.dxf.end, line.dxf.start
    if horizontal:
        for entity in doc.modelspace():
            d = entity.dxf
            if entity.dxftype() == "LINE":
                d.start, d.end = (d.start.y, d.start.x), (d.end.y, d.end.x)
            elif entity.dxftype() == "POINT":
                d.location = (d.location.y, d.location.x)
            else:
                d.insert = (d.insert.y, d.insert.x)
                if not entity.get_reactors():
                    d.rotation = 90
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    manifest = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    (row,) = report["group_point_conflicts"]
    assert point.dxf.handle != row["near_point"] and step.dxf.handle != row["step_line"]
    assert row["other_trace"] == dict(
        scope="group_conflict_trace",
        point=point.dxf.handle,
        step_line=step.dxf.handle,
        spans=[{key: v.dxf.handle for key, v in s.items()} for s in spans],
        near_line=near.dxf.handle,
        stop="near_perpendicular",
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    assert report["unresolved"] == [dict(reason="group_terminal_review", count=2)]
    follow = multi_stem_followup(report)
    assert follow == manifest["sheets"][0]["route"]["terminal_followup"]
    assert follow["group_conflict_traces"] == follow["group_unmatched_texts"] == 1
    assert follow["group_conflict_spans"] == n
    assert follow["grouped_terminal_ends"] == follow["group_line_steps"] == 2
    assert "group_profile_spans" not in follow
    assert plan["tasks"] == follow["tasks"]
    assert plan["tasks"][-4:] == [
        "check_group_point_conflicts",
        "check_group_trace_gaps",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]
    assert plan["status"] == "needs_evidence" and not plan["write_authorized"]
    assert not (folder / "terminal-edits.json").exists() and manifest["edits"] == 0
    assert engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "too_many",
        "adjacent_start",
        "adjacent_bridge",
        "adjacent_opposite",
        "tiny_overlap",
        "missing_bridge",
        "same_style",
        "base_fields",
        "different_width",
        "wrong_width",
        "different_style",
        "different_label",
        "missing_label",
        "other_layer",
        "hidden",
        "group",
        "z",
        "thickness",
        "crossing",
        "hidden_crossing",
        "branch",
        "point",
        "gap_point",
        "near_branch",
        "near_competitor",
        "shared",
        "exact_corner",
        "projected_inside",
        "too_far",
        "diagonal_ulp",
        "bent",
        "reversed_gap",
        "wrong_near_profile",
        "hidden_near",
        "budget",
    ],
)
def test_incomplete_or_ambiguous_geometry_keeps_old_conflict(tmp_path, fmt, fault, monkeypatch):
    doc, _, step, spans, near = _diagram(9 if fault == "too_many" else 3)
    model = doc.modelspace()
    m = spans[1]["middle"]
    b = spans[1]["bridge"]
    o = spans[1]["opposite"]
    x, y, _ = m.dxf.start
    sx, sy, _ = near.dxf.start
    if fault == "adjacent_start":
        spans[0]["middle"].dxf.start = (x, nextafter(-6, -inf))
    elif fault == "adjacent_bridge":
        b.dxf.start = (x, nextafter(b.dxf.start.y, -inf))
    elif fault == "adjacent_opposite":
        o.dxf.start = (x, nextafter(o.dxf.start.y, -inf))
    elif fault == "tiny_overlap":
        m.dxf.start = (x, nextafter(y, inf))
    elif fault == "missing_bridge":
        model.delete_entity(b)
    elif fault == "same_style":
        for span in spans:
            span["middle"].dxf.color = 256
        near.dxf.color = 256
    elif fault == "base_fields":
        m.discard_xdata("EXTRA_SETTING")
        _settings(m)
    elif fault == "different_width":
        o.dxf.lineweight = 50
    elif fault == "wrong_width":
        b.dxf.lineweight = 50
    elif fault == "different_style":
        m.dxf.color = 3
    elif fault == "different_label":
        m.set_xdata("EXTRA_SETTING", [(1070, 8)])
    elif fault == "missing_label":
        m.discard_xdata("EXTRA_SETTING")
    elif fault == "other_layer":
        m.dxf.layer = "body"
    elif fault == "hidden":
        m.dxf.invisible = 1
    elif fault == "group":
        doc.groups.new().set_data([m])
    elif fault == "z":
        m.dxf.start = (x, y, 1)
    elif fault == "thickness":
        b.dxf.thickness = 1
    elif fault in ("crossing", "hidden_crossing"):
        model.add_line((x - 1, y - 1), (x + 1, y - 1)).dxf.invisible = int(
            fault == "hidden_crossing"
        )
    elif fault == "branch":
        model.add_line((x, y), (x + 1, y))
    elif fault == "point":
        model.add_point((x, y - 1))
    elif fault == "gap_point":
        model.add_point((sx, sy))
    elif fault == "near_branch":
        model.add_line((sx, sy), (sx, sy - 1))
    elif fault == "near_competitor":
        model.add_line((x - 1, sy), (x - 1e-9, sy)).dxf.invisible = 1
    elif fault == "shared":
        model.add_line(m.dxf.start, m.dxf.end)
    elif fault == "exact_corner":
        near.dxf.start = (x, sy)
    elif fault == "projected_inside":
        near.dxf.start = (x - 1e-9, sy)
    elif fault == "too_far":
        near.dxf.start = (x + 1.1e-7, sy)
    elif fault == "diagonal_ulp":
        near.dxf.start = (sx, nextafter(sy, inf))
        near.dxf.end = (x + 3, nextafter(sy, inf))
    elif fault == "bent":
        near.dxf.end = (x + 3, sy + 1)
    elif fault == "reversed_gap":
        near.dxf.end = (x - 3, sy)
    elif fault == "wrong_near_profile":
        near.set_xdata("EXTRA_SETTING", [(1070, 5)])
    elif fault == "hidden_near":
        near.dxf.invisible = 1
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_traces, "_MAX_COMPARISONS", 1)
    _withheld(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize("kind", ["step", "bridge", "middle", "opposite", "near"])
def test_reserved_old_line_cannot_be_claimed(tmp_path, monkeypatch, kind):
    doc, _, step, spans, near = _diagram()
    reserved = dict(step=step, near=near, **spans[1])[kind].dxf.handle
    original = terminal_group_traces.observe_conflict_traces

    def reserve(doc, rows, claims, profiles, lines, used):
        original(doc, rows, claims, profiles, lines, used | {reserved})

    monkeypatch.setattr("cader_mcp.terminal_group_conflicts.observe_conflict_traces", reserve)
    _withheld(_read(_save(tmp_path, doc, "asc")))


@pytest.mark.parametrize("fault", ["middle", "near", "style", "subclass"])
def test_loaded_profile_needs_physical_confirmation(tmp_path, fault):
    doc, _, _, spans, near = _diagram()
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    raw = path.read_text(encoding="utf8")
    h = (near if fault == "near" else spans[1]["middle"]).dxf.handle
    start = raw.index(f"  5\n{h}\n")
    stop = raw.index("\n  0\n", start)
    record = raw[start:stop]
    before, after = (" 62\n1", " 62\n2") if fault == "style" else ("1070\n7", "1070\n8")
    if fault == "subclass":
        before = "100\nAcDbLine\n 10\n20.0\n"
        after = " 10\n20.0\n100\nAcDbLine\n"
    assert before in record
    path.write_text(raw[:start] + record.replace(before, after, 1) + raw[stop:], encoding="utf8")
    _withheld(_read(path, loaded))


@pytest.mark.parametrize("fmt", ["asc", "bin"])
def test_nonplotting_layer_withholds_only_trace(tmp_path, fmt):
    doc, _, _, _, _ = _diagram()
    # The group's existing title is on the default layer, so move only
    # ungrouped carrier segments onto a separate nonplotting layer.
    doc.layers.add("HIDDEN_TRACE").dxf.plot = 0
    for e in doc.modelspace().query("LINE"):
        if not e.get_reactors() and e.dxf.start.x >= 20:
            e.dxf.layer = "HIDDEN_TRACE"
    _withheld(_read(_save(tmp_path, doc, fmt)))
