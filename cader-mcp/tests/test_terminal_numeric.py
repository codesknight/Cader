"""Reciprocal socket numbers with and without duplicate forward references."""

import importlib
from collections import Counter
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_numeric"), importlib.import_module("terminal_strip")


def example(*, duplicate=False, third=False, size=4):
    d = ezdxf.new()
    m = d.modelspace()
    own = {}
    objects = {}
    ports = []

    def add(entity, sheet, key):
        own[entity.dxf.handle] = sheet
        objects[key] = entity
        return entity.dxf.handle

    def text(sheet, key, x, y, value, angle=0):
        return add(m.add_text(value, height=1, rotation=angle).set_placement((x, y)), sheet, key)

    def board(name, strip, offset):
        def label(k, x, y, v, angle=0):
            return text(name, name + k, x + offset, y, v, angle)

        label("head", 0, 0, name)
        for j in range(2):
            label("alias" + str(j), -5, 18 + 7 * j, "A0/" + strip)
        for j in range(size):
            n = str(j)
            x = 6 + 4 * j
            y = 17.5 + 7 * (j % 2)
            add(m.add_circle((offset + x, 4), 1), name, name + "ring" + n)
            label("pin" + n, x + 0.5, -0.4, n, 90)
            label("return" + n, x + 0.5, y, str(j + 1))
            label("sign" + n, x - 0.25, y + 1.5, "+-"[j % 2])
            segments = [(5.8, 8.8)] + (
                [(11.2, 13), (15.5, y + 0.9)] if j > 1 else [(11.2, y + 0.9)]
            )
            for t, (a, b) in enumerate(segments):
                add(
                    m.add_line((offset + x, a), (offset + x, b)), name, name + "stroke" + n + str(t)
                )

    board("R-1", "X1", 0)
    if duplicate:
        board("R-2", "X2", 60)
    if third:
        board("R-3", "X2", 120)
    for i in range(2 if duplicate else 1):
        strip = "X" + str(i + 1)
        h = text(strip, "heading" + strip, 0, 50 + 40 * i, strip, 90)
        for j in range(size):
            terminal = str(j + 1)
            num = text(strip, "number" + strip + terminal, 2 + j * 2, 50 + 40 * i, terminal, 90)
            v = "R-1-" + str(j)
            tag = text(strip, "tag" + strip + terminal, 2 + j * 2, 42 + 40 * i, v, 90)
            ports.append(
                dict(
                    strip=strip,
                    terminal=terminal,
                    heading=h,
                    number=num,
                    sheet=strip,
                    annotation=dict(value=v, handle=tag),
                )
            )
    return d, ports, own, objects


def run(modules, data, other=()):
    numeric, strip = modules
    d, ports, own, _ = data
    return numeric.numeric_review(ports, own, *strip.primitives(d), other)


def test_numeric_socket_rows_are_read_only(modules):
    data = example()
    review = run(modules, data)
    assert not review["signoff_verified"] and not review["write_authorized"]
    assert not review["alternatives"]
    assert [t["state"] for t in review["claims"]] == ["reciprocal"] * 4
    assert [len(t["column"]["strokes"]) for t in review["claims"]] == [2, 2, 3, 3]
    assert [t["column"]["polarity"] for t in review["claims"]] == list("+-+-")
    assert all(len(t["returns"]) == 1 for t in review["claims"])


def test_missing_last_pair_is_not_a_shorter_valid_bank(modules):
    data = example(size=6)
    objects = data[-1]
    for j in ("4", "5"):
        objects["R-1ring" + j].dxf.invisible = 1
    result = run(modules, data)
    assert Counter(t["state"] for t in result["claims"]) == {"unverified": 2, "incomplete_bank": 4}


def test_reverse_lookup_is_independent_of_device_claims(modules):
    data = example(duplicate=True)
    result = run(modules, data)
    assert result["alternatives"] == [
        dict(strip="X2", forward_device="R-1", reverse_device="R-2", positions=4)
    ]
    assert Counter(t["state"] for t in result["claims"]) == {
        "contested_return": 4,
        "strip_conflict": 4,
    }
    assert not result["write_authorized"] and "edits" not in result
    for t in result["claims"]:
        assert t["competing"] and t["remote"][0] == "R-1"
        assert t["returns"][0]["device"] == ("R-2" if t["local"][0] == "X2" else "R-1")
    triple = run(modules, example(duplicate=True, third=True))
    assert not triple["alternatives"]
    assert sum(t["state"] == "multiple_returns" for t in triple["claims"]) == 4


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "gap",
        "polarity",
        "hidden",
        "wrong_sheet",
        "wrong_number",
        "duplicate",
        "misaligned",
        "stale",
        "both_aliases",
        "heading",
        "partial",
        "extra_reference",
        "source_change",
    ],
)
def test_corruption_vetoes_whole_strip_hypothesis(modules, change):
    data = example(duplicate=True)
    d, ports, own, objects = data
    other = ()
    if change == "missing":
        d.modelspace().delete_entity(objects["R-2stroke21"])
    elif change == "gap":
        objects["R-2stroke00"].dxf.end = (66, 8, 0)
    elif change == "polarity":
        objects["R-2sign0"].dxf.text = "-"
    elif change == "hidden":
        objects["R-2return0"].dxf.invisible = 1
    elif change == "wrong_sheet":
        own[objects["R-2ring1"].dxf.handle] = "other"
    elif change == "wrong_number":
        objects["R-2pin0"].dxf.text = "7"
    elif change == "duplicate":
        e = d.modelspace().add_text("2", height=1).set_placement((70.5, 24.5))
        own[e.dxf.handle] = "R-2"
    elif change == "misaligned":
        objects["R-2ring1"].dxf.center = (70.5, 4, 0)
    elif change == "stale":
        own[ports[-1]["heading"]] = "other"
    elif change == "both_aliases":
        other = ("A0",)
    elif change == "heading":
        objects["R-2head"].dxf.text = "R-1"
    elif change == "partial":
        ports[-1]["annotation"] = None
    elif change == "extra_reference":
        d.modelspace().add_text("R-2-3", height=1).set_placement((40, 10))
    else:
        objects["numberX24"].dxf.text = "5"
    result = run(modules, data, other)
    assert not result["alternatives"] and not result["write_authorized"]
    assert all(t["state"] != "reciprocal" for t in result["claims"])
