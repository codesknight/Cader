import hashlib
from types import SimpleNamespace

import pytest

from cader_mcp.source_label_locations import inspect_payload, map_quad


@pytest.mark.parametrize(
    "rotation,quad,expected",
    [
        (0, [[1, 1], [3, 1], [3, 3], [1, 3]], [11, 21, 13, 23]),
        (90, [[1, 2], [5, 2], [5, 6], [1, 6]], [12, 21, 16, 25]),
    ],
)
def test_nonorigin_source_edges_map_without_resizing_or_cad_angles(rotation, quad, expected):
    points, bounds = map_quad(quad, [10, 20, 8, 6], rotation)
    assert bounds == expected
    assert len(points) == 4
    assert all(
        expected[0] <= x <= expected[2] and expected[1] <= y <= expected[3] for x, y in points
    )


@pytest.mark.parametrize("number", [float("nan"), float("inf"), True, "1", -1, 9])
def test_invalid_local_ocr_coordinates_are_not_silently_clamped(number):
    with pytest.raises(ValueError, match="QUAD_INVALID"):
        map_quad([[number, 1], [3, 1], [3, 3], [1, 3]], [10, 20, 8, 6], 0)


def test_source_change_refuses_before_loading_local_ocr(tmp_path):
    source = tmp_path / "source.bin"
    source.write_bytes(b"fixture")
    with pytest.raises(ValueError, match="IMAGE_CHANGED"):
        inspect_payload(
            {"source_path": str(source), "source_sha256": "a" * 64, "crop": [0, 0, 8, 6]}
        )


def test_bounded_worker_maps_both_views_and_never_approves_ocr(tmp_path):
    np = pytest.importorskip("numpy")
    cv2 = pytest.importorskip("cv2")
    image = np.full((40, 40, 3), 255, np.uint8)
    image[20, 10] = [0, 0, 255]
    source = tmp_path / "source.png"
    assert cv2.imwrite(str(source), image)
    before = source.read_bytes()
    calls = []

    def engine(pixels):
        calls.append(pixels.shape[:2])
        if len(calls) == 1:
            assert pixels[0, 0].tolist() == [0, 0, 255]
            box = [[1, 1], [3, 1], [3, 3], [1, 3]]
        else:
            assert pixels[0, -1].tolist() == [0, 0, 255]
            box = [[1, 2], [5, 2], [5, 6], [1, 6]]
        return SimpleNamespace(boxes=[box], txts=["CaseSensitive"], scores=[0.99])

    result = inspect_payload(
        {
            "source_path": str(source),
            "source_sha256": hashlib.sha256(before).hexdigest(),
            "crop": [10, 20, 8, 6],
        },
        engine,
    )
    assert calls == [(6, 8), (8, 6)]
    assert [c["bounds"] for c in result["candidates"]] == [[11, 21, 13, 23], [12, 21, 16, 25]]
    assert all(c["source_approved"] is False for c in result["candidates"])
    assert all(c["text_hypothesis"] == "CaseSensitive" for c in result["candidates"])
    assert result["quality_accepted"] is False
    assert source.read_bytes() == before


@pytest.mark.parametrize("crop", [[0, 0, 513, 1], [0, 0, 1, 0], [-1, 0, 1, 1], [0.1, 0, 1, 1]])
def test_scope_rejects_before_image_decode_or_ocr(tmp_path, crop):
    source = tmp_path / "source.bin"
    source.write_bytes(b"fixture")
    with pytest.raises(ValueError, match="SCOPE_INVALID"):
        inspect_payload(
            {
                "source_path": str(source),
                "source_sha256": hashlib.sha256(b"fixture").hexdigest(),
                "crop": crop,
            }
        )
