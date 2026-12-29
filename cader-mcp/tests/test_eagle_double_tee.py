"""Synthetic graph and four-state controls, without CAD or registered files."""

from collections import Counter
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return import_module("eagle_double_tee")


def tree():
    # Six pins on a thirteen-edge path. A tiny gap does not count as an endpoint.
    edges = [((i, 0), (i + 1, 0)) for i in range(13)]
    pins = {(f"P{i}", "1"): (x, 0) for i, x in enumerate([0, 3, 6, 7, 11, 13])}
    return edges, pins


@pytest.mark.parametrize("index", range(1, 13))
def test_incidence_requires_actual_shared_endpoint(api, index):
    edges, pins = tree()
    assert not api._gaps(edges, pins)
    edges[index] = ((index, 1e-12), edges[index][1])
    result = api._gaps(edges, pins)
    assert result == {(a, b) for a in pins for b in pins if pins[a][0] <= index < pins[b][0]}
    assert result == api._gaps([(v, u) for u, v in reversed(edges)], pins)


@pytest.mark.parametrize(
    "bad", ["loop", "duplicate", "zero", "dangling", "coincident", "extra", "short"]
)
def test_invalid_tree_is_refused(api, bad):
    edges, pins = tree()
    if bad == "loop":
        edges[4] = ((1, 0), (3, 0))
    elif bad == "duplicate":
        edges[2] = edges[4][::-1]
    elif bad == "zero":
        edges[1] = ((1, 0), (1, 0))
    elif bad == "dangling":
        pins["P0", "1"] = (6, 2)
    elif bad == "coincident":
        pins["P1", "1"] = (0, 0)
    elif bad == "extra":
        edges.append(((20, 0), (21, 0)))
    else:
        edges.pop()
    with pytest.raises(ValueError):
        api._gaps(edges, pins)


@pytest.mark.parametrize(
    "change", ["none", "wrong_side", "missing", "extra", "undo", "clean", "duplicate"]
)
def test_six_printed_endpoints_need_independent_proofs(api, change):
    paths = import_module("eagle_print_paths")
    before = {str(i): ((i, 0), (i, 1)) for i in range(12)}
    fixed = {k: ((int(k), -1), v[1]) if int(k) < 6 else v for k, v in before.items()}
    controls = Counter(frozenset([k]) for k in before)
    plans = [{"handle": str(i), "endpoint": {"start": [i, -1, 0]}} for i in range(6)]
    states = {
        "before": (before, controls),
        "fixed": (fixed, controls),
        "clean": (fixed, controls),
        "undo": (before, controls),
    }
    with pytest.raises(ValueError, match="unexpected wire edits"):
        paths.compare(states, plans)
    if change == "none":
        assert paths.compare(states, plans, double_tee=True)["changed_endpoints"] == 6
        return
    if change == "wrong_side":
        plans[1]["endpoint"] = {"end": [1, -1, 0]}
    elif change == "missing":
        fixed["2"] = before["2"]
    elif change == "extra":
        fixed["9"] = ((9, 1), (9, 3))
    elif change == "duplicate":
        plans[-1] = plans[0]
    else:
        states[change] = states["fixed" if change == "undo" else "before"]
    with pytest.raises(ValueError):
        paths.compare(states, plans, double_tee=True)


def supplied_tree():
    sheet = import_module("walrus_sheet")

    def entries(tip):
        ports = sheet.NetEntries()
        ports.add(tip)
        ports.supplies.add(tip)
        return ports

    left, right, root = (-1, 0), (1, 0), (0, 0)
    pins = {(f"D{i}", "1"): (i, -1) for i in range(-2, 3)}
    local = ("power", list(range(10)), pins, entries((0, 1)), {left, right, root})
    # Deliberately coincide with one pin on the other segment.
    remote = ("power", [10, 11], {("J", "1"): (-2, -1)}, entries((-3, 0)), set())
    lines = [
        ((0, -1), root),
        ((0, 1), root),
        ((-1, -1), left),
        (root, left),
        ((-2, -1), (-2, 0)),
        (left, (-2, 0)),
        ((1, -1), right),
        (root, right),
        ((2, -1), (2, 0)),
        (right, (2, 0)),
        ((-2, -1), (-3, -1)),
        ((-3, -1), (-3, 0)),
    ]
    return lines, local, remote


def test_scoped_power_graph_counts_all_64_subsets(api):
    lines, local, remote = supplied_tree()
    counts = []
    for mask in range(64):
        state = lines.copy()
        for bit, (wire, side) in enumerate([(2, 1), (3, 1), (5, 0), (6, 1), (7, 1), (9, 0)]):
            if not (1 << bit) & mask:
                a, b = state[wire]
                x, y = center = state[wire][side]
                other = state[wire][1 - side]
                gap = (x + (other[0] - x) * 0.2, y + (other[1] - y) * 0.2)
                assert gap != center
                state[wire] = (a, gap) if side else (gap, b)
        counts.append(len(api._gaps(*api._supply_graph(state, local, remote))))
    assert counts[0] == 14
    assert counts[63] == 0
    assert min(counts[:-1]) == 5
    assert sorted(counts[63 ^ (1 << i)] for i in range(6)) == [5, 5, 5, 5, 8, 8]


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("bad", ["label", "hidden", "floating", "pin", "extra", "wire", "device"])
def test_single_remote_pad_requires_independent_explicit_supply(api, side, bad):
    lines, local, remote = supplied_tree()
    _, wires, pads, ports, _ = (local, remote)[side]
    if bad == "label":
        ports.label_count = 1
    elif bad == "hidden":
        ports.supplies.clear()
    elif bad == "floating":
        ports.clear()
        ports.add((100, 100))
        ports.supplies = set(ports)
    elif bad == "pin":
        pads[next(iter(pads))] = next(iter(ports))
    elif bad == "extra":
        ports.add((3, 3))
    elif bad == "wire":
        wires[-1] = wires[0]
    else:
        pads[("D0" if side else "J", "2")] = pads.pop(next(iter(pads)))
    with pytest.raises(ValueError):
        api._supply_graph(lines, local, remote)


def test_matching_label_or_position_does_not_link_distinct_nets(api):
    lines, local, remote = supplied_tree()
    with pytest.raises(ValueError, match="different supply branches"):
        api._supply_graph(lines, local, ("other", *remote[1:]))
