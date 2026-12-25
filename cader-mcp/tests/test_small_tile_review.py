"""Synthetic, offline tests for small tile boundary evidence."""

from copy import deepcopy

import pytest

from cader_mcp.small_tile_review import ReviewHint, review


def _row(text, x, y=0, *, main=False, height=12, width=20, score=1.0):
    return {
        "box": [x, y, x + width, y + height],
        "kind": "tile_line" if main else "tile_line_orphan",
        "grayscale": [text, score],
        "review_only": True,
        "rotation": 0,
    }


def test_primary_acts_only_as_evidence_and_no_input_is_modified():
    rows = [_row("进线，", 0, main=True), _row("备用", 27, score=0.999)]
    prior = deepcopy(rows)
    assert review(rows) == [ReviewHint(1, 0, "punctuation_boundary")]
    assert rows == prior
    assert review([_row("进线，", 0, main=True), _row("备用", 27, main=True)]) == []


def test_same_band_only_and_multiple_peers_with_reordered_rows():
    rows = [
        _row("中段", 25),
        _row("其他", 24, 15),
        _row("右侧", 53),
        _row("左侧", 1, main=True),
    ]
    assert review(rows) == [
        ReviewHint(0, 3, "tight_phrase"),
        ReviewHint(0, 2, "near_phrase"),
        ReviewHint(2, 0, "near_phrase"),
    ]


@pytest.mark.parametrize("middle", ["3.", "１２、", "08", "+4.25", "K3", ""])
def test_complete_numeric_or_embedded_label_blocks_cross_boundary_join(middle):
    rows = [_row("左", 0, width=10), _row(middle, 10), _row("右", 31)]
    assert review(rows) == []


@pytest.mark.parametrize(
    ("left", "right", "x"),
    [("５．", "３", 24), ("15", ".42", 23), ("12", "34", 22), ("第7.", "9项", 21)],
)
def test_possible_decimal_and_split_integer_need_context_before_marker_protection(left, right, x):
    rows = [_row(left, 0), _row(right, x)]
    prior = deepcopy(rows)
    assert review(rows) == [
        ReviewHint(0, 1, "number_boundary"),
        ReviewHint(1, 0, "number_boundary"),
    ]
    assert rows == prior


def test_separate_numeric_columns_or_distinct_baselines_are_not_joined():
    assert not review([_row("4", 0), _row("36", 26)])
    assert not review([_row("4.", 0), _row("36", 20, 5)])
    assert not review([_row("第", 0), _row("章", 20, height=5)])
    assert not review([_row("甲，", 0), _row("乙", 30)])


def test_confidence_translation_and_order_do_not_change_the_flagged_boundaries():
    low = [_row("回路，", 0, score=0.2), _row("支线", 27, main=True, score=0.0)]
    high = [_row("支线", 127, 99, main=True), _row("回路，", 100, 99)]
    assert review(low) == [ReviewHint(0, 1, "punctuation_boundary")]
    assert review(high) == [ReviewHint(1, 0, "punctuation_boundary")]


def test_context_needed_even_if_ocr_is_confident_and_fragment_is_plausible():
    piece = _row("回路，", 0)
    assert review([piece]) == []
    assert review([piece, _row("支线", 27, main=True)]) == [
        ReviewHint(0, 1, "punctuation_boundary")
    ]


def test_repeated_numeric_column_supplies_a_peer_without_accepting_a_substitution():
    rows = [
        _row("1.", 5, 0, main=True),
        _row("Ａ．", 6, 20),
        _row("3.电源", 5, 40),
        _row("B.", 50, 60),
        _row("4.电源", 50, 80),
    ]
    assert review(rows) == [ReviewHint(1, 0, "marker_class"), ReviewHint(2, 0, "joined_marker")]


def test_empty_input_and_bounded_batch():
    assert review([]) == []
    rows = [_row("AB", i * 2, width=2) for i in range(500)]
    assert review(rows) == []
    with pytest.raises(ValueError):
        review(rows + [_row("AB", 1000)])


@pytest.mark.parametrize(
    "bad",
    [
        {"review_only": 1},
        {"kind": "geometry"},
        {"rotation": 90},
        {"rotation": False},
        {"box": [-1, 0, 5, 5]},
        {"box": [0, 0, 0, 5]},
        {"box": [0, 0, 7, 2049]},
        {"box": [0, 0, 7, True]},
        {"grayscale": ["字", float("nan")]},
        {"grayscale": ["字", 2]},
        {"grayscale": ["字", True]},
        {"grayscale": ["字" * 2049, 0.9]},
        {"grayscale": [None, 0.9]},
    ],
)
def test_malformed_observations_are_rejected(bad):
    with pytest.raises(ValueError):
        review([_row("形", 0) | bad])


def test_positive_area_overlap_rejected_even_for_primaries():
    with pytest.raises(ValueError, match="overlapping"):
        review([_row("A", 0, main=True), _row("B", 19, main=True)])
