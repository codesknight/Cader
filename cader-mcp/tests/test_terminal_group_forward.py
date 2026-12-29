"""One complete straight profile after each secondary cross, never a wire."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_fills import _disk  # noqa: E402
from test_terminal_group_secondary import _nested, _row, _secondary  # noqa: E402
from test_terminal_group_steps import _read, _settings  # noqa: E402
from test_terminal_group_text import _save  # noqa: E402
from test_terminal_group_traces import _other  # noqa: E402

from cader_mcp import engineering, terminal_group_forward  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402


def _drawing(fills=(False, True, True), tees=(False, True, False)):
    doc, rows = _secondary()
    model = doc.modelspace()
    expected = []
    for i, (_, _, peers) in enumerate(rows):
        # The straight arm need not be first in the file.
        arm = peers[i]
        arm.dxf.end, peers[0].dxf.end = peers[0].dxf.end, arm.dxf.end
        a = arm.dxf.end
        delta = a - arm.dxf.start
        b, p = a + delta, a + 2 * delta
        middle = _other(doc, model.add_line(a, b))
        last = _settings(model.add_line(b, p))
        lateral = delta.orthogonal()
        vectors = (lateral, -lateral) if tees[i] else (delta, lateral, -lateral)
        others = [_settings(model.add_line(p, p + v)) for v in vectors]
        hatch = _disk(model, p) if fills[i] else None
        expected.append((arm, middle, last, others, hatch))
    return doc, expected


def _absent(report):
    assert "forward" not in _row(report)["secondary"]
    follow = multi_stem_followup(report)
    assert not any(k.startswith("group_forward") for k in follow)
    assert "compare_group_forward_fills" not in follow["tasks"]
    assert follow["group_secondary_crossings"] == 3 and follow["group_secondary_lines"] == 9
    assert follow["group_point_conflicts"] == follow["group_unmatched_texts"] == 1
    assert "check_group_crossing_symbols" in follow["tasks"]
    assert not follow["electrical_verified"] and not follow["write_authorized"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(("fills", "tees"), [(0, 0), (2, 1), (3, 3), (0, 2), (3, 0)])
def test_one_forward_cycle_and_full_stop_only(tmp_path, fmt, reverse, fills, tees):
    doc, rows = _drawing([i + fills >= 3 for i in range(3)], [i < tees for i in (1, 0, 2)])
    expected = []
    for arm, middle, last, others, hatch in rows:
        if reverse:
            for e in (arm, middle, last, *others):
                e.dxf.start, e.dxf.end = e.dxf.end, e.dxf.start
        expected.append(
            dict(
                arm=arm.dxf.handle,
                lines=[middle.dxf.handle, last.dxf.handle],
                other_arms=[e.dxf.handle for e in others],
                same_fill_observed=hatch is not None,
                **(dict(hatch=hatch.dxf.handle) if hatch else {}),
            )
        )
    path = tmp_path / "source.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    manifest = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    assert _row(report)["secondary"]["forward"] == dict(
        scope="group_forward_stops",
        stops=expected,
        gap_crossed=False,
        wire_number_verified=False,
        electrical_verified=False,
        write_authorized=False,
    )
    follow = multi_stem_followup(report)
    assert follow == manifest["sheets"][0]["route"]["terminal_followup"]
    assert follow["group_forward_stops"] == 3 and follow["group_forward_fills"] == fills
    assert follow["group_forward_three_arms"] == tees
    assert follow["tasks"] == plan["tasks"]
    assert follow["tasks"][-4:] == [
        "check_group_crossing_symbols",
        "compare_group_forward_fills",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]
    assert plan["status"] == "needs_evidence" and not plan["write_authorized"]
    assert report["unresolved"] == [dict(reason="group_terminal_review", count=2)]
    assert engineering.digest(path) == sha and manifest["edits"] == 0
    assert not (folder / "terminal-edits.json").exists()


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "incomplete",
        "adjacent",
        "overlap",
        "bend",
        "elbow",
        "skew",
        "point",
        "elevated",
        "hidden",
        "grouped",
        "layer",
        "style",
        "data",
        "unregistered",
        "hidden_cross",
        "through",
        "extra",
        "buried",
        "short",
        "double",
        "arm_gap",
        "pickup",
        "on_arm",
        "intruder",
        "nested",
        "other_radius",
        "offset",
        "other_color",
        "other_layer",
        "other_boundary",
        "duplicate_fill",
        "on_run",
        "near_unfilled",
        "shared_arm",
        "same_stop",
        "overlapping_stop",
        "shared_hatch",
        "reserved_arm",
        "reserved_line",
        "reserved_hatch",
        "budget",
    ],
)
def test_forward_stops_are_withheld_together_without_erasing_crossings(
    tmp_path, fmt, fault, monkeypatch
):
    doc, rows = _drawing()
    model = doc.modelspace()
    _, middle, last, others, _ = rows[0]
    x, y, _ = last.dxf.end
    hatch = rows[1][-1]
    arc = hatch.paths[0].edges[0]
    if fault == "missing":
        model.delete_entity(middle)
    elif fault == "incomplete":
        model.delete_entity(rows[1][-2][-1])
    elif fault == "adjacent":
        last.dxf.start = (nextafter(middle.dxf.end.x, inf), y)
    elif fault == "overlap":
        last.dxf.start = (nextafter(middle.dxf.end.x, -inf), y)
    elif fault == "bend":
        middle.dxf.end = middle.dxf.start + (0, 2)
    elif fault == "elbow":
        last.dxf.end = last.dxf.start + (0, 2)
    elif fault == "skew":
        others[0].dxf.end = (x + 2, nextafter(y, inf))
    elif fault == "point":
        model.add_point((x + 0.25, y + 0.25)).dxf.invisible = 1
    elif fault == "elevated":
        others[0].dxf.end = (x + 2, y, 1)
    elif fault == "hidden":
        others[0].dxf.invisible = 1
    elif fault == "grouped":
        doc.groups.new().set_data([middle])
    elif fault == "layer":
        last.dxf.layer = "body"
    elif fault == "style":
        middle.dxf.lineweight = 20
    elif fault == "data":
        middle.set_xdata("EXTRA_SETTING", [(1070, 5)])
    elif fault == "unregistered":
        others[0].discard_xdata("回路间距")
    elif fault == "hidden_cross":
        model.add_line((x - 3, y - 1), (x - 3, y + 1)).dxf.invisible = 1
    elif fault == "through":
        others[1].dxf.start = (x, y - 1)
    elif fault == "extra":
        _settings(model.add_line((x, y), (x + 1, y + 1)))
    elif fault == "buried":
        others[1].dxf.end = others[0].dxf.end
    elif fault == "short":
        others[0].dxf.end = (x + 0.5, y)
    elif fault == "double":
        for v in ((2, 1), (2, -1)):
            model.add_line((x + 2, y), (x + v[0], y + v[1]))
    elif fault == "arm_gap":
        others[0].dxf.start = (nextafter(x, inf), y)
    elif fault == "pickup":
        model.add_line((x + 1, y), (x + 1, y + 1))
    elif fault == "on_arm":
        _disk(model, (x + 1, y))
    elif fault == "intruder":
        model.add_line((x + 0.3, y + 0.3), (x + 1, y + 1))
    elif fault == "nested":
        _nested(doc, (x, y, 0))
    elif fault == "other_radius":
        arc.radius = nextafter(arc.radius, inf)
    elif fault == "offset":
        arc.center = (nextafter(arc.center.x, inf), arc.center.y)
    elif fault == "other_color":
        hatch.dxf.color = 4
    elif fault == "other_layer":
        hatch.dxf.layer = "body"
    elif fault == "other_boundary":
        hatch.paths[0].path_type_flags = 1 - hatch.paths[0].path_type_flags
    elif fault == "duplicate_fill":
        _disk(model, arc.center)
    elif fault == "on_run":
        _disk(model, (x - 1, y))
    elif fault == "near_unfilled":
        _disk(model, (x + 0.5, y + 0.5))
    elif fault.startswith("reserved_"):
        h = {"reserved_arm": others[-1], "reserved_line": middle, "reserved_hatch": hatch}[
            fault
        ].dxf.handle
        batch = terminal_group_forward._batch

        def reserve(doc, found, lines, points, circles, profiles, members, reserved, obstacles):
            return batch(
                doc, found, lines, points, circles, profiles, members, reserved | {h}, obstacles
            )

        monkeypatch.setattr(terminal_group_forward, "_batch", reserve)
    elif fault == "budget":
        monkeypatch.setattr(terminal_group_forward, "_MAX_COMPARISONS", 1)
    else:
        # Simulate two locally valid observations with a global conflict.
        inspect = terminal_group_forward._stop

        def collision(*args):
            hit, p, r = inspect(*args)
            if hit["arm"] == rows[2][0].dxf.handle:
                if fault == "shared_arm":
                    hit["other_arms"][0] = others[0].dxf.handle
                elif fault == "shared_hatch":
                    hit["hatch"] = hatch.dxf.handle
                else:
                    p = (x + (r if fault == "overlapping_stop" else 0), y)
            return hit, p, r

        monkeypatch.setattr(terminal_group_forward, "_stop", collision)
    _absent(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize("fmt", ["asc", "bin"])
def test_first_joint_gap_also_invalidates_the_earlier_arm(tmp_path, fmt):
    doc, rows = _drawing()
    arm, middle, *_ = rows[0]
    end = arm.dxf.end
    middle.dxf.start = (nextafter(end.x, inf), end.y)
    report = _read(_save(tmp_path, doc, fmt))
    assert "secondary" not in _row(report)
    follow = multi_stem_followup(report)
    assert "check_group_branch_legend" in follow["tasks"]
    assert "check_group_crossing_symbols" not in follow["tasks"]
    assert "compare_group_forward_fills" not in follow["tasks"]


def test_raw_profile_and_loaded_segment_must_agree(tmp_path):
    doc, rows = _drawing()
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    raw = path.read_text(encoding="utf8")
    h = rows[-1][1].dxf.handle
    start = raw.index(f"  5\n{h}\n")
    stop = raw.index("\n  0\n", start)
    segment = raw[start:stop]
    assert "1070\n7" in segment
    path.write_text(
        raw[:start] + segment.replace("1070\n7", "1070\n5") + raw[stop:], encoding="utf8"
    )
    _absent(_read(path, loaded))
