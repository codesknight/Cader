"""Synthetic table cells and injected template comparisons, no project data or fonts."""

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def test_join_requires_a_unique_ink_valley():
    from cader_mcp.sheet_recover_residual import parts

    glyph = np.ones((50, 48), np.uint8)
    assert list(parts(glyph)) == [(0, 48)]
    glyph[1:, 24] = 0
    assert list(parts(glyph)) == [(0, 24), (24, 48)]
    glyph[1:, 32] = 0
    assert list(parts(glyph)) == [(0, 48)]
    glyph[:, 24] = 0
    assert list(parts(glyph)) == [(0, 24), (25, 48)]


def pattern():
    glyph = np.zeros((64, 32), np.uint8)
    cv2.rectangle(glyph, (3, 4), (28, 34), 1, 6)
    glyph[32:, 25:32] = 1
    return glyph


def style():
    return dict(style="CADER", score=0.91, factor=0.8, height=48, ink_ratio=0.9)


@pytest.mark.parametrize("case", ["ok", "absent", "ambiguous", "rival", "weak", "inconsistent"])
def test_loop_needs_shape_and_classifier_support(monkeypatch, case):
    from cader_mcp import sheet_recover_residual as m

    original = pattern()
    assert len(m.counters(original)) == 1
    assert not m.counters(np.zeros_like(original))
    if case == "ambiguous":
        original = np.roll(original, 13, axis=0)

    class Reader:
        def classify(self, samples):
            votes = [dict(text="9", score=0.98, margin=0.12) for _ in samples]
            if case == "weak":
                votes[0]["margin"] = 0.04
            if case == "inconsistent":
                votes[-1]["text"] = "6"
            return votes

    def render(_, value, w, h):
        return (
            original
            if value == "9" or (case == "rival" and value == "P")
            else original[::-1].copy()
        )

    monkeypatch.setattr(m.cad_ocr, "current", lambda: None if case == "absent" else Reader())
    monkeypatch.setattr(m, "fit", lambda *args, **kw: [style()])
    monkeypatch.setattr(m, "raster", render)
    assert bool(m.loop_digit(original, "9")) == (case == "ok")


def test_members_of_a_word_must_match_independently(monkeypatch):
    from cader_mcp import sheet_recover_residual as m

    glyph = np.ones((48, 22), np.uint8)
    line = np.zeros((48, 76), np.uint8)
    for start in (0, 27, 54):
        line[:, start : start + 22] = glyph
    monkeypatch.setattr(m, "fit", lambda *args, **kwargs: [style()])
    monkeypatch.setattr(m, "shape", lambda *args: (glyph, 48, 0))
    monkeypatch.setattr(m, "raster", lambda _, c, w, h: glyph if c != "Z" else 1 - glyph)
    assert m.spaced_code(line, "A22")
    assert not m.spaced_code(line, "A2")
    assert not m.spaced_code(line, "AZ2")


@pytest.mark.parametrize(
    "case", ["ok", "reread", "empty", "edge", "blocked", "port", "extra", "conflict"]
)
def test_only_isolated_labels_in_closed_cells_are_consumed(monkeypatch, case):
    from cader_mcp import sheet_recover_residual as m

    ink = np.zeros((140, 240), np.uint8)
    cv2.rectangle(ink, (18, 28), (218, 110), 1)
    for x in (71, 106, 141):
        cv2.rectangle(ink, (x, 44), (x + 24, 94), 1, 2)
    if case == "edge":
        ink[:, 18] = 0
    if case == "extra":
        ink[60:80, 189:193] = 1
    snapshot = ink.copy()
    used = np.zeros_like(ink)
    targets = [[2, 3, 14, 22]]
    if case == "blocked":
        targets.append([54, 39, 73, 50])
    records = [dict(ports=[dict(start=[63, 44], end=[66, 44])])] if case == "port" else []
    data = dict(labels=[dict(text="K19", score=1, quad=[[62, 39], [174, 39], [174, 99], [62, 99]])])
    if case == "conflict":
        data["local"] = [dict(data["labels"][0], text="K18")]
    monkeypatch.setattr(m, "spaced_code", lambda *args: (style(), dict(weakest=0.85, mean=0.94)))

    def read(images):
        if case == "empty":
            return []
        return [("K18" if case == "reread" and im.shape[0] > 50 else "K19", 1.0) for im in images]

    prior = targets.copy()
    new, log = m.restore(ink, used, records, targets, data, None, reader=read)
    assert np.array_equal(ink, snapshot)
    assert targets[: len(prior)] == prior
    if case == "ok":
        assert log["labels"][0]["index"] == 1 and len(targets) == 2
        assert new[0]["align"] == "MIDDLE" and new[0]["at"] == [118, -69]
        assert used.any() and not used[:, 18].any() and not used[28].any()
    else:
        assert not used.any() and not new and targets == prior
