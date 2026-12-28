"""An explicit group and matching XDATA can locate a port, never prove a wire."""

import json
from math import inf, nextafter

import pytest

ezdxf = pytest.importorskip("ezdxf")

from cader_mcp import engineering, terminal_group_ports, terminal_group_source  # noqa: E402
from cader_mcp.terminal_plan import review_blockers  # noqa: E402
from cader_mcp.terminal_review import multi_stem_followup, review  # noqa: E402

DEVICE, TITLE, PORT, SLOT = "元件编号", "元件编号文字", "元件端子号", "位置"


def _stamp(entity, **values):
    for app, value in values.items():
        entity.set_xdata(app, [(1000, value)])
    return entity


def _label(model, value, x, y):
    return model.add_text(value, dxfattribs={"height": 1, "insert": (x, y)})


def _sample():
    doc = ezdxf.new("R2018")
    for key in (DEVICE, TITLE, PORT, SLOT):
        doc.appids.add(key)
    doc.layers.add("symbol")
    m = doc.modelspace()
    point = _stamp(m.add_point((0, 0)), 元件编号="A1", 元件端子号="3", 位置="1")
    term = _stamp(_label(m, "3", 0.4, 0.4), 元件端子号="3", 位置="1")
    device = _stamp(_label(m, "A1", 2, 2), 元件编号="A1", 元件编号文字="A1")
    stroke = _stamp(m.add_line((-6, 0), (6, 0), dxfattribs={"layer": "symbol"}), 元件编号="A1")
    line = m.add_line((0, 0), (0, -5))
    group = doc.groups.new()
    group.set_data([point, term, device, stroke])
    return doc, group, point, term, device, stroke, line


def _write(doc, tmp_path, binary=False):
    folder = tmp_path / "sheet-1"
    folder.mkdir()
    path = folder / "drawing.dxf"
    doc.saveas(path, fmt="bin" if binary else "asc")
    return path


def _read(path):
    sha = engineering.digest(path)
    result = review(ezdxf.readfile(path), sha, sha, source_path=path)
    assert engineering.digest(path) == sha
    return result


def _withheld(report):
    assert "grouped_terminal_ends" not in report
    assert report["unresolved"] == [{"reason": "group_terminal_unverified"}]
    followup = multi_stem_followup(report)
    assert followup["group_terminal_unverified"] and not followup["write_authorized"]
    assert "terminal_device_groups" not in followup
    assert followup["tasks"] == [
        "check_device_source",
        "verify_endpoints_and_cores",
        "repeat_diagnosis",
    ]


@pytest.mark.parametrize("binary", [True, False])
def test_grouped_end_requires_physical_membership_and_its_own_checklist(tmp_path, binary):
    doc, group, point, term, device, stroke, line = _sample()
    source = tmp_path / "source.dxf"
    doc.saveas(source, fmt="bin" if binary else "asc")
    sha = engineering.digest(source)
    receipt = engineering.build(source, tmp_path, sha, terminal_plan=True)
    out = tmp_path / "sheet-1"
    report = json.loads((out / "terminal-review.json").read_bytes())
    plan = json.loads((out / "terminal-plan.json").read_bytes())
    assert report["grouped_terminal_ends"] == [
        dict(
            scope="group_xdata_terminal",
            point=point.dxf.handle,
            group=group.dxf.handle,
            terminal_text=term.dxf.handle,
            device_text=device.dxf.handle,
            stroke=stroke.dxf.handle,
            line=line.dxf.handle,
            side="start",
            device_identity_verified=False,
            wire_number_verified=False,
            electrical_verified=False,
            write_authorized=False,
        )
    ]
    assert report["unresolved"] == [{"reason": "group_terminal_review", "count": 1}]
    assert not report["candidates"] and "device_wire_links" not in report
    tasks = multi_stem_followup(report)
    assert tasks == receipt["sheets"][0]["route"]["terminal_followup"]
    assert tasks["grouped_terminal_ends"] == tasks["terminal_device_groups"] == 1
    assert "group_terminal_unverified" not in tasks
    assert "adjacent_group_ends" not in tasks
    assert (
        tasks["tasks"]
        == plan["tasks"]
        == [
            "check_device_register",
            "check_group_terminals",
            "verify_endpoints_and_cores",
            "repeat_diagnosis",
        ]
    )
    assert review_blockers({**report, "unresolved": []}, []) == {"group_terminal_review": 1}
    assert plan["status"] == "needs_evidence" and plan["blockers"]["group_terminal_review"] == 1
    assert not plan["write_authorized"] and not (out / "terminal-edits.json").exists()
    assert engineering.digest(source) == sha


@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("sign", [-1, 1])
def test_single_representable_step_is_disclosed_on_one_end(tmp_path, axis, sign):
    doc, _, _, _, _, _, line = _sample()
    for entity in doc.modelspace():
        entity.translate(sign, sign, 0)
    next_value = nextafter(sign, sign * inf)
    assert format(next_value, ".16g") == format(sign, ".16g")
    if axis == 0:
        line.dxf.start = (next_value, sign)
        line.dxf.end = (next_value, sign - 5)
    else:
        line.dxf.start, line.dxf.end = line.dxf.end, (sign, next_value)
    report = _read(_write(doc, tmp_path, binary=True))
    (item,) = report["grouped_terminal_ends"]
    assert item["adjacent_coordinate"] is True
    assert item["side"] == ("start" if axis == 0 else "end")
    assert not item["electrical_verified"] and not item["wire_number_verified"]
    followup = multi_stem_followup(report)
    assert followup["adjacent_group_ends"] == followup["grouped_terminal_ends"] == 1
    assert not followup["write_authorized"]


@pytest.mark.parametrize(
    "fault",
    [
        "two_steps",
        "two_axes",
        "at_zero",
        "across_zero",
        "large_grid",
        "decimal_disagreement",
        "slanted_lead",
        "slanted_stroke",
        "point_off_stroke",
        "elevation",
        "third_line",
    ],
)
def test_rounding_exception_does_not_match_other_geometry(tmp_path, fault):
    doc, _, point, _, _, stroke, line = _sample()
    base = {
        "at_zero": 0.0,
        "across_zero": nextafter(0.0, -inf),
        "large_grid": 2.0**20,
        "decimal_disagreement": nextafter(nextafter(1.0, inf), inf),
    }.get(fault, 1.0)
    step = nextafter(base, inf)
    for entity in doc.modelspace():
        entity.translate(base, base, 0)
    if fault == "two_steps":
        step = nextafter(step, inf)
        assert format(base, ".16g") == format(step, ".16g")
    elif fault == "across_zero":
        step = nextafter(0.0, inf)
    elif fault == "large_grid":
        assert 1e-11 < step - base < 1e-7
    elif fault == "decimal_disagreement":
        assert format(base, ".16g") != format(step, ".16g")
    line.dxf.start = (base, step)
    if fault == "two_axes":
        line.dxf.start, line.dxf.end = (step, step), (step, base - 5)
    elif fault == "slanted_lead":
        line.dxf.start = (step, base)
    elif fault == "slanted_stroke":
        stroke.dxf.end = (base + 6, step)
    elif fault == "point_off_stroke":
        point.dxf.location = (base, step)
    elif fault == "elevation":
        line.dxf.start = (base, base, nextafter(0.0, inf))
    elif fault == "third_line":
        doc.modelspace().add_line((base, base), (base, base + 5))
    _withheld(_read(_write(doc, tmp_path, binary=True)))


def test_registration_and_an_unused_definition_are_not_terminal_claims(tmp_path):
    doc = ezdxf.new("R2018")
    doc.appids.add(PORT)
    _stamp(doc.blocks.new("unused").add_point((0, 0)), 元件端子号="3")
    report = _read(_write(doc, tmp_path))
    assert multi_stem_followup(report) is None
    assert report["unresolved"] == [{"reason": "no_supported_terminal_evidence"}]


@pytest.mark.parametrize("repeat", [False, True])
def test_unique_pairs_only_even_when_multiple_terminals_share_a_stroke(tmp_path, repeat):
    doc, group, *rest = _sample()
    m = doc.modelspace()
    for i, x in enumerate((-4, 4)):
        port = "3" if repeat and not i else str(4 + i)
        pt = _stamp(m.add_point((x, 0)), 元件编号="A1", 元件端子号=port, 位置="2")
        tag = _stamp(_label(m, port, x + 0.4, 0.4), 元件端子号=port, 位置="2")
        m.add_line((x, -5), (x, 0))
        group.extend([pt, tag])
    report = _read(_write(doc, tmp_path))
    entries = report["grouped_terminal_ends"]
    assert len(entries) == (1 if repeat else 3)
    assert {e["stroke"] for e in entries} == {rest[-2].dxf.handle}
    assert multi_stem_followup(report)["terminal_device_groups"] == 1
    if repeat:
        assert entries[0]["point"] == pt.dxf.handle and entries[0]["side"] == "end"


@pytest.mark.parametrize("shared_lead", [False, True])
def test_parallel_strokes_may_share_a_group_but_not_a_lead(tmp_path, shared_lead):
    doc, group, _, _, _, stroke, line = _sample()
    model = doc.modelspace()
    x = 0 if shared_lead else 4
    p = _stamp(model.add_point((x, -5)), 元件编号="A1", 元件端子号="4", 位置="1")
    label = _stamp(_label(model, "4", x + 0.4, -5.4), 元件端子号="4", 位置="1")
    other = _stamp(model.add_line((-6, -5), (6, -5), dxfattribs={"layer": "symbol"}), 元件编号="A1")
    group.extend([p, label, other])
    if not shared_lead:
        line.dxf.end = (0, -2)
        model.add_line((4, -5), (4, -3))
    report = _read(_write(doc, tmp_path))
    if shared_lead:
        _withheld(report)
    else:
        assert {e["stroke"] for e in report["grouped_terminal_ends"]} == {
            stroke.dxf.handle,
            other.dxf.handle,
        }
        assert multi_stem_followup(report)["terminal_device_groups"] == 1


@pytest.mark.parametrize(
    "fault",
    [
        "wrong_group",
        "cross_group_title",
        "grouped_lead",
        "duplicate_device",
        "second_group_title",
        "duplicate_text",
        "same_point",
        "competing_end",
        "hidden_competitor",
        "crossing",
        "hidden_port",
        "frozen",
        "missing_slot",
        "wrong_slot",
        "wrong_port_text",
        "wrong_device_text",
        "wrong_stroke",
        "wrong_layer",
        "misplaced_label",
        "missing_alignment",
        "oblique",
        "near_gap",
        "off_plane",
        "bad_xdata",
        "pointer_stroke",
        "over_budget",
        "record_limit",
    ],
)
def test_unproven_group_claim_retains_a_blocker(tmp_path, monkeypatch, fault):
    doc, group, point, term, device, stroke, line = _sample()
    m = doc.modelspace()
    if fault in ("wrong_group", "cross_group_title"):
        move = term if fault == "wrong_group" else device
        group.set_data([e for e in group if e is not move])
        doc.groups.new().set_data([move])
    elif fault == "grouped_lead":
        group.extend([line])
    elif fault == "duplicate_device":
        _stamp(_label(m, "A1", 40, 10), 元件编号="A1", 元件编号文字="A1")
    elif fault == "second_group_title":
        group.extend([_stamp(_label(m, "B2", 10, 4), 元件编号="B2", 元件编号文字="B2")])
    elif fault == "duplicate_text":
        group.extend([_stamp(_label(m, "3", 2, 1), 元件端子号="3", 位置="1")])
    elif fault == "same_point":
        m.add_point((0, 0))
    elif fault == "competing_end":
        m.add_line((0, 0), (0, 5))
    elif fault == "hidden_competitor":
        m.add_line((1e-9, 0), (2, 5)).dxf.invisible = 1
    elif fault == "crossing":
        m.add_line((-2, -2), (2, 2))
    elif fault == "hidden_port":
        term.dxf.invisible = 1
    elif fault == "frozen":
        doc.layers.get("symbol").freeze()
    elif fault == "missing_slot":
        point.discard_xdata(SLOT)
    elif fault == "wrong_slot":
        _stamp(term, 位置="2")
    elif fault == "wrong_port_text":
        term.dxf.text = "4"
    elif fault == "wrong_device_text":
        device.dxf.text = "B1"
    elif fault == "wrong_stroke":
        _stamp(stroke, 元件编号="C1")
    elif fault == "wrong_layer":
        stroke.dxf.layer = line.dxf.layer
    elif fault == "misplaced_label":
        term.dxf.insert = (6, 6)
    elif fault == "missing_alignment":
        term.dxf.halign = 1
    elif fault == "oblique":
        line.dxf.end = (1e-9, -5)
    elif fault == "near_gap":
        line.dxf.start = (0, -1e-9)
    elif fault == "off_plane":
        point.dxf.location = (0, 0, 2)
    elif fault == "bad_xdata":
        point.set_xdata(PORT, [(1000, "3"), (1000, "4")])
    elif fault == "pointer_stroke":
        doc.appids.add("VIA_WD_WNPTR")
        stroke.set_xdata("VIA_WD_WNPTR", [(1005, device.dxf.handle)])
    elif fault == "over_budget":
        monkeypatch.setattr(terminal_group_ports, "_MAX_COMPARISONS", 1)
    elif fault == "record_limit":
        monkeypatch.setattr(terminal_group_source, "_MAX_RECORDS", 5)
    _withheld(_read(_write(doc, tmp_path)))


@pytest.mark.parametrize(
    "fault",
    [
        "owner",
        "missing_reactor",
        "wrong_reactor",
        "duplicate_member",
        "missing_member",
        "duplicate_slot",
        "duplicate_app",
        "duplicate_anchor",
        "moved_line",
        "missing_path",
        "digest",
    ],
)
def test_physical_evidence_cannot_be_reconstructed_by_the_reader(tmp_path, fault):
    doc, group, point, term, device, stroke, line = _sample()
    path = _write(doc, tmp_path)
    raw = path.read_text(encoding="utf8")
    member = f"340\n{point.dxf.handle}\n"
    reactor = f"102\n{{ACAD_REACTORS\n330\n{group.dxf.handle}\n102\n}}\n"
    header = f"  5\n{point.dxf.handle}\n"
    own = f"330\n{doc.modelspace().block_record_handle}\n"
    if fault == "owner":
        assert raw.count(header + reactor + own) == 1
        raw = raw.replace(header + reactor + own, header + reactor + f"330\n{group.dxf.handle}\n")
    elif fault == "missing_reactor":
        raw = raw.replace(header + reactor, header)
    elif fault == "wrong_reactor":
        raw = raw.replace(
            header + reactor, header + reactor.replace(group.dxf.handle, line.dxf.handle)
        )
    elif fault in ("duplicate_member", "missing_member"):
        assert raw.count(member) == 1
        raw = raw.replace(member, 2 * member if fault == "duplicate_member" else "")
    elif fault == "duplicate_slot":
        slot = f"1001\n{SLOT}\n1000\n1\n"
        raw = raw.replace(slot, slot.replace("1000\n1", "1000\n2") + slot, 1)
    elif fault == "duplicate_app":
        start = raw.index(f"  0\nAPPID\n  5\n{doc.appids.get(PORT).dxf.handle}\n")
        end = raw.index("  0\n", start + 1)
        duplicate = raw[start:end].replace(
            f"  5\n{doc.appids.get(PORT).dxf.handle}\n", "  5\nABC\n"
        )
        raw = raw[:start] + duplicate + raw[start:]
    elif fault == "duplicate_anchor":
        anchor = " 10\n0.0\n 20\n0.0\n 30\n0.0\n"
        start = raw.index(header + reactor)
        raw = raw[:start] + raw[start:].replace(anchor, anchor.replace("0.0", "7.0", 1) + anchor, 1)
    path.write_text(raw, encoding="utf8")
    loaded = ezdxf.readfile(path)
    if fault == "owner":
        assert loaded.entitydb[point.dxf.handle].dxf.owner == doc.modelspace().block_record_handle
    if fault == "moved_line":
        loaded.entitydb[line.dxf.handle].dxf.end = (0, -8)
    sha = engineering.digest(path)
    result = review(
        loaded,
        sha,
        "f" * 64 if fault == "digest" else sha,
        source_path=None if fault == "missing_path" else path,
    )
    _withheld(result)


def test_unverified_evidence_blocks_even_a_separate_geometric_candidate(tmp_path):
    doc, _, _, term, *_ = _sample()
    term.dxf.text = "99"
    m = doc.modelspace()
    for i in range(6):
        x = 50 + i * 5
        m.add_circle((x, 0), 1)
        m.add_text(str(i + 1), dxfattribs={"height": 1, "insert": (x, 0)})
        m.add_line((x, 3 if i == 0 else 1), (x, 8))
    source = tmp_path / "input.dxf"
    doc.saveas(source)
    engineering.build(source, tmp_path, engineering.digest(source), terminal_plan=True)
    out = tmp_path / "sheet-1"
    plan = json.loads((out / "terminal-plan.json").read_bytes())
    report = json.loads((out / "terminal-review.json").read_bytes())
    assert len(report["candidates"]) == 1 and plan["status"] == "needs_evidence"
    assert plan["blockers"] == {"group_terminal_unverified": 1}
    assert plan["tasks"][0] == "check_device_source"
    assert not plan["write_authorized"] and not (out / "terminal-edits.json").exists()
