"""Synthetic post-reveal grader. No filesystem or unregistered answer lookup."""

import importlib
from pathlib import Path

import pytest
from test_eagle_ground_probe import _forbidden
from test_eagle_remote_supply import peer, small


@pytest.fixture
def exercise(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    api = importlib.import_module("eagle_remote_trial")
    # The independent reference patcher admits one literal line per wire.
    raw = small().replace(b"<wire ", b"\n<wire ")
    reference = raw
    for old in (b"-1.3", b"0.71", b"-0.91", b"0.27"):
        token = b'="' + old + b'"'
        assert reference.count(token) == 1
        reference = reference.replace(token, b'="0"')
    pair = {
        "signals": 2,
        "matched_lands": 8,
        "declared_pairs": 16,
        "target_lands": 6,
        "target_pairs": 15,
        "target_explicit_pairs": 0,
        "peer_lands": 2,
        "peer_pairs": 1,
        "peer_explicit_pairs": 1,
        "other_pairs": 0,
        "other_explicit_pairs": 0,
        "explicit_pairs": 1,
        "unwitnessed_pairs": 15,
        "review_only": True,
        "physical_continuity_verified": False,
        "engineering_verified": False,
        "write_authorized": False,
        "pour_verified": False,
    }
    events = []

    def witness(data, *args):
        assert data == raw
        events.append("single")
        return peer()

    def paired(data, other):
        assert data == raw and other == b"board"
        events.append("board")
        return pair

    monkeypatch.setattr(api.observer.crossings, "_check", witness)
    monkeypatch.setattr(api.board_review, "inspect", paired)
    inputs = raw, reference, b"board"
    return api, inputs, tuple(map(api.sheet.sha, inputs)), pair, events


def test_independent_review_follows_single_input_and_all_subsets(exercise, monkeypatch):
    api, inputs, pins, _, events = exercise
    original = api.sheet.patch

    def recorded(data, edits):
        events.append(len(edits))
        return original(data, edits)

    monkeypatch.setattr(api.sheet, "patch", recorded)
    result = api.inspect(*inputs, expected=pins)
    assert events == ["single", 4, 4, *[mask.bit_count() for mask in range(16)], "board"]
    assert result["status"] == "post_reveal_only" and result["reference_byte_match"]
    assert result["inverse_byte_match"] and result["review_only"]
    for key in (
        "native_cycle_verified",
        "electrical_isolation_verified",
        "write_authorized",
        "physical_continuity_verified",
        "engineering_verified",
        "repair_authorized",
    ):
        assert result[key] is False
    assert (
        not result["schematic"]["reference_verified"] and not result["schematic"]["board_verified"]
    )
    assert result["subsets"] == {
        "complete_subsets": 1,
        "minimum_logical_witnesses": 6,
        "distinct_gap_counts": 5,
        "distinct_local_pair_sets": 5,
        "distinct_network_pair_sets": 12,
        "indistinguishable_from_empty": 5,
        "subsets_reparsed": 16,
        "missing_without_supply": 9,
        "missing_leaves_without_supply": 3,
    }


@pytest.mark.parametrize("where", range(3))
@pytest.mark.parametrize("fault", ["swap", "alias", "upper", "short", "grow", "object"])
def test_unbound_inputs_never_reach_observer(exercise, monkeypatch, where, fault):
    api, inputs, pins, _, events = exercise
    monkeypatch.setattr(api.observer, "_scope", _forbidden)
    pins = list(pins)
    inputs = list(inputs)
    j = (where + 1) % 3
    if fault == "swap":
        pins[where], pins[j] = pins[j], pins[where]
    if fault == "alias":
        pins[where], inputs[where] = pins[j], inputs[j]
    if fault == "upper":
        pins[where] = pins[where].upper()
    if fault == "short":
        pins.pop(where)
    if fault == "grow":
        inputs[where] += b" "
    if fault == "object":
        inputs[where] = bytearray(inputs[where])
    with pytest.raises(ValueError, match="^unverified remote trial$"):
        api.inspect(*inputs, expected=tuple(pins))
    assert not events


def test_equivalent_lexeme_is_not_the_registered_original(exercise):
    api, inputs, _, _, events = exercise
    source = inputs[1].replace(b'x2="0"', b'x2="0.0"', 1)
    assert source != inputs[1]
    args = inputs[0], source, inputs[2]
    with pytest.raises(ValueError, match="^unverified remote trial$"):
        api.inspect(*args, expected=tuple(map(api.sheet.sha, args)))
    assert events == ["single"]


@pytest.mark.parametrize(
    "key",
    [
        "matched_lands",
        "signals",
        "declared_pairs",
        "target_lands",
        "target_explicit_pairs",
        "target_pairs",
        "peer_pairs",
        "peer_lands",
        "peer_explicit_pairs",
        "other_pairs",
        "other_explicit_pairs",
        "explicit_pairs",
        "unwitnessed_pairs",
        "review_only",
        "pour_verified",
        "engineering_verified",
        "physical_continuity_verified",
        "write_authorized",
    ],
)
def test_joint_scope_rejects_conflicting_observations(exercise, key):
    api, inputs, pins, pair, events = exercise
    v = pair[key]
    pair[key] = not v if type(v) is bool else (v + 1 if v else False)
    with pytest.raises(ValueError, match="^unverified remote trial$"):
        api.inspect(*inputs, expected=pins)
    assert events == ["single", "board"]


@pytest.mark.parametrize("fault", ["missing", "duplicate", "extra", "fault", "count"])
def test_a_single_invalid_subset_stops_before_board_comparison(exercise, monkeypatch, fault):
    api, inputs, pins, _, events = exercise
    original = api.sheet.inspect_sheet
    calls = 0

    def altered(*args):
        nonlocal calls
        snap = original(*args)
        calls += 1
        if calls == 8:
            proof = snap[0]
            if fault == "missing":
                proof["missing"][0] = [("other", "1"), ("other", "2")]
            if fault == "duplicate":
                proof["missing"][0] = proof["missing"][1]
            if fault == "extra":
                proof["unexpected"] = [1]
            if fault == "fault":
                proof["faults"] = []
            if fault == "count":
                proof["matched_pairs"] += 1
        return snap

    monkeypatch.setattr(api.sheet, "inspect_sheet", altered)
    with pytest.raises(ValueError, match="^unverified remote trial$"):
        api.inspect(*inputs, expected=pins)
    assert calls >= 8 and events == ["single"]
