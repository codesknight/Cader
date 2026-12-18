import hashlib

import pytest

from cader_mcp.source_typography import inspect_text_ink
from cader_mcp.source_typography_completion import completion_hypothesis, inspect_payload

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_cut_glyph_gets_numeric_hypothesis_but_original_stays_rejected(rotation):
    image = np.full((80, 100), 255, np.uint8)
    image[30:45, 30:35] = 0
    image[30:45, 45:50] = 0
    item = {"id": "label", "bounds": [32, 27, 55, 48], "rotation": rotation}
    assert inspect_text_ink(image, item)["status"] == "uncertain"
    hint = completion_hypothesis(image, item)
    assert hint["bounds"] == [29, 27, 55, 48]
    assert hint["ink_bounds"] == [30, 30, 50, 45]
    assert not hint["source_approved"] and not hint["quality_accepted"]
    assert "text" not in hint
    assert inspect_text_ink(image, item)["status"] == "uncertain"
    assert inspect_text_ink(image, {**item, "bounds": hint["bounds"]})["status"] == "clear"


@pytest.mark.parametrize("kind", ["blank", "wire", "large-glyph", "already-clear"])
def test_no_unbounded_or_invented_completion(kind):
    image = np.full((80, 100), 255, np.uint8)
    item = {"id": "label", "bounds": [32, 27, 55, 48], "rotation": 0}
    if kind == "wire":
        image[35, :] = 0
    if kind == "large-glyph":
        image[30:45, 5:35] = 0
    if kind == "already-clear":
        image[30:45, 35:40] = 0
    assert completion_hypothesis(image, item) is None


def test_payload_keeps_hash_binding_and_original_ink_status(tmp_path):
    image = np.full((80, 100), 255, np.uint8)
    image[30:45, 30:35] = 0
    path = tmp_path / "source.png"
    cv2.imwrite(str(path), image)
    before = path.read_bytes()
    request = {
        "source_path": str(path),
        "source_sha256": hashlib.sha256(before).hexdigest(),
        "items": [{"id": "label", "bounds": [32, 27, 55, 48], "rotation": 0}],
    }
    report = inspect_payload(request)
    assert report["items"][0]["status"] == "uncertain"
    assert report["items"][0]["ink_bounds"] is None
    assert "completion_hypothesis" in report["items"][0]
    assert path.read_bytes() == before
    request["source_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="IMAGE_CHANGED"):
        inspect_payload(request)
