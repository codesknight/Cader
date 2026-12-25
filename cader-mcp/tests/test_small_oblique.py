"""Inclined raster proposals, independent of model files and native source text."""

import hashlib
import importlib

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
so = importlib.import_module("cader_mcp.small_oblique")
assess = importlib.import_module("cader_mcp.small_assess")
review = importlib.import_module("cader_mcp.small_review")
reader = importlib.import_module("cader_mcp.small_read")
fonts = importlib.import_module("cader_mcp.small_font_adapt")


def notes(turn=2):
    block = np.zeros((300, 800), np.uint8)
    for n in range(8):
        cv2.putText(
            block,
            "K3 1205  R2  A23  " + str(n) + " 12 34 56 78 90",
            (65, 66 + n * 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            255,
            2,
            cv2.LINE_AA,
        )
    return 255 - so._rotate(block, -turn)[0]


@pytest.mark.parametrize("tilt", [1, 2, -2])
def test_orientation_in_source_frame(tilt):
    page = notes(tilt)
    angle, gain = so.direction(page[35:240, 70:402])
    assert abs(angle - tilt) < 0.3 and gain > 1.02
    extra = so.propose(page)
    assert len(extra) >= 5
    assert all(row["rotation"] == (-tilt) % 360 and row["review_only"] for row in extra)
    for row in extra:
        x, y, u, v = row["box"]
        assert all(x <= a <= u and y <= b <= v for a, b in row["polygon"])
    assert len(so.propose(page, limit=2)) == 2


def test_no_automatic_upright_relabelling():
    assert not so.propose(notes(0))
    assert not so.propose(np.full((300, 300), 255, dtype=np.uint8))
    for budget in [-1, True, 241]:
        with pytest.raises(ValueError):
            so.propose(notes(), budget)
    with pytest.raises(ValueError):
        so.propose(np.zeros((200, 200, 3), np.uint8))


def test_oblique_and_cardinal_share_budget(tmp_path, monkeypatch):
    page = notes()
    path = tmp_path / "test.png"
    path.write_bytes(cv2.imencode(".png", page)[1].tobytes())
    source = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(
        reader, "detect_review", lambda gray, model, limit: ([dict(rotation=0)] * limit, [])
    )
    monkeypatch.setattr(reader, "_read", lambda images: [["synthetic", 0.9] for _ in images])

    def adapt(gray, rows):
        assert all(e["rotation"] == 0 for e in rows)
        return dict()

    monkeypatch.setattr(fonts, "adapt", adapt)
    data = review.review(path, source, {}, limit=24)
    assert len(data["oblique_rows"]) == 3 and len(data["rows"]) == 21
    assert all(e["grayscale"][0] == "synthetic" and e["review_only"] for e in data["oblique_rows"])
    assert data["pixels_sha256"] == source
    for bound in [0, 2401, True]:
        with pytest.raises(ValueError):
            review.review(path, source, {}, limit=bound)


def test_spare_height_band_is_bounded_and_axis_aware(monkeypatch):
    monkeypatch.setattr(reader, "scores", lambda features, model: [f[0] for f in features])

    def window(x=0, w=35, h=20, turn=0, q=0.8):
        return dict(box=[x, 0, x + w, h], rotation=turn, hits=1, features=[q])

    rows = [
        window(),
        window(2),
        window(44, h=21),
        window(100, h=19),
        window(150, h=22),
        window(200, w=21),
        window(250, w=20, h=32, turn=90),
        window(310, q=0.1),
    ]
    assert reader.tall_windows(rows, [], {}, 0) == []
    prior = [window(2), window(250, w=20, h=31, turn=270)]
    result = reader.tall_windows(rows, prior, {}, 96)
    assert [v["box"] for v in result] == [[44, 0, 79, 21]]
    assert result[0]["review_only"] and result[0]["kind"] == "tall_ink"
    assert len(reader.tall_windows(rows, [], {}, 2)) == 2
    assert len(reader.tall_windows([window(i * 40) for i in range(100)], [], {}, 200)) == 96
    assert all("review_only" not in v for v in rows + prior)


def test_oriented_pair_does_not_consult_ocr_or_reuse_a_window(monkeypatch):
    monkeypatch.setattr(assess, "projected", lambda anchor, transform: anchor)
    entry = dict(height=12, anchor=[12, 21], rotation=359, alignment="LEFT", value="A")
    key = dict(transform=[1], labels=[entry, dict(entry, anchor=[10, 20], value="B")])
    box = dict(rotation=359, polygon=[[10, 10], [50, 11], [50, 21], [10, 20]], binary=["A", 0.99])
    assert list(assess.oriented_pairs(key, [box])) == [(0, None), (1, box)]
    with pytest.raises(ValueError):
        list(assess.oriented_pairs(key, [dict(box, polygon=[[0, 1]])]))
