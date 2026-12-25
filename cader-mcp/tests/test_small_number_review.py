"""Offline diagnostic fixtures. No model, native references or CAD process."""

import importlib
from copy import deepcopy

import pytest

pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
reviewer = importlib.import_module("cader_mcp.small_number_review")


def scene(monkeypatch):
    gray = np.full((100, 180), 255, np.uint8)
    rows, raw = [], []
    for y in (10, 36, 62):
        rows.append(dict(box=[10, y, 54, y + 14], rotation=0))
        raw.append(dict(box=[10, y, 80, y + 14], rotation=0, features=[0.4]))
        # A short horizontal separator. Only its antialiasing touches the number.
        for start, end in [(10, 15), (48, 54), (64, 70), (72, 80)]:
            gray[y : y + 14, start:end] = 0
        gray[y + 5 : y + 8, 56:63] = 0
        gray[y + 5 : y + 8, 63] = 190
    rows.append(dict(box=[110, 10, 118, 24], rotation=270))
    raw.append(dict(box=[110, 10, 118, 24], rotation=0, features=[0.8]))
    packet = dict(
        size=[180, 100],
        rows=rows,
        review_only=True,
        oblique_rows=[dict(box=[4, 4, 30, 20], rotation=358, review_only=True)],
        tall_rows=[dict(box=[130, 40, 170, 61], rotation=0, review_only=True)],
    )
    monkeypatch.setattr(reviewer, "score_rows", lambda image: raw)
    monkeypatch.setattr(reviewer, "scores", lambda features, model: [f[0] for f in features])
    calls = []
    answer = dict(prefix="GROUP-", numbers=["01", "02", "03"], digit="5")

    def recognize(gray, clean, windows):
        result = []
        for row in windows:
            kind = row["kind"]
            calls.append(kind)
            i = (row["box"][1] - 10) // 26
            word = {
                "number_line": answer["prefix"] + answer["numbers"][i],
                "number_prefix": "GROUP-",
                "number_suffix": answer["numbers"][i],
                "axis_digit": answer["digit"],
            }[kind]
            a = answer.get(kind + "_binary", word)
            confidence = answer.get(kind + "_confidence", 0.99)
            result.append(dict(row, binary=[a, confidence], grayscale=[word, confidence]))
        return result

    monkeypatch.setattr(reviewer, "_recognize", recognize)
    return gray, packet, calls, answer


def test_independent_view_preserves_original_packet_and_axis_evidence(monkeypatch):
    gray, packet, calls, _ = scene(monkeypatch)
    snapshot = deepcopy(packet)
    result = reviewer.review(gray, packet, {})
    assert packet == snapshot
    assert result["review_only"] and not result["delivery"]
    assert len(calls) == result["attempts"] == 10
    assert result["total_attempts"] == 16
    assert len(result["rows"]) == 10 and len(result["digit_rows"]) == 1
    assert result["rows"][0] == packet["rows"][-1]  # Original vertical hypothesis remains.
    assert result["rows"][1:3] == packet["oblique_rows"] + packet["tall_rows"]
    assert result["digit_rows"][0]["rotation"] == 0
    assert result["digit_rows"][0]["review_only"]
    assert len(result["splits"]) == 3
    for i, group in enumerate(result["splits"]):
        assert group["covered"] == [i] and group["whole"]["review_only"]
        left, right = group["parts"]
        assert left["review_only"] and right["review_only"]
        assert left["box"][2] == 63 and right["box"][0] == 64
        assert left["grayscale"][0] + right["grayscale"][0] == group["whole"]["grayscale"][0]


@pytest.mark.parametrize(
    "patch",
    [
        dict(numbers=["01", "02", "01"]),
        dict(prefix="GROUP"),
        dict(prefix="OTHER-"),
        dict(number_line_confidence=0.96),
        dict(number_suffix_confidence=0.93),
    ],
)
def test_repeated_codes_need_independent_locations_and_both_halves(monkeypatch, patch):
    gray, packet, calls, answers = scene(monkeypatch)
    answers.update(patch)
    result = reviewer.review(gray, packet, {})
    assert not result["splits"]
    assert result["rows"][:4] == packet["rows"]
    assert result["attempts"] == len(calls)


def test_same_location_cannot_supply_three_separate_votes():
    values = [
        (dict(box=[x, 0, x + 70, 15], grayscale=[f"GROUP-0{x}", 0.99]), [x]) for x in range(3)
    ]
    assert list(reviewer._groups(values)) == []


def test_dark_bridge_or_removed_wire_invalidates_blank_column(monkeypatch):
    gray, _, _, _ = scene(monkeypatch)
    gray[15:18, 63] = 0
    mask = (gray < 150).astype(np.uint8)
    assert not reviewer._parts(gray, mask, [10, 10, 80, 24], 2)
    mask[:, 63] = 0
    assert not reviewer._parts(gray, mask, [10, 10, 80, 24], 2)


@pytest.mark.parametrize(
    "patch",
    [
        dict(axis_digit_binary="8"),
        dict(axis_digit_confidence=0.92),
        dict(digit="O"),
        dict(digit="1214"),
        dict(digit="７"),
    ],
)
def test_axis_review_requires_short_ascii_digits_and_two_readings(monkeypatch, patch):
    gray, packet, _, answers = scene(monkeypatch)
    answers.update(patch)
    assert not reviewer.review(gray, packet, {})["digit_rows"]


@pytest.mark.parametrize("remaining", [0, 1, 3, 4, 5, 6, 7, 9, 10])
def test_every_attempt_including_rejected_halves_costs_a_slot(monkeypatch, remaining):
    gray, packet, calls, answers = scene(monkeypatch)
    answers["number_suffix_confidence"] = 0.3
    result = reviewer.review(gray, packet, {}, limit=6 + remaining)
    assert not result["splits"]
    assert result["attempts"] == len(calls) <= remaining
    assert calls.count("number_suffix") == calls.count("number_prefix")
    assert result["total_attempts"] == 6 + len(calls)
    assert len(result["rows"]) <= result["total_attempts"]


def test_hard_cap_on_extra_windows_for_large_pages(monkeypatch):
    gray, packet, calls, _ = scene(monkeypatch)
    lines = [(reviewer._window([10, 10, 80, 24], "number_line"), [0])] * 500
    axes = [reviewer._window([110, 10, 118, 24], "axis_digit")] * 500
    monkeypatch.setattr(reviewer, "_alternatives", lambda *args: (lines, axes))
    monkeypatch.setattr(
        reviewer,
        "_groups",
        lambda observations: ((row, covered, "GROUP-", "01") for row, covered in observations),
    )
    result = reviewer.review(gray, packet, {})
    assert result["attempts"] == len(calls) == 192
    assert result["total_attempts"] == 198
    assert len(result["splits"]) == len(result["digit_rows"]) == 1


@pytest.mark.parametrize("limit", [True, 0, 5, 1441])
def test_invalid_budget_fails_before_any_recognition(monkeypatch, limit):
    gray, packet, calls, _ = scene(monkeypatch)
    with pytest.raises(ValueError):
        reviewer.review(gray, packet, {}, limit=limit)
    assert not calls


@pytest.mark.parametrize("fault", ["size", "box", "rotation", "marker", "sidecar"])
def test_bad_inputs_cannot_leak_into_horizontal_search(monkeypatch, fault):
    gray, packet, calls, _ = scene(monkeypatch)
    if fault == "size":
        packet["size"][0] += 1
    if fault == "box":
        packet["rows"][0]["box"][0] = -1
    if fault == "rotation":
        packet["rows"][0]["rotation"] = 358
    if fault == "marker":
        packet["rows"][0]["deskew"] = 2
    if fault == "sidecar":
        packet["tall_rows"][0]["review_only"] = False
    with pytest.raises(ValueError):
        reviewer.review(gray, packet, {})
    assert not calls


def test_fixed_orientation_keeps_both_views(monkeypatch):
    gray = np.full((20, 20), 220, np.uint8)
    seen = []

    def reader(images):
        seen.append(images[0].shape)
        return [[str(len(seen)), 0.95]]

    monkeypatch.setattr(reviewer, "_read", reader)
    row = reviewer._window([0, 1, 8, 17], "axis_digit")
    result = reviewer._recognize(gray, (gray < 224).astype(np.uint8), [row])
    assert seen == [(20, 12), (60, 36)]
    assert result[0]["binary"][0] == "1" and result[0]["grayscale"][0] == "2"
    assert result[0]["rotation"] == 0
