import copy
import hashlib

import pytest

from cader_mcp.source_geometry_fidelity import geometry_fidelity

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def fixture(tmp_path, inverted=False):
    image = np.full((100, 140), 255, np.uint8)
    # Independent antialiased source: three binary foreground rows but only
    # 1.5 fully black pixel equivalents. No proposal renderer creates this.
    image[49, 30:110] = 191
    image[50, 30:110] = 0
    image[51, 30:110] = 191
    if inverted:
        image = 255 - image
    path = tmp_path / "source.png"
    cv2.imwrite(str(path), image)
    item = {
        "id": "candidate",
        "kind": "path",
        "points": [[30, 50], [109, 50]],
        "closed": False,
        "stroke_width": 1.5,
    }
    request = {
        "source": {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "width": 140,
            "height": 100,
        },
        "bounds": [20, 40, 120, 60],
        "items": [item],
        "outside": [],
        "ports": [],
    }
    return path, request


@pytest.mark.parametrize("inverted", [False, True])
def test_grayscale_fractional_width_passes_and_binary_thickness_does_not(tmp_path, inverted):
    path, request = fixture(tmp_path, inverted)
    before = path.read_bytes()
    report = geometry_fidelity(path, request)
    assert report["ink_fidelity"]["matched"]
    assert report["geometry_supported"]
    assert report["ink_fidelity"]["ratio"] == pytest.approx(1, abs=0.04)
    assert report["quality_accepted"] is False
    request["items"][0]["stroke_width"] = 3
    thick = geometry_fidelity(path, request)
    assert thick["missing_pixels"] == 0
    assert thick["unexplained_pixels"] <= max(1, int(thick["proposal_pixels"] * 0.01))
    assert thick["ink_fidelity"]["ratio"] > 1.9
    assert not thick["ink_fidelity"]["matched"]
    assert not thick["geometry_supported"]
    assert path.read_bytes() == before


@pytest.mark.parametrize("width", [0.25, 0.5, 3, 5])
def test_large_weight_mismatch_is_rejected(tmp_path, width):
    path, request = fixture(tmp_path)
    request["items"][0]["stroke_width"] = width
    report = geometry_fidelity(path, request)
    assert not report["ink_fidelity"]["matched"]
    assert not report["geometry_supported"]


def test_raw_binary_thickness_is_not_grayscale_ink_width(tmp_path):
    path, request = fixture(tmp_path)
    request.update(items=[], observations_only=True)
    report = geometry_fidelity(path, request)
    run = report["source_observations"]["runs"][0]
    assert run["thickness"] == 3
    assert run["effective_ink_width"] == pytest.approx(1.5, abs=0.01)
    assert not report["geometry_supported"]
    assert "ink_fidelity" not in report


def test_hash_and_scope_remain_mandatory(tmp_path):
    path, request = fixture(tmp_path)
    for fault in ["hash", "scope"]:
        broken = copy.deepcopy(request)
        if fault == "hash":
            broken["source"]["sha256"] = "a" * 64
        else:
            broken["bounds"] = [0, 0, 900, 900]
        with pytest.raises(ValueError):
            geometry_fidelity(path, broken)


def test_blank_source_cannot_acquire_approval(tmp_path):
    path, request = fixture(tmp_path)
    cv2.imwrite(str(path), np.full((100, 140), 255, np.uint8))
    request["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    report = geometry_fidelity(path, request)
    assert report["ink_fidelity"]["ratio"] is None
    assert not report["geometry_supported"]
