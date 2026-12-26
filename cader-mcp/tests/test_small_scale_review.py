"""Synthetic registrations. Never load OCR weights or an engineering page."""

import copy
import hashlib
import importlib
from io import BytesIO

import pytest
from PIL import Image

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
scale = importlib.import_module("cader_mcp.small_scale_review")


def png(data):
    buffer = BytesIO()
    Image.fromarray(data).save(buffer, format="PNG")
    return buffer.getvalue()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def images():
    image = np.full((50, 82), 255, np.uint8)
    image[10:17, 7:17] = 0
    image[30:35, 50:76:2] = 0
    raw = png(image)
    more = png(image.repeat(2, axis=0).repeat(2, axis=1))
    parent = dict(
        schema="cader.small-text.v1",
        rows=[dict(box=[7, 10, 17, 17])],
        review_only=True,
        model_sha256=scale.small_review.PINNED,
        source_sha256=sha(raw),
        pixels_sha256=sha(raw),
        page_origin="top-left",
        size=[82, 50],
        boxes="pixel, xyxy, half open",
        review_attempts=4,
        code_rows=[],
        repeat_rows=[],
    )
    return raw, more, parent


def test_only_disjoint_proposals_run_and_all_attempts_count(monkeypatch):
    raw, hi, parent = images()
    before = copy.deepcopy(parent)
    pool = [
        dict(box=box, rotation=0)
        for box in (
            [33, 33, 45, 45],
            [100, 60, 121, 70],
            [120, 62, 125, 71],
            [125, 60, 152, 70],
            [72, 41, 88, 50],
        )
    ]
    called = []

    def fake(gray, clean, rows):
        assert clean.shape == gray.shape == (100, 164)
        called.append(len(rows))
        for q in rows:
            q.update(binary=["", 0.0], grayscale=["", 0.0])
        return rows

    monkeypatch.setattr(scale.small_read, "recognize", fake)
    monkeypatch.setattr(scale.small_review, "load_model", lambda: None)
    monkeypatch.setattr(scale.small_read, "select", lambda *a: pool)
    result = scale.review(
        raw, hi, parent, packet_sha256=scale.digest(parent), detail_sha256=sha(hi), limit=6
    )
    assert parent == before and called == [2]
    assert result["review_only"] and not result["delivery"]
    assert (result["prior_attempts"], result["additional_attempts"], result["total_attempts"]) == (
        4,
        2,
        6,
    )
    assert [row["box"] for row in result["rows"]] == [pool[1]["box"], pool[3]["box"]]
    assert all(row["review_only"] and row["kind"] == "detail_only" for row in result["rows"])
    assert all("binary" not in q for q in pool)
    assert result["size"] == [164, 100] and result["base_size"] == [82, 50]


def test_depleted_budget_skips_detection_and_adaptation(monkeypatch):
    raw, hi, parent = images()

    def fail(*args):
        pytest.fail("unbudgeted model or inference")

    monkeypatch.setattr(scale.small_review, "load_model", fail)
    monkeypatch.setattr(scale, "adapt", fail)
    out = scale.review(
        raw, hi, parent, packet_sha256=scale.digest(parent), detail_sha256=sha(hi), limit=4
    )
    assert out["rows"] == out["adaptation"]["readings"] == []
    assert out["additional_attempts"] == 0


@pytest.mark.parametrize("limit", [0, False, 3, 1441, 1.2])
def test_reject_invalid_budget(limit):
    a, b, p = images()
    with pytest.raises(ValueError):
        scale.review(a, b, p, packet_sha256=scale.digest(p), detail_sha256=sha(b), limit=limit)


@pytest.mark.parametrize(
    "field",
    [
        "schema",
        "source_sha256",
        "pixels_sha256",
        "size",
        "boxes",
        "page_origin",
        "model_sha256",
        "review_only",
        "review_attempts",
        "packet",
        "detail",
        "raw",
    ],
)
def test_reject_unbound_images_or_queues(field):
    a, b, p = images()
    if field in p:
        p[field] = None
    with pytest.raises(ValueError):
        scale.review(
            a if field != "raw" else b,
            b,
            p,
            packet_sha256="" if field == "packet" else scale.digest(p),
            detail_sha256=sha(a if field == "detail" else b),
            limit=4,
        )


def test_require_ink_alignment_in_both_directions():
    a, b, p = images()
    x, y = scale._png(a, sha(a)), scale._png(b, sha(b))
    scale._check(x, y[:-1, :-1])
    missing = y.copy()
    missing[58:, :] = 255
    extra = y.copy()
    extra[70:, 20:80] = 0
    for bad in (missing, extra, y[3:], np.roll(y, 10, axis=1), np.full_like(y, 255)):
        with pytest.raises(ValueError):
            scale._check(x, bad)


def test_project_fractional_edges_conservatively_and_bound_indices():
    base = [dict(box=[3, 1, 4, 4])]
    items = [dict(box=[4, 0, 6, 7]), dict(box=[8, 0, 10, 7])]
    assert scale._extra(base, items, [7, 4], [13, 7], 10) == items[1:]
    for bad in ([0, 0, 14, 7], [0, 0, 0, 7], [-1, 0, 4, 7], [False, 0, 2, 3]):
        with pytest.raises(ValueError):
            scale._extra(base, [dict(box=bad)], [7, 4], [13, 7], 1)


def test_only_grayscale_png():
    data = png(np.zeros((18, 18, 3), dtype=np.uint8))
    with pytest.raises(ValueError, match="grayscale"):
        scale._png(data, sha(data))
