"""Synthetic, offline fixtures only. No local OCR weights are used in CI."""

import hashlib
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from cader_mcp import small_notes_adapt as adapt
from cader_mcp import small_notes_capture as capture


@pytest.mark.parametrize("limit", [True, 0, -1, 2049, 12.5])
def test_invalid_budget_precedes_decoding_or_model_loading(limit):
    with pytest.raises(ValueError):
        capture.capture(b"test", expected_sha256="f" * 64, limit=limit)


def test_mismatched_image_digest_precedes_optional_imports():
    with pytest.raises(ValueError):
        capture.capture(b"test", expected_sha256="a" * 64)


def test_missing_or_truncated_model_never_calls_a_downloader(monkeypatch):
    monkeypatch.setattr(capture, "find_spec", lambda _: None)
    with pytest.raises(ValueError):
        capture._model_bytes()
    monkeypatch.setattr(capture, "find_spec", lambda _: SimpleNamespace(origin=__file__))
    with pytest.raises(ValueError):
        capture._model_bytes()


def test_wrong_model_digest_is_rejected_even_with_expected_length(monkeypatch):
    stub = SimpleNamespace(
        is_file=lambda: True,
        stat=lambda: SimpleNamespace(st_size=21_234_383),
        read_bytes=lambda: b"not pinned",
    )

    class ModelPath:
        def __truediv__(self, item):
            return self if item == "models" else stub

    monkeypatch.setattr(capture, "find_spec", lambda _: SimpleNamespace(origin="local"))
    monkeypatch.setattr(capture, "Path", lambda _: SimpleNamespace(parent=ModelPath()))
    with pytest.raises(ValueError):
        capture._model_bytes()


def test_missing_fields_or_changed_receipt_fail_before_replay():
    for record in ({}, {"schema": "other"}):
        with pytest.raises(ValueError):
            capture.replay(
                b"x", record, expected_sha256="0" * 64, capture_sha256=adapt.digest(record)
            )
    with pytest.raises(ValueError):
        capture.replay(b"", {}, expected_sha256="0" * 64, capture_sha256="1" * 64)


def test_extra_reads_have_both_a_page_and_a_supplement_limit():
    cache = dict(groups=[dict(ends=[]), dict(partner=1, local=dict(clips=[0, 1]))])
    assert capture._cost(cache, 3, 53) == 53
    with pytest.raises(ValueError):
        capture._cost(cache, 3, 52)
    with pytest.raises(ValueError):
        capture._cost(dict(groups=[dict(ends=[])] * 21), 21, capture.MAX_READS)


@pytest.fixture
def vision():
    np = pytest.importorskip("numpy")
    cv2 = pytest.importorskip("cv2")
    return np, cv2


@pytest.mark.parametrize("file_type", ["blank", "broken", "jpeg"])
def test_reject_non_png_or_no_oblique_notes_before_model_loading(vision, monkeypatch, file_type):
    np, cv2 = vision
    plain = np.full((120, 240), 255, np.uint8)
    ext = ".jpg" if file_type == "jpeg" else ".png"
    raw = cv2.imencode(ext, plain)[1].tobytes()
    if file_type == "broken":
        raw = raw[:32]
    monkeypatch.setattr(capture, "_Reader", lambda: pytest.fail("unexpected reader load"))
    with pytest.raises(ValueError):
        capture.capture(raw, expected_sha256=hashlib.sha256(raw).hexdigest())


def test_margin_view_clips_to_true_frame_instead_of_filling_missing_ink(vision):
    np, _ = vision
    gray = np.arange(20 * 40).reshape(20, 40).astype("uint8")
    row = dict(frame=[0, 0, 40, 20], interval=[0, 0, 40, 20], deskew=0.0)
    (patch,) = capture._crops(gray, [row])
    actual = capture._view(patch, "margin", row)
    assert np.array_equal(actual, capture._tile(255 - gray, pad=1))


def test_flat_patches_cannot_corroborate_similar_ocr(vision):
    np, _ = vision
    patch = np.zeros((29, 100), np.uint8)
    assert capture._registration(patch, patch) is None


def test_ctc_coordinates_keep_repeated_letters_separated_by_blanks(vision):
    np, _ = vision
    net = object.__new__(capture._Reader)
    net.chars = ["", "甲", "乙", "丙", "丁"]
    seq = np.array([0, 1, 1, 0, 1, 2, 0])
    scores = np.eye(5)[seq]
    reading, marks = net._decode(scores, 4, True)
    assert reading == ["甲甲乙", 1]
    assert [m[0] for m in marks] == [6, 18, 22]
    assert all(m[3][0] == [m[1], 1] for m in marks)
    scores[0, 0] = float("nan")
    with pytest.raises(ValueError):
        net._decode(scores, 4, True)


def test_reader_reuses_only_pixel_identical_views_and_restores_order(vision):
    np, _ = vision
    batches = []

    def run(_, args):
        data = args["input"]
        batches.append(data.shape)
        scores = np.zeros((len(data), 2, 5))
        for j, im in enumerate(data):
            scores[j, :, 1 if im[0, 0, 0] > 0 else 2] = 1
        return [scores]

    net = object.__new__(capture._Reader)
    net.input = "input"
    net.net = SimpleNamespace(run=run)
    net.chars = ["", "甲", "乙", "丙", "丁"]
    dark = np.zeros((16, 120), np.uint8)
    light = np.full((16, 60), 255, np.uint8)
    res = net.read([dark, light, light.copy()])
    assert [v[0][0] for v in res] == ["乙", "甲", "甲"]
    assert batches == [(2, 3, 48, 360)]


class FakeReader:
    def __init__(self, text):
        self.text = text
        self.batches = []

    def read(self, images, *, align=False):
        self.batches.append(len(images))
        # A narrow callout has a weak first character. All its expanded views
        # support exactly the same suffix. Paragraphs receive a final substitution.
        edge = len(self.text) < 10
        word = self.text
        if len(self.batches) > 10:
            word = word[1:] if edge else word[:-1] + "通"
        marks = []
        if align:
            for i, c in enumerate(word):
                p = 0.4 if edge and i == 0 else 0.92
                other = "甲" if c != "甲" else "乙"
                marks.append(((12 * i + 13) * 3, c, p, [[c, p], [other, 0.04]]))
        return [([word, 0.95], marks) for _ in images]


def setup_page(vision, monkeypatch, text="误测试文字"):
    from cader_mcp import small_oblique

    np, cv2 = vision
    rng = np.random.default_rng(3)
    gray = np.full((100, 240), 255, np.uint8)
    ink = rng.integers(0, 255, (16, 220), dtype=np.uint8)
    entries = []
    for i in range(2 if len(text) >= 10 else 1):
        y = 8 + 40 * i
        gray[y : y + 16, 8:228] = ink
        entries.append(
            dict(
                box=[8, y, 228, y + 16],
                frame=[0, y - 8, 240, y + 24],
                interval=[8, 8, 228, 24],
                kind="paragraph" if len(text) >= 10 else "callout",
                deskew=1.0,
                rotation=359,
                review_only=True,
            )
        )
    raw = cv2.imencode(".png", gray)[1].tobytes()
    model = FakeReader(text)
    monkeypatch.setattr(small_oblique, "propose", lambda gray, limit: deepcopy(entries))
    monkeypatch.setattr(capture, "_Reader", lambda: model)
    return raw, hashlib.sha256(raw).hexdigest(), model


def test_roundtrip_bound_callout_cache_does_not_rerun_model(vision, monkeypatch):
    raw, key, model = setup_page(vision, monkeypatch)
    record = capture.capture(raw, expected_sha256=key, limit=28)
    assert model.batches == [1] * 10 + [18]
    assert record["attempts"] == 28 and record["review_only"] and not record["delivery"]
    record = json.loads(json.dumps(record))
    seal = adapt.digest(record)
    monkeypatch.setattr(capture, "_Reader", lambda: pytest.fail("unexpected reader load"))
    result = capture.replay(raw, record, expected_sha256=key, capture_sha256=seal)
    assert result["attempts"] == 0 and result["capture_attempts"] == 28
    assert result["review_only"] and not result["delivery"] and "rows" not in result
    assert result["suggestions"][0]["conservative"] == "测试文字"
    assert adapt.digest(record) == seal


def test_fusion_generates_real_local_crops_but_cannot_copy_without_target_support(
    vision, monkeypatch
):
    raw, key, model = setup_page(vision, monkeypatch, "相同工程表格说明文字重复项")
    record = capture.capture(raw, expected_sha256=key)
    assert model.batches[:13] == [2] * 13
    assert sum(model.batches) == record["attempts"] > 26
    for g in record["cache"]["groups"]:
        assert g["quality"] > 0.90 and g["fraction"] > 0.9
        assert g["local"]["clips"]
    q = capture.replay(raw, record, expected_sha256=key, capture_sha256=adapt.digest(record))
    assert all(z["blocked"] and z["conservative"] == z["baseline"] for z in q["suggestions"])
    assert all(z["open_candidate"].endswith("通") for z in q["suggestions"])


def test_bounded_capture_never_returns_a_partial_group(vision, monkeypatch):
    raw, key, model = setup_page(vision, monkeypatch)
    with pytest.raises(ValueError):
        capture.capture(raw, expected_sha256=key, limit=9)
    assert model.batches == []
    with pytest.raises(ValueError):
        capture.capture(raw, expected_sha256=key, limit=27)
    assert model.batches == [1] * 10


@pytest.mark.parametrize(
    "fault",
    [
        "changed",
        "missing",
        "budget",
        "geometry",
        "profile",
        "image",
        "model",
        "delivery",
        "rows",
        "tokens",
        "cost",
        "cache",
        "reorder",
    ],
)
def test_replay_rejects_partial_unbound_or_modified_artifacts(vision, monkeypatch, fault):
    raw, key, _ = setup_page(vision, monkeypatch)
    record = capture.capture(raw, expected_sha256=key)
    seal = adapt.digest(record)
    if fault == "changed":
        record["evidence"][0]["views"]["thin"][0] = "改"
    if fault == "missing":
        record["cache"]["groups"] = []
    if fault == "budget":
        record["limit"] = 27
    if fault == "geometry":
        record["packet"]["oblique_rows"][0]["frame"][0] += 1
    if fault == "profile":
        record["evidence"][0]["profile"]["onset"] = 100
    if fault == "image":
        raw += b"extra"
    if fault == "model":
        record["model_sha256"] = "0" * 64
    if fault == "delivery":
        record["delivery"] = True
    if fault == "rows":
        record["packet"]["rows"] = []
    if fault == "tokens":
        del record["packet"]["oblique_rows"][0]["binary"]
    if fault == "cost":
        record["attempts"] -= 1
    if fault == "cache":
        record["cache_sha256"] = "f" * 64
    if fault == "reorder":
        record["cache"]["groups"][0]["views"].reverse()
    if fault != "changed":
        seal = adapt.digest(record)
    with pytest.raises(ValueError):
        capture.replay(raw, record, expected_sha256=key, capture_sha256=seal)
