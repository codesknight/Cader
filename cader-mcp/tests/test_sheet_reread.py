"""Deterministic OCR decision tests with no installed models or CAD fonts."""

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")


def test_readings_exclude_disputed_digits_and_ambiguous_windows():
    from cader_mcp.sheet_reread import additions

    yes = dict(
        box=(8, 6, 43, 26, 90),
        confidence=0.97,
        prior="保护开美",
        first="保护开关",
        other="保护开关",
    )
    result = additions([yes, yes])
    assert len(result) == 1 and result[0]["quad"] == [[8, 6], [42, 6], [42, 25], [8, 25]]
    assert not additions([yes, dict(yes, first="保护开美", other="保护开美")])
    for row in [
        dict(yes, confidence=0.95),
        dict(yes, other="配电箱"),
        dict(yes, first="A2", other="A2", prior="A1"),
        dict(yes, prior="2"),
        dict(yes, first="危险%", other="危险%"),
    ]:
        assert not additions([row])


def test_clipping_and_protected_second_opinions():
    from cader_mcp.sheet_reread import crops, read_twice

    t = dict(quad=[[9, 8], [28, 8], [28, 23], [9, 23]], angle=0, score=0.85, text="开关")
    img = np.zeros((55, 80), np.uint8)
    img[10:22, 10:28:4] = 1
    img[18, :] = 1
    [(box, value, fragment)] = list(crops(img, dict(labels=[t])))
    assert box == (10, 10, 27, 22, 0) and value == "开关" and not fragment[8].any()
    assert not list(crops(img, dict(labels=[t], second=[t])))
    assert not list(crops(img, dict(labels=[dict(t, score=0.98)])))
    assert not list(crops(img[:10], dict(labels=[t])))
    assert not list(read_twice(img, {}))


def test_preview_rotated_left_uses_advance(monkeypatch):
    pytest.importorskip("PIL")
    from PIL import ImageFont

    from cader_mcp import sheet_text

    monkeypatch.setattr(sheet_text, "face", lambda: ImageFont.load_default())
    layer = np.zeros((300, 80), np.uint8)
    sheet_text.paint_text(
        layer, dict(type="TEXT", value="TEST", height=16, factor=1, at=[40, -150], rotation=90)
    )
    y, x = np.nonzero(layer)
    assert y.max() <= 150 and y.min() < 130
    assert x.max() <= 40
