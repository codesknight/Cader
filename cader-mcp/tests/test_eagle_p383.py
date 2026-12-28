"""Corpus-free controls for the P3.83 replay and the two CAM supply editions."""

import importlib
import re
from itertools import combinations, product
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_p383")


def test_freeze(api):
    assert len(api.P383) == 23 and len(api.ROOTS) == 12
    assert {key.split("/")[0] for key in api.P383} == {k.split("/")[1] for k in api.ROOTS}
    assert {k.split("/")[1] for k in api.P383 if k.startswith("Project-")} == set(
        api.SUBDIRECTORIES
    )
    assert all(re.fullmatch("[a-f0-9]{40}", v) for v in api.ROOTS.values())
    assert all(
        len(v) == 2 and all(re.fullmatch("[a-f0-9]{64}", h) for h in v) for v in api.P383.values()
    )
    assert api.P383.keys().isdisjoint(api.blind.P378)
    assert api.DUPLICATES == {api.CAM12: api.CAM11} and api.P383[api.CAM12] != api.P383[api.CAM11]
    assert set(api.FIRST) == {"predictions", "results", "audit", "fanout"}


def test_seal(api, monkeypatch, tmp_path):
    monkeypatch.setitem(api.FIRST, "fanout", api.sha(b"a\nb"))
    f = tmp_path / "fanout.json"
    f.write_bytes(b"a\r\nb")
    api._verify(tmp_path, "fanout")
    f.write_bytes(b"a\nb\n")
    with pytest.raises(ValueError, match="first round"):
        api._verify(tmp_path, "fanout")


def test_same_damage_disjoint_outcomes(api):
    trials = [
        {"digest": str(i), "baseline": a, "status": b}
        for i, (a, b) in enumerate(product(["refused", "recovered"], repeat=2))
    ]
    rows = {"A": {"admitted": True, "trials": trials}}
    assert api.outcomes(rows) == {
        "neither": 1,
        "both": 1,
        "baseline_only": 1,
        "experiments_only": 1,
    }
    with pytest.raises(ValueError):
        api.outcomes({**rows, "B": rows["A"]})
    rows["A"]["admitted"] = False
    with pytest.raises(ValueError):
        api.outcomes(rows)
    rows["A"]["admitted"] = True
    trials[0]["baseline"] = "unknown"
    with pytest.raises(ValueError):
        api.outcomes(rows)


def controls():
    groups = [{"A"}, {"B"}, {"C", "D"}, {"E"}]
    restored = {}
    for mask in range(16):
        active = [g for i, g in enumerate(groups) if mask & (1 << i)]
        restored[mask] = {
            tuple(sorted(pair)) for a, b in combinations(active, 2) for pair in product(a, b)
        }
    return restored, dict.fromkeys("ABCDE", "N")


def test_cross_partition_requires_exact_board_membership(api):
    restored, pads = controls()
    assert api.partitions(restored, pads) == [{"A"}, {"B"}, {"C", "D"}, {"E"}]
    for change in ({"A": "S"}, {"S": "N"}):
        with pytest.raises(ValueError):
            api.partitions(restored, pads | change)
    pads.pop("C")
    with pytest.raises(ValueError):
        api.partitions(restored, pads)


@pytest.mark.parametrize("mask", range(16))
def test_even_one_bad_partial_state_blocks_attribution(api, mask):
    restored, pads = controls()
    restored[mask].add(("C", "D"))
    with pytest.raises(ValueError):
        api.partitions(restored, pads)
    del restored[mask]
    with pytest.raises(ValueError):
        api.partitions(restored, pads)


def test_edition_pins(api):
    flags = importlib.import_module("eagle_net_flags")
    assert flags.key_for("026") is None and flags.key_for(30) is None
    assert [flags.EXAMPLES[flags.key_for(i)] for i in (26, 27)] == [api.CAM11, api.CAM12]
    assert len(set(flags.CAM_PDF.values())) == 2
    assert flags.DAMAGE[api.CAM11] != flags.DAMAGE[api.CAM12]
    assert flags.TITLES["p383-26"] != flags.TITLES["p383-27"]


def test_landscape_fit_does_not_repair_wrong_pairing(api):
    fit = importlib.import_module("eagle_published")._fit
    lines = [[(0, 0), (4, 0)], [(4, 5), (0, 5)]]
    physical = [[(0, 0), (12.2, 0)], [(12.2, 15.25), (0, 15.25)]]
    _, scale, error = fit(lines, physical[::-1], quantized=True)
    assert scale == pytest.approx(3.05) and error < 1e-7
    physical[0][1], physical[1][1] = physical[1][1], physical[0][1]
    with pytest.raises(ValueError, match="ambiguous wire"):
        fit(lines, physical, quantized=True)


def test_kerning_is_directional_and_font_specific(api):
    flags = importlib.import_module("eagle_net_flags")
    item = flags.Flag("ME", (0, 0), "R0")
    glyph = {
        "text": "M",
        "x0": 3.81,
        "x1": 6,
        "y0": -2,
        "y1": 2,
        "fontname": "CIDFont+F1",
        "matrix": (0.75, 0, 0, 0.75, 3.81, -1.905),
    }
    other = {
        **glyph,
        "text": "E",
        "x0": 5.81784,
        "x1": 8,
        "matrix": (0.75, 0, 0, 0.75, 5.81784, -1.905),
    }

    def check(second):
        return flags._glyphs(item, [glyph, second], (0, 0), 3, 10, set(), landscape=True)

    assert check(other) == "ME"
    for change in (
        {"fontname": "Arial"},
        {"text": "X"},
        {"x0": 5.821},
        {"matrix": (0.75, 0, 0, 0.75, 6, 0)},
    ):
        with pytest.raises(ValueError):
            check(other | change)


def test_spacing_checks_all_annotation_rectangles(api):
    from collections import Counter

    def records():
        return {
            key: (
                None,
                Counter(
                    [("VCC-VIO", 50, 0, 10, 12), ("VCCIO", 42, 12, 70, 0), ("VCCIO", 12, 12, 0, 42)]
                ),
            )
            for key in ("before", "undo", "fixed", "clean")
        }

    assert api.supply_spacing(records()) == {
        "width_pt": 8,
        "height_pt": 12,
        "affected_prints": 4,
        "review_only": True,
    }
    for rect in [(50, 12, 70, 0), (43, 12, 70, 0), (42, 11, 70, 0), (float("nan"), 12, 70, 0)]:
        data = records()
        notes = data["clean"][1]
        notes["VCCIO", *rect] += 1
        with pytest.raises(ValueError):
            api.supply_spacing(data)
        del notes["VCCIO", 42, 12, 70, 0]
        with pytest.raises(ValueError):
            api.supply_spacing(data)
    data = records()
    del data["fixed"]
    with pytest.raises(ValueError):
        api.supply_spacing(data)
