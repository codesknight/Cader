"""Synthetic monotone arm choices, including shared-edge failures."""

import importlib
import itertools
from pathlib import Path

import pytest


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_contact_capacity").inspect


def pair(j):
    return (("A", str(j)), ("B", str(j)))


def exercise(required):
    return tuple(
        frozenset(pair(j) for j, mask in enumerate(required) if state & mask != mask)
        for state in range(16)
    )


def brute(states, paths):
    keys = list(paths)
    groups = len({s.intersection(keys) for s in states})

    def complete(allowed):
        return all(s.intersection(allowed) for s in states[:-1])

    def answers(chosen):
        edges = set(e for k in chosen for e in paths[k])
        yes = complete(chosen)
        return dict(
            classes=len({s.intersection(chosen) for s in states}) == groups,
            full=yes,
            drop=yes and all(complete(chosen - {k}) for k in chosen),
            edge=yes and all(complete({k for k in chosen if e not in paths[k]}) for e in edges),
        )

    out = {"classes": groups}
    for n in range(len(keys) + 1):
        for combo in itertools.combinations(keys, n):
            for kind, ok in answers(set(combo)).items():
                if ok and out.setdefault("min_" + kind, n) == n:
                    out["choices_" + kind] = out.get("choices_" + kind, 0) + 1
    for name in ("classes", "full", "drop", "edge"):
        out.setdefault("min_" + name, None)
        out.setdefault("choices_" + name, 0)
    return out


@pytest.mark.parametrize("code", range(20))
def test_exhaustive_comparison(study, code):
    required = [3, 5, 6, 9, 10, 12, 12]
    cases = exercise(required)
    paths = {
        pair(j): (100 + j, (code + j) % (code % 5 + 1))
        for j in range(7)
        if code % 7 != j or code < 10
    }
    before = paths.copy()
    result = study(cases, paths)
    assert paths == before
    assert brute(cases, paths).items() <= result.items()
    assert study(cases, {k: v[::-1] for k, v in reversed(paths.items())}) == result
    assert result["review_only"] and not result["write_authorized"]
    assert result["physical_continuity_verified"] is result["engineering_verified"] is False


def test_full_state_and_full_signature_are_different_questions(study):
    states = exercise([3, 5, 6, 9, 10, 12])
    paths = {pair(j): (j,) for j in range(6)}
    view = study(states, paths)
    assert view["classes"] == 12
    assert (view["min_classes"], view["choices_classes"]) == (6, 1)
    assert (view["min_full"], view["choices_full"]) == (2, 3)
    assert (view["min_edge"], view["choices_edge"]) == (4, 3)
    assert view["min_drop"] == 4
    assert view["indistinguishable_from_full"] == 1


def test_shared_track_defeats_query_redundancy(study):
    states = exercise([15, 15, 15])
    board = {pair(j): (17, j) for j in range(3)}
    report = study(states, board)
    assert report["min_full"] == 1
    assert (report["min_drop"], report["choices_drop"]) == (2, 3)
    assert report["min_edge"] is None and report["choices_edge"] == 0


def test_disconnected_arms_can_ignore_an_informative_pin(study):
    states = exercise([3, 12])
    view = study(states, {pair(0): (3,), pair(3): (4,)})
    assert view["classes"] == 2 and view["indistinguishable_from_full"] == 4
    assert view["min_classes"] == 1 and view["min_full"] is None


def test_no_route_evidence_is_never_a_pass(study):
    report = study(exercise([3, 5, 6, 9, 10, 12]), {})
    assert report["classes"] == 1 and report["min_classes"] == 0
    assert report["choices_classes"] == 1 and report["indistinguishable_from_full"] == 16
    for key in ("full", "drop", "edge"):
        assert report["min_" + key] is None and report["choices_" + key] == 0


@pytest.mark.parametrize(
    "bad", [(), (False,), (-1,), (2**31,), ("0",), (0.0,), [0], None, (1, 2, 1), tuple(range(257))]
)
def test_invalid_path_even_for_constant_pair(study, bad):
    with pytest.raises(ValueError):
        study(exercise([3]), {pair(99): bad})


@pytest.mark.parametrize(
    "bad",
    [
        ("a", "b"),
        pair(0)[::-1],
        (("A", "0"),) * 2,
        (("a", False), ("b", "1")),
        (("", "0"), ("B", "1")),
        (("A", "0\n"), ("B", "1")),
    ],
)
def test_terminal_identity(study, bad):
    with pytest.raises(ValueError):
        study(exercise([3]), {bad: (0,)})
    with pytest.raises(ValueError):
        study((frozenset({bad}),) + (frozenset(),) * 15, {})


def test_monotone_lattice_and_empty_complete_state(study):
    rows = exercise([3, 12])
    for malformed in (
        rows[:-1],
        list(rows),
        rows[:-1] + (rows[0],),
        rows[:1] + (frozenset(),) + rows[2:],
        (frozenset(),) * 16,
        (set(rows[0]),) + rows[1:],
    ):
        with pytest.raises(ValueError):
            study(malformed, {})


def test_bound_is_on_informative_pairs(study):
    paths = {pair(j): (j,) for j in range(19)}
    with pytest.raises(ValueError):
        study(exercise([15] * 19), paths)
    view = study(exercise([15] * 18), paths)
    assert view["min_drop"] == view["min_edge"] == 2
    assert view["choices_drop"] == view["choices_edge"] == 153
    assert view["informative_pairs"] == 18 and view["available_pairs"] == 19
