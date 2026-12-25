"""Small image tests without OCR model weights or CAD."""

import importlib
from copy import deepcopy

import pytest

pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
rr = importlib.import_module("cader_mcp.small_repeat_review")


def sample():
    tile = np.random.default_rng(39).integers(0, 2, (16, 24), dtype=np.uint8) * 255
    gray = np.full((96, 200), 255, np.uint8)
    rows = []
    for i, x in enumerate([8, 44, 80, 116, 152]):
        gray[24:40, x : x + 24] = tile
        if i < 2:
            rows.append(
                dict(
                    rotation=0, box=[x, 24, x + 24, 40], binary=["Z2", 0.97], grayscale=["Z2", 0.96]
                )
            )
    gray[24:40, 141:145] = 0
    return gray, dict(rows=rows, total_attempts=20, review_only=True, delivery=False)


def test_dual_vote_and_prefix_clearance(monkeypatch):
    gray, packet = sample()
    prior = deepcopy(packet)

    def recognize(page, mask, proposals):
        assert {e["box"][0] for e in proposals} == {80, 152}
        return [
            dict(e, binary=["Z2", 1], grayscale=["Z2" if e["box"][0] == 80 else "Z3", 1])
            for e in proposals
        ]

    monkeypatch.setattr(rr, "_recognize", recognize)
    out = rr.review(gray, packet)
    assert packet == prior and np.array_equal(gray, sample()[0])
    assert out["total_attempts"] == 22 and out["attempts"] == 2
    assert out["review_only"] and not out["delivery"]
    (extra,) = out["repeat_rows"]
    assert extra["box"] == [80, 24, 104, 40] and extra["review_only"]
    assert out["rows"][:2] == prior["rows"] and out["rows"][-1] == extra


@pytest.mark.parametrize(
    "condition",
    ["low", "direction", "overlap", "numeric", "empty", "duplicate", "exhausted", "flat"],
)
def test_skip_unsafe_or_unneeded_search(monkeypatch, condition):
    gray, packet = sample()
    rows = packet["rows"]
    if condition == "low":
        rows[1]["grayscale"][1] = 0.83
    if condition == "direction":
        rows[1]["rotation"] = 90
    if condition == "overlap":
        rows[1]["box"] = [9, 24, 33, 40]
    if condition == "numeric":
        for row in rows:
            row["grayscale"][0] = "52"
    if condition == "empty":
        rows.clear()
    if condition == "duplicate":
        rows[1] = rows[0].copy()
    if condition == "exhausted":
        packet["total_attempts"] = 1440
    if condition == "flat":
        gray[:] = 255
    monkeypatch.setattr(
        rr, "_recognize", lambda g, c, proposals: pytest.fail() if proposals else []
    )
    out = rr.review(gray, packet)
    assert out["rows"] == rows and out["attempts"] == 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("total_attempts", 1),
        ("total_attempts", True),
        ("total_attempts", 1441),
        ("review_only", False),
        ("delivery", True),
    ],
)
def test_account_for_attempts_not_just_successes(field, value):
    gray, packet = sample()
    packet[field] = value
    with pytest.raises(ValueError):
        rr.review(gray, packet)


def test_one_slot_and_invalid_box(monkeypatch):
    gray, packet = sample()
    monkeypatch.setattr(rr, "_recognize", lambda g, c, proposals: [])
    assert rr.review(gray, packet, limit=21)["total_attempts"] == 21
    packet["rows"][0]["box"][0] = -2
    with pytest.raises(ValueError):
        rr.review(gray, packet)
