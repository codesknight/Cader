"""Offline identifier gates. Every glyph, OCR vote and style is synthetic."""

import pytest


@pytest.fixture
def fixture(monkeypatch):
    np = pytest.importorskip("numpy")
    cv2 = pytest.importorskip("cv2")
    from cader_mcp import sheet_identifier as ident
    from cader_mcp import sheet_native as native

    ink = np.zeros((120, 180), np.uint8)
    line = np.zeros((24, 42), np.uint8)
    for left in [0, 16, 32]:
        cv2.rectangle(line, (left, 0), (left + 9, 23), 1, 1)
    ink[20:44, 20:62] = ink[70:94, 20:62] = line
    box = [20, 20, 62, 44]
    peer = dict(text="OK9", score=0.90, angle=0, quad=[[20, 70], [61, 70], [61, 93], [20, 93]])

    def fit(image, text, styles=None):
        proposed = styles == ("CADER_TXT",)
        return [
            dict(
                style="CADER_TXT" if proposed else "CADER",
                score=0.95 if proposed else 0.64,
                factor=1,
                height=image.shape[0],
                ink_ratio=1,
            )
        ]

    def raster(style, text, w, h):
        image = cv2.resize(line, (w, h), interpolation=cv2.INTER_NEAREST)
        if style != "CADER_TXT":
            image[:, : w // 3] = 0
        return image

    monkeypatch.setattr(native, "fit", lambda *a: [])
    monkeypatch.setattr(ident, "fit", fit)
    monkeypatch.setattr(ident, "raster", raster)
    monkeypatch.setattr(ident, "read_images", lambda crops: [("OK9", 0.99)] * len(crops))
    return ident, ink, box, line, peer


def test_repeated_identifier_must_have_original_and_blind_reads(fixture):
    from cader_mcp.sheet_native import restore

    ident, ink, box, line, peer = fixture
    assert ident.verify_identifier(ink, box, line, 0, "□K9", "OK9", [peer])["style"] == "CADER_TXT"
    local = dict(peer, quad=[[20, 20], [61, 20], [61, 43], [20, 43]], text="□K9")
    second = dict(local, text="OK9")
    rows, audit = restore(ink, ink * 0, [], [local, peer], [], second=[second])
    assert len(rows) == audit["revised"] == audit["identifier_verified"] == 1
    assert rows[0]["value"] == "OK9" and rows[0]["style"] == "CADER_TXT"
    assert not restore(ink, ink * 0, [], [local], [], second=[second])[0]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("OK9", "OK8"),
        ("□K9", "OK8"),
        ("1K9", "IK9"),
        ("IK9", "1K9"),
        ("□K9", "0K9"),
        ("□K9", "OK"),
        ("□K9", "OK9%"),
        ("□KA", "OKA"),
        ("甲K9", "AK9"),
        ("□K9", "□K9"),
    ],
)
def test_no_digit_inference_or_relaxed_syntax(fixture, monkeypatch, old, new):
    ident, ink, box, line, peer = fixture
    monkeypatch.setattr(ident, "_peer", lambda *a: pytest.fail("must veto before looking at peers"))
    assert not ident.verify_identifier(ink, box, line, 0, old, new, [peer])


def test_reject_duplicate_crop_wrong_scale_rotation_text_and_score(fixture):
    ident, ink, box, line, peer = fixture
    for other in [
        dict(peer, quad=[[20, 20], [61, 20], [61, 43], [20, 43]]),
        dict(peer, quad=[[20, 70], [41, 70], [41, 80], [20, 80]]),
        dict(peer, angle=90),
        dict(peer, score=0.85),
        dict(peer, text="OK8"),
    ]:
        assert not ident.verify_identifier(ink, box, line, 0, "□K9", "OK9", [other])
    ink[70:94, 20:62] = 0
    assert not ident.verify_identifier(ink, box, line, 0, "□K9", "OK9", [peer])


@pytest.mark.parametrize(
    "votes", [[], [("OK9", 1)], [("OK9", 1), ("OK8", 1)], [("OK9", 0.94), ("OK9", 1)]]
)
def test_blind_votes_have_veto(fixture, monkeypatch, votes):
    ident, ink, box, line, peer = fixture
    monkeypatch.setattr(ident, "_reads", lambda *a: votes)
    assert not ident.verify_identifier(ink, box, line, 0, "□K9", "OK9", [peer])


@pytest.mark.parametrize("scale", [1, 3])
def test_text_gain_cannot_mask_bad_character(fixture, monkeypatch, scale):
    ident, ink, box, line, peer = fixture
    original = ident.raster

    def mismatch(style, text, w, h):
        image = original(style, text, w, h)
        if h == line.shape[0] * scale:
            image[:, : w // 3] = 0
        return image

    monkeypatch.setattr(ident, "raster", mismatch)
    monkeypatch.setattr(ident, "_reads", lambda *a: pytest.fail("premature OCR"))
    assert not ident.verify_identifier(ink, box, line, 0, "□K9", "OK9", [peer])


def test_txt_requires_explicit_font_activation_and_plain_identifier(monkeypatch):
    pytest.importorskip("cv2")
    from cader_mcp import sheet_fonts
    from cader_mcp.sheet_live import entity

    assert "CADER_TXT" not in sheet_fonts.STYLES
    assert sheet_fonts.OUTPUT_STYLES["CADER_TXT"] == "txt.shx"
    monkeypatch.setattr(sheet_fonts, "installed_txt", lambda: None)
    sheet_fonts.shape.cache_clear()
    assert not sheet_fonts.shape("CADER_TXT", "OK9")
    sheet_fonts.shape.cache_clear()
    row = dict(
        type="TEXT", layer="LABELS", height=24, at=[0, 0], factor=1, style="CADER_TXT", value="OK9"
    )
    assert '(7 . "CADER_TXT")' in entity(row)
    for bad in [dict(row, type="MTEXT"), dict(row, value="□K9"), dict(row, value="OK9\\Q")]:
        with pytest.raises(ValueError):
            entity(bad)
