"""Paired local symbol ends are drawing observations only, including in isolation."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from test_terminal_group_fills import _disk  # noqa: E402
from test_terminal_group_steps import SETTINGS, _read, _sample, _settings  # noqa: E402
from test_terminal_group_text import _save  # noqa: E402

from cader_mcp import engineering, terminal_group_symbols, terminal_plan  # noqa: E402
from cader_mcp.terminal_group_source import SYMBOL_SIDE  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup, review  # noqa: E402

_END = ["verify_endpoints_and_cores", "repeat_diagnosis"]


def _symbol(*, doc=None, rotation=0, shared=False, reverse=False, n=1):
    if doc is None:
        doc = ezdxf.new("R2018")
        doc.layers.add("body")
        for name in SETTINGS:
            doc.appids.add(name)
    doc.layers.add("marks")
    doc.appids.add(SYMBOL_SIDE)
    block = doc.blocks.new("symbol")
    pieces = [((0, 0), (4, 0))] if shared else [((0, 0), (1, 0)), ((4, 0), (3, 0))]
    inner = []
    for start, stop in pieces:
        inner.append(block.add_line(stop, start) if reverse else block.add_line(start, stop))
    if not shared:
        block.add_arc((2, 0), 1, 0, 180)
    model = doc.modelspace()
    rows = []
    records = []
    for i in range(n):
        origin = (40 + i * 30, 40)
        delta = (0, -1) if rotation else (1, 0)
        coords = [origin, (origin[0] + 8 * delta[0], origin[1] + 8 * delta[1])]
        ref = model.add_blockref(
            block.name,
            origin,
            dxfattribs=dict(layer="body", xscale=2, yscale=2, zscale=2, rotation=rotation),
        )
        tips = []
        lines = []
        ends = []
        for j, loc in enumerate(coords):
            p = model.add_point(loc, dxfattribs=dict(layer="marks"))
            p.set_xdata(SYMBOL_SIDE, [(1000, "Right" if j else "Left")])
            tips.append(p)
            far = (loc[0] + 4 * (2 * j - 1) * delta[0], loc[1] + 4 * (2 * j - 1) * delta[1])
            line = _settings(model.add_line(far, loc) if reverse else model.add_line(loc, far))
            lines.append(line)
            inside = inner[0 if shared else j]
            ends.append(
                dict(
                    point=p.dxf.handle,
                    line=line.dxf.handle,
                    side="end" if reverse else "start",
                    block_line=inside.dxf.handle,
                    block_side="end" if bool(shared and j) != reverse else "start",
                )
            )
        group = doc.groups.new()
        group.set_data([tips[1], ref, tips[0]])
        rows.append(
            dict(
                scope="group_symbol_pair",
                group=group.dxf.handle,
                insert=ref.dxf.handle,
                ends=ends,
                device_identity_verified=False,
                wire_number_verified=False,
                electrical_verified=False,
                write_authorized=False,
            )
        )
        records.append((group, ref, tips, lines, inner))
    return doc, records, rows


def _unverified(report):
    assert "group_symbol_pairs" not in report
    assert report["unresolved"] == [dict(reason="group_symbol_unverified")]
    follow = multi_stem_followup(report)
    assert follow["tasks"] == ["check_device_source", *_END]
    assert follow["group_symbol_unverified"] is True and "group_symbol_pairs" not in follow
    assert not follow["write_authorized"] and follow["status"] == "needs_evidence"
    assert terminal_plan.review_blockers(report, [])["group_symbol_unverified"] == 1


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("rotation", [0, 270])
@pytest.mark.parametrize("shared", [True, False])
@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("n", [1, 2])
def test_standalone_pairs_bind_both_roles_and_always_block(
    tmp_path, fmt, rotation, shared, reverse, n
):
    doc, records, rows = _symbol(rotation=rotation, shared=shared, reverse=reverse, n=n)
    # A far-end contact does not imply the direction or ownership of the circuit.
    for _, _, _, lines, _ in records:
        d = lines[0].dxf
        p = d.start if reverse else d.end
        for v in ((0, 1), (0, -1), (-1, 0)) if not rotation else ((1, 0), (-1, 0), (0, 1)):
            doc.modelspace().add_line(p, p + v)
    path = tmp_path / "input.dxf"
    doc.saveas(path, fmt=fmt)
    sha = engineering.digest(path)
    result = engineering.build(path, tmp_path, sha, terminal_plan=True)
    folder = tmp_path / "sheet-1"
    report = json.loads((folder / "terminal-review.json").read_bytes())
    plan = json.loads((folder / "terminal-plan.json").read_bytes())
    assert report["group_symbol_pairs"] == rows
    assert "grouped_terminal_ends" not in report and "device_wire_links" not in report
    assert report["unresolved"] == [dict(reason="group_symbol_review", count=n)]
    assert plan["blockers"]["group_symbol_review"] == 1 and report["summary"]["unresolved"] == 1
    assert (
        terminal_plan.review_blockers(dict(report, unresolved=[]), [])["group_symbol_review"] == 1
    )
    follow = multi_stem_followup(report)
    assert result["sheets"][0]["route"]["terminal_followup"] == follow
    assert follow["group_symbol_pairs"] == n and "group_symbol_unverified" not in follow
    assert (
        follow["tasks"]
        == plan["tasks"]
        == ["check_device_register", "check_group_symbol_pairs", *_END]
    )
    assert follow["status"] == plan["status"] == "needs_evidence"
    assert not follow["write_authorized"] and not plan["write_authorized"]
    assert not follow["electrical_verified"] and not follow["device_identity_verified"]
    assert result["edits"] == 0 and not (folder / "terminal-edits.json").exists()
    assert engineering.digest(path) == sha


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize(
    "fault",
    [
        "hidden_ref",
        "hidden_point",
        "hidden_outer",
        "hidden_inner",
        "inactive_layer",
        "nonplot",
        "xdata",
        "repeated_side",
        "swapped",
        "missing_side",
        "unregistered",
        "mixed_app",
        "nonlocal",
        "broken_group",
        "extra_member",
        "grouped_line",
        "absent_line",
        "scalar_reuse",
        "duplicate_pin",
        "inactive_competitor",
        "interior",
        "joint",
        "near_in",
        "near_out",
        "far_overlap",
        "far_gap",
        "skew",
        "outer_data",
        "outer_color",
        "same_layer",
        "wrong_line",
        "wrong_ref",
        "rotation",
        "mirror",
        "scale",
        "elevation",
        "missing_def",
        "nested",
        "insert_at_tip",
        "arc_at_tip",
        "circle",
        "text",
        "polyline",
        "hatch",
        "hidden_fill",
        "double_inside",
        "partial_overlap",
        "shift_base",
        "block_off_axis",
        "group_budget",
        "model_budget",
        "comparison_budget",
    ],
)
def test_insufficient_evidence_never_completes_half_a_pair(tmp_path, fmt, fault, monkeypatch):
    doc, records, _ = _symbol()
    model = doc.modelspace()
    group, ref, points, lines, inner = records[0]
    p, q = points
    a, b = lines
    block = ref.block()
    if fault.startswith("hidden_") and fault != "hidden_fill":
        {"hidden_ref": ref, "hidden_point": p, "hidden_outer": b, "hidden_inner": inner[0]}[
            fault
        ].dxf.invisible = 1
    elif fault == "inactive_layer":
        doc.layers.get("body").off()
    elif fault == "nonplot":
        doc.layers.get("marks").dxf.plot = 0
    elif fault == "xdata":
        p.set_xdata(SYMBOL_SIDE, [(1000, "Left"), (1000, "Left")])
    elif fault == "repeated_side":
        q.set_xdata(SYMBOL_SIDE, [(1000, "Left")])
    elif fault == "swapped":
        p.set_xdata(SYMBOL_SIDE, [(1000, "Right")])
        q.set_xdata(SYMBOL_SIDE, [(1000, "Left")])
    elif fault == "missing_side":
        q.discard_xdata(SYMBOL_SIDE)
    elif fault == "unregistered":
        doc.appids.remove(SYMBOL_SIDE)
    elif fault == "mixed_app":
        doc.appids.add("OTHER")
        q.set_xdata("OTHER", [(1000, "Right")])
    elif fault == "nonlocal":
        q.dxf.location = (48, 40, 1)
    elif fault == "broken_group":
        group.set_data([ref, p])
    elif fault == "extra_member":
        group.set_data([ref, p, q, model.add_point((300, 300))])
    elif fault == "grouped_line":
        doc.groups.new().set_data([b])
    elif fault == "absent_line":
        model.delete_entity(b)
    elif fault == "scalar_reuse":
        model.delete_entity(b)
        a.dxf.end = q.dxf.location
    elif fault == "duplicate_pin":
        model.add_point(q.dxf.location)
    elif fault == "inactive_competitor":
        model.add_line((39, 40), (41, 40)).dxf.invisible = 1
    elif fault == "interior":
        model.add_line((38, 39), (38, 41))
    elif fault == "joint":
        model.add_line((48, 40), (48, 45))
    elif fault == "near_in":
        inner[1].dxf.start = (nextafter(4.0 + 32, inf) - 32, 0)
    elif fault == "near_out":
        a.dxf.start = (nextafter(40.0, -inf), 40)
    elif fault == "far_overlap":
        model.add_line((36, 40), (38, 40))
    elif fault == "far_gap":
        model.add_line((nextafter(36, -inf), 40), (34, 40))
    elif fault == "skew":
        b.dxf.end = (52, nextafter(40, inf))
    elif fault == "outer_data":
        b.set_xdata(SETTINGS[2], [(1070, 5)])
    elif fault == "outer_color":
        b.dxf.color = 2
    elif fault == "same_layer":
        a.dxf.layer = b.dxf.layer = "body"
    elif fault == "wrong_line":
        b.discard_xdata(SETTINGS[1])
    elif fault == "wrong_ref":
        ref.dxf.insert = (40, 41)
    elif fault == "rotation":
        ref.dxf.rotation = 90
    elif fault == "mirror":
        ref.dxf.yscale = -2
    elif fault == "scale":
        ref.dxf.zscale = 5
    elif fault == "elevation":
        inner[0].dxf.end = (1, 0, 2)
    elif fault == "missing_def":
        ref.dxf.name = "unknown"
    elif fault == "nested":
        nested = doc.blocks.new("child")
        nested.add_line((0, 0), (0, 1))
        block.add_blockref("child", (1, 1))
    elif fault == "insert_at_tip":
        model.add_blockref("symbol", (40, 40))
    elif fault == "arc_at_tip":
        block.add_arc((0, 0), 1, 0, 180)
    elif fault == "circle":
        model.add_circle((38, 40), 0.25)
    elif fault == "text":
        model.add_text("X", dxfattribs={"insert": (38, 40), "height": 0.1})
    elif fault == "polyline":
        model.add_lwpolyline([(38, 38), (38, 41)])
    elif fault in ("hatch", "hidden_fill"):
        doc.layers.add("dots")
        h = _disk(model, (38, 40))
        if fault == "hidden_fill":
            h.dxf.invisible = 1
    elif fault == "double_inside":
        block.add_line((0, 0), (1, 0))
    elif fault == "partial_overlap":
        block.add_line((-1, 0), (0, 0))
    elif fault == "shift_base":
        block.block.dxf.base_point = (1, 0)
    elif fault == "block_off_axis":
        inner[0].dxf.end = (1, 1)
    else:
        key = {
            "group_budget": "_MAX_PAIRS",
            "model_budget": "_MAX_MODEL",
            "comparison_budget": "_MAX_COMPARISONS",
        }[fault]
        monkeypatch.setattr(terminal_group_symbols, key, 0)
    _unverified(_read(_save(tmp_path, doc, fmt)))


@pytest.mark.parametrize("fmt", ["asc", "bin"])
@pytest.mark.parametrize("broken", [True, False])
def test_unrelated_terminal_group_does_not_supply_or_erase_symbol_evidence(tmp_path, fmt, broken):
    doc, _, _ = _sample()
    doc, records, rows = _symbol(doc=doc)
    if broken:
        records[0][2][0].dxf.invisible = 1
    report = _read(_save(tmp_path, doc, fmt))
    follow = multi_stem_followup(report)
    assert follow["grouped_terminal_ends"] == follow["group_line_steps"] == 1
    assert follow["tasks"].count("check_device_register") == 1
    assert report["unresolved"][0] == dict(reason="group_terminal_review", count=1)
    if broken:
        assert follow["group_symbol_unverified"] and follow["tasks"][0] == "check_device_source"
        assert (
            "group_symbol_pairs" not in report and "check_group_symbol_pairs" not in follow["tasks"]
        )
    else:
        assert report["group_symbol_pairs"] == rows
        assert follow["tasks"][-3:] == ["check_group_symbol_pairs", *_END]


@pytest.mark.parametrize("fault", ["unbound", "wrong_sha", "detached", "wrong_name"])
def test_work_copy_must_be_bound_before_a_positive_claim(tmp_path, fault):
    doc, _, _ = _symbol()
    path = _save(tmp_path, doc, "asc")
    sha = engineering.digest(path)
    loaded = ezdxf.readfile(path)
    if fault == "wrong_name":
        path = path.rename(path.with_name("other.dxf"))
        loaded = ezdxf.readfile(path)
    if fault == "detached":
        loaded.filename = None
    _unverified(
        review(
            loaded,
            sha,
            "0" * 64 if fault == "wrong_sha" else sha,
            source_path=None if fault == "unbound" else path,
        )
    )


@pytest.mark.parametrize("role", ["insert", "group", "point", "block_line", "line"])
def test_existing_refs_cannot_be_reused_even_with_case_changes(tmp_path, role):
    doc, _, rows = _symbol()
    row = rows[0]
    path = _save(tmp_path, doc, "asc")
    old = row[role] if role in row else row["ends"][0][role]
    result = terminal_group_symbols.group_symbol_pairs(
        ezdxf.readfile(path),
        path,
        engineering.digest(path),
        dict(existing=[dict(role=old.lower())]),
    )
    assert result == ([], True)


def test_unrelated_registration_or_other_values_have_no_effect(tmp_path):
    doc, records, _ = _symbol()
    for p in records[0][2]:
        p.set_xdata(SYMBOL_SIDE, [(1000, "Other")])
    report = _read(_save(tmp_path, doc, "bin"))
    assert "group_symbol_pairs" not in report
    assert report["unresolved"] == [dict(reason="no_supported_terminal_evidence")]
    assert multi_stem_followup(report) is None


def test_an_invalid_group_cannot_borrow_another_pair(tmp_path):
    doc, records, rows = _symbol(n=2, shared=True)
    records[0][2][0].dxf.invisible = 1
    report = _read(_save(tmp_path, doc, "asc"))
    assert report["group_symbol_pairs"] == [rows[1]]
    assert report["unresolved"] == [dict(reason="group_symbol_review", count=1)]


def test_missing_blocker_still_forbids_writes_when_candidates_exist(tmp_path, monkeypatch):
    doc, _, _ = _symbol()
    path = _save(tmp_path, doc, "bin")
    report = _read(path)
    report["unresolved"] = []
    report["summary"].update(status="review", unresolved=0, candidates=1)
    monkeypatch.setattr(terminal_plan, "simulate", lambda *a, **k: pytest.fail("no simulation"))
    plan = terminal_plan.plan(path, report, "0" * 64, warnings=[])
    assert plan["status"] == "needs_evidence" and "edits_file" not in plan
    assert not path.with_name("terminal-edits.json").exists()


@pytest.mark.parametrize(
    "fault",
    [
        "group_member",
        "group_reactor",
        "group_class",
        "group_duplicate",
        "insert_owner",
        "insert_scale",
        "insert_name",
        "insert_color",
        "point_location",
        "point_value",
        "point_owner",
        "definition_owner",
        "definition_name",
        "definition_class",
        "block_class",
        "boundary_class",
        "reverse_ref",
        "block_name",
        "block_owner",
        "endblk_owner",
        "member_owner",
        "invisible",
        "member_location",
        "other_layer",
        "profile",
        "outer_location",
        "arc_center",
        "arc_radius",
        "arc_sweep",
    ],
)
def test_raw_physical_record_overrules_a_stale_reader(tmp_path, fault):
    doc, records, _ = _symbol()
    group, ref, points, lines, inner = records[0]
    block = ref.block()
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    raw = path.read_text(encoding="utf8")
    entity, code, new_value = {
        "group_member": (group, 340, "BAD"),
        "group_reactor": (points[0], 330, "BAD"),
        "group_class": (group, 100, "AcDbLine"),
        "group_duplicate": (group, 340, None),
        "insert_owner": (ref, 330, "BAD"),
        "insert_scale": (ref, 41, "3.0"),
        "insert_name": (ref, 2, "elsewhere"),
        "insert_color": (ref, 8, None),
        "point_location": (points[0], 10, "41.0"),
        "point_value": (points[1], 1000, "Left"),
        "point_owner": (points[0], 330, "BAD"),
        "definition_owner": (block.block_record, 330, "BAD"),
        "definition_name": (block.block_record, 2, "elsewhere"),
        "definition_class": (block.block_record, 100, "AcDbEntity"),
        "block_class": (block.block, 100, "AcDbArc"),
        "boundary_class": (block.endblk, 100, "AcDbLine"),
        "reverse_ref": (block.block_record, 2, None),
        "block_name": (block.block, 2, "elsewhere"),
        "block_owner": (block.block, 330, "BAD"),
        "endblk_owner": (block.endblk, 330, "BAD"),
        "member_owner": (inner[0], 330, "BAD"),
        "invisible": (inner[0], 8, None),
        "member_location": (inner[1], 10, "4.000000001"),
        "other_layer": (points[1], 8, "body"),
        "profile": (lines[1], 1070, "8"),
        "outer_location": (lines[0], 10, "41.0"),
        "arc_center": (block[-1], 10, "2.1"),
        "arc_radius": (block[-1], 40, "2.0"),
        "arc_sweep": (block[-1], 51, "190.0"),
    }[fault]
    offset = raw.index(f"  5\n{entity.dxf.handle}\n")
    stop = raw.index("\n  0\n", offset)
    fields = raw[offset:stop].split("\n")
    places = [idx for idx in range(0, len(fields), 2) if int(fields[idx]) == code]
    pos = places[-1] if fault in ("insert_owner", "point_owner") else places[0]
    if new_value is not None:
        assert fields[pos + 1] != new_value
        fields[pos + 1] = new_value
    elif fault == "reverse_ref":
        fields.extend(["102", "{BLKREFS", "331", "BAD", "102", "}"])
    elif fault == "insert_color":
        fields.extend([" 62", "7"])
    elif fault == "invisible":
        fields.extend([" 60", "1"])
    else:
        fields.extend(fields[pos : pos + 2])
    path.write_text(raw[:offset] + "\n".join(fields) + raw[stop:], encoding="utf8")
    _unverified(_read(path, loaded))


def test_damaged_tag_stream_keeps_a_source_check(tmp_path):
    doc, _, _ = _symbol()
    path = _save(tmp_path, doc, "asc")
    loaded = ezdxf.readfile(path)
    content = path.read_bytes()
    path.write_bytes(b"INVALID\nSECTION\n" + content)
    _unverified(_read(path, loaded))
