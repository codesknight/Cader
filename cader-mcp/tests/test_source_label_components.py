import hashlib
from types import SimpleNamespace

import pytest

from cader_mcp.source_label_components import component_observations, inspect_payload

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def diagram():
    image = np.full((140, 180), 255, np.uint8)
    image[20, 10:171] = 0
    image[20:121, 10] = 0
    image[65, 10:171] = 0
    for left, top in [(30, 30), (38, 30), (80, 30), (88, 30), (30, 48), (38, 48)]:
        image[top : top + 12, left : left + 4] = 0
    return image


@pytest.mark.parametrize("inverted", [False, True])
def test_numeric_rows_split_stacked_ink_and_do_not_classify_the_frame(inverted):
    image = diagram()
    if inverted:
        image = 255 - image
    before = image.copy()
    report = component_observations(image, [10, 20, 150, 100], "a" * 64)
    border = next(c for c in report["components"] if c["touches_crop_edge"])
    assert border["pixels"] > 200
    horizontal = [r for r in report["row_hypotheses"] if r["axis"] == "horizontal"]
    assert [r["bounds"] for r in horizontal] == [
        [28, 28, 44, 44],
        [28, 46, 44, 62],
        [78, 28, 94, 44],
    ]
    assert all(border["id"] not in r["component_ids"] for r in report["row_hypotheses"])
    assert report["not_source_approval"] and not report["quality_accepted"]
    assert all("text" not in r for r in report["row_hypotheses"])
    assert np.array_equal(image, before)


def test_decimal_dot_is_retained_in_local_numeric_group():
    image = diagram()
    image[38:40, 44:46] = 0
    report = component_observations(image, [10, 20, 150, 100], "a" * 64)
    row = next(
        r
        for r in report["row_hypotheses"]
        if r["axis"] == "horizontal" and r["bounds"][0:2] == [28, 28]
    )
    assert row["bounds"] == [28, 28, 48, 44]
    assert len(row["component_ids"]) == 3


def test_caps_report_missing_inventory_without_claiming_completeness():
    image = np.full((512, 512), 255, np.uint8)
    image[2::4, 2::4] = 0
    report = component_observations(image, [0, 0, 512, 512], "a" * 64)
    assert len(report["components"]) == 128
    assert report["truncated"]
    assert report["row_hypotheses_truncated"]
    assert len(report["row_hypotheses"]) <= 64


@pytest.mark.parametrize(
    "crop",
    [
        [-1, 0, 20, 20],
        [0, 0, 513, 20],
        [0, 0, 0, 20],
        [10.5, 0, 20, 20],
        [0, 0, True, 20],
        [170, 0, 20, 20],
    ],
)
def test_invalid_partial_scope_refuses(crop):
    with pytest.raises(ValueError, match="SCOPE_INVALID"):
        component_observations(diagram(), crop, "a" * 64)


def test_blank_does_not_invent_regions():
    result = component_observations(np.full((40, 40), 255, np.uint8), [0, 0, 40, 40], "a" * 64)
    assert result["components"] == [] and result["row_hypotheses"] == []


def test_empty_ocr_still_returns_readonly_source_regions(tmp_path):
    image = diagram()
    file = tmp_path / "source.png"
    cv2.imwrite(str(file), image)
    before = file.read_bytes()
    payload = {
        "source_path": str(file),
        "source_sha256": hashlib.sha256(before).hexdigest(),
        "crop": [10, 20, 150, 100],
    }
    report = inspect_payload(payload, engine=lambda _: SimpleNamespace(txts=None))
    assert report["candidates"] == []
    assert len(report["source_ink_regions"]["components"]) == 7
    assert file.read_bytes() == before
    payload["source_sha256"] = "b" * 64
    with pytest.raises(ValueError, match="IMAGE_CHANGED"):
        inspect_payload(payload, engine=lambda _: SimpleNamespace(txts=None))
