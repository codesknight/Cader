"""Three secondary crossings are a single drawing observation, never a circuit."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_branches import _drawing  # noqa: E402
from test_terminal_group_fills import _disk  # noqa: E402
from test_terminal_group_steps import _read, _settings  # noqa: E402
from test_terminal_group_text import _save  # noqa: E402
from test_terminal_group_traces import _other  # noqa: E402

from cader_mcp import engineering, terminal_group_branches, terminal_group_obstacles  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402


def _secondary(n=2):
    doc, _, _, arms, _ = _drawing()
    model = doc.modelspace()
    rows = []
    for arm, repeats in zip(arms, (n, 1, 1), strict=True):
        p = arm.dxf.end
        delta = p - arm.dxf.start
        run = []
        for i in range(3 * repeats - 1):
            entity = model.add_line(p, p + delta)
            run.append(_other(doc, entity) if i % 3 == 0 else _settings(entity))
            p += delta
        other = delta.orthogonal()
        additional = [_settings(model.add_line(p, p + q)) for q in (delta, other, -other)]
        rows.append((arm, run, additional))
    return doc, rows


def _row(report):
    (item,) = report["group_point_conflicts"]
    trace = item["other_trace"]
    assert trace["stop"] == "near_perpendicular"
    branch = trace["separate_branch"]
    assert branch["gap_crossed"] is False
    return branch


def _absent(report):
    assert "secondary" not in _row(report)
    follow = multi_stem_followup(report)
    assert not {"group_secondary_crossings", "group_secondary_lines"} & follow.keys()
    assert "check_group_crossing_symbols" not in follow["tasks"]
    assert follow["group_separate_branches"] == 1 and follow["group_separate_lines"] == 8
    assert follow["group_point_conflicts"] == follow["group_unmatched_texts"] == 1
    assert follow["grouped_terminal_ends"] == 2
    assert not follow["electrical_verified"] and not follow["write_authorized"]


def _nested(doc, location):
    child = doc.blocks.new("nested")
    edge = child.add_line((0, -0.25), (0, 0.25))
    child.add_arc((0, 0), 0.4, 0, 90)
    child.add_circle((0, 0), 0.35)
    child.add_text("?", dxfattribs={"height": 0.25})
    block = doc.blocks.new("outer")
    nested = block.add_blockref("nested", (10, 0))
    x, y, _ = location
    # The insertion point remains far away. Only the transformed child can
    # overlap the observed crossing after rotation and scaling.
    top = doc.modelspace().add_blockref(
        "outer", (x, y - 20), dxfattribs={"xscale": 2, "yscale": 2, "rotation": 90}
    )
    return top, nested, edge


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("n", [1, 2, 8])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("rotate", [False, True])
def test_all_three_anchored_crossings_are_geometry_only(tmp_path, fmt, n, reverse, rotate):
    doc, rows = _secondary(n)
    model = doc.modelspace()
    for arm, run, others in rows:
        for e in others:
            _settings(model.add_line(e.dxf.end, 2 * e.dxf.end - e.dxf.start))
        if reverse:
            for e in (arm, *run, *others):
                e.dxf.start, e.dxf.end = e.dxf.end, e.dxf.start
    if rotate:
        for e in model:
            d = e.dxf
            if e.dxftype() == "LINE":
                d.start, d.end = (-d.start.y, d.start.x), (-d.end.y, d.end.x)
            elif e.dxftype() == "POINT":
                d.location = (-d.location.y, d.location.x)
            elif e.dxftype() == "TEXT":
                d.insert = (-d.insert.y, d.insert.x)
                if not e.get_reactors():
                    d.rotation = 90
            else:
                arc = e.paths[0].edges[0]
                arc.center = (-arc.center.y, arc.center.x)
    # The outer rectangle encloses all centers. Its edges do not cross them.
    model.add_lwpolyline([(-200, -200), (200, -200), (200, 200), (-200, 200)], close=True)
    _nested(doc, (300, 300, 0))
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    manifest = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    branch = _row(report)
    assert branch["secondary"] == dict(
        scope="group_secondary_crossings",
        crossings=[
            dict(
                arm=arm.dxf.handle,
                lines=[e.dxf.handle for e in run],
                other_arms=[e.dxf.handle for e in others],
            )
            for arm, run, others in rows
        ],
        same_fill_observed=False,
        gap_crossed=False,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    follow = multi_stem_followup(report)
    assert follow == manifest["sheets"][0]["route"]["terminal_followup"]
    assert follow["group_secondary_crossings"] == 3
    assert follow["group_secondary_lines"] == 3 * n + 3
    assert follow["group_separate_lines"] == 8 and follow["group_line_steps"] == 2
    assert "group_round_fills" not in follow
    assert plan["tasks"] == follow["tasks"]
    assert plan["tasks"][-4:] == [
        "check_group_branch_legend",
        "check_group_crossing_symbols",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]
    assert report["unresolved"] == [dict(reason="group_terminal_review", count=2)]
    assert plan["status"] == "needs_evidence" and not plan["write_authorized"]
    assert not (folder / "terminal-edits.json").exists()
    assert manifest["edits"] == 0 and engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "missing_run",
        "one_missing",
        "two_missing",
        "all_missing",
        "too_long",
        "adjacent_run",
        "adjacent_arm",
        "adjacent_overlap",
        "skew",
        "short",
        "coincident",
        "pickup",
        "elbow",
        "collision",
        "hidden_cross",
        "center_point",
        "hidden_point",
        "extra_at_end",
        "interior_point",
        "line_in_disk",
        "opening",
        "excess_contact",
        "invisible",
        "hidden_arm",
        "other_layer",
        "group",
        "elevated",
        "thick",
        "wrong_profile",
        "different_style",
        "different_xdata",
        "missing_field",
        "center_fill",
        "near_fill",
        "fill_on_lead",
        "fill_on_arm",
        "circle",
        "touching_arc",
        "text",
        "align",
        "polyline",
        "wide_edge",
        "unknown_bulge",
        "block",
        "nested",
        "nested_on_line",
        "unresolved",
        "obstacle_budget",
        "budget",
    ],
)
def test_incomplete_or_ambiguous_secondary_set_withholds_all_three(
    tmp_path, fmt, fault, monkeypatch
):
    doc, rows = _secondary(9 if fault == "too_long" else 2)
    model = doc.modelspace()
    _, run, peers = rows[0]
    x, y, _ = run[-1].dxf.end
    u, v, _ = run[1].dxf.start
    if fault == "missing_run":
        model.delete_entity(run[-1])
    elif fault in ("one_missing", "two_missing", "all_missing"):
        n = {"one_missing": 1, "two_missing": 2, "all_missing": 3}[fault]
        for _, _, arms in rows[-n:]:
            model.delete_entity(arms[-1])
    elif fault == "adjacent_run":
        run[1].dxf.start = (nextafter(u, inf), v)
    elif fault == "adjacent_arm":
        peers[0].dxf.start = (nextafter(x, inf), y)
    elif fault == "adjacent_overlap":
        run[1].dxf.start = (nextafter(u, -inf), v)
    elif fault == "skew":
        peers[1].dxf.end = (nextafter(x, inf), y + 2)
    elif fault == "short":
        peers[0].dxf.end = (x + 0.5, y)
    elif fault == "coincident":
        peers[1].dxf.end = peers[-1].dxf.end
    elif fault == "pickup":
        peers[0].dxf.start = (x - 1, y)
    elif fault == "elbow":
        run[2].dxf.end = run[2].dxf.start + (0, 2)
    elif fault == "collision":
        model.add_line((x - 3, y - 1), (x - 3, y + 1))
    elif fault == "hidden_cross":
        model.add_line((x - 1, y + 1), (x + 1, y + 1)).dxf.invisible = 1
    elif fault == "center_point":
        model.add_point((x, y))
    elif fault == "hidden_point":
        model.add_point((x + 0.3, y - 0.3)).dxf.invisible = 1
    elif fault == "extra_at_end":
        model.add_line((x, y), (x + 1, y + 1))
    elif fault == "interior_point":
        model.add_point((x + 1, y))
    elif fault == "line_in_disk":
        model.add_line((x + 0.3, y + 0.4), (x + 3, y + 2))
    elif fault == "opening":
        peers[0].dxf.start = (x + 0.2, y)
    elif fault == "excess_contact":
        model.add_line((x + 2, y), (x + 2, y + 1))
        model.add_line((x + 2, y), (x + 3, y))
    elif fault == "invisible":
        run[0].dxf.invisible = 1
    elif fault == "hidden_arm":
        peers[2].dxf.invisible = 1
    elif fault == "other_layer":
        peers[1].dxf.layer = "body"
    elif fault == "group":
        doc.groups.new().set_data([run[3]])
    elif fault == "elevated":
        run[1].dxf.end = (u + 2, v, 0.01)
    elif fault == "thick":
        peers[0].dxf.thickness = 2
    elif fault == "wrong_profile":
        run[1].dxf.color = 7
    elif fault == "different_style":
        peers[2].dxf.lineweight = 20
    elif fault == "different_xdata":
        run[3].set_xdata("EXTRA_SETTING", [(1070, 9)])
    elif fault == "missing_field":
        run[2].discard_xdata("回路间距")
    elif fault == "center_fill":
        _disk(model, (x, y))
    elif fault == "near_fill":
        _disk(model, (x + 0.5, y - 0.5))
    elif fault == "fill_on_lead":
        _disk(model, (x - 1, y))
    elif fault == "fill_on_arm":
        _disk(model, (x + 1, y))
    elif fault == "circle":
        model.add_circle((x, y), 0.4)
    elif fault == "touching_arc":
        model.add_arc((x + 0.45, y + 0.45), 0.25, 90, 270)
    elif fault == "text":
        model.add_text("X", dxfattribs={"insert": (x, y), "height": 0.25})
    elif fault == "align":
        model.add_text(
            "X",
            dxfattribs={"insert": (300, 300), "height": 0.25, "halign": 1, "align_point": (x, y)},
        )
    elif fault == "polyline":
        model.add_lwpolyline([(x - 1, y + 1), (x + 1, y + 1)])
    elif fault == "wide_edge":
        model.add_lwpolyline(
            [(x + 0.7, y + 0.4), (x + 0.7, y + 1)], dxfattribs={"const_width": 0.8}
        )
    elif fault == "unknown_bulge":
        model.add_lwpolyline([(x - 1, y + 1, 1), (x + 1, y + 1, 0)], format="xyb")
    elif fault == "block":
        local = doc.blocks.new("test")
        local.add_point((x, y))
        model.add_blockref("test", (0, 0))
    elif fault == "nested":
        _nested(doc, (x, y, 0))
    elif fault == "nested_on_line":
        _nested(doc, (x - 3, y, 0))
    elif fault == "unresolved":
        model.add_blockref("MISSING", (0, 0))
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_branches, "_MAX_SECONDARY_COMPARISONS", 1)
    elif fault == "obstacle_budget":
        monkeypatch.setattr(terminal_group_obstacles, "_MAX_EXPANDED", 1)
    _absent(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize("role", ["line", "arm"])
def test_prior_handle_usage_blocks_secondary_set(tmp_path, monkeypatch, role):
    doc, rows = _secondary()
    h = rows[-1][1 if role == "line" else 2][-1].dxf.handle
    original = terminal_group_branches._secondary

    def reserve(doc, hits, lines, points, circles, profiles, members, reserved, path):
        original(doc, hits, lines, points, circles, profiles, members, reserved | {h}, path)

    monkeypatch.setattr(terminal_group_branches, "_secondary", reserve)
    _absent(_read(_save(tmp_path, doc, "asc")))


@pytest.mark.parametrize("fault", ["profile", "circle", "polyline", "nested", "nested_line"])
def test_original_dxf_conflict_cannot_silently_disappear(tmp_path, fault):
    doc, rows = _secondary()
    model = doc.modelspace()
    entity = rows[0][1][0]
    before, after = "1070\n7", "1070\n5"
    if fault == "circle":
        entity = model.add_circle((300, 300), 0.25)
        before, after = " 40\n0.25", " 40\n1.25"
    elif fault == "polyline":
        entity = model.add_lwpolyline([(300, 300), (301, 300)])
        before, after = " 10\n301.0", " 10\n302.0"
    elif fault.startswith("nested"):
        _, nested, edge = _nested(doc, (300, 300, 0))
        entity = nested if fault == "nested" else edge
        before, after = (
            (" 10\n10.0", " 10\n11.0") if fault == "nested" else (" 20\n-0.25", " 20\n-0.35")
        )
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    raw = path.read_text(encoding="utf8")
    start = raw.index(f"  5\n{entity.dxf.handle}\n")
    stop = raw.index("\n  0\n", start)
    segment = raw[start:stop]
    assert before in segment
    path.write_text(raw[:start] + segment.replace(before, after, 1) + raw[stop:], encoding="utf8")
    _absent(_read(path, loaded))
