"""Synthetic switch with real junction enumeration, XML edits and plan checks."""

import importlib
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def sw(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_switch")


def _drawing():
    a, b, c = (10, 10), (15, 10), (20, 10)
    edges = [
        ((5, 10), a),
        (a, (10, 15)),
        (a, b),
        (b, (15, 15)),
        ((15, 5), b),
        (b, c),
        (c, (25, 10)),
        ((20, 5), c),
    ]
    edges.extend(((30, i), (34, i)) for i in range(28))
    xml = "\n".join(
        f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" layer="91"/>' for (x, y), (u, v) in edges
    )
    return (
        "<eagle><drawing><schematic><sheets><sheet><nets><net><segment>\n"
        + xml
        + "\n</segment></net></nets></sheet></sheets></schematic></drawing></eagle>"
    ).encode()


def _proof(missing=0, marks=0, components=1):
    faults = []
    if missing:
        faults.append({"net": 0, "segment": 0, "components": components, "detached_marks": marks})
    return {
        "expected_pairs": 31,
        "matched_pairs": 31 - missing,
        "missing": list(range(missing)),
        "unexpected": [],
        "faults": faults,
    }


@pytest.fixture
def case(sw, tmp_path, monkeypatch):
    source, board = _drawing(), b"synthetic switch board"
    schematic = tmp_path / (sw.NAME + ".sch")
    pcb = tmp_path / (sw.NAME + ".brd")
    schematic.parent.mkdir()
    schematic.write_bytes(source)
    pcb.write_bytes(board)
    injection = {
        0: ("x2", "10", "9.6"),
        1: ("y1", "10", "10.4"),
        2: ("x1", "10", "10.4"),
        5: ("x2", "20", "19.6"),
        6: ("x1", "20", "20.4"),
        7: ("y2", "10", "9.6"),
    }
    refused = sw.sheet.patch(
        source,
        {
            2: ("x2", "15", "14.6"),
            3: ("y1", "10", "10.4"),
            4: ("y2", "10", "9.6"),
            5: ("x1", "15", "15.4"),
        },
    )
    damaged = sw.sheet.patch(source, injection)
    edits = {i: (k, new, old) for i, (k, old, new) in injection.items()}
    monkeypatch.setattr(sw, "INPUTS", (sw.sha(source), sw.sha(board)))
    monkeypatch.setattr(sw, "REFUSED", sw.sha(refused))
    monkeypatch.setattr(sw, "DAMAGE", sw.sha(damaged))
    events = []
    original = sw.sheet.read

    def read(path):
        events.append(path.suffix)
        return original(path)

    monkeypatch.setattr(sw.sheet, "read", read)
    derived = (object(), object())
    confirmed = (dict.fromkeys(range(17)), {i: i % 7 for i in range(23)})
    proofs = {source: _proof(), refused: _proof(13, 1, 5), damaged: _proof(14, 2, 7)}
    marks = {(10, 10), (15, 10), (20, 10)}

    def inventory(data, reference):
        assert data == source and reference == board
        return *confirmed, {}

    def inspect(data, *args):
        assert args in (derived, confirmed)
        wires = [
            (sw.sheet.xy(w, "1"), sw.sheet.xy(w, "2"))
            for w in sw.sheet.ET.fromstring(data).iter("wire")
        ]
        return deepcopy(proofs[data]), wires, [(0, list(range(8)), {}, set(), marks)], set()

    def repair(data, devices, pads, limit):
        assert (devices, pads) == derived and limit == sw.sheet.D("0.6")
        if data == refused:
            events.append("four")
            raise ValueError("unverified four-arm contact")
        assert data == damaged
        events.append("two tees")
        return source, deepcopy(edits), deepcopy(proofs[data]), deepcopy(proofs[source])

    monkeypatch.setattr(sw.boards, "predict", lambda data: derived if data in proofs else None)
    monkeypatch.setattr(sw.boards, "_inventory", inventory)
    monkeypatch.setattr(
        sw.boards, "compare_prediction", lambda d, *c: {"wrong": d != derived or c != confirmed}
    )
    monkeypatch.setattr(sw.sheet, "inspect_sheet", inspect)
    monkeypatch.setattr(sw.sheet, "repair", repair)
    return SimpleNamespace(
        root=tmp_path,
        schematic=schematic,
        pcb=pcb,
        source=source,
        damaged=damaged,
        refused=refused,
        edits=edits,
        events=events,
        proofs=proofs,
        marks=marks,
        confirmed=confirmed,
    )


def test_refusal_then_recovery_then_independent_board(sw, case):
    trial = sw.replay(case.root)
    assert (sw.KEY, sw.TITLE) == ("p395-34", "P3.95")
    assert case.events == [".sch", "four", "two tees", ".brd"]
    assert trial == (
        case.damaged,
        case.source,
        *case.confirmed,
        case.edits,
        _proof(14, 2, 7),
        _proof(),
    )


@pytest.mark.parametrize(
    "fault",
    [
        "source",
        "refused digest",
        "damage digest",
        "absent tee",
        "unexpected cross",
        "accepted",
        "wrong refusal",
        "predictor",
        "failed inverse",
        "wrong fixed",
    ],
)
def test_drift_before_board_read(sw, case, monkeypatch, fault):
    original = sw.sheet.repair

    def repair(data, *args):
        if data == case.refused:
            if fault == "accepted":
                return None
            if fault == "wrong refusal":
                raise ValueError("different reason")
        result = original(data, *args)
        return (case.damaged, *result[1:]) if fault == "wrong fixed" else result

    monkeypatch.setattr(sw.sheet, "repair", repair)
    if fault == "source":
        case.schematic.write_bytes(case.source + b" ")
    elif fault == "refused digest":
        monkeypatch.setattr(sw, "REFUSED", sw.DAMAGE)
    elif fault == "damage digest":
        monkeypatch.setattr(sw, "DAMAGE", sw.REFUSED)
    elif fault == "absent tee":
        case.marks.remove((10, 10))
    elif fault == "unexpected cross":
        monkeypatch.setattr(sw.multi.crosses, "bare_crosses", lambda _: [])
    elif fault == "failed inverse":
        case.edits[0] = ("x2", "9.6", "10.1")
    elif fault == "predictor":
        predict = sw.boards.predict

        def substitute(data):
            if data == case.refused:
                raise ValueError("unverified four-arm contact")
            return predict(data)

        monkeypatch.setattr(sw.boards, "predict", substitute)
    with pytest.raises(ValueError):
        sw.replay(case.root)
    assert ".brd" not in case.events


@pytest.mark.parametrize(
    "fault",
    [
        "board",
        "wrong pins",
        "omitted",
        "inconsistent",
        "four components",
        "four missing",
        "two detached",
        "clean short",
        "cross degree",
    ],
)
def test_board_and_fault_controls(sw, case, monkeypatch, fault):
    if fault == "board":
        case.pcb.write_bytes(b"substitute board")
    elif fault == "wrong pins":
        monkeypatch.setattr(sw.boards, "compare_prediction", lambda *_: {"wrong": 1})
    elif fault == "omitted":
        monkeypatch.setattr(sw.boards, "_inventory", lambda *_: (*case.confirmed, {"part"}))
    elif fault == "four components":
        case.proofs[case.refused]["faults"][0]["components"] = 7
    elif fault == "four missing":
        case.proofs[case.refused] = _proof(14, 1, 5)
    elif fault == "two detached":
        case.proofs[case.damaged]["faults"][0]["detached_marks"] = 1
    else:
        inspect = sw.sheet.inspect_sheet

        def changed(data, *args):
            proof, wires, segments, points = inspect(data, *args)
            if args == case.confirmed:
                if fault == "inconsistent":
                    proof["extra"] = True
                elif fault == "clean short" and data == case.source:
                    proof["unexpected"] = [1]
                elif fault == "cross degree" and data == case.refused:
                    wires[2] = ((10, 10), (15, 10))
            return proof, wires, segments, points

        monkeypatch.setattr(sw.sheet, "inspect_sheet", changed)
    with pytest.raises(ValueError):
        sw.replay(case.root)
    assert case.events == [".sch", "four", "two tees", ".brd"]


def _binding(sw, case):
    handles = [f"{256 + i:X}" for i in range(36)]
    wires = list(sw.sheet.ET.fromstring(case.damaged).iter("wire"))
    plans = []
    for i, (key, _, new) in case.edits.items():
        expected = [[*map(float, sw.sheet.xy(wires[i], s)), 0] for s in ("1", "2")]
        index = int(key[-1]) - 1
        target = expected[index].copy()
        target["xy".index(key[0])] = float(new)
        plans.append(
            {
                "handle": handles[i],
                "expected": expected,
                "endpoint": {("start", "end")[index]: target},
            }
        )
    return handles, plans


def test_separate_pinned_inventories(sw, case, monkeypatch):
    handles, plans = _binding(sw, case)
    sw.check_plans(case.edits, handles, plans, damaged=case.damaged)
    bp = importlib.import_module("eagle_backpack")
    with pytest.raises(ValueError, match="different damaged input"):
        bp.check_plans(case.edits, handles, plans, damaged=case.damaged)
    monkeypatch.setattr(bp, "DAMAGE", sw.DAMAGE)
    monkeypatch.setattr(bp, "INPUTS", sw.INPUTS)
    with pytest.raises(ValueError, match="invalid wire inventory"):
        bp.check_plans(case.edits, handles, plans, damaged=case.damaged)


@pytest.mark.parametrize(
    "fault",
    [
        "wrong damage",
        "order",
        "extra handles",
        "duplicate",
        "stale",
        "side",
        "target",
        "extra field",
        "invalid point",
        "wrong role",
        "edit order",
        "missing edit",
    ],
)
def test_reject_mixed_or_stale_plans(sw, case, fault):
    handles, plans = _binding(sw, case)
    edits, damaged = case.edits, case.damaged
    if fault == "wrong damage":
        damaged = case.refused
    elif fault == "order":
        plans.reverse()
    elif fault == "extra handles":
        handles.extend(f"{i:X}" for i in range(400, 460))
    elif fault == "duplicate":
        handles[-1] = handles[-2].lower()
    elif fault == "stale":
        plans[0]["expected"][0][0] += 1
    elif fault == "side":
        goal = plans[0]["endpoint"]
        goal["start"] = goal.pop("end")
    elif fault == "target":
        plans[0]["endpoint"]["end"][1] += 1
    elif fault == "extra field":
        plans[0]["override"] = True
    elif fault == "invalid point":
        plans[0]["expected"][0][2] = False
    elif fault == "wrong role":
        plans[0]["handle"] = handles[9]
    elif fault == "edit order":
        edits = dict(reversed(edits.items()))
    elif fault == "missing edit":
        edits.pop(0)
    with pytest.raises(ValueError):
        sw.check_plans(edits, handles, plans, damaged=damaged)
