import hashlib

import pytest


def fixture(tmp_path):
    np = pytest.importorskip("numpy")
    cv2 = pytest.importorskip("cv2")
    image = np.full((100, 120), 255, np.uint8)
    cv2.line(image, (10, 20), (110, 20), 0, 2)
    cv2.line(image, (50, 60), (60, 40), 173, 1)
    path = tmp_path / "pale.png"
    cv2.imwrite(str(path), image)
    source = {"width": 120, "height": 100, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    native = {
        "source": source,
        "snapshot_sha256": "fixture",
        "document": "owned",
        "verified_text_entity_ids": [],
        "entities": [
            {
                "object_id": 1,
                "type": "AcDb2dPolyline",
                "coordinate_dimension": 3,
                "coordinates": [
                    10 * 1000 / 120,
                    80 * 1000 / 120,
                    0,
                    110 * 1000 / 120,
                    80 * 1000 / 120,
                    0,
                ],
                "closed": False,
                "normal": [0, 0, 1],
                "elevation": 0,
                "constant_width": 2 * 1000 / 120,
            }
        ],
    }
    return image, path, native


def test_generator_retains_pale_detached_slash_without_widening_strong_strokes(tmp_path):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    from cader_mcp.source_index import source_ink

    image, _, _ = fixture(tmp_path)
    old_threshold, old = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    assert old_threshold < 173 and old[50, 55] == 0
    ink, evidence = source_ink(image)
    assert ink[50, 55] == 255 and evidence["detached_pale_pixels"] > 0
    assert np.array_equal(ink[:30], old[:30])
    assert ink[80, 80] == 0


def test_independent_residual_detects_ink_below_global_otsu_and_proposes_only_new_paths(tmp_path):
    from cader_mcp.source_residual import compare, path_support, propose_gaps

    _, path, native = fixture(tmp_path)
    report = compare(path, native)
    assert not report["geometry_residual_clear"]
    assert report["source_ink_method"] == "independent-background-contrast/1"
    gaps = propose_gaps(path, native)
    assert gaps["proposals"] and gaps["quality_accepted"] is False
    assert path_support(path, {"source": native["source"], "items": gaps["proposals"]})["checks"][
        0
    ]["source_supported"]
    for i, proposal in enumerate(gaps["proposals"]):
        s = 1000 / 120
        native["entities"].append(
            {
                "object_id": 10 + i,
                "type": "AcDb2dPolyline",
                "coordinate_dimension": 3,
                "coordinates": [
                    v for x, y in proposal["points"] for v in [x * s, (100 - y) * s, 0]
                ],
                "closed": proposal["closed"],
                "normal": [0, 0, 1],
                "elevation": 0,
                "constant_width": proposal["stroke_width"] * s,
            }
        )
    assert compare(path, native)["geometry_residual_clear"]
    assert not propose_gaps(path, native)["proposals"]


def test_source_text_box_exclusion_requires_an_explicitly_verified_real_text_id(tmp_path):
    from cader_mcp.source_residual import compare

    _, path, native = fixture(tmp_path)
    native["verified_source_text_bounds"] = [{"entity_id": 99, "bounds": [45, 35, 65, 65]}]
    with pytest.raises(ValueError, match="UNVERIFIED_ID"):
        compare(path, native)
    native["verified_text_entity_ids"] = [99]
    with pytest.raises(ValueError, match="UNVERIFIED_ID"):
        compare(path, native)
    native["entities"].append(
        {
            "object_id": 99,
            "type": "AcDbText",
            "bounding_box": {"min": [450, 350, 0], "max": [500, 400, 0]},
        }
    )
    assert compare(path, native)["geometry_residual_clear"]
    native["verified_source_text_bounds"][0]["bounds"] = [-1, 0, 10, 20]
    with pytest.raises(ValueError, match="BOUNDS_INVALID"):
        compare(path, native)
