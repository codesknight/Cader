"""Local path-only fixtures. Do not load models, CAD or native engineering files."""

import hashlib
import importlib

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("scipy")
pytest.importorskip("pypdfium2")
paths = importlib.import_module("cader_mcp.small_stroke_paths")
review = importlib.import_module("cader_mcp.small_stroke_review")


def line(points, starts=(0,)):
    xy = np.array(points, dtype=float)
    return paths.Stroke(tuple((*xy.min(axis=0), *xy.max(axis=0))), xy, starts)


def example(x, y):
    return line([(x, y), (x + 5, y), (x + 1, y + 12)])


def sample(other="77"):
    strokes = {}
    checks = []
    image = np.full((100, 120), 255, np.uint8)
    for i, text in enumerate(("77", other)):
        y = 6 + 25 * i
        strokes[3 * i] = example(10, y)
        strokes[3 * i + 1] = example(18, y)
        checks.append(
            dict(
                observation=dict(
                    rotation=0,
                    box=[8, y - 2, 25, y + 14],
                    binary=[text, 0.98],
                    grayscale=[text, 0.96],
                ),
                primary=None,
                rank=i,
                reason="additional",
                review_only=True,
            )
        )
    strokes[8] = example(10, 60)
    strokes[9] = example(20, 60)
    strokes[10] = line([(20, 56), (110, 56)])
    for obj in strokes.values():
        cv2.polylines(image, [obj.points.astype("int32")], False, 0, 3)
    occupied = np.array([c["observation"]["box"] for c in checks])
    return image, strokes, checks, occupied


PROFILE = dict(height_254=6, pen_254=2)


def test_support_requires_two_different_windows_and_never_infers_content():
    gray, strokes, checks, boxes = sample()
    results = paths.select(gray, strokes, PROFILE, boxes, checks, 20)
    assert len(results) == 1
    assert results[0]["parts"] == [8, 9]
    assert results[0]["digit_support"] and results[0]["witnesses"] == 2
    assert results[0]["box"] == [8, 58, 27, 74]
    assert not set(results[0]).intersection({"original", "text", "candidate", "value"})
    assert not paths.select(gray, strokes, PROFILE, boxes, checks[:1], 20)
    assert not paths.select(gray, strokes, PROFILE, boxes, [checks[0], checks[0]], 20)
    assert not paths.select(gray, strokes, PROFILE, boxes, sample("ZZ")[2], 20)
    assert not paths.select(gray, strokes, PROFILE, boxes, checks, 0)
    assert not paths.select(gray, strokes, PROFILE, np.vstack((boxes, [9, 59, 13, 63])), checks, 1)
    checks[1]["observation"]["binary"][1] = 0.93
    assert not paths.select(gray, strokes, PROFILE, boxes, checks, 1)


def test_cluster_stops_at_border_wire_new_line_or_order_break():
    strokes = {0: example(10, 10), 1: example(21, 10)}
    assert paths._run(strokes, 0, {0, 1}, 12) == (0, 1)
    for t in (
        example(20, 20),
        example(46, 10),
        line([(14, 11), (85, 11)]),
        line([(18, 9), (30, 9), (30, 21), (18, 21), (18, 9)]),
    ):
        strokes[1] = t
        assert paths._run(strokes, 0, {0, 1}, 12) == (0, 0)
    assert paths._run({0: strokes[0], 2: example(21, 10)}, 0, {0, 2}, 12) == (0, 0)


def test_mask_cannot_create_ink_join_subpaths_or_retain_neighboring_lines():
    gray = np.full((32, 32), 255, np.uint8)
    gray[4:26, 5:9] = 0
    gray[4:26, 21:25] = 0
    gray[12:16, :] = 0
    saved = gray.copy()
    strokes = {0: line([(7, 5), (7, 24), (23, 5), (23, 24)], (0, 2))}
    row = dict(box=[2, 2, 29, 28], parts=[0])
    masked = paths.isolate(gray, strokes, row, 12)
    assert masked is not None and masked.min() == 0
    assert np.all(masked >= gray[2:28, 2:29])
    assert masked[:, 12:16].min() == 255
    assert np.array_equal(gray, saved)
    gray[:, 20:26] = 255
    assert paths.isolate(gray, strokes, row, 12) is None


def fixture():
    gray, strokes, checks, _ = sample()
    parent = dict(
        schema="cader.small-text.v1",
        review_only=True,
        model_sha256=review.small_review.PINNED,
        source_sha256="a" * 64,
        pixels_sha256="a" * 64,
        boxes="pixel, xyxy, half open",
        page_origin="top-left",
        size=[60, 50],
        rows=[],
        code_rows=[],
        repeat_rows=[],
        review_attempts=3,
    )
    view = dict(
        profiles=[PROFILE],
        source_sha256="b" * 64,
        pixels_sha256=hashlib.sha256(gray).hexdigest(),
        size=[120, 100],
        dpi=508,
        review_only=True,
        delivery=False,
    )
    packet = dict(
        schema="cader.vector-review.v1",
        view=view,
        packet_sha256=review.digest(parent),
        checks=checks,
        prior_attempts=3,
        additional_attempts=2,
        total_attempts=5,
        review_only=True,
        delivery=False,
    )
    return gray, strokes, parent, packet


def test_exact_budget_binds_parent_and_both_views(monkeypatch):
    gray, strokes, parent, packet = fixture()
    pin = review.digest(packet)
    seen = []

    def read(images):
        seen.append(len(images))
        return [["A7" if len(seen) == 1 else "7", 0.999]]

    monkeypatch.setattr(review.small_read, "_read", read)
    monkeypatch.setattr(paths, "collect", lambda *a: strokes)
    monkeypatch.setattr(review.small_vector_view, "render", lambda *a, **k: (gray, packet["view"]))

    def run(limit, first=parent, second=packet):
        return review.review(b"pdf", first, second, expected_sha256=pin, limit=limit)

    assert run(5) is None
    for limit in (4, True, 1441):
        with pytest.raises(ValueError):
            run(limit)
    with pytest.raises(ValueError):
        run(6, dict(parent, rows=[{}]))
    with pytest.raises(ValueError):
        run(6, second=dict(packet, review_only=False))
    assert seen == []
    actual = run(6)
    assert seen == [1, 1]
    assert actual["total_attempts"] == 6 and actual["additional_attempts"] == 1
    assert actual["review_only"] and not actual["delivery"]
    assert actual["checks"][0]["reason"] == "disagreement"
    assert actual["checks"][0]["original"][0] == "A7"
    assert review.digest(packet) == pin
    monkeypatch.setattr(review.small_vector_view, "render", lambda *a, **k: None)
    with pytest.raises(ValueError, match="different stroke view"):
        run(6)


@pytest.mark.parametrize(
    ("first", "other", "reason"),
    [
        ("77", "77", "same_reading"),
        ("A7", "7", "disagreement"),
        ("B5", "85", "disagreement"),
        ("7", "", "empty"),
        ("", "7", "empty"),
    ],
)
def test_shared_model_never_certifies_or_drops_an_identifier(first, other, reason):
    assert review._reason([first, 0.98], [other, 1]) == reason
    with pytest.raises(ValueError):
        review._reason([first, 2], [other, 1])


def test_unregistered_page_and_mixed_font_profiles_decline():
    _, _, parent, packet = fixture()
    with pytest.raises(ValueError):
        review._occupied(dict(parent, size=[50, 50]), packet, dict(groups=[]))
    packet["view"]["profiles"].append(dict(height_254=7, pen_254=3))
    assert review.review(b"", parent, packet, expected_sha256=review.digest(packet)) is None
    assert not paths.collect(b"", packet["view"])
    assert not paths.select(None, {}, PROFILE, None, None, 1)
