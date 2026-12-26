"""Offline review fixtures. No actual OCR, native text, CAD or external calls."""

import copy
import hashlib
import importlib
import json
from io import BytesIO

import pytest
from PIL import Image

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pairs = importlib.import_module("cader_mcp.small_scale_pairs")
advice = importlib.import_module("cader_mcp.small_scale_advice")


def encode(image):
    stream = BytesIO()
    Image.fromarray(image).save(stream, format="PNG")
    return stream.getvalue()


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def box(x=10, y=8, w=24, h=8, rot=0):
    return dict(box=[x, y, x + w, y + h], rotation=rot, binary=["X0", 0.67], grayscale=["X1", 0.67])


def fixture():
    m = np.full((48, 96), 255, np.uint8)
    m[8:16, 10:34:2] = 0
    raw = encode(m)
    large = encode(m.repeat(2, axis=0).repeat(2, axis=1))
    first = dict(
        schema="cader.small-text.v1",
        rows=[box()],
        review_only=True,
        model_sha256=pairs.small_review.PINNED,
        source_sha256=sha(raw),
        pixels_sha256=sha(raw),
        page_origin="top-left",
        size=[96, 48],
        boxes="pixel, xyxy, half open",
        review_attempts=7,
        code_rows=[],
        repeat_rows=[],
    )
    added = dict(
        schema="cader.small-detail.v1",
        review_only=True,
        delivery=False,
        packet_sha256=pairs.digest(first),
        detail_sha256=sha(large),
        base_size=first["size"].copy(),
        size=[192, 96],
        boxes=first["boxes"],
        page_origin=first["page_origin"],
        prior_attempts=7,
        additional_attempts=1,
        total_attempts=8,
        rows=[dict(box(80, 32), kind="detail_only", review_only=True)],
    )
    return raw, large, first, added


def view(x=20, y=16, w=48, h=16, rot=0):
    return dict(box=[x, y, x + w, y + h], rotation=rot)


def test_preocr_pairing_ignores_new_direction_and_words():
    _, _, p, d = fixture()
    assert pairs._pairs(p, d, [view(w=24)], 1) == [(0, 0, 0.5)]
    assert pairs._pairs(p, d, [view(w=23)], 1) == []
    assert pairs._pairs(p, d, [dict(view(rot=90), binary=["X1", 1])], 1) == [(0, 0, 1)]
    assert pairs._pairs(p, d, [view(x=68)], 1) == []
    d["size"] = [191, 95]
    assert 0.92 < pairs._pairs(p, d, [view()], 1)[0][-1] < 1


def test_abstain_before_truncating_or_copying_the_prior_queue():
    _, _, p, d = fixture()
    assert not pairs._pairs(p, d, [view(), view(x=21)], 1)
    assert not pairs._pairs(p, d, [view()], 0)
    d["rows"] = [view()]
    assert not pairs._pairs(p, d, [view()], 1)
    d["rows"] = []
    p["rows"].append(box(x=33))
    assert not pairs._pairs(p, d, [view()], 1)
    p["rows"][1] = box(x=34)
    assert pairs._pairs(p, d, [view()], 1)
    p["rows"][0] = dict(box(), binary=["Z", 0.94], grayscale=["Z", 0.97])
    assert not pairs._pairs(p, d, [view()], 1)


@pytest.mark.parametrize(
    "w,h,rot,ok",
    [
        (18, 10, 0, True),
        (17, 10, 0, False),
        (11, 32, 90, False),
        (8, 29, 270, True),
        (24, 6, 180, False),
    ],
)
def test_height_and_aspect_in_primary_direction(w, h, rot, ok):
    _, _, p, d = fixture()
    p["rows"] = [box(w=w, h=h, rot=rot)]
    assert bool(pairs._pairs(p, d, [view(w=w * 2, h=h * 2)], 1)) is ok


@pytest.mark.parametrize("value", [True, -0.01, 2, float("nan"), float("inf")])
def test_invalid_score(value):
    with pytest.raises(ValueError):
        pairs._uncertain(dict(box(), binary=["0", value]))
    with pytest.raises(ValueError):
        advice._gray(dict(box(), grayscale=["0", value]))


def test_revisit_only_eligible_pixels_and_never_project_a_writable_string(monkeypatch):
    a, b, p, d = fixture()
    original = copy.deepcopy((p, d))
    called = []

    def recognize(gray, clean, rows):
        assert gray.shape == clean.shape == (96, 192)
        called.append(rows.copy())
        assert rows == [view()]
        return [dict(view(), grayscale=["Z17", 0.97])]

    monkeypatch.setattr(pairs.small_read, "recognize", recognize)
    monkeypatch.setattr(
        pairs.small_read, "select", lambda *args: [view(x=80, y=32, w=24, h=8), view()]
    )
    monkeypatch.setattr(pairs.small_review, "load_model", lambda: None)
    extra = pairs.review(a, b, p, d, additions_sha256=pairs.digest(d), limit=9)
    assert len(called) == 1 and (p, d) == original
    assert [extra[t] for t in ("prior_attempts", "additional_attempts", "total_attempts")] == [
        8,
        1,
        9,
    ]
    assert not extra["delivery"] and extra["rows"][0]["same_direction"]
    result = advice.advise(p, d, extra, expected_sha256=pairs.digest(extra), limit=9)
    assert result["checks"] == [dict(primary=0, second_view=0, reason="inspect_detail")]
    assert result["review_only"] and not result["delivery"]
    assert all(t not in json.dumps(result) for t in ("Z17", "X1", "X0"))


def test_no_budget_no_detector(monkeypatch):
    a, b, p, d = fixture()
    monkeypatch.setattr(pairs.small_review, "load_model", lambda: pytest.fail("budget"))
    out = pairs.review(a, b, p, d, additions_sha256=pairs.digest(d), limit=8)
    assert out["rows"] == [] and out["total_attempts"] == 8
    assert advice.advise(p, d, out, expected_sha256=pairs.digest(out), limit=8)["checks"] == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("prior_attempts", 8),
        ("total_attempts", 9),
        ("additional_attempts", True),
        ("review_only", False),
        ("delivery", True),
        ("packet_sha256", "a"),
        ("detail_sha256", "b"),
        ("schema", "legacy"),
        ("boxes", "closed"),
        ("base_size", [95, 48]),
        ("size", [191, 96]),
        ("page_origin", "center"),
    ],
)
def test_bind_all_inputs(field, value):
    a, b, p, d = fixture()
    d[field] = value
    with pytest.raises(ValueError):
        pairs.review(a, b, p, d, additions_sha256=pairs.digest(d), limit=8)


@pytest.mark.parametrize("limit", [True, 0, 1441, 7, 8.0])
def test_reject_invalid_or_exhausted_parent(limit):
    a, b, p, d = fixture()
    with pytest.raises(ValueError):
        pairs.review(a, b, p, d, additions_sha256=pairs.digest(d), limit=limit)


@pytest.mark.parametrize(
    "text,confidence,expected",
    [
        ("X1", 1, "same_reading"),
        ("", 0.95, "empty"),
        ("X7", 0.93, "disagreement"),
        ("X7", 0.94, "inspect_detail"),
        ("X7", 0.995, "inspect_detail"),
    ],
)
def test_cautious_diagnostic_not_consensus(text, confidence, expected):
    assert advice._reason(box(), dict(box(), grayscale=[text, confidence])) == expected
    assert (
        advice._reason(box(), dict(box(rot=90), grayscale=[text, confidence]))
        == "direction_conflict"
    )
    assert (
        advice._reason(dict(box(), grayscale=["P", 0.94]), dict(box(), grayscale=["R", 1]))
        == "disagreement"
    )
    assert (
        advice._reason(dict(box(), grayscale=["P", 0.93]), dict(box(), grayscale=["R", 0.97]))
        == "disagreement"
    )


@pytest.mark.parametrize(
    "change",
    [
        dict(primary=1),
        dict(primary=False),
        dict(review_only=1),
        dict(rank=-1),
        dict(rank=True),
        dict(iou=0.99),
        dict(same_direction=False),
        dict(observation=dict(view(x=80), grayscale=["1", 0.6])),
    ],
)
def test_rebuilt_evidence_must_match_even_with_new_digest(change):
    _, _, p, d = fixture()
    row = dict(
        primary=0,
        rank=0,
        review_only=True,
        iou=1.0,
        same_direction=True,
        observation=dict(view(), grayscale=["1", 0.99]),
    )
    body = dict(
        schema="cader.small-pairs.v1",
        delivery=False,
        review_only=True,
        prior_attempts=8,
        total_attempts=9,
        additional_attempts=1,
        rows=[row],
        additions_sha256=pairs.digest(d),
    )
    pin = pairs.digest(body)
    assert advice.advise(p, d, body, expected_sha256=pin)["counts"] == {"inspect_detail": 1}
    row.update(change)
    for code in (pin, pairs.digest(body)):
        with pytest.raises(ValueError):
            advice.advise(p, d, body, expected_sha256=code)
