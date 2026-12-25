"""Synthetic shape fixtures. The unit suite does not require installed CAD fonts."""

import importlib

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
sheet_glyph_verify = importlib.import_module("cader_mcp.sheet_glyph_verify")
text_trust = importlib.import_module("cader_mcp.text_trust")
check = importlib.import_module("cader_mcp.text_corroborate")


def _mask():
    glyph = np.zeros((90, 70), np.uint8)
    cv2.line(glyph, (3, 0), (3, 89), 255, 6)
    cv2.rectangle(glyph, (29, 3), (66, 86), 255, 6)
    return glyph


@pytest.fixture
def sample(monkeypatch):
    glyph = _mask()
    other = np.flip(glyph, axis=1).copy()
    monkeypatch.setattr(
        check, "shape", lambda style, word: (glyph if word == "10" else other, 90, 0)
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    bold = cv2.dilate(np.pad(glyph, 5), kernel)
    return (cv2.resize(bold, (24, 30), interpolation=cv2.INTER_AREA) > 127).astype(np.uint8)


def _check(image, text="10", angle=0, initial="uncertain", gap=None):
    visible = np.rot90(image, int(angle) // 90)
    h, w = visible.shape
    clean = np.pad(visible, 64)
    if gap is not None:
        clean[64 : 64 + h, 64 + w + gap] = 1
    box = [64, 64, 64 + w, 64 + h]
    row = {"value": text, "rotation": angle}
    original = clean.copy()
    result = check.corroborate(clean, row, box, initial)
    assert np.array_equal(clean, original)
    assert row == {"value": text, "rotation": angle}
    return result


@pytest.mark.parametrize("angle", [0, 90, 180, 270.0])
def test_rendered_thick_strokes_match_all_quarter_turns(sample, angle):
    assert _check(sample, angle=angle) == "supported"


@pytest.mark.parametrize("prior", ["conflict", "supported", "unknown"])
def test_restricted_to_glyph_vetoes(sample, prior):
    assert _check(sample, initial=prior) == prior


@pytest.mark.parametrize("text", [None, "", "1", "12/13", "中文", "一0三", "0123456", "□12"])
def test_no_unbounded_or_unhandled_script(sample, text):
    assert _check(sample, text) == "uncertain"


def test_compact_number_needs_clearance_for_a_whole_digit(sample):
    assert _check(sample, initial="fragment", gap=14) == "fragment"
    assert _check(sample, initial="fragment", gap=15) == "supported"


def test_clearance_exception_does_not_extend_to_codes(sample, monkeypatch):
    monkeypatch.setattr(check, "_supports", lambda *args: True)
    assert _check(sample, "K2", gap=26) == "uncertain"
    assert _check(sample, "K2", gap=27) == "supported"


def test_rejects_wrong_visual_content_and_missing_fonts(sample, monkeypatch):
    assert _check(sample, "19") == "uncertain"
    monkeypatch.setattr(check, "shape", lambda *_: None)
    assert _check(sample) == "uncertain"


def test_alternative_missing_or_nearly_indistinguishable(sample, monkeypatch):
    monkeypatch.setattr(check, "shape", lambda *_: (_mask(), 90, 0))
    assert _check(sample) == "uncertain"
    monkeypatch.setattr(check, "shape", lambda _, text: None if text != "10" else (_mask(), 90, 0))
    assert _check(sample) == "uncertain"


def test_competitors_include_digits_and_foreign_lookalikes():
    rivals = set(check._alternatives("10"))
    assert {"I0", "1O", "18", "50", "19", "11"} <= rivals
    assert "10" not in rivals
    assert "接申器" in set(check._alternatives("接电器"))


def test_one_bad_region_vetoes_high_aggregate(sample, monkeypatch):
    def bad_fit(source, _):
        mask = source.copy()
        mask[:, :4] = 1 - mask[:, :4]
        return 0.99, mask

    monkeypatch.setattr(check, "_fit", bad_fit)
    assert _check(sample, "控制柜") == "uncertain"


def test_rejects_invalid_masks_and_geometry(sample):
    assert _check(sample, angle=45) == "uncertain"
    assert _check(np.pad(sample, 1)) == "uncertain"
    assert _check(sample.astype(np.float32)) == "uncertain"
    assert _check(sample * 255) == "uncertain"
    assert _check(np.ones_like(sample)) == "uncertain"
    assert _check(sample[:8]) == "uncertain"
    assert check.corroborate(sample, {"value": "10"}, [-1, 0, 4, 4], "uncertain") == "uncertain"


@pytest.mark.parametrize(
    ("glyphs", "weight", "votes", "veto", "expected"),
    [
        (False, False, (("10", 1), ("10", 1)), "uncertain", "supported"),
        (True, False, (("10", 1), ("10", 1)), "uncertain", "uncertain"),
        (True, True, (("10", 1), ("10", 1)), "uncertain", "supported"),
        (True, True, (("10", 1), ("10", 1)), "fragment", "supported"),
        (True, True, (("10", 1), ("19", 1)), "uncertain", "conflict"),
        (True, True, (("10", 1), ("10", 0.96)), "uncertain", "uncertain"),
        (True, True, (), "uncertain", "uncertain"),
    ],
)
def test_only_dual_reads_can_reach_new_review(
    sample, monkeypatch, glyphs, weight, votes, veto, expected
):
    mask = np.pad(sample, 64)
    box = [64, 64, 64 + sample.shape[1], 64 + sample.shape[0]]
    monkeypatch.setattr(text_trust, "isolate_rules", lambda ink: ink)
    monkeypatch.setattr(text_trust, "glyph_check", lambda *_: veto)
    monkeypatch.setattr(sheet_glyph_verify, "read_images", lambda _: votes)
    counts, decisions = text_trust.inspect(
        mask,
        mask,
        [{"type": "TEXT", "value": "10"}],
        [box],
        verify_glyphs=glyphs,
        check_weight=weight,
    )
    assert counts[expected] == 1
    assert decisions == [expected]
