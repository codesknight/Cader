"""Triplet fixtures for distinct image regions. No OCR, network or CAD."""

from copy import deepcopy
from itertools import permutations

import pytest

from cader_mcp import small_notes_triplet as triplet

PEER = "电压测量表"
TARGET = "电压测童表"
BAR = "川" + PEER


def _row(text, y, q=0.98):
    return dict(
        kind="callout",
        review_only=True,
        interval=[0, y, 85, y + 16],
        frame=[0, 0, 200, 500],
        box=[0, y, 85, y + 16],
        deskew=1.5,
        grayscale=[text, q],
        binary=[text, 0.72],
    )


def _rows():
    return [_row(TARGET, 0), _row(PEER, 30), _row(BAR, 60, 0.82)]


def test_all_numeric_forms_and_non_han_symbols_are_excluded():
    for c in [*triplet._NUMERIC, "\u4dc0", "\u4dff", "\U00020000"]:
        assert not triplet._plain(_row("电压测" + c + "表", 0))
    for c in ["\u3400", "\u4dbf", "\u9fff"]:
        assert triplet._plain(_row("电压测" + c + "表", 0))


@pytest.mark.parametrize("order", list(permutations(range(3))))
def test_compares_all_links_without_using_positions_as_labels(order, monkeypatch):
    rows = [_rows()[i] for i in order]
    target, literal, bar = (order.index(i) for i in range(3))
    before = deepcopy(rows)
    probes = []

    def image(index, count, require_bar):
        assert count == 5 and require_bar is (index == bar)
        return (index,)

    def linked(left, right):
        probes.append({left[0], right[0]})
        return True

    monkeypatch.setattr(triplet, "_tile", image)
    monkeypatch.setattr(triplet, "_linked", linked)
    expected = [dict(index=target, at=3, literal=literal, bar=bar)]
    assert triplet.compare(rows, range(3), {bar: literal}) == expected
    assert probes == [{target, literal}, {target, bar}, {literal, bar}]
    assert rows == before


@pytest.mark.parametrize(
    "fault",
    [
        "identifier",
        "number",
        "numeric_han",
        "financial",
        "two",
        "same",
        "long",
        "weak",
        "misread",
        "box",
        "interval",
        "angle",
        "paragraph",
        "writable",
        "competition",
        "duplicate",
        "ambiguous",
        "no_bar",
        "two_only",
        "overflow",
    ],
)
def test_rejects_ambiguous_labels_before_touching_pixels(fault):
    rows = _rows()
    edges = {2: 1}
    substitutions = dict(
        identifier="电压测A表",
        number="电压测2表",
        numeric_han="电压测两表",
        financial="电压测佰表",
        two="电流测童表",
        same=PEER,
        long=TARGET + "盘",
    )
    if fault in substitutions:
        rows[0]["grayscale"][0] = substitutions[fault]
    if fault == "weak":
        rows[1]["grayscale"][1] = 0.9499
    if fault == "misread":
        rows[2]["grayscale"][0] = "川" + TARGET
    if fault in ("box", "interval"):
        rows[0][fault] = rows[1][fault]
    if fault == "angle":
        rows[0]["deskew"] += 2.01
    if fault == "paragraph":
        rows[0]["kind"] = "paragraph"
    if fault == "writable":
        rows[2]["review_only"] = False
    if fault == "competition":
        rows.append(_row("电流测量表", 90))
    if fault == "duplicate":
        rows.append(_row(BAR, 90, 0.82))
        edges[3] = 1
    if fault == "ambiguous":
        rows.extend([_row("电压测同表", 90), _row("川电压测同表", 120)])
        edges[4] = 3
    if fault == "no_bar":
        edges.clear()
    if fault == "two_only":
        rows.pop()
    if fault == "overflow":
        rows.extend(_row(TARGET, n) for n in range(100, 340, 30))
    assert triplet.compare(rows, [], edges) == []


@pytest.mark.parametrize("fault", ["missing", "blank", "first", "middle", "bar", "none"])
def test_every_crop_is_required_and_every_cell_must_agree(fault):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    # Deliberately irregular high-contrast texture, with a stable full-height left edge.
    rng = np.random.default_rng(142)
    pattern = np.where(rng.random((14, 70)) > 0.38, 240, 0)
    pattern[:, [0, -1]] = 240
    crops = [np.zeros((25, 92), dtype=np.uint8) for _ in range(3)]
    for crop in crops:
        crop[5:19, 15:85] = pattern
    if fault != "missing":
        crops[2][2:-2, 5:7] = 255
    if fault == "blank":
        crops[0][:] = 0
    if fault in ("first", "middle", "bar"):
        crop = crops[dict(first=0, middle=1, bar=2)[fault]]
        crop[5:19, 57:71] = 240 - pattern[:, 42:56]
    hints = triplet.compare(_rows(), crops, {2: 1})
    assert bool(hints) is (fault == "none")


def test_uniform_inner_templates_cannot_support_each_other():
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    cell = np.zeros((20, 20), dtype=np.uint8)
    cell[2:-2, 2:-2] = 255
    assert cell.std() > 18 and triplet._similarity(cell, 255 - cell) == 0


@pytest.mark.parametrize("level", range(3))
@pytest.mark.parametrize("slot", [0, 2, 5])
def test_one_bad_scale_or_cell_is_a_veto(monkeypatch, level, slot):
    first = (70, 14, [[1.0] * 6 for _ in range(3)])
    second = deepcopy(first)
    monkeypatch.setattr(triplet, "_similarity", min)
    assert triplet._linked(first, second)
    second[2][level][slot] = 0.64 if slot == 0 else 0.54
    assert not triplet._linked(first, second)
