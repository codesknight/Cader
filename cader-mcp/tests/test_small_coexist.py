"""Synthetic masks and local receipts for safe small-label experiments."""

import importlib
from copy import deepcopy

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
core = importlib.import_module("cader_mcp.small_coexist")
guard = importlib.import_module("cader_mcp.small_guard")
gate = importlib.import_module("cader_mcp.small_print_gate")
joint = importlib.import_module("cader_mcp.small_joint_verify")


def fixture():
    ink = np.zeros((90, 80), np.uint8)
    ink[:, 19] = 1
    ink[31:44, 20:22] = 1
    ink[31:44, 28:30] = 1
    ink[31:33, 20:30] = 1
    row = dict(
        box=[20, 31, 30, 44],
        rotation=90,
        binary=["12", 0.999],
        grayscale=["12", 0.998],
        ambiguity=False,
        detector=0.9,
    )
    return ink, row


def stub(monkeypatch):
    from cader_mcp import cad_ocr, sheet_fonts

    monkeypatch.setattr(cad_ocr, "read_line", lambda line: None)
    monkeypatch.setattr(
        sheet_fonts,
        "fit",
        lambda *args: [dict(style="CADER", height=10, factor=0.93, ink_ratio=1.0, score=0.9)],
    )


def test_rule_separation_requires_clean_glyph_and_empty_ring():
    ink, row = fixture()
    assert core.neighbors(ink, core.isolate_rules(ink), row["box"]) is True
    ink[36, 30] = 1
    assert core.neighbors(ink, core.isolate_rules(ink), row["box"]) is None
    ink[36, 30] = 0
    ink[:, 26] = 1
    assert core.neighbors(ink, core.isolate_rules(ink), row["box"]) is None
    assert core.neighbors(ink, ink, [-1, 31, 30, 44]) is None


@pytest.mark.parametrize(("angle", "at"), [(90, [29, -43]), (270, [20, -31]), (0, [20, -43])])
def test_retain_baseline_and_never_erase_wire(monkeypatch, angle, at):
    stub(monkeypatch)
    ink, row = fixture()
    row["rotation"] = angle
    used = np.zeros_like(ink)
    targets = []
    labels = []
    audit = core.apply(ink, used, [], targets, labels, [row, row], None, None)
    assert audit["outcomes"] == ["trial", "protected"]
    assert labels[0]["at"] == at and "align" not in labels[0]
    assert targets == [row["box"]]
    assert used.sum() > 0 and not used[:, 19].any()
    assert (ink - used)[:, 19].all()


@pytest.mark.parametrize(
    "veto", ["port", "occupancy", "disagreement", "rotation", "witness", "ambiguous"]
)
def test_no_write_on_conflict(monkeypatch, veto):
    stub(monkeypatch)
    ink, row = fixture()
    records = []
    used = np.zeros_like(ink)
    if veto == "port":
        records = [{"ports": [dict(start=[19, 1], end=[19, 66])]}]
    if veto == "occupancy":
        used[36, 25] = 1
    if veto == "disagreement":
        row["binary"][0] = "31"
    if veto == "rotation":
        row["rotation"] = 180
    if veto == "witness":
        from cader_mcp import cad_ocr

        monkeypatch.setattr(cad_ocr, "read_line", lambda _: {"text": "3"})
        monkeypatch.setattr(cad_ocr, "accepted", lambda _: True)
    if veto == "ambiguous":
        row["ambiguity"] = True
    original = used.copy()
    audit = core.apply(ink, used, records, [], [], [row], None, lambda *_: True)
    assert not audit["accepted"] and np.array_equal(used, original)


def test_single_requires_witness_and_neighbor_veto(monkeypatch):
    stub(monkeypatch)
    ink, row = fixture()
    row["binary"][0] = row["grayscale"][0] = "3"

    def apply(ok):
        return core.apply(ink, np.zeros_like(ink), [], [], [], [row], None, lambda *_: ok)[
            "outcomes"
        ]

    assert apply(False) == ["unconfirmed"]
    assert apply(True) == ["trial"]
    ink[48:53, 20:29] = 1
    assert apply(True) == ["fragment"]


def test_geometry_checks_long_lines_beyond_ports():
    ink, row = fixture()
    trial = ink.copy()
    trial[34, 19] = 0
    trial[80, 63] = 1
    assert guard.changes(ink, ink, trial, [row["box"]]) == dict(
        line_loss=1, outside=1, line_recovered=0
    )
    record = {"ports": [dict(start=[19, 20], end=[19, 68])]}
    assert guard.lead_loss([record], ink, trial) == 1
    assert guard.lead_loss([record], trial, trial) == 0
    assert guard.lead_loss([dict(record, shapes=[])], trial, trial) == 1


def test_new_handles_are_local_but_moved_devices_are_not_allowed():
    cad = dict(blocks={"X": []}, entities=[dict(type="INSERT", name="X", at=[1, 1])])
    original = {"devices": [dict(id=1, handle="11", ports=[[1, 1]])]}
    updated = {"devices": [dict(id=1, handle="12", ports=[[1, 1]])]}
    assert guard.devices(cad, original) == guard.devices(cad, updated)
    moved = deepcopy(cad)
    moved["entities"][0]["at"][0] = 2
    assert guard.devices(cad, original) != guard.devices(moved, updated)
    updated["devices"][0]["ports"] = []
    assert guard.devices(cad, original) != guard.devices(cad, updated)


def test_default_angle_readback_and_edited_text_rejection():
    _, row = fixture()
    row["rotation"] = 0
    text = dict(type="TEXT", value="12")
    change = dict(label=text, window=0, index=0, box=row["box"])
    data = dict(entities=[dict(text, rotation=0)], label_targets=[row["box"]])
    original = dict(entities=[], label_targets=[])
    guard.validate_text(original, data, [change], [row], ["trial"])
    data["entities"][0]["value"] = "32"
    with pytest.raises(ValueError, match="unconfirmed"):
        guard.validate_text(original, data, [change], [row], ["trial"])


def test_real_print_gate_never_trades_a_missing_line_for_better_characters():
    ink, row = fixture()
    before = ink.copy()
    before[32:35, 20:29] = 0
    axes = ink - core.isolate_rules(ink)
    assert gate.compare_window(ink, before, ink, axes, row["box"])["keep"]
    lost = ink.copy()
    lost[36, 19] = 0
    assert gate.compare_window(ink, before, lost, axes, row["box"])["reason"] == "line"
    assert not gate.compare_window(ink, ink, before, axes, row["box"])["keep"]
    assert not gate.compare_window(ink, ink, ink, axes, row["box"])["keep"]


def test_pass_requires_all_three_checks():
    geometry = dict(safe=True, added=1, issues=[])
    after = dict(passed=True, regressions=[])
    windows = [dict(keep=True)]
    assert not joint.decision(geometry, after, windows)
    assert joint.decision(dict(geometry, safe=False), after, windows) == ["geometry"]
    assert joint.decision(geometry, dict(after, passed=False), windows) == ["page"]
    assert joint.decision(geometry, after, []) == ["count"]
    assert joint.decision(geometry, after, [dict(keep=False)]) == ["local"]
