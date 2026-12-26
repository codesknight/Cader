"""Synthetic line work, including a real pass through path ranking and isolation."""

import hashlib
import importlib
from copy import deepcopy

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("scipy")
pytest.importorskip("pypdfium2")
model = importlib.import_module("cader_mcp.small_digit_evidence")
stroke = model.small_stroke_review


def path(points):
    coords = np.asarray(points, dtype=float)
    return model.drawing.Stroke(tuple((*coords.min(axis=0), *coords.max(axis=0))), coords, (0,))


def digit(x, y):
    return path(np.asarray([(0, 3), (1, 1), (4, 0), (7, 2), (7, 5), (0, 12), (7, 12)]) + (x, y))


def sample():
    checks = []
    paths = {}
    for i, word in enumerate(("A2", "B2", "C2")):
        y = 7 + 30 * i
        paths[3 * i] = path([(6, y), (7, y + 12), (9, y)])
        paths[3 * i + 1] = digit(13, y)
        checks.append(
            dict(
                rank=i,
                reason="additional",
                primary=None,
                review_only=True,
                observation=dict(
                    box=[4, y - 2, 22, y + 14],
                    rotation=0,
                    grayscale=[word, 0.98],
                    binary=[word, 0.99],
                ),
            )
        )
    paths[15] = path([(17, 102), (15, 116), (13, 107), (12, 111)])
    paths[16] = digit(19, 103)
    paths[17] = path([(17, 102), (28, 102)])
    row = dict(
        box=[10, 100, 28, 118],
        parts=[15, 16],
        rotation=0,
        original=["72", 0.83],
        isolated=["V2", 0.85],
        review_only=True,
    )
    return paths, checks, row


def hints(paths, checks, row, blocked=()):
    return model._suggest(paths, 12, checks, [row], blocked)


def test_preserve_both_whole_readings_and_protected_prefix():
    paths, checks, row = sample()
    saved = deepcopy((checks, row))
    result = hints(paths, checks, row)
    assert result == [
        dict(
            stroke_index=0,
            reason="under_overline",
            at=1,
            view="original",
            detail_indices=[0, 1, 2],
            review_only=True,
        )
    ]
    assert (checks, row) == saved
    assert not hints(paths, checks, row, {0})
    assert model._extent(row, paths, 2) == [17, 101, 28, 117]
    with pytest.raises(ValueError, match="outside"):
        model._extent(row, paths, 4)
    paths[15] = path(paths[15].points[::-1])
    assert hints(paths, checks, row) == result


@pytest.mark.parametrize(
    "change",
    (
        "no_bar",
        "line_gap",
        "vertical",
        "straight",
        "extra_dot",
        "reordered",
        "missing",
        "wrong_end",
        "low",
        "leading_space",
        "long_word",
        "extra_path",
        "weak_shape",
    ),
)
def test_no_shortening_a_designation(change):
    paths, checks, row = sample()
    if change == "no_bar":
        del paths[17]
    if change == "line_gap":
        paths[17] = path([(18, 102), (28, 102)])
    if change == "vertical":
        paths[17] = path([(17, 102), (17, 112)])
    if change == "straight":
        paths[15] = path([(17, 102), (15, 109), (13, 112), (12, 116)])
    if change == "extra_dot":
        paths[18] = path([(17, 113), (17, 115)])
    if change == "reordered":
        paths[13] = paths.pop(17)
    if change == "missing":
        row["isolated"][0] = ""
    if change == "wrong_end":
        row["original"][0] = "73"
    if change == "low":
        row["original"][1] = 0.69
    if change == "leading_space":
        row["original"][0] = " 72"
    if change == "long_word":
        row["original"][0] = "Q72"
    if change == "extra_path":
        row["parts"].append(17)
    if change == "weak_shape":
        paths[16] = path([(19, 103), (26, 103), (19, 115)])
    assert not hints(paths, checks, row)


@pytest.mark.parametrize(
    "change", ("few", "duplicate", "single_context", "ambiguous", "uncertain", "clipped", "shifted")
)
def test_support_requires_disjoint_locations_and_unambiguous_codes(change):
    paths, checks, row = sample()
    if change == "few":
        checks.pop()
    if change == "duplicate":
        checks[2] = deepcopy(checks[0])
    if change == "single_context":
        for c in checks:
            for view in ("grayscale", "binary"):
                c["observation"][view][0] = "A2"
    if change == "ambiguous":
        for view in ("grayscale", "binary"):
            checks[2]["observation"][view][0] = "B3"
    if change == "uncertain":
        checks[0]["observation"]["binary"][1] = 0.93
    if change == "clipped":
        checks[0]["observation"]["box"][2] = 17
    if change == "shifted":
        paths[7] = path(paths[7].points[::-1])
    assert not hints(paths, checks, row)


def test_conflict_only_when_clean_single_digit_has_witnesses():
    paths, checks, row = sample()
    del paths[15], paths[17]
    row.update(parts=[16], original=["工", 0.53], isolated=["2", 0.98])
    (hit,) = hints(paths, checks, row)
    assert hit["at"] == 0 and hit["reason"] == "isolated_conflict" and hit["view"] == "isolated"
    for text in ("A", "壹贰", "２", "/", "2"):
        assert not hints(paths, checks, dict(row, original=[text, 0.5]))
    assert not hints(paths, checks, dict(row, original=["工", 0.84]))
    assert not hints(paths, checks, dict(row, isolated=["2", 0.92]))
    paths[18] = path([(12, 105), (14, 105)])
    assert not hints(paths, checks, row)


def packets(monkeypatch):
    paths, checks, row = sample()
    gray = np.full((140, 90), 255, np.uint8)
    for s in paths.values():
        cv2.polylines(gray, [s.points.astype("int32")], False, 0, 3)
    p = dict(
        schema="cader.small-text.v1",
        review_only=True,
        model_sha256=stroke.small_review.PINNED,
        source_sha256="a" * 64,
        pixels_sha256="a" * 64,
        boxes="pixel, xyxy, half open",
        page_origin="top-left",
        size=[45, 70],
        rows=[],
        code_rows=[],
        repeat_rows=[],
        review_attempts=3,
    )
    view = dict(
        profiles=[dict(height_254=6, pen_254=2)],
        source_sha256="b" * 64,
        pixels_sha256=hashlib.sha256(gray).hexdigest(),
        size=[90, 140],
        dpi=508,
        review_only=True,
        delivery=False,
    )
    q = dict(
        schema="cader.vector-review.v1",
        view=view,
        packet_sha256=stroke.digest(p),
        checks=checks,
        prior_attempts=3,
        additional_attempts=3,
        total_attempts=6,
        review_only=True,
        delivery=False,
    )
    v = dict(
        schema="cader.stroke-review.v1",
        packet_sha256=stroke.digest(q),
        view=view,
        boxes=p["boxes"],
        page_origin=p["page_origin"],
        prior_attempts=6,
        additional_attempts=1,
        total_attempts=7,
        checks=[row],
        review_only=True,
        delivery=False,
    )
    monkeypatch.setattr(model.drawing, "collect", lambda *args: paths)
    monkeypatch.setattr(model.small_vector_view, "render", lambda *args, **kwargs: (gray, view))
    monkeypatch.setattr(stroke.small_read, "_read", lambda *args: pytest.fail("unexpected OCR"))
    monkeypatch.setattr(stroke.small_read, "recognize", lambda *args: pytest.fail("unexpected OCR"))
    return p, q, v


def test_bound_review_spends_no_slots_and_leaves_receipts_unchanged(monkeypatch):
    p, q, v = packets(monkeypatch)
    pin = stroke.digest(v)
    result = model.review(b"", p, q, v, expected_sha256=pin, limit=7)
    assert result["review_only"] and not result["delivery"]
    assert result["total_attempts"] == 7 and result["additional_attempts"] == 0
    assert result["stroke_sha256"] == pin
    assert result["checks"][0]["component_box"] == [17, 101, 28, 117]
    assert (p["boxes"], p["page_origin"], q["view"]) == (
        result["boxes"],
        result["page_origin"],
        result["view"],
    )
    assert (stroke.digest(p), stroke.digest(q), stroke.digest(v)) == (
        q["packet_sha256"],
        v["packet_sha256"],
        pin,
    )
    for limit in (True, 6, 1441):
        with pytest.raises(ValueError):
            model.review(b"", p, q, v, expected_sha256=pin, limit=limit)
    with pytest.raises(ValueError):
        model.review(b"", p, q, v, expected_sha256="0" * 64)
    with pytest.raises(ValueError):
        model.review(b"", p, dict(q, delivery=True), v, expected_sha256=pin)
    monkeypatch.setattr(model.small_vector_view, "render", lambda *args, **kwargs: None)
    with pytest.raises(ValueError, match="different digit view"):
        model.review(b"", p, q, v, expected_sha256=pin)


def test_forged_geometry_fails_even_with_updated_checksum(monkeypatch):
    p, q, v = packets(monkeypatch)
    v["checks"][0]["parts"] = [16]
    with pytest.raises(ValueError, match="different digit path sequence"):
        model.review(b"", p, q, v, expected_sha256=stroke.digest(v))
    monkeypatch.setattr(model.drawing, "collect", lambda *args: {})
    with pytest.raises(ValueError, match="missing digit path evidence"):
        model.review(b"", p, q, v, expected_sha256=stroke.digest(v))
