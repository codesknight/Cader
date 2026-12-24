"""Synthetic masks and fake readers for the second, additive writeback pass."""

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def label(value="A3"):
    return dict(text=value, score=0.998, quad=[[40, 40], [110, 40], [110, 90], [40, 90]])


def style():
    return dict(score=0.92, factor=1.0, height=40, ink_ratio=0.9, style="CADER")


@pytest.mark.parametrize(
    "veto",
    ["reader", "alternate", "used", "older", "conflict", "risk", "second", "lead", "none"],
)
def test_extra_cannot_replace_older_labels_or_evidence(monkeypatch, veto):
    from cader_mcp import sheet_writeback_extra as extra

    ink = np.zeros((140, 160), np.uint8)
    for x in (46, 80):
        cv2.rectangle(ink, (x, 45), (x + 23, 85), 1, 3)
    ink[:, 71] = 1
    ink[64:66, :] = 1
    original = ink.copy()
    data = dict(labels=[label()])
    targets = [[8, 8, 14, 20]]
    records = []
    risk = None
    used = np.zeros_like(ink)
    if veto == "used":
        used[48, 50] = 1
    if veto == "older":
        targets.append([45, 42, 50, 50])
    if veto == "conflict":
        data["local"] = [label("A8")]
    if veto == "risk":
        risk = dict(warnings=["possible_placeholder_runs"], runs=[dict(box=[40, 40, 42, 42])])
    if veto == "second":
        data["second"] = [label("A8")]
    if veto == "lead":
        records.append(dict(ports=[dict(start=[41, 41], end=[42, 41])]))
    monkeypatch.setattr(extra, "_style", lambda *args: style())
    before, prior = used.copy(), targets.copy()

    def read(images):
        if veto == "reader":
            return []
        return [("A8" if veto == "alternate" and im.shape[0] > 50 else "A3", 0.99) for im in images]

    new, audit = extra.restore(ink, used, records, targets, data, risk, reader=read)
    assert np.array_equal(ink, original)
    assert targets[: len(prior)] == prior
    if veto == "none":
        assert len(new) == 1 and len(targets) == 2
        assert new[0]["value"] == "A3"
        assert audit["labels"][0]["index"] == 1 and audit["labels"][0]["cross"]
        assert used.any() and not used[:, 71].any() and not used[64:66].any()
    else:
        assert not new and not audit["labels"]
        assert np.array_equal(used, before) and targets == prior


def test_single_glyph_rejects_ambiguous_neighbour_and_only_trims_blank_columns():
    from cader_mcp.sheet_writeback_extra import _crop, isolated_digit

    ink = np.zeros((130, 200), np.uint8)
    cv2.rectangle(ink, (90, 43), (98, 83), 1, 2)
    region = [75, 40, 114, 88]
    assert _crop(ink, region, False) is None
    box, _, _ = _crop(ink, region, True)
    assert isolated_digit(ink, box)
    ink[43:84, 52:58] = 1
    assert not isolated_digit(ink, box)
    # A sub-threshold dot omitted by the first segmentation still blocks trimming.
    ink[55, 75] = 1
    assert _crop(ink, region, True) is None


@pytest.mark.parametrize("mode", ["missing", "weak", "different", "similar", "ok"])
def test_independent_classification_and_rendered_rivals(monkeypatch, mode):
    from cader_mcp import sheet_writeback_extra as extra

    class Reader:
        def classify(self, images):
            return [
                dict(text="8" if mode == "different" and i == 1 else "3")
                for i in range(len(images))
            ]

        def accepts(self, item):
            return mode != "weak"

    def rival(line, value, *, styles):
        return [dict(score=0.91 if mode == "similar" and value == "B" else 0.6)]

    monkeypatch.setattr(extra, "fit", rival)
    monkeypatch.setattr(extra.cad_ocr, "current", lambda: None if mode == "missing" else Reader())
    assert extra._digit(np.ones((41, 20), np.uint8), "3", 0.92) == (mode == "ok")


def test_multiscale_shape_must_agree(monkeypatch):
    from cader_mcp import sheet_writeback_extra as extra

    line = np.zeros((64, 90), np.uint8)
    line[:22] = 1
    monkeypatch.setattr(extra, "fit", lambda *args, **kw: [style()])
    monkeypatch.setattr(extra, "raster", lambda *args: line)
    assert extra._style(line, "K1")
    assert not extra._style(line[::-1], "K1")
