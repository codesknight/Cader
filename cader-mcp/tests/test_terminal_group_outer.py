"""Four-way frame observations are confined to raw, exact model LINE ends."""

import json
from math import nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_frames import _drawing, _field  # noqa: E402
from test_terminal_group_steps import SETTINGS, _read, _settings  # noqa: E402
from test_terminal_group_text import _save  # noqa: E402

from cader_mcp import engineering, terminal_plan  # noqa: E402
from cader_mcp.terminal_group_source import SYMBOL_SIDE  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup  # noqa: E402

_OTHER = "PROFILE2"


def _ordinary(doc, model, p, line):
    """Second mark of an independent symbol uses the north line's other end."""
    b = doc.blocks.new("ordinary")
    b.add_line((0, 0), (1, 0))
    b.add_line((4, 0), (3, 0))
    b.add_arc((2, 0), 1, 0, 180)
    x, y = p
    ref = model.add_blockref(
        b.name,
        (x, y + 8),
        dxfattribs=dict(layer="body", rotation=270, xscale=2, yscale=2, zscale=2),
    )
    left = model.add_point((x, y + 8), dxfattribs=dict(layer="marks"))
    right = model.add_point(p, dxfattribs=dict(layer="marks"))
    _field(left, SYMBOL_SIDE, "Left")
    _field(right, SYMBOL_SIDE, "Right")
    doc.groups.new().set_data([right, ref, left])
    line((x, y + 8), (x, y + 12))
    return right.dxf.handle


def _routes(n=2, *, reverse=False, reuse=False, cycles=1):
    doc, (_, _, _, _, members), want = _drawing(n, reverse=reverse)
    doc.appids.add(_OTHER)
    model = doc.modelspace()
    routes = []

    def line(start, end, alt=False):
        wire = model.add_line(end, start) if reverse else model.add_line(start, end)
        wire.dxf.color = 5 if alt else 3
        if alt:
            wire.set_xdata(_OTHER, [(1070, 7)])
        else:
            _settings(wire)
        return wire

    side = "end" if reverse else "start"
    for i, (_, _, _, leads, _) in enumerate(members):
        for lead in leads:
            lead.dxf.color = 3
        x = 50 + 10 * i
        y = 104
        steps = []
        parts = []
        for j in range(3 * cycles):
            alt = j % 3 == 1
            height = 8 if alt else 4
            e = line((x, y), (x, y + height), alt)
            parts.append(e)
            steps.append(dict(line=e.dxf.handle, side=side, profile="alternate" if alt else "base"))
            y += height
        north = line((x, y), (x, y + 4))
        east = line((x, y), (x + 3, y))
        west = line((x, y), (x - 3, y))
        arms = {
            k: dict(line=e.dxf.handle, side=side)
            for k, e in zip(("north", "east", "west"), (north, east, west), strict=True)
        }
        if reuse and i == 0:
            arms["north"]["symbol_point"] = _ordinary(doc, model, (x, y + 4), line)
        routes.append((parts, north, east, west))
        want["symbols"][i]["outer_junction"] = dict(
            scope="frame_outer_junction",
            steps=steps,
            **arms,
            device_identity_verified=False,
            wire_number_verified=False,
            electrical_verified=False,
            write_authorized=False,
        )
    return doc, routes, want


def _no_outer(report):
    assert len(report["group_frame_contacts"]) == 1
    assert all(
        "outer_junction" not in item for item in report["group_frame_contacts"][0]["symbols"]
    )
    follow = multi_stem_followup(report)
    assert not any(k.startswith("group_frame_outer") for k in follow)
    assert "check_frame_outer_junctions" not in follow["tasks"]
    assert "check_group_frame_contacts" in follow["tasks"]
    assert terminal_plan.review_blockers(report, [])["group_frame_review"] == 1
    assert not follow["write_authorized"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("reuse", [False, True])
@pytest.mark.parametrize("n,cycles", [(2, 1), (4, 2)])
def test_alternating_frame_runs_end_at_exact_four_way_contacts(
    tmp_path, fmt, reverse, reuse, n, cycles
):
    doc, _, want = _routes(n, reverse=reverse, reuse=reuse, cycles=cycles)
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    manifest = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    assert report["group_frame_contacts"] == [want]
    if reuse:
        old = report["group_symbol_pairs"][0]["ends"][1]
        north = want["symbols"][0]["outer_junction"]["north"]
        assert old["line"] == north["line"] and old["point"] == north["symbol_point"]
        assert old["side"] != north["side"]
    else:
        assert "group_symbol_pairs" not in report
    follow = multi_stem_followup(report)
    assert follow["group_frame_outer_junctions"] == n
    assert follow["group_frame_outer_steps"] == 3 * n * cycles
    assert follow["group_frame_outer_reused"] == int(reuse)
    assert follow["tasks"][-4:] == [
        "check_group_frame_contacts",
        "check_frame_outer_junctions",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]
    assert follow["tasks"] == plan["tasks"]
    assert not follow["electrical_verified"] and not follow["write_authorized"]
    assert plan["status"] == "needs_evidence" and plan["blockers"]["group_frame_review"] == 1
    assert not plan["write_authorized"] and not (folder / "terminal-edits.json").exists()
    assert manifest["edits"] == 0 and engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "near_step",
        "near_arm",
        "gap",
        "slanted",
        "inverted",
        "missing",
        "backtrack",
        "phase",
        "base_color",
        "base_fields",
        "base_layer",
        "alt_color",
        "alt_visible",
        "no_app",
        "wrong_integer",
        "extra_field",
        "unregistered",
        "mixed_alt",
        "other_style",
        "arm_elevation",
        "arm_missing",
        "arm_color",
        "arm_angle",
        "arm_hidden",
        "crossing",
        "hidden_crossing",
        "overlap",
        "endpoint",
        "hidden_point",
        "nested",
        "blocked_node",
        "label",
        "point",
        "dot",
        "interior",
        "overlaid_arm",
        "fifth",
        "reused",
        "underlying",
        "off_axis_end",
        "foreign",
        "duplicate_branch",
        "early",
        "non_marked",
    ],
)
def test_failed_step_or_arm_withholds_the_complete_frame_extension(tmp_path, fmt, fault):
    doc, rows, _ = _routes()
    # Break one side of the second path only. The first is still complete.
    (first, alt, last), north, east, west = rows[1]
    model = doc.modelspace()
    if fault == "near_step":
        alt.dxf.start = (60, nextafter(108, 109))
    elif fault == "near_arm":
        west.dxf.start = (nextafter(60, 59), 120)
    elif fault == "gap":
        alt.dxf.end = (60, 115.9)
    elif fault == "slanted":
        alt.dxf.end = (60.1, 116)
    elif fault == "inverted":
        last.dxf.end = (60, 110)
    elif fault == "missing":
        model.delete_entity(alt)
    elif fault == "backtrack":
        north.dxf.end = (60, 118)
    elif fault == "phase":
        alt.discard_xdata(_OTHER)
        _settings(alt)
        alt.dxf.color = 3
    elif fault == "base_color":
        first.dxf.color = 2
    elif fault == "base_fields":
        last.set_xdata(SETTINGS[0], [(1070, 9)])
    elif fault == "base_layer":
        last.dxf.layer = "marks"
    elif fault == "alt_color":
        alt.dxf.color = 3
    elif fault == "alt_visible":
        alt.dxf.invisible = 1
    elif fault == "no_app":
        alt.discard_xdata(_OTHER)
    elif fault == "wrong_integer":
        alt.set_xdata(_OTHER, [(1070, 0)])
    elif fault == "extra_field":
        alt.set_xdata(SETTINGS[0], [(1070, 9)])
    elif fault == "unregistered":
        doc.appids.remove(_OTHER)
    elif fault == "mixed_alt":
        alt.set_xdata(_OTHER, [(1070, 8)])
    elif fault == "other_style":
        alt.dxf.ltscale = 2
    elif fault == "arm_elevation":
        north.dxf.end = (60, 124, 1)
    elif fault == "arm_missing":
        model.delete_entity(east)
    elif fault == "arm_color":
        north.dxf.color = 2
    elif fault == "arm_angle":
        east.dxf.end = (65, 126)
    elif fault == "arm_hidden":
        west.dxf.invisible = 1
    elif fault == "crossing":
        model.add_line((58, 110), (62, 110))
    elif fault == "hidden_crossing":
        model.add_line((59, 111), (62, 111), dxfattribs=dict(invisible=1))
    elif fault == "overlap":
        model.add_line((60, 110), (60, 112))
    elif fault == "endpoint":
        model.add_line((61, 108), (60, 108))
    elif fault == "hidden_point":
        model.add_point((60, 120), dxfattribs=dict(invisible=1))
    elif fault == "nested":
        b = doc.blocks.new("hidden_mark")
        b.add_line((1, 0), (4, 0))
        model.add_blockref(b.name, (58, 110))
    elif fault == "blocked_node":
        model.add_circle((60, 120), 0.2)
    elif fault == "label":
        model.add_text("K", dxfattribs=dict(height=0.25, insert=(60, 115)))
    elif fault == "point":
        model.add_point((60, 117))
    elif fault == "dot":
        from test_terminal_group_fills import _disk

        doc.layers.add("dots")
        _disk(model, (60, 120))
    elif fault == "interior":
        model.delete_entity(west)
        east.dxf.start = (57, 120)
    elif fault == "overlaid_arm":
        model.add_line((60, 120), (65, 120))
    elif fault == "fifth":
        model.add_line((60, 120), (61, 121))
    elif fault == "reused":
        # One shared horizontal model LINE must not be claimed by both nodes.
        model.delete_entity(west)
        rows[0][2].dxf.end = (60, 120)
    elif fault == "underlying":
        doc.groups.new().set_data([alt])
    elif fault == "off_axis_end":
        north.dxf.end = (nextafter(60, 59), 124)
    elif fault == "foreign":
        doc.groups.new().set_data([west])
    elif fault == "duplicate_branch":
        model.add_line((60, 120), (60, 130))
    elif fault == "early":
        model.delete_entity(last)
        alt.dxf.end = (60, 120)
    elif fault == "non_marked":
        east.discard_xdata(SETTINGS[0])
    else:
        raise AssertionError(fault)
    _no_outer(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize("fmt", ["asc", "bin"])
def test_arm_observation_stops_at_the_junction(tmp_path, fmt):
    doc, _, want = _routes()
    model = doc.modelspace()
    # No inference about these competing contacts on arm bodies or at far ends.
    model.add_line((nextafter(47, 46), 120), (40, 120))
    model.add_line((58, 120), (58, 126))
    model.add_point((60, 124))
    model.add_line((53, 120), (53, 125))
    report = _read(_save(tmp_path, doc, fmt))
    assert report["group_frame_contacts"] == [want]
    assert not report["write_authorized"] and not report["engineering_verified"]


@pytest.mark.parametrize("target", ["step", "north", "east", "west"])
def test_cannot_alias_other_earlier_lines(tmp_path, target):
    from cader_mcp.terminal_group_symbols import group_symbol_pairs

    doc, rows, _ = _routes()
    steps, north, east, west = rows[1]
    taken = dict(step=steps[1], north=north, east=east, west=west)[target]
    path = _save(tmp_path, doc, "bin")
    frames = []
    _, missing = group_symbol_pairs(
        ezdxf.readfile(path),
        path,
        engineering.digest(path),
        [{"line": taken.dxf.handle}],
        frames=frames,
    )
    assert missing and len(frames) == 1
    assert not any("outer_junction" in x for x in frames[0]["symbols"])


@pytest.mark.parametrize("limit", ["_MAX_STEPS", "_MAX_COMPARISONS"])
def test_outer_limits_do_not_remove_either_parent_layer(tmp_path, monkeypatch, limit):
    from cader_mcp import terminal_group_outer

    doc, _, _ = _routes(reuse=True)
    path = _save(tmp_path, doc, "asc")
    before = _read(path)
    assert before["group_frame_contacts"][0]["symbols"][0]["outer_junction"]
    monkeypatch.setattr(terminal_group_outer, limit, 1)
    after = _read(path)
    _no_outer(after)
    assert after["group_symbol_pairs"] == before["group_symbol_pairs"]
    assert after["unresolved"] == before["unresolved"] and after["summary"] == before["summary"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("variant", ["pointer", "alias", "disagree", "all_bylayer", "nonuniform"])
def test_only_two_consistent_explicit_styles_with_non_pointer_fields(tmp_path, fmt, variant):
    from cader_mcp.terminal_device_source import POINTER_APP

    doc, rows, want = _routes(cycles=2)
    if variant in ("pointer", "alias"):
        key = POINTER_APP if variant == "pointer" else POINTER_APP.lower()
        doc.appids.add(key)
        for steps, *_ in rows:
            for step in steps[1::3]:
                step.discard_xdata(_OTHER)
                step.set_xdata(key, [(1070, 7)])
    elif variant == "disagree":
        rows[0][0][4].set_xdata(_OTHER, [(1070, 8)])
    elif variant == "all_bylayer":
        for line in doc.modelspace().query("LINE"):
            if line.dxf.color == 3:
                line.dxf.color = 256
    else:
        # Length is not an identity or authorization condition.
        rows[0][0][1].dxf.end = (50, 115)
        rows[0][0][2].dxf.start = (50, 115)
        report = _read(_save(tmp_path, doc, fmt))
        assert report["group_frame_contacts"] == [want]
        return
    _no_outer(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize(
    "fault", ["field", "base", "changed", "arm", "app", "owner", "shift", "duplicate", "displaced"]
)
def test_stale_loader_cannot_fabricate_a_readback(tmp_path, fault):
    doc, rows, _ = _routes()
    (first, alt, _), north, east, _ = rows[1]
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    positive = _read(path, loaded)
    assert positive["group_frame_contacts"][0]["symbols"][0]["outer_junction"]
    entity, code, new = {
        "field": (alt, 1070, "20"),
        "base": (first, 1070, "20"),
        "changed": (alt, 62, "1"),
        "arm": (north, 62, "2"),
        "app": (doc.appids.get(_OTHER), 2, "NO_LEAD"),
        "owner": (east, 330, "BAD"),
        "shift": (alt, 20, "108.00000000000001"),
        "duplicate": (alt, 1070, None),
        "displaced": (east, 10, "61.0"),
    }[fault]
    data = path.read_text(encoding="utf8")
    offset = data.index(f"  5\n{entity.dxf.handle}\n")
    end = data.index("\n  0\n", offset)
    fields = data[offset:end].split("\n")
    index = next(i for i in range(0, len(fields), 2) if int(fields[i]) == code)
    if new:
        assert fields[index + 1] != new
        fields[index + 1] = new
    else:
        fields.extend(fields[index : index + 2])
    path.write_text(data[:offset] + "\n".join(fields) + data[end:], encoding="utf8")
    report = _read(path, loaded)
    follow = multi_stem_followup(report)
    assert "check_frame_outer_junctions" not in follow["tasks"]
    assert not follow["write_authorized"] and follow["status"] == "needs_evidence"
    if "group_frame_contacts" in report:
        _no_outer(report)
    else:
        assert follow["group_symbol_unverified"]


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "z0",
        "z1",
        "zboth",
        "thickness",
        "extrusion",
        "scale",
        "lineweight",
        "foreign",
        "other_xdata",
        "diff_colour",
        "duplicate",
    ],
)
def test_no_3d_or_coincident_different_style_as_eligible_evidence(tmp_path, fmt, fault):
    doc, rows, _ = _routes()
    step = rows[0][0][1]
    if fault in ("z0", "zboth"):
        step.dxf.start = (50, 108, 0.01)
    if fault in ("z1", "zboth"):
        step.dxf.end = (50, 116, 0.01)
    if fault == "thickness":
        step.dxf.thickness = 0.5
    if fault == "extrusion":
        step.dxf.extrusion = (0, 1, 0)
    if fault == "scale":
        step.dxf.ltscale = 0.5
    if fault == "lineweight":
        step.dxf.lineweight = 50
    if fault == "foreign":
        step.dxf.layer = "marks"
    if fault == "other_xdata":
        doc.appids.add("FURTHER")
        step.discard_xdata(_OTHER)
        step.set_xdata("FURTHER", [(1070, 7)])
    if fault == "diff_colour":
        step.dxf.color = 2
    if fault == "duplicate":
        extra = _settings(doc.modelspace().add_line(step.dxf.start, step.dxf.end))
        extra.dxf.color = 1
    report = _read(_save(tmp_path, doc, fmt))
    _no_outer(report)


@pytest.mark.parametrize("limited", [False, True])
def test_changed_source_after_walk_invalidates_all_evidence(tmp_path, monkeypatch, limited):
    from cader_mcp import terminal_group_outer, terminal_group_symbols

    doc, _, _ = _routes(reuse=True)
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    original = engineering.digest(path)
    if limited:
        monkeypatch.setattr(terminal_group_outer, "_MAX_COMPARISONS", 0)

    def change_source(doc, frames, *args):
        terminal_group_outer.observe_outer(doc, frames, *args)
        assert ("outer_junction" in frames[0]["symbols"][0]) is not limited
        path.write_bytes(path.read_bytes() + b"\n")

    monkeypatch.setattr(terminal_group_symbols, "observe_outer", change_source)
    output = []
    assert terminal_group_symbols.group_symbol_pairs(loaded, path, original, [], frames=output) == (
        [],
        True,
    )
    assert not output and engineering.digest(path) != original


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("cycles", [21, 22])
def test_last_complete_cycle_is_accepted_without_truncating_longer_runs(tmp_path, fmt, cycles):
    doc, _, want = _routes(cycles=cycles)
    report = _read(_save(tmp_path, doc, fmt))
    if cycles == 21:
        assert report["group_frame_contacts"] == [want]
        assert multi_stem_followup(report)["group_frame_outer_steps"] == 126
    else:
        _no_outer(report)


@pytest.mark.parametrize("fmt", ["asc", "bin"])
def test_entry_side_is_local_to_each_incoming_segment(tmp_path, fmt):
    doc, rows, want = _routes(reuse=True)
    for row, item in zip(rows, want["symbols"], strict=True):
        steps, _, east, _ = row
        observation = item["outer_junction"]
        for e in (steps[0], steps[2], east):
            e.dxf.start, e.dxf.end = e.dxf.end, e.dxf.start
        observation["steps"][0]["side"] = "end"
        observation["steps"][2]["side"] = "end"
        observation["east"]["side"] = "end"
    report = _read(_save(tmp_path, doc, fmt))
    assert report["group_frame_contacts"] == [want]
