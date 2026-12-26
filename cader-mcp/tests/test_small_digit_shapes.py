"""Procedural paths only. CI needs neither the private font pack nor OCR weights."""

import hashlib
import importlib
from copy import deepcopy
from types import SimpleNamespace
from zipfile import BadZipFile

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("scipy")
pytest.importorskip("pypdfium2")
model = importlib.import_module("cader_mcp.small_digit_shapes")

ZIGZAG = np.array([[0, 0], [10, 0], [0, 9], [10, 9]], dtype=float)
STRIPES = np.array([[0, 0], [10, 0], [0, 9], [10, 9]], dtype=float)
OPEN = np.array([[0, 0], [0, 9], [10, 9]], dtype=float)
BOX = np.array([[0, 0], [0, 9], [10, 9], [10, 0], [0, 0]], dtype=float)


def labels():
    return model._bank(
        [
            ("2", model._mask(ZIGZAG, (0,))),
            ("5", model._mask(OPEN, (0,))),
            ("L", model._mask(STRIPES, (0, 2))),
        ]
    )


def test_order_scale_and_lifts_preserved():
    zig = model._mask(ZIGZAG, (0,))
    assert np.array_equal(zig, model._mask(ZIGZAG[::-1] * [1.15, 0.87] + [12.1, 4.31], (0,)))
    bare = model._mask(STRIPES, (0, 2))
    assert not np.array_equal(zig, bare)
    pair = model._distances(labels(), [zig, bare])
    assert pair[0, 0] == 0 and pair[1, 2] == 0
    assert pair[0, 2] > 0.1 and pair[0, 2] == pytest.approx(pair[1, 0])
    assert model._mask(OPEN, (0,))[0, -1] == 0
    assert model._mask(BOX, (0,))[0, -1] == 1


@pytest.mark.parametrize(
    ("xy", "starts"),
    [
        ([], ()),
        ([[2, 8], [2, 2]], (0,)),
        (ZIGZAG, (1,)),
        (ZIGZAG, ()),
        (ZIGZAG, (0, 0)),
        (ZIGZAG, (0, 1)),
        (ZIGZAG, (0, 3)),
        (ZIGZAG, (False,)),
        (ZIGZAG, (0, 4)),
        (ZIGZAG, (0, 2.0)),
        (ZIGZAG * 1e8, (0,)),
        ([[0, 1], [3, float("nan")]], (0,)),
        (np.tile(ZIGZAG, (300, 1)), (0,)),
        (np.tile(ZIGZAG, (40, 1)), tuple(range(0, 130, 2))),
    ],
)
def test_rejects_ill_formed_path_without_proposing_other_geometry(xy, starts):
    assert model._mask(xy, starts) is None


def test_same_shape_is_deduplicated_per_code_and_cannot_break_a_tie():
    mask = model._mask(ZIGZAG, (0,))
    bank = model._bank(
        [("2", mask), ("2", mask.copy()), ("Z", mask.copy()), ("5", model._mask(BOX, (0,)))]
    )
    assert bank.codes == "2Z5"
    assert model._verdict(bank.codes, model._distances(bank, [mask])[0], "2") == "ambiguous"
    assert model._bank([]) is None


@pytest.mark.parametrize(
    ("d", "reason"),
    [
        ([0.04, 0.19, 0.13], "supported"),
        ([0.08, 0.19, 0.19], "unknown"),
        ([0.04, 0.06, 0.19], "ambiguous"),
        ([0.04, 0.19, 0.07], "ambiguous"),
        ([0.04, 0.04, 0.04], "ambiguous"),
        ([0.19, 0.04, 0.19], "conflict"),
        ([0.19, 0.19, 0.04], "conflict"),
        ([0.22, 0.08, 0.1], "unknown"),
    ],
)
def test_distance_needs_separate_digit_and_letter_competitors(d, reason):
    assert model._verdict("25A", d, "2") == reason


def test_missing_competition_or_nonfinite_measurement_never_validates_a_claim():
    for codes in ["25", "A2", "A5"]:
        assert model._verdict(codes, [0.01, 0.2], "2") == "unknown"
    for label in ("", "22", "A", "２"):
        with pytest.raises(ValueError):
            model._verdict("25A", [0.01, 0.2, 0.2], label)
    for m in (-0.01, np.nan, np.inf):
        with pytest.raises(ValueError):
            model._verdict("25A", [0.01, 0.2, m], "2")


def fixture():
    marks = [
        dict(stroke_index=i, view="original", at=1, detail_indices=[0, 1, 2], review_only=True)
        for i in range(4)
    ]
    rows = [dict(parts=[9, i], original=["A" + d, 0.99]) for i, d in enumerate("2252")]
    paths = {
        i: SimpleNamespace(points=m, starts=(0,))
        for i, m in enumerate([ZIGZAG, OPEN, OPEN, ZIGZAG * 0])
    }
    return marks, rows, paths


def test_correlated_wrong_ocr_cannot_label_the_reference_shapes():
    marks, rows, paths = fixture()
    before = deepcopy(rows)
    assert model._filter(marks, rows, paths, labels()) == [
        "supported",
        "conflict",
        "supported",
        "unknown",
    ]
    assert rows == before
    for row in rows:
        row["original"][0] = "A5"
    assert model._filter(marks, rows, paths, labels()) == [
        "conflict",
        "supported",
        "supported",
        "unknown",
    ]
    assert model._filter(marks, rows, paths, None) == ["unavailable"] * 4


@pytest.mark.parametrize(
    "mode", ("none", "wrong_font", "bytes_changed", "damaged", "missing_codes")
)
def test_incomplete_bank_never_weakens_rejection(monkeypatch, mode):
    raw = b"procedural"
    key = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(model, "_FONTS", {"single.shx": key})

    def source():
        if mode == "none":
            return None
        if mode == "damaged":
            raise BadZipFile
        return SimpleNamespace(
            matches=lambda n: [] if mode == "wrong_font" else [key],
            raw=lambda h: b"modified" if mode == "bytes_changed" else raw,
        )

    monkeypatch.setattr(model.font_pack, "current", source)

    def proposed(content):
        assert content == raw
        return [("2", model._mask(ZIGZAG, (0,)))]

    monkeypatch.setattr(model, "_glyphs", proposed)
    assert model._load() is None


def test_review_requires_bound_evidence_and_returns_only_original_indices(monkeypatch):
    marks, rows, paths = fixture()
    packet = dict(
        checks=marks,
        view={"size": [200, 100]},
        prior_attempts=70,
        total_attempts=70,
        additional_attempts=0,
        delivery=False,
        review_only=True,
    )
    saved = deepcopy(packet)

    def existing(raw, parent, detail, strokes, *, expected_sha256, limit):
        if raw != b"source" or expected_sha256 != "a" * 64 or limit != 70:
            raise ValueError("binding")
        return packet

    monkeypatch.setattr(model.small_digit_evidence, "review", existing)
    monkeypatch.setattr(model.small_stroke_paths, "collect", lambda raw, view: paths)
    monkeypatch.setattr(model, "_load", labels)

    def review(pin="a" * 64):
        return model.review(b"source", {}, {}, dict(checks=rows), expected_sha256=pin, limit=70)

    with pytest.raises(ValueError, match="binding"):
        review("b" * 64)
    report = review()
    assert report["checks"] == [marks[0], marks[2]]
    assert packet == saved and report["evidence_sha256"] == model.digest(packet)
    assert report["reference_sha256"] == model.digest(model._FONTS)
    assert report["withheld"] == [
        dict(stroke_index=1, reason="conflict", review_only=True),
        dict(stroke_index=3, reason="unknown", review_only=True),
    ]
    assert report["total_attempts"] == 70 and report["additional_attempts"] == 0
    assert report["review_only"] and not report["delivery"]
    monkeypatch.setattr(model, "_load", lambda: None)
    held = review()
    assert not held["checks"] and all(row["reason"] == "unavailable" for row in held["withheld"])
    monkeypatch.setattr(
        model.small_stroke_paths, "collect", lambda *args: pytest.fail("no candidates")
    )
    packet["checks"] = []
    assert review()["withheld"] == []
    monkeypatch.setattr(model.small_digit_evidence, "review", lambda *args, **kwargs: None)
    assert review() is None
