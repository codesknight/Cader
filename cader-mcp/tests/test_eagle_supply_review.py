"""The sealed replay cannot turn an unverified crossing into a write request."""

import importlib
from decimal import Decimal
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_supply_review")


def example(api, x="2"):
    gap = Decimal("0.4")
    off = Decimal(x)
    wires = [
        ((5, 0), (gap, 0)),
        ((0, -5), (0, -gap)),
        ((-5, 0), (-gap, 0)),
        ((0, 5), (0, gap)),
        ((off, -4), (off, 4)),
    ]
    pins = {(key, "1"): wires[i][0] for i, key in enumerate("ABC")}
    other = {("D", "1"): wires[4][0], ("E", "1"): wires[4][1]}
    entries = api.sheet.NetEntries()
    entries.verified = entries.distinct_pins = entries.single_mark = entries.chain_clear = True
    entries.add((0, 5))
    entries.supplies.add((0, 5))
    entries.supply_witnesses.add("W")
    segments = [
        ("V", [0, 1, 2, 3], pins, entries, {(0, 0)}),
        ("K", [4], other, api.sheet.NetEntries(), set()),
    ]
    proof = {"faults": [{"segment": 0}], "missing": [1], "unexpected": []}
    pads = {k: name for name, _, p, _, _ in segments for k in p}
    points = set(pins.values()) | set(other.values()) | entries.supplies
    return (proof, wires, segments, points), pads


def test_replay_preserves_distinct_foreign_geometry(api):
    snapshot, pads = example(api)
    _, wires, segments, points = snapshot
    strict = list(api.sheet.candidates(wires, segments[0], points, api.LIMIT))
    assert not api.sheet.four_arm_contact(wires, segments[0], points, strict, (0, 0))
    with pytest.raises(ValueError, match="unverified four-arm contact"):
        api.sheet.plan(snapshot, api.LIMIT)
    changes, selected, existing = api._plan(snapshot, pads)
    assert set(changes) == {0, 1, 2, 3} and selected == 0
    assert existing == {(0, 4, "K", (2, 0))}
    assert api.sheet.supply_cross(wires[:4], segments[0], points, strict, (0, 0))
    assert not api.sheet.four_arm_contact(wires, segments[0], points, strict, (0, 0))


@pytest.mark.parametrize("x", ["0", "0.1", "0.4", "0.41", "1.0", "4.4", "5", "6"])
def test_no_new_contact_or_close_approach(api, x):
    with pytest.raises(ValueError):
        api._plan(*example(api, x))


@pytest.mark.parametrize(
    "mode",
    [
        "entry",
        "dot",
        "tip",
        "third",
        "same",
        "foreign_pad",
        "lost_pad",
        "no_witness",
        "no_distinct",
        "extra_fault",
        "overlap",
        "unwitnessed",
        "disconnected",
    ],
)
def test_conflicting_evidence_blocks_replay(api, mode):
    snapshot, pads = example(api)
    proof, lines, segs, points = snapshot
    if mode == "entry":
        segs[1][3].add((2, 0))
    elif mode == "dot":
        segs[1][4].add((2, 0))
    elif mode == "tip":
        lines[4] = ((2, 0), (2, 4))
    elif mode == "third":
        lines.append(((2, -2), (2, 1)))
    elif mode == "same":
        segs[1] = ("V", *segs[1][1:])
        pads.update({p: "V" for p in segs[1][2]})
    elif mode == "foreign_pad":
        pads["E", "1"] = "X"
    elif mode == "lost_pad":
        pads["A", "1"] = "X"
    elif mode == "no_witness":
        segs[0][3].supply_witnesses.clear()
    elif mode == "no_distinct":
        segs[0][3].distinct_pins = False
    elif mode == "extra_fault":
        proof["faults"].append({"segment": 1})
    elif mode == "overlap":
        lines[4] = ((1, 0), (3, 0))
    elif mode == "unwitnessed":
        segs[1][2].popitem()
    elif mode == "disconnected":
        lines.append(((7, 7), (8, 7)))
        segs[1][1].append(5)
    with pytest.raises(ValueError):
        api._plan(snapshot, pads)


def test_broken_board_never_reaches_simulation(api):
    scheme, board = importlib.import_module("test_eagle_lands").sample()
    with pytest.raises(ValueError, match="pin-to-signal mismatch"):
        api.simulate(scheme, board.replace(b'signal name="N"', b'signal name="X"'))
