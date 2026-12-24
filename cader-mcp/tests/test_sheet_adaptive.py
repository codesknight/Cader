"""Source-only, anchored typeface trials with synthetic glyph masks."""

from copy import deepcopy

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")


def bank(monkeypatch, turn=0, style="CADER_SONG"):
    from cader_mcp import sheet_adaptive as adaptive

    good = np.zeros((20, 30), np.uint8)
    good[:, [0, 1, 10, 11, 28, 29]] = 255
    good[[0, 1, 18, 19], :13] = 255
    bad = np.zeros_like(good)
    bad[:, [4, 5, 18, 19]] = 255
    bad[[7, 8, 13, 14]] = 255

    def parts(font, text):
        return (good if font == style else bad), 20, 0, 0, 0

    monkeypatch.setattr(adaptive, "_parts", parts)
    monkeypatch.setattr(adaptive, "installed_txt", lambda: True)
    monkeypatch.setattr(adaptive, "_preview", lambda ink, row, box: 0.9 if "style" in row else 0.7)
    ink = np.zeros((300, 300), np.uint8)
    rows, boxes = [], []
    for i in range(4):
        x, y = (40, 20 + 60 * i) if turn else (20 + 60 * i, 40)
        w, h = (20, 30) if turn else (30, 20)
        boxes.append([x, y, x + w, y + h])
        ink[y : y + h, x : x + w] = np.rot90(good // 255, turn // 90)
        at = {0: [x, 1 - y - h], 90: [x + w - 1, 1 - y - h], 270: [x, -y]}[turn]
        row = dict(type="TEXT", value=f"Q{i}", factor=1, height=20, at=at, rotation=turn)
        if i < 2:
            row["style"] = style
        rows.append(row)
    return adaptive, ink, rows, boxes


@pytest.mark.parametrize("turn", [0, 90, 270])
def test_local_trial_preserves_identity_and_anchor(monkeypatch, turn):
    adaptive, ink, rows, boxes = bank(monkeypatch, turn)
    prior = deepcopy(rows)
    edits = adaptive.adapt(ink, rows, boxes, supplementary=1)
    assert [e["index"] for e in edits] == [2, 3]
    assert [e["supplementary"] for e in edits] == [False, True]
    assert all(e["witnesses"] == [0, 1] for e in edits)
    assert rows == [dict(row, style="CADER_SONG") for row in prior]
    assert adaptive.adapt(ink, rows, boxes) == []


@pytest.mark.parametrize(
    "fault", ["angle", "size", "missing", "weak", "mtext", "distant", "script", "blocked", "factor"]
)
def test_do_not_borrow_unsupported_or_conflicting_fonts(monkeypatch, fault):
    adaptive, ink, rows, boxes = bank(monkeypatch)
    if fault == "angle":
        rows[0]["rotation"] = 90
    if fault == "size":
        boxes[0][3] += 8
    if fault == "missing":
        monkeypatch.setattr(adaptive, "_parts", lambda *args: None)
    if fault == "weak":
        ink[:, :60] = 0
    if fault == "mtext":
        rows[0]["type"] = "MTEXT"
    if fault == "distant":
        ink[210:230, 20:50] = ink[40:60, 20:50]
        boxes[0] = [20, 210, 50, 230]
        rows[0]["at"] = [20, -229]
    if fault == "script":
        rows[0]["value"] = "测试"
    if fault == "blocked":
        rows[0]["style"] = "CADER_HZ"
    if fault == "factor":
        rows[0]["factor"] = 1.51
    prev = deepcopy(rows)
    assert adaptive.adapt(ink, rows, boxes) == []
    assert rows == prev


def test_txt_requires_binding_and_ascii_identifier(monkeypatch):
    adaptive, ink, rows, boxes = bank(monkeypatch, style="CADER_TXT")
    rows[2]["value"] = "A-3"
    monkeypatch.setattr(adaptive, "installed_txt", lambda: None)
    assert adaptive.adapt(ink, rows, boxes) == []
    monkeypatch.setattr(adaptive, "installed_txt", lambda: True)
    assert [e["index"] for e in adaptive.adapt(ink, rows, boxes)] == [3]
    assert "style" not in rows[2]


def test_no_partial_changes_on_unbound_targets(monkeypatch):
    adaptive, ink, rows, boxes = bank(monkeypatch)
    with pytest.raises(ValueError, match="unbound"):
        adaptive.adapt(ink, rows, boxes[:-1])
    with pytest.raises(ValueError, match="unbound"):
        adaptive.adapt(ink, rows, boxes, supplementary=-1)


@pytest.mark.parametrize("after", [None, 0.66])
def test_preview_can_veto_a_local_style_match(monkeypatch, after):
    adaptive, ink, rows, boxes = bank(monkeypatch)
    prior = deepcopy(rows)
    monkeypatch.setattr(
        adaptive, "_preview", lambda ink, row, box: after if "style" in row else 0.81
    )
    assert adaptive.adapt(ink, rows, boxes) == []
    assert rows == prior
