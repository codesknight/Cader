"""Synthetic package and exact layer controls. No archived drawings."""

import importlib
from decimal import Decimal as D
from pathlib import Path
from xml.etree import ElementTree as et

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_multi_lands")


def pt(x, y=0):
    return D(x), D(y)


def edge(side, x, y, r=".1"):
    return (side, pt(x)), (side, pt(y)), et.Element("wire"), None, D(r)


@pytest.mark.parametrize(
    "case",
    [
        "aliased_position",
        "same_count_swap",
        "double_key",
        "marker",
        "occupied_supply",
        "two_points",
        None,
    ],
)
def test_logical_pin_needs_its_exact_triple(api, case):
    lines = [(pt(k), pt(k + 1)) for k in range(4)]
    ports = api.sheet.NetEntries()
    ports.add(pt(0))
    ports.supplies.add(pt(0))
    marks = {pt(j) for j in range(1, 4)}
    placed = {(k, 0, 0): pt(k) for k in range(1, 5)}
    physical = {k: ["A", "B", "C"] for k in placed}
    keys = {(k, name): pt(k) for k in range(1, 5) for name in "ABC"}
    if case == "aliased_position":
        placed[1, 0, 1] = pt(1)
    elif case == "same_count_swap":
        keys[1, "B"], keys[4, "B"] = pt(4), pt(1)
    elif case == "double_key":
        physical[1, 0, 0] = ["A", "B", "B"]
    elif case == "marker":
        marks.remove(pt(1))
        marks.add(pt(4))
    elif case == "occupied_supply":
        ports.supplies.clear()
    elif case == "two_points":
        lines[1] = pt(5), pt(6)
    args = ("s", range(4), keys, ports, marks), lines, placed, physical
    if case is None:
        assert {frozenset(x) for x in api._bundles(*args)} == {
            frozenset((i, p) for p in "ABC") for i in range(1, 5)
        }
    else:
        with pytest.raises(ValueError):
            api._bundles(*args)


def footprint():
    hole = {"name": "H", "x": "0", "y": "0", "drill": "4", "diameter": "6"}
    pad = {
        "name": "T",
        "layer": "1",
        "x": "1",
        "y": "0",
        "dx": "10",
        "dy": "8",
        "roundness": "60",
        "cream": "no",
    }
    return [("pad", hole), ("smd", pad), ("smd", {**pad, "name": "B", "layer": "16"})]


@pytest.mark.parametrize(
    ("n", "field", "value"),
    [
        (0, "x", "1"),
        (0, "drill", "2"),
        (0, "diameter", "4"),
        (1, "roundness", "0"),
        (1, "y", "1"),
        (1, "rot", "R90"),
        (1, "dx", "12"),
        (2, "layer", "1"),
        (2, "x", "-1"),
        (2, "cream", "yes"),
    ],
)
def test_no_silent_package_coalescing(api, n, field, value):
    parts = footprint()
    assert api._footprint(parts) == D(2)
    parts[n][1][field] = value
    with pytest.raises(ValueError):
        api._footprint(parts)


def test_oblique_nonzero_offsets_need_strict_radial_exclusion(api):
    item = et.Element("element", x="5", y="2", rot="R67")
    face = et.Element("smd", layer="1", x="1", y="0")
    center = et.Element("pad", x="0", y="0")
    vertices = {("1", pt(5, 2)), ("16", pt(5, 2)), ("1", pt("6.000000001", 2)), ("16", pt(6, 2))}
    assert api._hits(item, face, vertices) == set()
    assert api._hits(item, center, vertices) == {("1", pt(5, 2)), ("16", pt(5, 2))}
    # Equal radius is inconclusive, even if the direction looks different.
    with pytest.raises(ValueError, match="unresolved"):
        api._hits(item, face, vertices | {("1", pt(5, 3))})


def test_mirror_and_layer_are_both_required(api):
    item = et.Element("element", x="5", y="2", rot="MR90")
    face = et.Element("smd", layer="1", x="3", y="1")
    vertices = {("1", pt(6, 5)), ("16", pt(6, 5)), ("16", pt(4, 5))}
    assert api._hits(item, face, vertices) == {("16", pt(6, 5))}
    item.set("rot", "R37")
    with pytest.raises(ValueError):
        api._hits(item, face, vertices)


def test_no_path_through_same_pad_on_opposite_faces(api):
    rows = [edge("1", 0, 1), edge("16", 0, -1)]
    hits = {("1", pt(0)): "H", ("16", pt(0)): "H", ("1", pt(1)): "T", ("16", pt(-1)): "B"}
    pairs, sizes = api._paths(rows, hits, {"H", "T", "B"})
    assert pairs == {("H", "T"), ("B", "H")} and sizes == [2, 2]
    assert ("B", "T") not in pairs


@pytest.mark.parametrize("fault", ["cycle", "alias", "island", "foreign"])
def test_tree_components_reject_incomplete_ownership(api, fault):
    rows = [edge("1", 0, 1), edge("1", 1, 2)]
    hits = {("1", pt(0)): "A", ("1", pt(2)): "B"}
    if fault == "cycle":
        rows.append(edge("1", 2, 0))
    elif fault == "alias":
        hits["1", pt(1)] = "A"
    elif fault == "island":
        rows.append(edge("16", 1, 2))
    else:
        hits["1", pt(2)] = "X"
    with pytest.raises(ValueError):
        api._paths(rows, hits, {"A", "B"})


def test_within_pin_pairs_must_be_direct_and_distinct(api):
    rows = []
    hits = {}
    pairs = set()
    groups = []
    for k in range(4):
        groups.append({(k, tag) for tag in "HTB"})
        for tag, layer in (("T", "1"), ("B", "16")):
            hits[layer, pt(k * 3)] = (k, "H")
            rows.append(edge(layer, k * 3, k * 3 + 1))
            if k < 2:
                hits[layer, pt(k * 3 + 1)] = (k, tag)
                pairs.add(tuple(sorted(((k, "H"), (k, tag)))))
    assert api._within(groups, hits, pairs, rows) == (12, 4)
    with pytest.raises(ValueError):
        api._within(groups, hits, pairs, rows[1:])
    pairs.pop()
    pairs.add(((0, "B"), (0, "T")))
    with pytest.raises(ValueError):
        api._within(groups, hits, pairs, rows)


def test_center_strokes_are_distinct_from_continuation(api):
    base = [edge("1", 0, 1), edge("16", 0, 1)]
    drills = {pt(0): D(3)}
    hits = {("1", pt(1)), ("16", pt(1))}
    assert api._inside(base, drills, hits) == (2, 0)
    mirrored = [*base, edge("16", -1, 0)]
    assert api._inside(mirrored, drills, hits) == (3, 0)
    expanded = [*mirrored, edge("1", 2, 1)]
    assert api._inside(expanded, drills, hits) == (3, 1)
    assert api._inside([*expanded, edge("1", 0, 6)], drills, hits) == (3, 1)
    with pytest.raises(ValueError):
        api._inside([*expanded, edge("1", 2, 6)], drills, hits)
    with pytest.raises(ValueError):
        api._inside(expanded, drills, hits | {("16", pt(-1))})
    with pytest.raises(ValueError):
        api._inside(expanded, drills, hits | {("1", pt(2))})
    with pytest.raises(ValueError):
        api._inside(expanded, drills, set())
    with pytest.raises(ValueError, match="overlapping drill"):
        api._inside(expanded, {**drills, pt(5): D(2)}, hits)


@pytest.mark.parametrize(
    "other",
    [
        edge("16", 0, 2),
        edge("1", 0, 2),
        edge("1", 2, 3),
        edge("16", 1, 3),
        edge("1", 1, "0.5"),
    ],
)
def test_wrong_direction_and_detached_strokes(api, other):
    base = [edge("1", 0, 1), edge("16", 0, 1), edge("16", 0, -1)]
    with pytest.raises(ValueError):
        api._inside([*base, other], {pt(0): D(4)}, {("1", pt(1)), ("16", pt(1))})


@pytest.mark.parametrize("r", ["1", "1.09", "1.1"])
def test_drill_inclusion_uses_full_trace_width_and_strict_boundary(api, r):
    with pytest.raises(ValueError):
        api._inside([edge("1", 0, 1), edge("16", 0, 1)], {pt(0): D(r)}, set())


@pytest.mark.parametrize(
    "source", [None, b"", b"<!ENTITY name>", b"<local-name>", b"large" * (2**19)]
)
def test_public_refusal_does_not_echo_inputs(api, source):
    with pytest.raises(ValueError, match="^unverified multiple-land review$"):
        api.inspect(source, b"board")
