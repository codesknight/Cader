"""Synthetic slanted geometry and stub recognizers. No OCR weights or CAD."""

import importlib
import math
from copy import deepcopy
from types import SimpleNamespace

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
steep = importlib.import_module("cader_mcp.small_steep")
review = importlib.import_module("cader_mcp.small_review")
numbers = importlib.import_module("cader_mcp.small_number_review")
repeat = importlib.import_module("cader_mcp.small_repeat_review")


def grid(angle):
    return np.array(
        [[20, j, 420, j - round(math.tan(math.radians(angle)) * 400)] for j in range(180, 410, 25)]
    )


@pytest.mark.parametrize("angle", [5, 9, -9, 20, -20])
def test_lines_can_vote_together_even_when_perpendicular(angle):
    lines = grid(angle)
    v = lines[5:].copy()
    v[:, [0, 2]] = -lines[5:, [1, 3]]
    v[:, [1, 3]] = lines[5:, [0, 2]]
    grid_lines = np.vstack([lines[:3], v])
    result = steep._pose(grid_lines)
    assert result[0] == angle and len(result[1]) == len(grid_lines)


@pytest.mark.parametrize("angle", [0, 4, -4, 21, 40])
def test_other_directions_are_left_alone(angle):
    assert steep._pose(grid(angle)) is None


def test_direction_requires_several_long_lines():
    assert steep._pose(grid(9)[:4]) is None
    assert steep._pose(grid(9) // 10) is None
    gray = np.full((600, 700), 255, np.uint8)
    assert steep.direction(gray) is None
    assert steep.direction(255 - gray) is None
    for x, y, r, b in grid(9).tolist():
        cv2.line(gray, (x, y), (r, b), 0, 1)
    result = steep.direction(gray)
    assert result and abs(result[0] - 9) <= 1


def test_proximity_uses_finite_segment():
    lines = np.array([[[10, 10], [90, 10]]], float)
    assert steep._close(40, 20, lines, 10)
    assert not steep._close(200, 10, lines, 10)


def test_rule_cleanup_does_not_edit_source():
    img = np.full((80, 80), 255, np.uint8)
    img[20, :] = 0
    img[:, 30] = 0
    img[52:57, 46:51] = 0
    prior = img.copy()
    page, ink = steep._line_free(img)
    assert np.array_equal(img, prior)
    assert not ink[20].any() and not ink[:, 30].any() and ink.sum() == 25
    assert np.array_equal(page < 148, ink)


@pytest.mark.parametrize("limit", [True, -1, 105, 1.5])
def test_invalid_budget(limit):
    with pytest.raises(ValueError):
        steep.detect(np.full((450, 450), 255, np.uint8), limit=limit)


def test_empty_budget_cannot_load_models(monkeypatch):
    monkeypatch.setattr(steep, "direction", lambda gray: pytest.fail())
    rows, stats = steep.detect(np.full((80, 80), 255, np.uint8), limit=0)
    assert not rows and not stats["attempts"] and not stats["tiles"]


def test_real_projection_keeps_only_owned_interior_boxes(monkeypatch):
    gray = np.full((450, 450), 255, np.uint8)
    gray[140:300:4, 130:310:5] = 0
    prior = gray.copy()
    lines = grid(9).reshape(-1, 2, 2).astype(float)
    monkeypatch.setattr(steep, "direction", lambda gray: (9, lines))

    def detect(view, **options):
        assert options["use_det"] and not options["use_rec"]
        quad = np.array([[0, 0], [30, 0], [30, 13], [0, 13]], float)
        return SimpleNamespace(
            boxes=[quad * np.nan, quad, (quad + 198) * 1.4, (quad + 244) * 1.4, (quad + 270) * 1.4]
        )

    monkeypatch.setattr(steep, "engine", lambda: detect)

    def read(patches):
        assert len(patches) == 2
        return [["测试", 0.8], ["Z2", 0.99]]

    monkeypatch.setattr(steep, "_read", read)
    accepted, stats = steep.detect(gray, limit=2)
    assert stats == dict(angle=9, attempts=2, lines=len(lines), tiles=1)
    (row,) = accepted
    assert row["review_only"] and row["rotation"] == 9 and row["kind"] == "steep_local"
    x, y, r, b = row["box"]
    assert all(0 <= x <= a <= r <= 450 and 0 <= y <= d <= b <= 450 for a, d in row["polygon"])
    assert np.array_equal(prior, gray)


def test_half_open_tile_boundary_has_one_owner(monkeypatch):
    poly = np.array([[40, 20], [60, 20], [60, 32], [40, 32]], float) * 1.4
    monkeypatch.setattr(steep, "engine", lambda: lambda *a, **kw: SimpleNamespace(boxes=[poly]))
    page = np.full((80, 100), 255, np.uint8)

    def run(x):
        cell = dict(view=(0, 0, 100, 80), owner=(x, 0, x + 50, 80))
        return list(
            steep._tile_words(
                page, page, cell, np.array([[[0, 0], [80, 0]]], float), np.eye(3)[:2], -9, (100, 80)
            )
        )

    assert not run(0)
    assert run(50)[0][0]["rotation"] == 351


def test_diagnostics_share_budget_and_never_replace_parent(monkeypatch):
    gray = np.zeros((60, 120), np.uint8)
    parent = dict(rotation=0, box=[10, 10, 60, 24])
    packet = dict(rows=[parent], oblique_rows=[], tall_rows=[], size=[120, 60], review_only=True)
    before = deepcopy(packet)
    part = dict(review_only=True, rotation=0, kind="number_prefix")
    split = dict(covered=[0], parts=[part, dict(part, kind="number_suffix")])
    monkeypatch.setattr(
        numbers, "review", lambda *a, **k: dict(splits=[split], digit_rows=[], total_attempts=4)
    )
    monkeypatch.setattr(
        repeat,
        "review",
        lambda *a, **k: dict(
            repeat_rows=[dict(kind="repeated_code", review_only=True)], total_attempts=30
        ),
    )

    def detect(gray, limit):
        assert limit == 2
        return [dict(kind="steep_local", review_only=True)], dict(attempts=2)

    monkeypatch.setattr(steep, "detect", detect)
    out = review._extend(gray, packet, {}, 32)
    assert packet == before and out["rows"] == [parent]
    assert out["review_attempts"] == 32
    assert len(out["oblique_rows"]) == len(out["repeat_rows"]) == 1
    assert [e["covered"] for e in out["code_rows"]] == [[0], [0]]


@pytest.mark.parametrize(
    "change",
    [
        dict(review_attempts=True),
        dict(review_attempts=2),
        dict(review_attempts=1441),
        dict(rows=[dict(review_only=True)]),
        dict(rows=[dict(polygon=[])]),
        dict(code_rows=[dict(review_only=False)]),
        dict(repeat_rows=[dict(review_only=True)]),
        dict(code_rows=[dict(review_only=True)] * 193, review_attempts=300),
    ],
)
def test_malformed_queue_is_rejected(change):
    packet = dict(
        rows=[{}],
        code_rows=[dict(review_only=True)],
        repeat_rows=[dict(kind="repeated_code", review_only=True)],
        review_attempts=3,
    )
    with pytest.raises(ValueError):
        review.supplements({**packet, **change}, 1440)


def test_old_packet_and_incomplete_new_packet():
    assert review.supplements(dict(rows=[{}]), 960)["review_attempts"] == 1
    with pytest.raises(ValueError):
        review.supplements(dict(rows=[{}], repeat_rows=[]), 960)
