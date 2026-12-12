import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")

from cader_mcp.source_typography import inspect_text_ink  # noqa: E402


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_ocr_padding_is_removed_without_guessing_literal_or_moving_ink(rotation):
    image = np.full((40, 80), 255, dtype=np.uint8)
    image[15:25, 20:25] = 0
    image[15:25, 35:40] = 0
    result = inspect_text_ink(
        image, {"id": "label", "bounds": [10, 10, 60, 30], "rotation": rotation}
    )
    assert result["status"] == "clear"
    assert result["ink_bounds"] == [20, 15, 40, 25]
    assert result["original_bounds"] == [10, 10, 60, 30]
    assert result["foreground_pixels"] == 100
    assert "text" not in result


def test_connected_rule_cut_by_ocr_box_cannot_become_a_typography_patch():
    image = np.full((40, 80), 255, dtype=np.uint8)
    image[20, :] = 0
    result = inspect_text_ink(image, {"id": "label", "bounds": [10, 10, 60, 30], "rotation": 0})
    assert result["status"] == "uncertain"
    assert result["ink_bounds"] is None


def test_empty_ocr_box_stays_uncertain():
    image = np.full((40, 80), 255, dtype=np.uint8)
    result = inspect_text_ink(image, {"id": "label", "bounds": [10, 10, 60, 30], "rotation": 0})
    assert result["status"] == "uncertain"
