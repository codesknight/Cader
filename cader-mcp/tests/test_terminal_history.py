"""Ordered observations constrain explanations, never CAD write authority."""

import importlib
from itertools import combinations, permutations
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_history")


def example(n, m):
    names = [("X", str(i)) for i in range(n + m + 1)]
    ports = [
        dict(strip=s, terminal=t, issues=[], marker=dict(x=int(t) * 10, y=0, r=1, handle=t))
        for s, t in names
    ]
    declaration = dict(pairs=[(names[0], t) for t in names[1 : n + 1]], isolated=names[n + 1 :])
    old = [(1, 0, 10 * j + 9, 0, f"orig{j}", "0") for j in range(n)]
    new = [(1, 0, 10 * (n + j) + 9, 0, f"new{j}", "0") for j in range(m)]
    return ports, declaration, old, new


def check(api, ports, declared, *frames):
    result = api.review_history(ports, declared, [(f, api.snapshot_digest(f)) for f in frames])
    assert not result["edits"] and not result["remove"]
    assert not result["write_authorized"] and not result["signoff_verified"]
    assert not result["history_verified"]
    return result


@pytest.mark.parametrize("added_first", [True, False])
def test_non_adjacent_interval_and_independent_handles(api, added_first):
    ports, declared, old, new = example(1, 2)
    mid = old + [new[1]] if added_first else new[:1]
    mid = [(u, v, x, y, str(i), layer) for i, (x, y, u, v, _, layer) in enumerate(reversed(mid))]
    result = check(api, ports, declared, old, old, mid, mid, new, new[::-1])
    assert result["explanations"] == 2 and result["remaining"] == 1
    assert result["minimum_checkpoints"] == [[2]]
    assert result["status"] == "conditional_unique"
    assert result["origins"] == [
        dict(
            current="new0",
            if_added=0,
            by_original=[dict(pair=declared["pairs"][0], explanations=1)],
        ),
        dict(current="new1", if_added=1, by_original=[]),
    ]


def test_all_small_snapshot_cuts_against_bijections(api):
    ports, declared, old, new = example(2, 3)
    for i in range(3):
        for gone in combinations(range(2), i):
            for j in range(4):
                for seen in combinations(range(3), j):
                    mid = [line for t, line in enumerate(old) if t not in gone] + [
                        new[h] for h in seen
                    ]
                    result = check(api, ports, declared, old, mid, new)
                    ways = [
                        a
                        for a in permutations(range(3), 2)
                        if all((t in gone) == (a[t] in seen) for t in range(2))
                    ]
                    if not ways:
                        assert result["status"] == "inconsistent" and "origins" not in result
                        continue
                    assert result["remaining"] == len(ways)
                    assert result["minimum_checkpoints"] == ([[]] if len(ways) == 6 else [[1]])
                    for j, item in enumerate(result["origins"]):
                        assert item["if_added"] == sum(j not in way for way in ways)
                        assert item["by_original"] == [
                            dict(pair=edge, explanations=sum(a[t] == j for a in ways))
                            for t, edge in enumerate(declared["pairs"])
                            if any(a[t] == j for a in ways)
                        ]


def test_all_additions_known_but_originals_permuted(api):
    ports, declared, old, new = example(2, 4)
    early = old + new[2:]
    after_first = old[1:] + [new[0], *new[2:]]
    result = check(api, ports, declared, old, early, new)
    assert result["status"] == "ambiguous" and result["remaining"] == 2
    assert result["minimum_checkpoints"] == [[1]]
    result = check(api, ports, declared, old, early, after_first, new)
    assert result["status"] == "conditional_unique"
    assert result["minimum_checkpoints"] == [[1, 2]]


def test_three_originals_need_two_cuts_even_without_additions(api):
    ports, declared, old, new = example(3, 3)
    steps = [new[:k] + old[k:] for k in range(4)]
    result = check(api, ports, declared, *steps)
    assert (result["explanations"], result["remaining"]) == (6, 1)
    assert result["minimum_checkpoints"] == [[1, 2]]
    assert [t["excluded_alone"] for t in result["checkpoints"]] == [4, 4]


@pytest.mark.parametrize(
    "case", ["unrelated", "revert", "missing", "layer", "drift", "duplicate", "unpaired"]
)
def test_inconsistent_histories_do_not_expose_an_origin(api, case):
    ports, declared, old, new = example(1, 2)
    fixed = (0, 3, 1, 8, "u", "0")
    before = [*old, fixed]
    after = [*new, fixed]
    mid = [new[1], fixed]
    stages = [mid]
    if case == "unrelated":
        mid.append((10, 3, 11, 8, "v", "0"))
    elif case == "revert":
        stages.append(before)
    elif case == "missing":
        mid.pop()
    elif case == "layer":
        mid[0] = (*mid[0][:5], "other")
    elif case == "drift":
        mid[0] = (1 + 1e-9, *mid[0][1:])
    elif case == "duplicate":
        mid.append((*fixed[:4], "v", "0"))
    else:
        mid.pop(0)
    result = check(api, ports, declared, before, *stages, after)
    assert result["status"] == "inconsistent" and "origins" not in result


def test_empty_history_not_a_tie_breaker(api):
    ports, declared, old, new = example(1, 2)
    result = check(api, ports, declared, old, new)
    assert result["remaining"] == 2 and result["minimum_checkpoints"] == [[]]
    assert check(api, ports, declared, old, new[:1])["status"] == "review"
    assert check(api, ports, declared["pairs"], old, new)["status"] == "review"


@pytest.mark.parametrize("i", range(3))
def test_pins_are_checked_at_every_stage(api, i):
    ports, declared, old, new = example(1, 2)
    frames = [(f, api.snapshot_digest(f)) for f in (old, new[:1], new)]
    frames[i] = (frames[i][0], "0" * 64)
    with pytest.raises(ValueError, match="stale"):
        api.review_history(ports, declared, frames)
    with pytest.raises(ValueError, match="required"):
        api.review_history(ports, declared, frames[:1])
    with pytest.raises(ValueError, match="invalid"):
        check(api, ports, declared, old, [new[0], new[0]], new)
