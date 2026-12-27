"""Contact alternatives for terminals with no visible lead of their own."""

import importlib
from copy import deepcopy
from itertools import combinations, product
from pathlib import Path

import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return tuple(importlib.import_module("terminal_" + k) for k in ("observation", "reachability"))


def chain(obs, n=3, *, fixed=1, stop=False):
    ports = []
    owners = {"head": "sheet"}
    lines = []
    bundles = []
    for j in range(n + 1):
        marker = dict(x=j * 10, y=0, r=1, handle=f"m{j}")
        p = dict(
            strip="X",
            terminal=str(j),
            heading="head",
            number=f"n{j}",
            marker=marker,
            issues=["unlabelled"],
            reference_handles=[],
        )
        ports.append(p)
        owners[p["number"]] = owners[marker["handle"]] = "sheet"
        if not j:
            continue
        h = f"l{j}"
        owners[h] = "sheet"
        x = 10 * (j - 1) + (1.25 if stop and j == n else 1 if j <= fixed else 0.8)
        lines.append((x, 0, j * 10 - 1, 0, h, "0"))
        if j in {1, n}:
            path = [p["number"], f"s{j}", f"b{j}", f"r{j}", f"t{j}"]
            owners.update(dict.fromkeys(path, "sheet"))
            bundles.append(dict(local=["X", str(j)], code=f"C{j}", evidence=path))
    remote = ["D-2", "P4"]
    ports[-1].update(issues=[], reference="D-2-P4", reference_handles=["r"])
    owners.update(r="sheet", device="other", label="other", socket="other")
    pin = dict(
        local=["X", str(n)],
        remote=remote,
        evidence=["head", ports[-1]["number"], "r", "device", "label", "socket"],
    )
    continuity = obs.trace_unlabelled(dict(ports=ports, edges=[pin]), lines, bundles)
    return continuity, ports, owners, bundles


def test_two_contacts_required_to_reach_remote_label_but_not_local_cable(modules):
    obs, review = modules
    args = chain(obs)
    previous = deepcopy(args)
    result = review.review_reachability(*args)
    assert args == previous
    assert not result["signoff_verified"] and not result["write_authorized"]
    first = result["terminals"][0]
    assert (
        first["status"] == "review"
        and first["connection_state"] == "unknown"
        and first["core"] is None
    )
    assert first["contacts"] == ["l2", "l3"] and first["assignments"] == 4
    (joint,) = result["joint_checks"]
    assert joint["terminals"] == [0, 1]
    assert joint["minimum_exclusions"] == [["l2", "l3"]]
    assert joint["impact"] == [
        dict(line="l2", cables=[0, 1], pins=[0]),
        dict(line="l3", cables=[0, 1], pins=[0, 1]),
    ]
    assert first["cables"] == [
        dict(code="C1", requires=[[]]),
        dict(code="C3", requires=[["l2", "l3"]]),
    ]
    assert first["pins"] == [dict(remote=("D-2", "P4"), requires=[["l2", "l3"]])]
    assert (
        first["cable_checks"]
        == first["pin_checks"]
        == dict(pivotal=["l2", "l3"], minimum_exclusions=[["l2"], ["l3"]])
    )
    args[0]["links"].reverse()
    args[1].reverse()
    assert review.review_reachability(*args) == result


def test_external_gap_has_no_finite_contact_scenario(modules):
    obs, review = modules
    first = review.review_reachability(*chain(obs, stop=True))["terminals"][0]
    assert first["excluded"] == ["l3"] and first["contacts"] == ["l2"]
    assert first["cables"] == [dict(code="C1", requires=[[]])] and not first["pins"]
    assert not first["cable_checks"]["pivotal"]


@pytest.mark.parametrize(
    "change",
    [
        "page",
        "line",
        "bundle",
        "ambiguous",
        "target",
        "pin",
        "markers",
        "label",
        "branch",
        "ghost",
        "peer",
        "repeat",
        "positive_gap",
        "nan",
        "unsupported",
    ],
)
def test_stale_or_ambiguous_evidence_cannot_narrow_review(modules, change):
    obs, review = modules
    args = chain(obs)
    c, ports, owners, bundles = args
    first = c["terminals"][0]
    if change == "page":
        owners["l2"] = "elsewhere"
    elif change == "line":
        first["review_paths"][0]["lines"] = ["l1"]
    elif change == "bundle":
        owners["b3"] = "elsewhere"
    elif change == "ambiguous":
        bundles.append(deepcopy(bundles[0]))
    elif change == "target":
        ports[-1]["reference"] = "D-2-P5"
    elif change == "pin":
        owners["socket"] = "sheet"
    elif change == "markers":
        c["links"][0]["markers"][0] = "other"
    elif change == "label":
        ports.append(deepcopy(ports[-1]))
    elif change == "branch":
        c["links"] *= 2
    elif change == "ghost":
        del first["review_paths"][0]
    elif change == "peer":
        first["peers"], first["review_paths"] = first["review_paths"], first["peers"]
    elif change == "repeat":
        first["peers"] *= 2
    elif change == "positive_gap":
        c["links"][1]["gaps"][0] = 0.1
    elif change == "nan":
        c["links"][1]["intersections"][0] = (float("nan"), 0)
    else:
        c["links"][1]["review"] = "duplicate_link"
    report = review.review_reachability(*args)
    assert report["joint_checks"] is None
    t = report["terminals"][0]
    assert t["status"].startswith("inconsistent") and not {
        "cables",
        "pins",
        "contacts",
    }.intersection(t)
    assert t["connection_state"] == "unknown" and t["core"] is None


@pytest.mark.parametrize("size", [8, 9])
def test_component_bound_never_samples_a_subset(modules, size):
    obs, review = modules
    result = review.review_reachability(*chain(obs, size, fixed=0))
    t = result["terminals"][0]
    assert len(t["contacts"]) == size
    if size == 9:
        assert result["joint_checks"] is None
        assert t["status"] == "limit" and "assignments" not in t
    else:
        assert t["assignments"] == 256
        assert t["cable_checks"]["minimum_exclusions"] == [["l1"]]


def test_all_four_node_contact_graphs_against_independent_component_merging(modules):
    _, review = modules
    edges = list(combinations(range(4), 2))
    # Two neighbour ports share one cable code. Track the other independently.
    targets = {1: ["A"], 2: ["A"], 3: ["B"]}
    for states in product(range(3), repeat=len(edges)):
        graph = {i: [] for i in range(4)}
        optional = []
        for j, ((a, b), state) in enumerate(zip(edges, states, strict=True)):
            if not state:
                continue
            record = dict(line=j, review=state == 2)
            graph[a].append((b, record))
            graph[b].append((a, record))
            if state == 2:
                optional.append(j)
        routes = review._scenarios(0, graph, optional, targets)
        truth = {}
        for bits in product((False, True), repeat=len(optional)):
            enabled = frozenset(k for k, active in zip(optional, bits, strict=True) if active)
            components = [{i} for i in range(4)]
            for j, (a, b) in enumerate(edges):
                if states[j] == 1 or j in enabled:
                    group = components[a] | components[b]
                    for k in group:
                        components[k] = group
            expected = {code for k in components[0] for code in targets.get(k, ())}
            truth[enabled] = expected
            assert {
                code for code, paths in routes.items() if any(set(p) <= enabled for p in paths)
            } == expected
        checks = review._sensitivity(routes)
        assert checks["pivotal"] == [
            k for k in optional if any(truth[s] != truth[s | {k}] for s in truth)
        ]
        cuts = [sorted(s) for s in truth if truth[frozenset(optional) - s] == truth[frozenset()]]
        width = min(map(len, cuts))
        assert checks["minimum_exclusions"] == (
            sorted(s for s in cuts if len(s) == width) if width else []
        )
