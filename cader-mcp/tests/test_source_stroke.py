import copy

import pytest

from cader_mcp.source_stroke import estimate_stroke_width

np = pytest.importorskip("numpy")


def test_antialias_ink_mass_is_not_binary_distance_width():
    image = np.full((40, 60), 255, dtype=np.uint8)
    image[20, 8:52] = 17
    image[21, 8:52] = 117
    points = [[10, 20], [50, 20]]
    before = copy.deepcopy(points)
    report = estimate_stroke_width(image, points, 0.91)
    assert report["status"] == "clear"
    assert report["proposed_width"] == pytest.approx((238 + 138) / 255, abs=1e-5)
    assert points == before
    assert not report["quality_accepted"]


def test_retracing_the_same_native_edge_does_not_bias_width():
    image = np.full((40, 60), 255, dtype=np.uint8)
    image[20, 8:52] = 0
    a = estimate_stroke_width(image, [[10, 20], [50, 20]], 1)
    b = estimate_stroke_width(image, [[10, 20], [50, 20], [10, 20]], 1)
    assert a == b


@pytest.mark.parametrize("case", ["blank", "weak", "crowded", "boundary", "short"])
def test_missing_or_ambiguous_width_never_authorizes_a_proposal(case):
    image = np.full((40, 60), 255, dtype=np.uint8)
    points = [[10, 20], [50, 20]]
    if case == "weak":
        image[20, 8:52] = 180
    elif case == "crowded":
        image[18, 8:52] = 0
        image[22, 8:52] = 0
    elif case == "boundary":
        image[0, 8:52] = 0
        points = [[10, 0], [50, 0]]
    elif case == "short":
        image[20, 8:52] = 0
        points = [[10, 20], [11, 20]]
    report = estimate_stroke_width(image, points, 1)
    assert report["status"] == "uncertain"
    assert report["proposed_width"] is None


@pytest.mark.parametrize("width", [float("nan"), float("inf"), -1, 0])
def test_invalid_geometry_is_rejected(width):
    with pytest.raises(ValueError, match="STROKE_GEOMETRY_INVALID"):
        estimate_stroke_width(np.full((30, 30), 255), [[5, 5], [20, 5]], width)
