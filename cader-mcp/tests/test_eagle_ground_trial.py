"""The 16 geometric subsets can only produce 12 network pair sets."""

import importlib
from itertools import combinations, permutations
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_ground_trial")


def trial(order, secondary=False):
    groups = (0, 1, 2, 3, 3, 3) + ((2,) if secondary else ())
    members = [order[arm] for arm in groups]
    roles = {3: "leaf", 4: "other", 5: "direct"}
    missing = {
        (i, j): roles.get(i, roles.get(j, "local"))
        for i, j in combinations(range(len(members)), 2)
        if members[i] != members[j]
    }
    states = [
        frozenset(
            (i, j) for i, j in missing if not (mask >> members[i] & 1 and mask >> members[j] & 1)
        )
        for mask in range(16)
    ]
    return missing, states


@pytest.mark.parametrize("secondary", [True, False])
def test_minimum_six_pair_checks_ignore_arm_order(api, secondary):
    for order in permutations(range(4)):
        result = api._signatures(*trial(order, secondary))
        assert result == {
            "subsets_reparsed": 16,
            "distinct_gap_counts": 9 if secondary else 5,
            "distinct_local_pair_sets": 5,
            "distinct_network_pair_sets": 12,
            "indistinguishable_from_empty": 5,
            "minimum_logical_witnesses": 6,
            "missing_without_supply": 12 if secondary else 9,
            "missing_leaves_without_supply": 4 if secondary else 3,
            "complete_subsets": 1,
        }


@pytest.mark.parametrize("mask", range(16))
def test_missing_or_substituted_pair_rejects_whole_trial(api, mask):
    claim, states = trial(range(4))
    states[mask] ^= {(0, 1)}
    with pytest.raises(ValueError):
        api._signatures(claim, states)


@pytest.mark.parametrize("mask", [3, 7, 9, 11])
def test_equal_count_different_identity(api, mask):
    claim, states = trial(range(4))
    states[mask] = next(s for s in states if s != states[mask] and len(s) == len(states[mask]))
    with pytest.raises(ValueError):
        api._signatures(claim, states)


@pytest.mark.parametrize("role", ["leaf", "other", "direct"])
def test_no_arbitrary_remote_witness(api, role):
    claim, states = trial(range(4))
    if role == "leaf":
        claim[0, 1] = role
    else:
        claim[1, 3] = role
    with pytest.raises(ValueError):
        api._signatures(claim, states)


@pytest.mark.parametrize("fault", ["count", "extra", "pairs", "repeat", "premature", "late"])
def test_every_subset_reparsed_and_checked(api, monkeypatch, fault):
    claim, states = trial(range(4))
    edits = dict(enumerate(range(4)))
    calls = []
    monkeypatch.setattr(api.registered.boards, "predict", lambda _: (None, None))
    monkeypatch.setattr(api.sheet, "patch", lambda _, active: sum(1 << i for i in active))

    def inspect(mask, *args):
        calls.append(mask)
        lost = sorted(states[mask])
        wrong = mask == 14
        return [
            {
                "missing": lost * (2 if wrong and fault == "repeat" else 1),
                "matched_pairs": 15 - len(lost) + int(wrong and fault == "pairs"),
                "unexpected": [1] if wrong and fault == "extra" else [],
                "faults": (
                    [1]
                    if (mask < 15 and not (wrong and fault == "premature")) or fault == "late"
                    else []
                ),
            }
        ]

    monkeypatch.setattr(api.sheet, "inspect_sheet", inspect)
    run = api._replay
    if fault == "count":
        assert run(b"x", edits, SimpleNamespace(missing=claim), 15) == api._signatures(
            claim, states
        )
        assert calls == list(range(16))
    else:
        with pytest.raises(ValueError):
            run(b"x", edits, SimpleNamespace(missing=claim), 15)


@pytest.mark.parametrize("fault", ["sheet", "board", "type", "second", "grade", "ok"])
def test_grade_after_both_proposals_or_no_report(api, monkeypatch, fault):
    seen = []
    monkeypatch.setattr(api.registered, "SOURCE_SHA256", api.sheet.sha(b"s"))
    monkeypatch.setattr(api.registered, "BOARD_SHA256", api.sheet.sha(b"b"))
    monkeypatch.setattr(api.cohort, "_rebuild", lambda _: [1, 2, 3])

    def observe(index):
        seen.append(index)
        if fault == "second" and index == 2:
            raise ValueError("sensitive")
        return index

    def grade(source, board, index, prediction):
        assert seen[:2] == [1, 2] and prediction == index
        seen.append(-index)
        if fault == "grade" and index == 2:
            raise ValueError("sensitive")
        return {"reference_byte_match": True}

    monkeypatch.setattr(api.scope, "_scope", observe)
    monkeypatch.setattr(api, "_grade", grade)
    if fault == "ok":
        result = api.inspect(b"s", b"b")
        assert result["status"] == "post_reveal_only" and result["review_only"]
        assert len(result["cases"]) == 2 and seen == [1, 2, -1, -2]
        for name in (
            "native_cycle_verified",
            "write_authorized",
            "engineering_verified",
            "physical_continuity_verified",
        ):
            assert result[name] is False
    else:
        with pytest.raises(ValueError, match="^unverified ground trial$"):
            api.inspect(
                {"sheet": b"t", "type": bytearray(b"s")}.get(fault, b"s"),
                b"c" if fault == "board" else b"b",
            )
        if fault in {"sheet", "board", "type"}:
            assert not seen
