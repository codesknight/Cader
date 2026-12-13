import hashlib

import pytest

from cader_mcp.source_circle_observations import source_circle_observations
from cader_mcp.source_geometry_fidelity import geometry_fidelity

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def density(circles, size=128, width=1, lead=False):
    scale = 8
    image = np.full((size * scale, size * scale), 255, np.uint8)
    for x, y, radius in circles:
        cv2.circle(
            image,
            (round(x * scale), round(y * scale)),
            round(radius * scale),
            0,
            round(width * scale),
        )
    if lead:
        cv2.line(image, (60 * scale, 60 * scale), (120 * scale, 60 * scale), 0, scale)
    return 1 - cv2.resize(image, (size, size), interpolation=cv2.INTER_AREA).astype(float) / 255


def nearest(report, x, y, radius):
    return min(
        report["candidates"],
        key=lambda c: (
            (c["center"][0] - x) ** 2 + (c["center"][1] - y) ** 2 + (c["radius"] - radius) ** 2
        ),
    )


def test_fractional_circle_preserves_original_frame_and_grayscale_width():
    pixels = density([(60.25, 70.75, 19.5)])
    before = pixels.copy()
    result = source_circle_observations(pixels, 100, 200)
    circle = nearest(result, 160.25, 270.75, 19.5)
    assert circle["center"] == pytest.approx([160.25, 270.75], abs=0.65)
    assert circle["radius"] == pytest.approx(19.5, abs=0.65)
    assert 0.6 < circle["effective_ink_width"] < 1.6
    assert circle["support_fraction"] > 0.95
    assert circle["extent_inside_bounds"] is True
    assert result["not_source_approval"] is True
    assert np.array_equal(pixels, before)


def test_overlapping_circles_and_crossings_are_not_a_preselected_component_plan():
    expected = [(60, 45, 20), (45, 60, 20), (75, 60, 20), (60, 75, 20)]
    result = source_circle_observations(density(expected, lead=True), 0, 0)
    for x, y, radius in expected:
        circle = nearest(result, x, y, radius)
        assert circle["center"] == pytest.approx([x, y], abs=0.8)
        assert circle["radius"] == pytest.approx(radius, abs=0.8)
    assert "unclassified" in result["meaning"]
    assert "No chosen plan" in result["meaning"]
    assert "semantics" not in result


def test_partial_circle_extent_is_not_shifted_inside_query():
    result = source_circle_observations(density([(18.5, 60, 20)]), 100, 200)
    circle = nearest(result, 118.5, 260, 20)
    assert circle["center"] == pytest.approx([118.5, 260], abs=0.8)
    assert circle["center"][0] - circle["radius"] < 100
    assert circle["extent_inside_bounds"] is False


def test_radial_width_uses_measured_ink_instead_of_a_constant_default():
    thin = nearest(source_circle_observations(density([(60, 60, 22)], width=1), 0, 0), 60, 60, 22)
    thick = nearest(source_circle_observations(density([(60, 60, 22)], width=2), 0, 0), 60, 60, 22)
    assert thick["effective_ink_width"] > thin["effective_ink_width"] * 1.5


def test_blank_lines_and_incomplete_arc_do_not_invent_full_circles():
    blank = np.zeros((128, 128), dtype=float)
    assert source_circle_observations(blank, 0, 0)["candidates"] == []
    grid = blank.copy()
    grid[::12] = 1
    grid[:, ::12] = 1
    assert source_circle_observations(grid, 0, 0)["candidates"] == []
    arc = np.zeros((128, 128), np.uint8)
    cv2.ellipse(arc, (60, 60), (22, 22), 0, 0, 220, 255, 1)
    assert source_circle_observations(arc.astype(float) / 255, 0, 0)["candidates"] == []


def test_detection_work_is_bounded_and_truncation_stays_explicit(monkeypatch):
    monkeypatch.setattr(
        cv2, "HoughCircles", lambda *_a, **_k: np.array([[[60, 60, 22]] * 70], dtype=float)
    )
    result = source_circle_observations(density([(60, 60, 22)]), 0, 0)
    assert result["detected_count"] == 70
    assert result["evaluated_count"] == 64
    assert result["truncated"] is True
    assert len(result["candidates"]) == result["measured_count"] == 1


@pytest.mark.parametrize("inverted", [False, True])
def test_real_observation_worker_keeps_hash_and_never_approves_geometry(tmp_path, inverted):
    image = np.rint(255 * (1 - density([(60, 60, 22)]))).astype(np.uint8)
    if inverted:
        image = 255 - image
    path = tmp_path / "source.png"
    cv2.imwrite(str(path), image)
    before = path.read_bytes()
    request = {
        "source": {"sha256": hashlib.sha256(before).hexdigest(), "width": 128, "height": 128},
        "bounds": [0, 0, 128, 128],
        "items": [],
        "outside": [],
        "ports": [],
        "observations_only": True,
    }
    report = geometry_fidelity(path, request)
    assert report["source_circle_observations"]["candidates"]
    assert report["geometry_supported"] is False
    assert report["quality_accepted"] is False
    assert report["semantics"] == "not_verified"
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "pixels", [np.zeros((0, 1)), np.zeros((513, 1)), np.full((20, 20), np.nan)]
)
def test_invalid_or_unbounded_density_is_refused(pixels):
    with pytest.raises(ValueError, match="SOURCE_CIRCLE_OBSERVATION_INPUT_INVALID"):
        source_circle_observations(pixels, 0, 0)
