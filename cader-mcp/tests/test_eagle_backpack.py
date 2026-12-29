"""Synthetic version and binding controls. No user-supplied drawings are required."""

import importlib
from copy import deepcopy
from math import inf, nan, nextafter
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def bp(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_backpack")


def _drawing():
    segments = []
    tips = {}
    for i in range(96):
        x, y = 10 * i + 1, 10 * i + 5
        row = {"x1": x, "y1": y, "x2": x + 3, "y2": y + 3}
        if i % 2:
            row["y2"] = y
        else:
            row["x2"] = x
        key = ("y1", "x1", "y2", "x2")[i % 4]
        tips[i] = (key, str(row[key]), str(row[key] + (0.5 if key.endswith("1") else -0.5)))
        fields = " ".join(f'{k}="{v}"' for k, v in row.items())
        segments.append(f'<wire {fields} layer="91"/>')
    return (
        "<eagle><drawing><schematic><sheets><sheet><nets><net><segment>\n"
        + "\n".join(segments)
        + "\n</segment></net></nets></sheet></sheets></schematic></drawing></eagle>"
    ).encode(), tips


@pytest.fixture
def case(bp, tmp_path, monkeypatch):
    source, tips = _drawing()
    board = b"independent synthetic registration"
    scheme = tmp_path / (bp.NAME + ".sch")
    pcb = tmp_path / (bp.NAME + ".brd")
    scheme.parent.mkdir()
    scheme.write_bytes(source)
    pcb.write_bytes(board)
    first = bp.sheet.patch(source, {i: tips[i] for i in range(6)})
    indices = (0, 1, 2, 6, 7, 8)
    second = bp.sheet.patch(source, {i: tips[i] for i in indices})
    changes = {i: (tips[i][0], tips[i][2], tips[i][1]) for i in indices}
    monkeypatch.setattr(bp, "INPUTS", (bp.sha(source), bp.sha(board)))
    monkeypatch.setattr(bp, "REFUSED", bp.sha(first))
    monkeypatch.setattr(bp, "DAMAGE", bp.sha(second))
    marks = [
        dict(
            segment=2,
            center=[i, 0],
            arms=[(j, int(tips[j][0][1]) - 1) for j in range(3 * i, 3 * i + 3)],
        )
        for i in range(6)
    ]
    options = {(j, int(field[1]) - 1): (field, old, new) for j, (field, old, new) in tips.items()}
    monkeypatch.setattr(bp.multi, "fixtures", lambda _: iter(marks))
    monkeypatch.setattr(bp.multi, "_shortfalls", lambda *_: options)
    derived = (object(), object())
    confirmed = (object(), object())
    events = []

    def read(path):
        events.append(path.suffix)
        return path.read_bytes()

    monkeypatch.setattr(bp.sheet, "read", read)

    def predictor(data):
        assert data in (source, first, second)
        return derived

    def board_inventory(data, reference):
        assert data == source and reference == board
        return (*confirmed, {})

    monkeypatch.setattr(bp.boards, "predict", predictor)
    monkeypatch.setattr(bp.boards, "_inventory", board_inventory)
    monkeypatch.setattr(
        bp.boards, "compare_prediction", lambda d, *c: {"wrong": d != derived or c != confirmed}
    )
    after = dict(expected_pairs=69, matched_pairs=69, missing=[], unexpected=[], faults=[])
    before = dict(
        after, matched_pairs=55, missing=list(range(14)), faults=[dict(segment=2, detached_marks=2)]
    )

    def inspect(data, *args):
        if args == derived:
            assert data == source
            return ()
        assert args == confirmed and data in (source, second)
        return (deepcopy(before if data == second else after),)

    monkeypatch.setattr(bp.sheet, "inspect_sheet", inspect)

    def repair(data, devices, pads, limit):
        assert (devices, pads) == derived and limit == bp.sheet.D("0.6")
        assert data in (first, second)
        if data == first:
            events.append("first")
            raise ValueError("three-arm junction without independent devices")
        events.append("second")
        return source, deepcopy(changes), deepcopy(before), deepcopy(after)

    monkeypatch.setattr(bp.sheet, "repair", repair)
    return SimpleNamespace(
        folder=tmp_path,
        scheme=scheme,
        pcb=pcb,
        source=source,
        first=first,
        second=second,
        edits=changes,
        events=events,
        before=before,
        after=after,
        marks=marks,
        options=options,
        confirmed=confirmed,
    )


def test_fixed_order_rejection_proposal_then_reference(bp, case):
    result = bp.replay(case.folder)
    assert result == (
        case.second,
        case.source,
        *case.confirmed,
        case.edits,
        case.before,
        case.after,
    )
    assert case.events == [".sch", "first", "second", ".brd"]
    assert sorted(case.scheme.parent.iterdir()) == [case.pcb, case.scheme]
    assert case.scheme.read_bytes() == case.source


@pytest.mark.parametrize(
    "fault",
    [
        "source",
        "board",
        "first_snapshot",
        "second_snapshot",
        "first_succeeds",
        "wrong_reason",
        "second_fails",
        "missing_arm",
        "duplicate_wire",
        "pair_order",
        "different_count",
        "changed_edit",
        "missing_edit",
        "different_fixed",
        "fake_proof",
        "board_inventory",
        "wrong_segment",
        "wrong_missing",
        "wrong_count",
        "unexpected",
        "leftover",
        "detached",
    ],
)
def test_refusal_drift_and_damaged_references_are_never_substituted(bp, case, monkeypatch, fault):
    repair = bp.sheet.repair

    def alter(data, *args):
        if data == case.first:
            if fault == "first_succeeds":
                return object()
            if fault == "wrong_reason":
                raise ValueError("unrelated refusal")
        if fault == "second_fails" and data == case.second:
            raise ValueError("declined")
        fixed, edits, before, after = repair(data, *args)
        if fault == "different_fixed":
            fixed += b" "
        if fault == "changed_edit":
            edits[0] = ("y1", "5.5", "100")
        if fault == "missing_edit":
            edits.pop(0)
        if fault == "fake_proof":
            after["extra"] = True
        return fixed, edits, before, after

    monkeypatch.setattr(bp.sheet, "repair", alter)
    if fault == "source":
        case.scheme.write_bytes(case.second)
    if fault == "board":
        case.pcb.write_bytes(b"different")
    if fault == "first_snapshot":
        monkeypatch.setattr(bp, "REFUSED", bp.DAMAGE)
    if fault == "second_snapshot":
        monkeypatch.setattr(bp, "DAMAGE", bp.REFUSED)
    if fault == "missing_arm":
        case.options.pop((6, 1))
    if fault == "duplicate_wire":
        case.marks[0]["arms"][0] = case.marks[0]["arms"][1]
    if fault == "pair_order":
        case.marks.reverse()
    if fault == "different_count":
        case.marks.pop()
    if fault == "board_inventory":
        monkeypatch.setattr(bp.boards, "compare_prediction", lambda *_: {"wrong": 1})
    if fault == "wrong_segment":
        case.before["faults"][0]["segment"] = 3
    if fault == "wrong_missing":
        case.before["missing"].pop()
    if fault == "wrong_count":
        case.after["matched_pairs"] = 68
    if fault == "unexpected":
        case.before["unexpected"].append(1)
    if fault == "leftover":
        case.after["missing"].append(42)
    if fault == "detached":
        case.before["faults"][0]["detached_marks"] = 1
    with pytest.raises(ValueError):
        bp.replay(case.folder)
    if fault in (
        "first_succeeds",
        "wrong_reason",
        "second_fails",
        "changed_edit",
        "different_fixed",
    ):
        assert ".brd" not in case.events


@pytest.fixture
def binding(bp, case):
    handles = [f"{i + 11:X}" for i in range(96)]
    wires = bp.sheet.ET.fromstring(case.second).findall(".//wire")
    plans = []
    for i, (key, _, target) in case.edits.items():
        expected = [[float(wires[i].get(a + k)) for a in "xy"] + [0] for k in ("1", "2")]
        n = int(key[1]) - 1
        row = expected[n].copy()
        row["xy".index(key[0])] = float(target)
        plans.append(
            dict(handle=handles[i], expected=expected, endpoint={("start", "end")[n]: row})
        )
    return handles, plans


def test_unbound_and_native_plan_preserve_all_other_coordinates(bp, case, binding):
    handles, plans = binding
    bp.check_plans(case.edits, handles, plans, damaged=case.second)
    for plan in plans:
        for point in plan["expected"]:
            point[0] = nextafter(point[0], inf)
            point[1] = nextafter(point[1], inf)
        for side, point in plan["endpoint"].items():
            old = plan["expected"][int(side == "end")]
            axis = 0 if abs(old[0] - point[0]) > 0.1 else 1
            point[1 - axis] = old[1 - axis]
    snapshot = deepcopy(plans)
    bp.check_plans(case.edits, handles, plans, damaged=case.second)
    assert plans == snapshot


@pytest.mark.parametrize(
    "fault",
    [
        "scope",
        "short",
        "extra",
        "order",
        "handle",
        "reload",
        "duplicate",
        "casefold",
        "zero",
        "wide",
        "bad_hex",
        "wire_count",
        "alias",
        "other_end",
        "same_change",
        "wrong_axis",
        "drift",
        "wrong_side",
        "other_side",
        "second_axis",
        "small_change",
        "stale",
        "shifted",
        "nan",
        "inf",
        "z",
        "target_z",
        "bool",
        "too_short",
        "malformed",
        "edit_order",
        "bool_key",
        "wrong_key",
        "bad_old",
        "bad_new",
        "extra_field",
        "damage",
    ],
)
def test_forward_plans_are_bound_to_all_six_roles_and_their_unmodified_ends(
    bp, case, binding, fault
):
    handles, plans = binding
    plan = plans[0]
    a, b = plan["expected"]
    endpoint = plan["endpoint"]
    target = endpoint["start"]
    edits = case.edits
    damaged = case.second
    if fault == "scope":
        plan["erase"] = True
    elif fault == "short":
        plans.pop()
    elif fault == "extra":
        plans.append(plan)
    elif fault == "order":
        plans.reverse()
    elif fault == "handle":
        plan["handle"] = handles[1]
    elif fault == "reload":
        handles[0] = handles[-1]
    elif fault == "duplicate":
        handles[-1] = handles[-2]
    elif fault == "casefold":
        handles[-1] = handles[0].lower()
    elif fault == "zero":
        handles[-1] = "01"
    elif fault == "wide":
        handles[-1] = "1" * 17
    elif fault == "bad_hex":
        handles[-1] = "?5"
    elif fault == "wire_count":
        handles.pop()
    elif fault == "alias":
        plans[-1] = plan
    elif fault == "other_end":
        b[1] += 1
    elif fault == "same_change":
        endpoint["start"] = a.copy()
    elif fault == "wrong_axis":
        endpoint["start"] = [2, 5.5, 0]
    elif fault == "drift":
        a[0] = nextafter(a[0], inf)
    elif fault == "wrong_side":
        plan["endpoint"] = {"end": target}
    elif fault == "other_side":
        endpoint["end"] = b.copy()
    elif fault == "second_axis":
        target[0] += 1
    elif fault == "small_change":
        target[1] = nextafter(target[1], inf)
    elif fault == "stale":
        a[1] += 0.1
    elif fault == "shifted":
        a[0] += 0.1
        target[0] += 0.1
    elif fault == "nan":
        b[1] = nan
    elif fault == "inf":
        target[0] = inf
    elif fault == "z":
        b[2] = 1e-10
    elif fault == "target_z":
        target[2] = 1e-10
    elif fault == "bool":
        target[0] = True
    elif fault == "too_short":
        a.pop()
    elif fault == "malformed":
        plan["endpoint"] = None
    elif fault == "edit_order":
        edits = dict(reversed(edits.items()))
    elif fault == "bool_key":
        edits = {False if i == 0 else i: v for i, v in edits.items()}
    elif fault == "wrong_key":
        edits[0] = ("z1", "0", "1")
    elif fault == "bad_old":
        edits[0] = ("y1", "6", "5")
    elif fault == "bad_new":
        edits[0] = ("y1", "5.5", "10")
    elif fault == "extra_field":
        edits[0] = (*edits[0], "write")
    elif fault == "damage":
        damaged = case.first
    else:
        raise AssertionError(fault)
    with pytest.raises(ValueError):
        bp.check_plans(edits, handles, plans, damaged=damaged)
