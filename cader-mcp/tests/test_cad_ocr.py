"""Synthetic character fixtures. Never read a user's fonts or private models."""

import hashlib
from importlib import import_module

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
ocr = import_module("cader_mcp.cad_ocr")
dataset = import_module("cader_mcp.cad_ocr_dataset")
train = import_module("cader_mcp.cad_ocr_train")


def glyphs():
    a = np.zeros((14, 10), np.uint8)
    a[:, :2] = a[:, -2:] = a[6:8] = 1
    b = np.zeros_like(a)
    b[:, :2] = b[-2:] = 1
    return a, b


def model():
    first, second = glyphs()
    features = np.stack([ocr.feature(g) for g in (first, first, second)])
    return ocr.Classifier("HHL", features, 0.9, 0.01)


def test_distinct_alternative_and_word_abstention():
    m = model()
    a, b = glyphs()
    line = np.hstack((a, np.zeros((14, 2), np.uint8), b))
    chars = m.classify(ocr.segments(line))
    assert [c["alternate"] for c in chars] == ["L", "H"]
    result = ocr.join(chars)
    assert result["text"] == "HL" and m.accepts(result)
    chars[1]["margin"] = 0
    assert not m.accepts(result)
    assert not m.accepts(None)
    assert not m.accepts(dict(text="H", score=float("nan"), margin=0.8))
    assert m.classify([np.zeros_like(a), np.ones_like(b)]) == [None, None]
    assert len(ocr.segments(np.hstack((a, b)))) == 1


def test_workspace_model_missing_valid_and_corrupted(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    raw = ocr.encode(model(), "fixture")
    sha = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(ocr, "PINNED_SHA256", sha)
    a, b = glyphs()
    assert ocr.recognize(a) is None
    assert not ocr.accepted(None)
    ocr.MODEL.parent.mkdir(parents=True)
    ocr.MODEL.write_bytes(raw)
    assert ocr.accepted(ocr.read_line(a))
    assert ocr.recognize(b)["text"] == "L"
    ocr.MODEL.write_bytes(raw[:-1])
    assert ocr.classify([a, b]) == [None, None]
    with pytest.raises(ValueError, match="digest"):
        ocr.decode(raw + b"x", sha)
    with pytest.raises(ValueError, match="shape"):
        ocr.decode(raw[:-1], hashlib.sha256(raw[:-1]).hexdigest())


def test_disjoint_groups_and_conflicting_sources():
    samples = [dict(source=str(i), family=i // 3) for i in range(24)]
    plan = dataset.group_split(samples)
    assert set(plan.values()) == set(dataset.SPLITS)
    assert plan == dataset.group_split(samples[::-1])
    with pytest.raises(ValueError, match="multiple families"):
        dataset.group_split([*samples, dict(source="0", family=4)])


def test_fit_and_packbits_repeatable():
    a, b = glyphs()
    assert np.array_equal(dataset.unpack_mask(dataset.pack_mask(a), a.shape), a)
    features = [ocr.feature(g) for g in (a, b, a, b)]
    centers = train.prototypes(features, 3)
    assert centers.shape == (2, ocr.DIMENSIONS)
    assert np.allclose(np.linalg.norm(centers, axis=1), 1)
    assert np.array_equal(centers, train.prototypes(features, 3))


def test_development_gate_ignores_weak_originals_and_rejects_insufficient_support():
    scored = [
        (k, dict(value="A"), dict(text="A", score=0.98, margin=0.08))
        for k, n in (("font", 101), ("clean", 21))
        for _ in range(n)
    ]
    assert train.choose(scored) == train.choose(scored + [("source", dict(value="Z"), None)] * 500)
    with pytest.raises(ValueError, match="precision"):
        train.choose(scored[:100])
