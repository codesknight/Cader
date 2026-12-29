"""The far side of a gap has its own evidence. Do not connect it."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_fills import _disk  # noqa: E402
from test_terminal_group_steps import _read, _settings  # noqa: E402
from test_terminal_group_text import _save  # noqa: E402
from test_terminal_group_traces import _diagram, _other  # noqa: E402

from cader_mcp import engineering, terminal_group_branches  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402


def _drawing(n=2):
    doc, _, _, _, near = _diagram()
    model = doc.modelspace()
    doc.layers.add("dots")
    x, y, _ = near.dxf.end
    run = []
    for i in range(3 * n + 1):
        line = model.add_line((x, y), (x + 2, y))
        run.append(_other(doc, line) if i % 3 == 2 else _settings(line))
        x += 2
    arms = [_settings(model.add_line((x, y), v)) for v in ((x + 2, y), (x, y + 2), (x, y - 2))]
    hatch = _disk(model, (x, y))
    return doc, near, run, arms, hatch


def _withheld(report):
    (row,) = report["group_point_conflicts"]
    assert "separate_branch" not in row["other_trace"]
    assert row["other_trace"]["stop"] == "near_perpendicular"
    follow = multi_stem_followup(report)
    assert follow["group_conflict_traces"] == 1 and follow["group_conflict_spans"] == 3
    assert not {"group_separate_lines", "group_separate_branches"} & follow.keys()
    assert "check_group_branch_legend" not in follow["tasks"]
    assert "check_group_trace_gaps" in follow["tasks"]
    assert not follow["write_authorized"] and not follow["electrical_verified"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("n", [1, 12, 16])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("rotate", [False, True])
def test_separate_collinear_observation_with_distinct_hatch(tmp_path, fmt, n, reverse, rotate):
    doc, near, run, arms, mark = _drawing(n)
    for arm in arms:
        a, b = arm.dxf.start, arm.dxf.end
        _settings(doc.modelspace().add_line(b, 2 * b - a))
    if reverse:
        for line in [near, *run, *arms]:
            line.dxf.start, line.dxf.end = line.dxf.end, line.dxf.start
    if rotate:
        for e in doc.modelspace():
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
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    manifest = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    (row,) = report["group_point_conflicts"]
    trace = row["other_trace"]
    assert trace["near_line"] == near.dxf.handle and trace["stop"] == "near_perpendicular"
    assert trace["separate_branch"] == dict(
        scope="group_separate_branch",
        lines=[e.dxf.handle for e in run],
        other_arms=[e.dxf.handle for e in arms],
        hatch=mark.dxf.handle,
        gap_crossed=False,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    follow = multi_stem_followup(report)
    assert follow == manifest["sheets"][0]["route"]["terminal_followup"]
    assert follow["group_separate_lines"] == len(run) + 1 and follow["group_separate_branches"] == 1
    assert follow["group_conflict_traces"] == 1 and follow["group_conflict_spans"] == 3
    assert "group_round_fills" not in follow and follow["grouped_terminal_ends"] == 2
    assert plan["tasks"] == follow["tasks"]
    assert plan["tasks"][-4:] == [
        "check_group_trace_gaps",
        "check_group_branch_legend",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]
    assert report["unresolved"] == [dict(reason="group_terminal_review", count=2)]
    assert not plan["write_authorized"] and plan["status"] == "needs_evidence"
    assert manifest["edits"] == 0 and engineering.digest(path) == sha
    assert not (folder / "terminal-edits.json").exists()


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "too_long",
        "too_short",
        "ulp",
        "ulp_arm",
        "ulp_center",
        "extra",
        "point",
        "crossing",
        "hidden",
        "group",
        "wrong_settings",
        "changed_integer",
        "different_layer",
        "style",
        "missing_arm",
        "same_direction",
        "short_arm",
        "angled",
        "duplicate",
        "disk",
        "hidden_arm",
        "arm_style",
        "arm_crossing",
        "arm_overlap",
        "arm_point",
        "two_remote",
        "tangent",
        "extra_fill",
        "fill_on_run",
        "fill_on_arm",
        "fill_on_last",
        "missing_fill",
        "same_layer",
        "hidden_fill",
        "fillmode",
        "arc",
        "gradient",
        "budget",
    ],
)
def test_incomplete_competing_or_misplaced_geometry_keeps_trace(tmp_path, fmt, fault, monkeypatch):
    doc, near, run, arms, mark = _drawing(
        17 if fault == "too_long" else 0 if fault == "too_short" else 2
    )
    model = doc.modelspace()
    x, y, _ = run[-1].dxf.end
    a, b, _ = run[0].dxf.start
    if fault == "ulp":
        run[0].dxf.start = (nextafter(a, inf), b)
    elif fault == "ulp_arm":
        arms[0].dxf.start = (nextafter(x, inf), y)
    elif fault == "ulp_center":
        mark.paths[0].edges[0].center = (nextafter(x, inf), y)
    elif fault == "extra":
        _settings(model.add_line((a, b), (a, b + 1)))
    elif fault == "point":
        model.add_point((a + 1, b)).dxf.invisible = 1
    elif fault == "crossing":
        model.add_line((a + 1, b - 1), (a + 1, b + 1)).dxf.invisible = 1
    elif fault == "hidden":
        run[0].dxf.invisible = 1
    elif fault == "group":
        doc.groups.new().set_data([run[0]])
    elif fault == "wrong_settings":
        run[0].discard_xdata("回路间距")
    elif fault == "changed_integer":
        run[2].set_xdata("EXTRA_SETTING", [(1070, 8)])
    elif fault == "different_layer":
        run[0].dxf.layer = "body"
    elif fault == "style":
        run[-1].dxf.color = 4
    elif fault == "missing_arm":
        model.delete_entity(arms[2])
    elif fault == "same_direction":
        arms[2].dxf.end = (x, y + 3)
    elif fault == "short_arm":
        arms[2].dxf.end = (x, y - 0.1)
    elif fault == "angled":
        arms[2].dxf.end = (x + 0.1, y - 1)
    elif fault == "duplicate":
        model.add_line((x, y), (x + 2, y))
    elif fault == "disk":
        model.add_point((x + 0.1, y - 0.1))
    elif fault == "hidden_arm":
        arms[1].dxf.invisible = 1
    elif fault == "arm_style":
        arms[2].dxf.color = 3
    elif fault == "arm_crossing":
        model.add_line((x - 1, y + 1), (x + 1, y + 1))
    elif fault == "arm_overlap":
        model.add_line((x + 2, y), (x + 0.5, y))
    elif fault == "arm_point":
        model.add_point((x, y + 1))
    elif fault == "two_remote":
        model.add_line((x + 2, y), (x + 3, y))
        model.add_line((x + 2, y), (x + 2, y - 1))
    elif fault == "tangent":
        model.add_line((x + 0.15, y + 0.2), (x + 1, y + 0.2))
    elif fault == "extra_fill":
        _disk(model, (x, y))
    elif fault == "fill_on_run":
        _disk(model, (a + 1, b))
    elif fault == "fill_on_arm":
        _disk(model, (x, y + 1))
    elif fault == "fill_on_last":
        _disk(model, (x - 1, y))
    elif fault == "missing_fill":
        model.delete_entity(mark)
    elif fault == "same_layer":
        mark.dxf.layer = "0"
    elif fault == "hidden_fill":
        mark.dxf.invisible = 1
    elif fault == "fillmode":
        doc.header["$FILLMODE"] = 0
    elif fault == "arc":
        mark.paths[0].edges[0].end_angle = 359
    elif fault == "gradient":
        mark.set_gradient()
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_branches, "_MAX_COMPARISONS", 1)
    _withheld(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize("role", ["hatch", "arm", "line"])
def test_reserved_roles_do_not_leak_into_the_separate_observation(tmp_path, role, monkeypatch):
    doc, _, run, arms, mark = _drawing()
    h = dict(line=run[1], arm=arms[1], hatch=mark)[role].dxf.handle
    original = terminal_group_branches._observations

    def reserve(doc, entries, rows, profiles, lines, members, path, used):
        return original(doc, entries, rows, profiles, lines, members, path, used | {h})

    monkeypatch.setattr(terminal_group_branches, "_observations", reserve)
    _withheld(_read(_save(tmp_path, doc, "asc")))


@pytest.mark.parametrize("fault", ["middle", "arc"])
def test_raw_dxf_must_support_the_observation(tmp_path, fault):
    doc, _, run, _, mark = _drawing()
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    raw = path.read_text(encoding="utf8")
    h = mark.dxf.handle if fault == "arc" else run[2].dxf.handle
    i = raw.index(f"  5\n{h}\n")
    j = raw.index("\n  0\n", i)
    section = raw[i:j]
    src, dst = (" 40\n0.25", " 40\n0.45") if fault == "arc" else ("1070\n7", "1070\n8")
    assert src in section
    path.write_text(raw[:i] + section.replace(src, dst, 1) + raw[j:], encoding="utf8")
    _withheld(_read(path, loaded))
