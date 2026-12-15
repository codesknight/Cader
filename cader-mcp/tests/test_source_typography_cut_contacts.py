import hashlib

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")

from cader_mcp.source_typography import inspect_text_ink  # noqa: E402


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_crossing_rule_contacts_exclude_isolated_interior_glyphs(rotation):
    image = np.full((96, 96), 255, dtype=np.uint8)
    image[24, :] = 0
    image[30:36, 20:25] = 0
    result = inspect_text_ink(
        image, {"id": "label", "bounds": [10, 20, 70, 60], "rotation": rotation}
    )
    assert result["status"] == "uncertain" and result["ink_bounds"] is None
    assert result["foreground_pixels"] == 90
    diagnostic = result["cut_ink_diagnostic"]
    assert diagnostic["contract"] == "source-cut-ink-boundary/1"
    assert diagnostic["coordinate_system"] == "original-source-pixels"
    assert diagnostic["connectivity"] == 8 and diagnostic["max_halo_pixels"] == 3
    assert diagnostic["cut_component_count"] == 1 and diagnostic["cut_foreground_pixels"] == 60
    assert diagnostic["sample_limit"] == 16
    assert diagnostic["boundary_contacts"] == [
        {"side": "top", "count": 0, "samples": [], "truncated": False},
        {"side": "right", "count": 1, "samples": [[69, 24]], "truncated": False},
        {"side": "bottom", "count": 0, "samples": [], "truncated": False},
        {"side": "left", "count": 1, "samples": [[10, 24]], "truncated": False},
    ]
    assert diagnostic["source_approved"] is False and diagnostic["quality_accepted"] is False
    assert "text" not in diagnostic and "bounds" not in diagnostic


def test_contact_counts_survive_bounded_samples():
    image = np.full((96, 96), 255, dtype=np.uint8)
    image[:, 20:45] = 0
    result = inspect_text_ink(image, {"id": "label", "bounds": [10, 20, 70, 60], "rotation": 0})
    assert result["status"] == "uncertain" and result["ink_bounds"] is None
    diagnostic = result["cut_ink_diagnostic"]
    assert diagnostic["cut_foreground_pixels"] == 1000
    top, right, bottom, left = diagnostic["boundary_contacts"]
    assert top == {
        "side": "top",
        "count": 25,
        "samples": [[x, 20] for x in range(20, 36)],
        "truncated": True,
    }
    assert bottom == {
        "side": "bottom",
        "count": 25,
        "samples": [[x, 59] for x in range(20, 36)],
        "truncated": True,
    }
    assert right["count"] == left["count"] == 0


def test_diagonal_crossing_uses_existing_eight_connectivity_and_original_coordinates():
    image = np.full((64, 64), 255, dtype=np.uint8)
    for x, y in [(9, 19), (10, 20), (11, 21), (12, 22)]:
        image[y, x] = 0
    result = inspect_text_ink(image, {"id": "label", "bounds": [10, 20, 30, 40], "rotation": 90})
    assert result["status"] == "uncertain"
    diagnostic = result["cut_ink_diagnostic"]
    assert diagnostic["cut_component_count"] == 1 and diagnostic["cut_foreground_pixels"] == 3
    assert diagnostic["boundary_contacts"][0]["samples"] == [[10, 20]]
    assert diagnostic["boundary_contacts"][3]["samples"] == [[10, 20]]


def test_clear_ink_receipt_has_no_additive_diagnostic_or_changed_fields():
    image = np.full((64, 64), 255, dtype=np.uint8)
    image[25:31, 20:25] = 0
    result = inspect_text_ink(image, {"id": "label", "bounds": [10, 20, 40, 40], "rotation": 0})
    assert result == {
        "id": "label",
        "original_bounds": [10, 20, 40, 40],
        "ink_bounds": [20, 25, 25, 31],
        "rotation": 0,
        "status": "clear",
        "reason": "ISOLATED_SOURCE_INK",
        "rectangle_sha256": hashlib.sha256(image[20:40, 10:40].tobytes()).hexdigest(),
        "foreground_pixels": 30,
    }
