"""Synthetic ink patterns only. No training corpus or OCR weights required."""

import importlib
from copy import deepcopy

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
sp = importlib.import_module("cader_mcp.small_spaced")
review = importlib.import_module("cader_mcp.small_review")


def stripe(count=2, pitch=14, slots=2):
    patch = np.full((16, int(pitch * (count + (count - 1) * slots / 2))), 255, np.uint8)
    for i in range(count):
        x = int(i * pitch * (1 + slots / 2))
        patch[:, x : x + pitch : 2] = 0
        patch[7:10, x : x + pitch] = 0
    return patch


def sample(angle=0, *, pitch=14, slots=2, split=True):
    page = np.full((210, 240), 255, np.uint8)
    rows = []

    def add(box, word, turn):
        rows.append(dict(box=list(box), rotation=turn, grayscale=[word, 0.99], binary=[word, 0.99]))

    for i, word in enumerate(("信号", "装置", "复位")):
        y = i * 26 + 8
        page[y : y + 16, 10 : 10 + pitch * 2] = stripe(pitch=pitch, slots=0)
        add((10, y, 10 + pitch * 2, y + 16), word, 0)
    patch = stripe(pitch=pitch, slots=slots)
    x, y = 115, 102
    img = np.rot90(patch, angle // 90)
    b, r = y + img.shape[0], x + img.shape[1]
    page[y:b, x:r] = img
    if not split:
        add([x, y, r, b], "电流", angle)
    elif angle:
        add([x, y, r, y + pitch], "流", 0)
        add([x, b - pitch, r, b], "电", 270)
    else:
        add([x, y, x + pitch, b], "电", 90)
        add([r - pitch, y, r, b], "流", 0)
    return page, rows, [x, y, r, b]


@pytest.mark.parametrize("angle", [0, 90])
@pytest.mark.parametrize("pitch", [12, 14, 16])
@pytest.mark.parametrize("slots", [1, 2, 3])
def test_spaced_ideographs_use_original_coordinates_and_page_pitch(
    monkeypatch, angle, pitch, slots
):
    gray, rows, box = sample(angle, pitch=pitch, slots=slots)
    before = deepcopy(rows)

    def read(views):
        assert len(views) == 2
        assert all(v.shape[1] > v.shape[0] for v in views)
        return [["电流", 0.99], ["电流", 0.88]]

    monkeypatch.setattr(sp, "_read", read)
    proposed, used = sp.detect(gray, rows, limit=7)
    assert rows == before
    assert used == 1 and len(proposed) == 1
    entry = proposed[0]
    assert entry["review_only"] and entry["kind"] == "spaced_han"
    assert entry["pitch"] == pitch and entry["witnesses"] == 3
    assert entry["proposal"] == "电" + " " * slots + "流"
    assert entry["grayscale"] == ["电流", 0.99]
    assert entry["rotation"] == angle and entry["box"] == box and entry["fragments"] == [3, 4]


def test_existing_word_reuses_votes_and_charges_one_diagnostic_slot(monkeypatch):
    gray, rows, _ = sample(90, split=False)
    monkeypatch.setattr(sp, "_read", lambda *_: pytest.fail("extra OCR"))
    assert sp.detect(gray, rows, limit=0) == ([], 0)
    result, used = sp.detect(gray, rows, limit=1)
    assert used == 1 and result[0]["proposal"] == "电  流"
    assert result[0]["fragments"] == [3]


@pytest.mark.parametrize("problem", ["rule", "duplicate", "too-few", "outlier", "blank"])
def test_no_merge_across_cells_or_uncalibrated_fonts(monkeypatch, problem):
    gray, rows, box = sample()
    if problem == "rule":
        gray[:, box[0] + 20 : box[0] + 22] = 0
    elif problem == "duplicate":
        rows[0]["grayscale"] = rows[1]["grayscale"]
    elif problem == "too-few":
        rows.pop(0)
    elif problem == "outlier":
        rows[0]["box"][2] -= 9
    elif problem == "blank":
        gray[:] = 255
    monkeypatch.setattr(sp, "_read", lambda *_: pytest.fail("unsupported label"))
    assert sp.detect(gray, rows, limit=96) == ([], 0)


@pytest.mark.parametrize(
    "votes",
    [
        [["电号", 0.99], ["电流", 0.99]],
        [["电流", 0.94], ["电流", 0.90]],
        [["电5", 0.99], ["电5", 0.99]],
        [["电流表", 0.99], ["电流表", 0.99]],
        [["电流", float("nan")], ["电流", 0.99]],
        [["电 流", 1.0], ["电 流", 1.0]],
    ],
)
def test_disagreements_digits_and_bad_evidence_are_charged_and_dropped(monkeypatch, votes):
    gray, rows, _ = sample()
    monkeypatch.setattr(sp, "_read", lambda _: votes)
    assert sp.detect(gray, rows, limit=1) == ([], 1)


def test_short_result_cannot_shift_ocr_pairs(monkeypatch):
    gray, rows, _ = sample()
    monkeypatch.setattr(sp, "_read", lambda _: [["电流", 0.99]])
    with pytest.raises(ValueError, match="incomplete"):
        sp.detect(gray, rows, limit=1)


@pytest.mark.parametrize(
    "problem", ["negative", "fraction", "box", "rotation", "dtype", "channels"]
)
def test_invalid_windows(problem):
    gray, rows, _ = sample()
    if problem == "box":
        rows[-1]["box"][0] = -1
    if problem == "rotation":
        rows[-1]["rotation"] = 45
    if problem == "dtype":
        gray = gray.astype(float)
    if problem == "channels":
        gray = gray[:, :, None]
    with pytest.raises(ValueError):
        sp.detect(gray, rows, limit={"negative": -1, "fraction": 1.5}.get(problem, 3))


def test_extreme_spacing_and_uncertain_half_slots_rejected():
    assert not sp._spacing(stripe(slots=5), "电流", 14)
    assert not sp._spacing(stripe(slots=1.5), "电流", 14)
    assert not sp._spacing(stripe(slots=0), "电流", 14)


def test_spaced_uses_remaining_slots_after_all_existing_review(monkeypatch):
    gray, rows, _ = sample()
    packet = dict(rows=rows, oblique_rows=[], tall_rows=[])
    numbers = importlib.import_module("cader_mcp.small_number_review")
    repeats = importlib.import_module("cader_mcp.small_repeat_review")
    steep = importlib.import_module("cader_mcp.small_steep")
    monkeypatch.setattr(numbers, "review", lambda *a, **k: dict(splits=[], digit_rows=[]))
    monkeypatch.setattr(repeats, "review", lambda *a, **k: dict(repeat_rows=[], total_attempts=29))
    monkeypatch.setattr(steep, "detect", lambda *a, **k: ([], dict(attempts=2)))

    def read(image, primary, limit):
        assert limit == 1 and primary is rows
        return [dict(kind="spaced_han", review_only=True)], 1

    monkeypatch.setattr(sp, "detect", read)
    result = review._extend(gray, packet, {}, 32)
    assert result["rows"] is rows and result["review_attempts"] == 32
    assert len(result["spaced_rows"]) == 1


def test_budget_envelope_rejects_unbound_and_disguised_rows():
    s = dict(review_only=True, kind="spaced_han")
    current = dict(rows=[{}], review_attempts=2, code_rows=[], repeat_rows=[], spaced_rows=[s])
    assert review.supplements(current, 2)["spaced_rows"] == [s]
    for change in [
        dict(spaced_rows=[dict(s, review_only=False)]),
        dict(spaced_rows=[dict(s, kind="other")]),
        dict(spaced_rows=[s] * 97, review_attempts=99),
        dict(review_attempts=1),
        dict(rows=[dict(kind="spaced_han")]),
    ]:
        with pytest.raises(ValueError):
            review.supplements({**current, **change}, 960)
    with pytest.raises(ValueError):
        review.supplements(dict(rows=[], spaced_rows=[]), 960)
