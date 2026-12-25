"""Synthetic masks only. An aligned match never authorizes an edit."""

import importlib

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
probe = importlib.import_module("cader_mcp.small_note_print")


def observation():
    return dict(
        kind="paragraph",
        review_only=True,
        box=[2, 1, 42, 17],
        polygon=[[2, 1], [42, 5], [41, 17], [2, 13]],
    )


def test_polygon_excludes_unrelated_corner_strokes_and_preserves_gray_source():
    gray = np.full((24, 60), 255, np.uint8)
    gray[1, 41] = 0
    gray[8, 12] = 223
    gray[8, 13] = 224
    before = gray.copy()
    mask = probe.reference(gray, observation())
    assert mask.shape == (16, 40) and mask.sum() == 1 and mask[7, 10] == 1
    assert np.array_equal(gray, before)


@pytest.mark.parametrize(
    "change",
    [
        dict(kind="steep_local"),
        dict(review_only=False),
        dict(box=[3, 1, 63, 17]),
        dict(box=[2, 1, 39, 17]),
        dict(polygon=[[2, 1], [42, 5], [12, 10], [41, 17]]),
        dict(polygon=[[2, 1], [42, 5], [41, 17], [2, float("nan")]]),
    ],
)
def test_unknown_windows_fail_closed(change):
    with pytest.raises(ValueError):
        probe.reference(np.zeros((24, 60), np.uint8), dict(observation(), **change))


def test_blank_and_greyscale_masks_cannot_score():
    for mask in [
        np.zeros((3, 3), np.uint8),
        np.full((10, 10), 255, np.uint8),
        np.zeros((5, 0), np.uint8),
        np.ones((240, 1201), np.uint8),
        np.ones((4, 4), float),
    ]:
        with pytest.raises(ValueError):
            probe.compare(mask, mask)
    with pytest.raises(ValueError):
        probe.reference(np.full((24, 60), 255, np.uint8), observation())


def test_pilot_outside_region_counts_even_when_source_is_contained():
    source = np.ones((1, 3), np.uint8)
    pilot = np.ones((1, 9), np.uint8)
    score = probe.compare(source, pilot, radius=2)
    assert score.offset == (0, 0) and not score.at_limit
    assert score.exact == 0.5 and score.tolerant == pytest.approx(8 / 12)
    assert probe.compare(source, source).exact == 1


@pytest.mark.parametrize("bad", [-1, True, 17, 1.2])
def test_bounded_translation(bad):
    tile = np.ones((6, 7), np.uint8)
    with pytest.raises(ValueError):
        probe.compare(tile, tile, radius=bad)


@pytest.mark.parametrize("seed", range(8))
def test_translation_and_tie_break_match_brute_force_with_unequal_bounds(seed):
    rng = np.random.default_rng(seed)
    ref = (rng.random((9, 17)) > 0.67).astype(np.uint8)
    mark = (rng.random((12 - seed, 12 + seed)) > 0.7).astype(np.uint8)
    ref[:2, :2] = 1
    mark[:2, :2] = 1
    x, y, w, h = cv2.boundingRect(ref)
    a, b, u, v = cv2.boundingRect(mark)

    def coords(z):
        return {(int(i), int(j)) for j, i in np.argwhere(z)}

    def grow(points):
        return {(i + dx, j + dy) for i, j in points for dx in range(-1, 2) for dy in range(-1, 2)}

    first = coords(ref)
    second = coords(mark)
    denom = len(first) + len(second)
    candidates = []
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            moved = {
                (i - a + x + (w - u) // 2 + dx, j - b + y + (h - v) // 2 + dy) for i, j in second
            }
            exact = 2 * len(first & moved) / denom
            soft = (len(first & grow(moved)) + len(grow(first) & moved)) / denom
            candidates.append((-exact, -soft, dx * dx + dy * dy, (dx, dy)))
    hard, soft, _, offset = min(candidates)
    assert probe.compare(ref, mark, radius=2) == probe.RegistrationScore(
        -hard, -soft, offset, max(map(abs, offset)) == 2
    )
