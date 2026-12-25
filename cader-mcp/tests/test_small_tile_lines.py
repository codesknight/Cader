"""Synthetic horizontal tiles only. No OCR weights, credentials or local project data."""

import importlib
from itertools import combinations

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
lines = importlib.import_module("cader_mcp.small_tile_lines")


def canvas(*boxes, width=160):
    gray = np.full((90, width), 255, dtype=np.uint8)
    for x, y, right, bottom in boxes:
        gray[y:bottom, x:right] = 55
    return gray


def reader(words, calls):
    def read(batch):
        assert 0 < len(batch) <= 3
        result = []
        for view in batch:
            assert view.ndim == 2 and view.dtype == np.uint8
            # Cubic interpolation can tint the inner edge of the white padding.
            assert view[:3].min() >= 250 and view.min() < 155
            w = view.shape[1] // 3 - 4
            calls.append(w)
            result.append([words[w], 0.95])
        return result

    return read


def test_decimal_controls_are_not_replaced_by_overlapping_fragments():
    gray = canvas((15, 14, 27, 27), (32, 14, 51, 27))
    clean = gray.copy()
    calls = []
    rows = lines.detect(gray, reader=reader({12: "12.", 19: "050", 36: "12.050"}, calls))
    assert np.array_equal(gray, clean)
    assert sorted(calls) == [12, 19, 36]
    assert rows == [
        dict(
            box=[15, 14, 51, 27],
            rotation=0,
            kind="tile_line",
            review_only=True,
            grayscale=["12.050", 0.95],
        )
    ]


def test_prefix_and_body_remain_distinct():
    gray = canvas((11, 12, 18, 24), (22, 11, 46, 25))
    rows = lines.detect(gray, reader=reader({7: "1.", 24: "电流", 35: "1.电流"}, []))
    assert len(rows) == 2
    assert {tuple(e["box"]): e["grayscale"][0] for e in rows} == {
        (11, 12, 18, 24): "1.",
        (22, 11, 46, 25): "电流",
    }


def test_new_mixed_script_patches_are_read_not_sliced_from_parent():
    gray = canvas((10, 12, 21, 27), (22, 14, 28, 26))
    calls = []
    rows = lines.detect(gray, reader=reader({18: "相7", 11: "端", 6: "4"}, calls))
    assert sorted(calls) == [6, 11, 18]
    assert [e["grayscale"][0] for e in rows] == ["端", "4"]
    assert [e["box"] for e in rows] == [[10, 12, 21, 27], [22, 14, 28, 26]]
    assert all(e["review_only"] for e in rows)


def test_long_merged_row_restores_independent_fragments_and_respects_limit():
    boxes = [(x, 20, x + 10, 34) for x in range(20, 1044, 16)]
    gray = canvas(*boxes, width=1080)
    gray[62:64, 5:1050] = 0
    for limit in (7, 100):
        calls = []
        rows = lines.detect(gray, limit=limit, reader=reader({10: "测"}, calls))
        assert len(rows) == len(calls) == min(limit, len(boxes))
        assert all(e["kind"] == "tile_line_orphan" and e["review_only"] for e in rows)
        assert [tuple(e["box"]) for e in rows] == boxes[:limit]
        assert not any(lines._overlap(a["box"], b["box"]) for a, b in combinations(rows, 2))


def test_partial_children_and_conflicting_extras_never_displace_primary():
    parent = (18, 10, 45, 23)
    child = (20, 10, 30, 23)
    overlap = (10, 12, 21, 24)
    left = (8, 10, 18, 22)
    right = (45, 11, 56, 23)
    fine = [left, overlap, child, right, left]
    ink = np.ones((32, 72), dtype=np.uint8)
    cache = {b: ("电压", 0.9) for b in [parent, *fine]}
    for order in (fine, fine[::-1]):
        chosen, extra = lines._combine(ink, [parent], order, cache, 100)
        assert chosen == [parent] and set(extra) == {left, right} and len(extra) == 2
        assert lines._combine(ink, [parent], order, cache, 1) == ([parent], [])


def test_noise_and_blank_do_not_start_recognition():
    def fail(_):
        pytest.fail("unexpected reader")

    noise = canvas((2, 44, 150, 46))
    assert lines.detect(noise, reader=fail) == []
    assert lines.detect(canvas(), reader=fail) == []
    noise[::2, ::2] = 0
    assert lines.detect(noise, reader=fail) == []


@pytest.mark.parametrize("limit", [0, -1, True, 501, 2.0])
def test_window_limit(limit):
    with pytest.raises(ValueError):
        lines.detect(canvas(), limit=limit)


@pytest.mark.parametrize(
    "gray",
    [
        None,
        np.zeros((0, 5), np.uint8),
        np.zeros((3, 4, 3), np.uint8),
        np.zeros((2049, 8), np.uint8),
        np.zeros((3, 3)),
    ],
)
def test_bad_input(gray):
    with pytest.raises(ValueError):
        lines.detect(gray)


@pytest.mark.parametrize(
    "result", [[], [["x", float("nan")]], [["x", 1.1]], [[3, 0.5]], [["x", True]]]
)
def test_bad_recognition_output_is_rejected(result):
    with pytest.raises(ValueError):
        lines.detect(canvas((5, 5, 14, 16)), reader=lambda batch: result)
