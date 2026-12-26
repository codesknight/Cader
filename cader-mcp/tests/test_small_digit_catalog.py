"""Exercise the alternate SHX bank without real font files, engineering data or OCR."""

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
catalog = importlib.import_module("cader_mcp.small_digit_catalog")
shapes = catalog.small_digit_shapes
ORIGINAL = shapes._mask([[0, 0], [8, 0], [0, 12], [8, 12]], (0,))
ALTERNATE = shapes._mask([[0, 0], [0, 12], [8, 12]], (0,))
LETTER = shapes._mask([[0, 0], [8, 0], [0, 12], [8, 12]], (0, 2))
RAW = b"synthetic"
PIN = hashlib.sha256(RAW).hexdigest()


def base():
    return shapes._bank([("2", ORIGINAL), ("5", ALTERNATE), ("Z", LETTER)])


def test_additions_are_distinct_pinned_objects():
    keys = catalog._ADDITIONAL
    assert len(keys) == len(set(keys)) == 19
    assert not set(keys).intersection(shapes._FONTS.values())
    assert all(len(bytes.fromhex(key)) == 32 for key in keys)


def test_rebuilding_base_deduplicates_same_code_and_keeps_conflicting_labels(monkeypatch):
    old = base()
    previous = old.ink.copy()
    monkeypatch.setattr(catalog, "_ADDITIONAL", (PIN,))

    def produce(raw):
        assert raw == RAW
        return [(c, ORIGINAL) for c in "0123456789"]

    monkeypatch.setattr(shapes, "_glyphs", produce)
    new = catalog._extend(old, SimpleNamespace(raw=lambda key: RAW))
    assert new.codes.startswith(old.codes) and new.codes.count("2") == 1
    assert new.codes.count("5") == 2
    assert np.array_equal(old.ink, previous)
    assert np.array_equal(old.ink, new.ink[:3])
    # The distance transform can differ by a few float32 rounding steps.
    np.testing.assert_allclose(old.squared, new.squared[:3], rtol=1e-6, atol=1e-7)
    d = shapes._distances(new, [ORIGINAL])[0]
    assert shapes._verdict(new.codes, d, "2") == "ambiguous"


@pytest.mark.parametrize(
    "mode", ["absent", "no_base", "damaged", "different", "subset", "missing_key"]
)
def test_missing_fonts_never_contribute_positive_evidence(monkeypatch, mode):
    monkeypatch.setattr(catalog, "_ADDITIONAL", (PIN,))
    monkeypatch.setattr(shapes, "_load", lambda: None if mode == "no_base" else base())

    def raw(key):
        assert key == PIN
        if mode == "damaged":
            raise BadZipFile
        if mode == "missing_key":
            raise KeyError
        return b"other" if mode == "different" else RAW

    def subset(data):
        assert data == RAW and mode == "subset"
        return [("2", ORIGINAL)]

    monkeypatch.setattr(shapes, "_glyphs", subset)
    monkeypatch.setattr(
        catalog.font_pack, "current", lambda: None if mode == "absent" else SimpleNamespace(raw=raw)
    )
    assert catalog._load()[1] is None


@pytest.mark.parametrize(
    ("old", "expanded", "expected"),
    [
        ("supported", "supported", "supported"),
        ("unknown", "supported", "supported"),
        ("ambiguous", "supported", "supported"),
        ("conflict", "supported", "disagreement"),
        ("supported", "conflict", "conflict"),
        ("supported", "ambiguous", "ambiguous"),
        ("supported", "unknown", "unknown"),
        ("unavailable", "supported", "unavailable"),
        ("supported", "unavailable", "unavailable"),
    ],
)
def test_strong_disagreement_or_missing_data_prevents_recommendation(old, expanded, expected):
    assert catalog._combine(old, expanded) == expected


def test_read_only_catalog_preserves_geometry_budget_and_indices(monkeypatch):
    rows = [
        dict(
            stroke_index=i,
            view="original",
            at=1,
            component_box=[2 + i, 3, 8 + i, 13],
            review_only=True,
        )
        for i in range(2)
    ]
    original = dict(
        schema="source",
        view={},
        checks=rows,
        total_attempts=17,
        additional_attempts=0,
        delivery=False,
        review_only=True,
    )
    packet = deepcopy(original)

    def upstream(raw, parent, detail, strokes, *, expected_sha256, limit):
        assert raw == b"page" and limit == 17
        if expected_sha256 != "a" * 64:
            raise ValueError("wrong fingerprint")
        return packet

    monkeypatch.setattr(catalog.small_digit_evidence, "review", upstream)
    monkeypatch.setattr(catalog.small_stroke_paths, "collect", lambda *args: {})
    first, second = object(), object()
    monkeypatch.setattr(catalog, "_load", lambda: (first, second))

    def vote(checks, input_rows, paths, bank):
        assert checks == rows and input_rows == ["raw"] and not paths
        return ["conflict", "unknown"] if bank is first else ["supported", "supported"]

    monkeypatch.setattr(shapes, "_filter", vote)

    def run(pin):
        return catalog.review(b"page", {}, {}, dict(checks=["raw"]), expected_sha256=pin, limit=17)

    with pytest.raises(ValueError, match="fingerprint"):
        run("b" * 64)
    result = run("a" * 64)
    assert packet == original and result["checks"] == [rows[1]]
    assert result["evidence_sha256"] == catalog.digest(packet)
    assert result["withheld"] == [dict(stroke_index=0, reason="disagreement", review_only=True)]
    assert result["total_attempts"] == 17 and result["additional_attempts"] == 0
    assert result["review_only"] and not result["delivery"]
    monkeypatch.setattr(catalog, "_load", lambda: pytest.fail("lazy bank"))
    packet["checks"] = []
    assert run("a" * 64)["checks"] == []
    monkeypatch.setattr(catalog.small_digit_evidence, "review", lambda *a, **kw: None)
    assert run("a" * 64) is None
