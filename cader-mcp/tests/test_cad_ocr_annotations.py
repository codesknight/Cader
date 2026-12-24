"""Sidecar labels use binary fixtures and require no private drawing or font."""

from importlib import import_module

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
side = import_module("cader_mcp.cad_ocr_annotations")


def pair(i=0):
    mask = np.zeros((9, 8), dtype=np.uint8)
    mask[2:8, 1] = mask[7, 1:6] = 1
    row = dict(
        tag="font",
        value="L",
        shape=list(mask.shape),
        width_scale=0.75,
        source="fixture",
        sha256=str(i),
    )
    font = dict(split="test", kind="unifont", name="fixture")
    return side.glyph(row, mask, i, font, "test"), mask


@pytest.mark.parametrize("turn", range(4))
def test_rotated_boxes_reconstruct_non_square_letters(turn):
    group = [pair(0), pair(1)]
    img, chars = side.compose(group, turn)
    assert group[0][0]["box"] == [1, 2, 6, 8]
    assert all(
        c["width_px"] == 5 and c["height_px"] == 6 and c["angle_deg"] == turn * 90 for c in chars
    )
    upright = np.rot90(img, -turn)
    assert upright.shape == (13, 22)
    assert side.bounds(upright) == [3, 4, 18, 10]
    record = dict(chars=chars, angle_deg=turn * 90, box=side.bounds(img), text="LL")
    side.restore_line(record, img, dict(enumerate(group)))
    chars[0]["box"][0] += 1
    with pytest.raises(ValueError, match="invalid character"):
        side.restore_line(record, img, dict(enumerate(group)))


def test_different_split_forbidden_and_groups_do_not_repeat_last_letter():
    meta, mask = pair()
    row = dict(tag="font", shape=list(mask.shape))
    with pytest.raises(ValueError, match="glyph source"):
        side.glyph(row, mask, 0, dict(split="development"), "train")
    with pytest.raises(ValueError, match="blank"):
        side.bounds(mask * 0)
    for n in range(2, 20):
        batches = list(side.lines({("fixture", 9): [pair(i) for i in range(n)]}))
        assert all(2 <= len(v) <= 7 for v in batches)
        assert sorted(m["record"] for group in batches for m, _ in group) == list(range(n))
    assert meta["font"] == "fixture"


def test_p2_cad_crop_keeps_registered_angle_without_projecting_a_text_box():
    row = dict(
        id="sample",
        family=1,
        source="fixture",
        sha256="strip",
        value="A",
        raw_dxf="A",
        handle="AA",
        turn=1,
    )
    label = dict(value=" A ", raw="A", handle="AA", rotation=90)
    sample = dict(
        id="sample",
        source="fixture",
        sha256="strip",
        label=label,
        box=[7, 8, 16, 16],
        transform=[1, 0, 0],
        support=0.9,
    )
    _, mask = pair()
    out, orig, clean = side.p2_label(row, [mask, mask], sample, 0, "fixture")
    assert np.array_equal(orig, np.rot90(mask))
    assert np.array_equal(clean, orig)
    assert out["clean"]["box"] == [2, 2, 8, 7]
    assert out["clean"]["angle_deg"] == 90
    assert "box" not in out["original"] and "chars" not in out["clean"]
    sample["label"]["raw"] = "other"
    with pytest.raises(ValueError, match="unbound"):
        side.p2_label(row, [mask, mask], sample, 0, "fixture")
