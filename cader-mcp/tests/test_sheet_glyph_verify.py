"""Synthetic glyph masks and mocked local reads. No real fonts, OCR or CAD."""

import pytest

OLD = "配电柜"
NEW = "配电箱"


@pytest.fixture
def sample(monkeypatch):
    pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    from cader_mcp import sheet_fonts, sheet_glyph_verify

    box = np.zeros((12, 10), np.uint8)
    box[:, [0, -1]] = box[[0, -1], :] = 1
    cross = np.zeros_like(box)
    cross[:, 4] = cross[5, :] = 1
    space = np.zeros((12, 2), np.uint8)
    masks = {"箱": box, "柜": cross}
    for text in (OLD, NEW):
        masks[text] = np.column_stack([box, space, box, space, masks[text[-1]]])

    def shape(style, value):
        assert style == "CADER_HZ"
        return masks[value] * 255, 12, 0

    monkeypatch.setattr(sheet_fonts, "shape", shape)
    monkeypatch.setattr(sheet_glyph_verify, "_reread", lambda _: [(NEW, 0.97), (NEW, 0.99)])
    return sheet_glyph_verify, masks[NEW]


def test_verified_substitution_emits_the_measured_style_once(sample, monkeypatch):
    import numpy as np

    from cader_mcp import sheet_native

    module, line = sample
    monkeypatch.setattr(sheet_native, "fit", lambda *a: [])
    ink = np.pad(line, 20)
    used = np.zeros_like(ink)
    label = dict(quad=[[20, 20], [53, 20], [53, 31], [20, 31]], angle=0, score=0.91, text=OLD)
    second = [dict(label, text=NEW)]
    targets = []
    rows, audit = sheet_native.restore(ink, used, [], [label], targets, second=second)
    assert audit["glyph_verified"] == audit["revised"] == len(rows) == 1
    assert targets == [[20, 20, 54, 32]] and np.array_equal(used, ink)
    assert rows[0]["value"] == NEW and rows[0]["style"] == "CADER_HZ"
    assert rows[0]["height"] == 12 and rows[0]["factor"] == 1
    assert not sheet_native.restore(ink, used, [], [label], targets, second=second)[0]
    assert module.verify(np.rot90(line), 90, OLD, NEW)["style"] == "CADER_HZ"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (OLD, OLD),
        (OLD, "配电"),
        (OLD, "输电箱"),
        ("配1柜", "配1箱"),
        ("配三柜", "配三箱"),
        ("配A柜", "配A箱"),
        (OLD, "配电%"),
    ],
)
def test_only_one_non_numeric_han_glyph(sample, monkeypatch, old, new):
    module, line = sample
    monkeypatch.setattr(module, "fit_hz", lambda *a: pytest.fail("must reject before rendering"))
    assert module.verify(line, 0, old, new) is None


def test_touching_or_missing_glyph_abstains_before_ocr(sample, monkeypatch):
    module, line = sample
    monkeypatch.setattr(module, "_reread", lambda _: pytest.fail("premature read"))
    joined = line.copy()
    joined[2, 9:13] = 1
    assert module.verify(joined, 0, OLD, NEW) is None
    monkeypatch.setattr(module, "fit_hz", lambda *a: None)
    assert module.verify(line, 0, OLD, NEW) is None


@pytest.mark.parametrize("height,length", [(12, 1), (36, 1), (12, 3), (36, 3)])
def test_each_glyph_and_line_scale_has_a_veto(sample, monkeypatch, height, length):
    module, line = sample

    def fit(image, text):
        score = 0.8
        if text.endswith("箱"):
            score = 0.95
            if image.shape[0] == height and len(text) == length:
                score = 0.84 if length == 1 else 0.79
        return dict(score=score, ink_ratio=1.0)

    monkeypatch.setattr(module, "fit_hz", fit)
    monkeypatch.setattr(module, "_reread", lambda _: pytest.fail("premature read"))
    assert module.verify(line, 0, OLD, NEW) is None


@pytest.mark.parametrize("votes", [(), [(NEW, 1)], [(NEW, 1), (OLD, 1)], [(NEW, 1), (NEW, 0.94)]])
def test_both_crop_readings_must_support_the_new_text(sample, monkeypatch, votes):
    module, line = sample
    monkeypatch.setattr(module, "_reread", lambda _: votes)
    assert module.verify(line, 0, OLD, NEW) is None
