import copy
import hashlib

import pytest

from cader_mcp.source_geometry_fidelity import geometry_fidelity
from cader_mcp.source_geometry_observations import observe_geometry, source_axis_observations
from cader_mcp.source_geometry_support import geometry_support

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def fixture(tmp_path, inverted=False):
    image = np.full((180, 160), 255, np.uint8)
    image[50:53, 40:110] = 0
    image[80:120, 70:72] = 0
    if inverted:
        image = 255 - image
    path = tmp_path / "source.png"
    cv2.imwrite(str(path), image)
    request = {
        "source": {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "width": 160,
            "height": 180,
        },
        "bounds": [20, 30, 140, 140],
        "items": [],
        "outside": [],
        "ports": [],
        "observations_only": True,
    }
    return path, request


@pytest.mark.parametrize("inverted", [False, True])
def test_numeric_spans_keep_original_frame_and_do_not_approve_geometry(tmp_path, inverted):
    path, request = fixture(tmp_path, inverted)
    before = path.read_bytes()
    report = observe_geometry(path, request)
    measurements = report["source_observations"]
    assert measurements["coordinate_system"] == "original-source-pixels"
    assert measurements["not_source_approval"] is True
    assert not report["geometry_supported"]
    assert not report["quality_accepted"]
    assert report["semantics"] == "not_verified"
    horizontal = next(r for r in measurements["runs"] if r["axis"] == "horizontal")
    vertical = next(r for r in measurements["runs"] if r["axis"] == "vertical")
    assert horizontal == {
        "axis": "horizontal",
        "start": [40, 51],
        "end": [109, 51],
        "thickness": 3,
        "pixels": 210,
    }
    assert vertical == {
        "axis": "vertical",
        "start": [70.5, 80],
        "end": [70.5, 119],
        "thickness": 2,
        "pixels": 80,
    }
    assert path.read_bytes() == before


def test_observations_cap_reports_truncation_without_silent_completeness():
    image = np.zeros((470, 100), np.uint8)
    image[::6, 10:90] = 255
    result = source_axis_observations(image, 100, 200)
    assert len(result["runs"]) == 64
    assert result["truncated"] is True
    assert result == source_axis_observations(image, 100, 200)


def test_blank_does_not_invent_geometry():
    result = source_axis_observations(np.zeros((30, 30), np.uint8), 7, 11)
    assert result["runs"] == []
    assert result["not_source_approval"] is True


@pytest.mark.parametrize("inverted", [False, True])
@pytest.mark.parametrize("bounds", [[14, 12, 17, 15], [12, 10, 20, 18]])
def test_preserved_ink_coverage_is_not_observation_approval(tmp_path, inverted, bounds):
    image = np.full((32, 32), 255, np.uint8)
    left, top, right, bottom = bounds
    image[top:bottom, left:right] = 0
    if inverted:
        image = 255 - image
    path = tmp_path / "covered.png"
    cv2.imwrite(str(path), image)
    request = {
        "source": {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "width": 32,
            "height": 32,
        },
        "bounds": bounds,
        "items": [],
        "outside": [
            {
                "id": f"preserved-{x}",
                "kind": "path",
                "points": [[x, 0], [x, 31]],
                "closed": False,
                "stroke_width": 20,
            }
            for x in [left - 1, right + 1]
        ],
        "ports": [],
        "observations_only": True,
    }
    original = copy.deepcopy(request)
    pixels = path.read_bytes()
    numeric = geometry_support(path, request)
    assert numeric["geometry_supported"] is True
    assert numeric["source_pixels"] > 0
    for observation in [observe_geometry(path, request), geometry_fidelity(path, request)]:
        assert observation["geometry_supported"] is False
        assert observation["quality_accepted"] is False
        assert observation["semantics"] == "not_verified"
        assert observation["source_topology"] == numeric["source_topology"]
        assert observation["source_pixels"] == numeric["source_pixels"]
        assert observation["source_observations"]["not_source_approval"] is True
    assert request == original
    assert path.read_bytes() == pixels
    proposal = copy.deepcopy(request)
    proposal.pop("observations_only")
    assert geometry_support(path, proposal)["geometry_supported"] is True


@pytest.mark.parametrize("fault", ["hash", "bounds", "items", "purpose"])
def test_invalid_observation_request_refuses(tmp_path, fault):
    path, request = fixture(tmp_path)
    request = copy.deepcopy(request)
    if fault == "hash":
        request["source"]["sha256"] = "f" * 64
    elif fault == "bounds":
        request["bounds"] = [0, 0, 999, 999]
    elif fault == "items":
        request["items"] = [{"id": "not-read-only"}]
    else:
        request["observations_only"] = False
    with pytest.raises(ValueError):
        observe_geometry(path, request)
