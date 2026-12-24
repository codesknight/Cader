"""Fixture checks for the optional fine-tuned CAD print recognizer."""

import random
from importlib import import_module

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
reader = import_module("cader_mcp.cad_print")
seq = import_module("cader_mcp.cad_sequence")
data = import_module("cader_mcp.cad_print_data")
train = import_module("cader_mcp.cad_print_train")
metrics = import_module("cader_mcp.cad_print_eval")


def test_partition_groups_normalized_labels_and_preserves_validation():
    for value in ("F-001", "f.001", "f/001", "F 001"):
        assert data.group(value) == data.group("F001")
    assert data.group("1") == "fit"
    assert data.group("电") == "fit"
    labels = [f"AB{i}" for i in range(100)]
    assert set(map(data.group, labels)) == {"fit", "development", "validation"}
    for text in labels:
        assert (data.group(text) == "validation") == (int(data.sha(text.encode())[:2], 16) % 5 == 0)


def test_synthetic_recombination_cannot_reproduce_held_out_groups():
    singles = [(np.ones((8, 4), np.uint8), c, [(0, 4)]) for c in "ABC0123456" * 15]
    y = list(train.concatenate({("fixture", 8): singles}, random.Random(15)))
    assert y
    for mask, text, boxes in y:
        assert data.group(text) == "fit"
        assert len(boxes) == len(text)
        assert all(mask[:, x:r].all() and r - x == 4 for x, r in boxes)


def test_fit_prefers_print_development_without_access_to_held_out_metrics():
    record = dict(print=5, clean=20, mixed=3, line=9, validation=10000)
    assert train.freeze_score(record) == 57
    result = dict(text="AB", score=1, margin=1)
    rows = [
        dict(kind=k, exact=True, result=result)
        for k, n in (("line", 30), ("clean", 10), ("print", 10))
        for _ in range(n)
    ]
    meta = dict(alphabet="AB")
    assert metrics.choose(rows, meta)
    with pytest.raises(ValueError, match="support"):
        metrics.choose(rows[:-1], meta)
    with pytest.raises(ValueError, match="support"):
        metrics.choose([*rows, dict(kind="print", exact=False, result=result)], meta)


def test_separate_optional_model_and_unmodified_fallback(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert reader.current() is None and reader.read_line(np.eye(4)) is None
    assert not reader.accepted(None)
    reader.MODEL.parent.mkdir(parents=True)
    weights = [np.zeros(shape, np.float32) for shape in seq.shapes(2)]
    meta = dict(alphabet="AB", score=0.9, margin=0.1, base=seq.PINNED_SHA256)
    for base in ("bad", seq.PINNED_SHA256):
        raw = seq.encode(weights, dict(meta, base=base))
        monkeypatch.setattr(reader, "PINNED_SHA256", data.sha(raw))
        reader.MODEL.write_bytes(raw)
        assert bool(reader.current()) == (base == seq.PINNED_SHA256)
        assert seq.current() is None
    assert reader.accepted(dict(text="AB", score=1.0, margin=0.7))
    reader.MODEL.write_bytes(raw[:-1])
    assert reader.current() is None


def test_crop_hash_and_folder_are_checked(tmp_path):
    folder = tmp_path / "a/crops"
    folder.mkdir(parents=True)
    path = folder / "test.png"
    path.write_bytes(b"changed")
    row = dict(batch="a", crop="crops/test.png", sha256="0" * 64)
    with pytest.raises(ValueError, match="changed"):
        data.crop(tmp_path, row)
    outside = tmp_path / "a/other.png"
    outside.write_bytes(b"demo")
    with pytest.raises(ValueError, match="outside"):
        data.crop(tmp_path, dict(row, crop="other.png"))
