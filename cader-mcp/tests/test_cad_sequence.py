"""Fixtures for the sequence recognizer. Never read private weights or CAD reports."""

from importlib import import_module

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
seq = import_module("cader_mcp.cad_sequence")
train = import_module("cader_mcp.cad_sequence_train")
data = import_module("cader_mcp.cad_sequence_data")
evaluate = import_module("cader_mcp.cad_sequence_eval")
transfer = import_module("cader_mcp.cad_sequence_transfer")


def test_instance_pairs_keep_extraction_failures_in_denominator(monkeypatch):
    from types import SimpleNamespace

    from cader_mcp import sheet_instances

    images = [np.ones((20, 40), dtype=np.uint8) * i for i in (1, 2, 3)]
    monkeypatch.setattr(
        sheet_instances, "extract", lambda x: None if x[0, 0] == 1 else SimpleNamespace(glyph=x + 1)
    )
    monkeypatch.setattr(seq, "infer", lambda x, _: dict(text="AB" if x[0, 0] in (1, 3) else "X"))
    monkeypatch.setattr(seq, "passes", lambda result, _: bool(result))
    pairs = evaluate.compare_instances(
        [("clean", {}, None)] + [("mixed", dict(value="AB"), x) for x in images], (None, {})
    )
    assert pairs["all"] == dict(
        n=3, extracted=2, raw=2, separated=1, gained=1, lost=2, accepted=2, accepted_correct=1
    )


def fake():
    meta = dict(alphabet="AB", score=0.98, margin=0.1)
    arrays = [np.zeros(shape, np.float32) for shape in seq.shapes(2)]
    arrays[-1][1] = 9
    return arrays, meta


def test_ctc_collapse_merges_adjacent_repeats_but_preserves_separated_ones():
    logits = np.eye(3, dtype=np.float32)[[0, 1, 1, 0, 1, 2, 2, 0]] * 9
    result = seq.collapse(logits, "AB")
    assert result["text"] == "AAB"
    assert result["score"] > 0.999 and result["mean"] > 0.999
    assert seq.collapse(np.zeros((5, 3)), "AB") is None


def test_numeric_model_shape_digest_and_abstention(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    ink = np.eye(10, dtype=np.uint8)
    assert seq.read_line(ink) is None and not seq.accepted(None)
    arrays, meta = fake()
    raw = seq.encode(arrays, meta)
    monkeypatch.setattr(seq, "PINNED_SHA256", data.sha(raw))
    seq.MODEL.parent.mkdir(parents=True)
    seq.MODEL.write_bytes(raw)
    assert seq.current()[1] == meta
    result = seq.read_line(ink)
    assert result["text"] == "A" and not seq.accepted(result)
    assert seq.accepted(dict(text="AB", score=0.99, margin=0.2))
    assert not seq.accepted(dict(text="A?", score=1, margin=0.8))
    assert not seq.accepted(dict(text="AB", score=1, margin=float("nan")))
    assert seq.read_line(np.zeros_like(ink)) is None
    seq.MODEL.write_bytes(raw[:-1])
    assert seq.read_line(ink) is None
    with pytest.raises(ValueError):
        seq.decode(raw[:-1], data.sha(raw[:-1]))
    arrays[0].flat[0] = float("nan")
    broken = seq.encode(arrays, meta)
    with pytest.raises(ValueError, match="non-finite"):
        seq.decode(broken, data.sha(broken))


def test_frame_supervision_only_for_labeled_glyphs():
    t = train.frame_targets([(1, 7), (12, 18)], [1, 2], 1, 1, 15)
    assert set(t[:15]) == {0, 1, 2}
    assert np.flatnonzero(t == 1).max() < np.flatnonzero(t == 2).min()
    assert np.all(t[15:] == -1)
    assert np.all(train.frame_targets([], [1, 2], 0, 1, 14) == -1)


@pytest.mark.parametrize("turn", [0, 1, 2, 3])
def test_orientation_maps_the_same_frame_positions(turn):
    ink = np.zeros((12, 30), np.uint8)
    ink[2:9, 3:9] = 1
    ink[2:9, 14:25] = 1
    rotated = np.rot90(ink, turn)
    boxes = []
    for lo, hi in [(3, 9), (14, 25)]:
        plane = ink.copy()
        plane[:, :lo] = 0
        plane[:, hi:] = 0
        y, x = np.nonzero(np.rot90(plane, turn))
        boxes.append(dict(box=[min(x), min(y), max(x) + 1, max(y) + 1]))
    image, text, bounds = train.upright(dict(angle_deg=90 * turn, text="AB", chars=boxes), rotated)
    assert text == "AB" and np.array_equal(image, ink)
    assert bounds == [(3, 9), (14, 25)]
    assert turn in transfer.turns(rotated)


def test_threshold_requires_support_and_precision_separately():
    meta = fake()[1]
    result = dict(text="AB", score=0.996, margin=0.4)
    example = dict(exact=True, result=result)
    rows = [dict(example, kind="line")] * 30 + [dict(example, kind="clean")] * 10
    assert evaluate.choose(rows, meta)[0] == 40
    with pytest.raises(ValueError, match="precision"):
        evaluate.choose(rows + [dict(kind="mixed", exact=False, result=result)], meta)
    with pytest.raises(ValueError, match="precision"):
        evaluate.choose(rows[:-1], meta)
    assert evaluate.distance("ABB", "AB") == 1
    assert evaluate.distance("", "AB") == 2


def test_signed_split_rejects_changes(tmp_path):
    index = tmp_path / "manifest.json"
    index.write_bytes(b"v1")
    assert data.signed(index, data.sha(b"v1")) == b"v1"
    index.write_bytes(b"v2")
    with pytest.raises(ValueError, match="changed"):
        data.signed(index, data.sha(b"v1"))
    with pytest.raises(ValueError, match="split"):
        list(data.source(tmp_path, "unrelated"))


def test_transfer_pairs_do_not_treat_unaccepted_alternatives_as_vetoes():
    assert transfer.conflicts("XY", "AB", "AB", False)["rescued"] == 1
    assert not transfer.conflicts("XY", "AB", "AB", False)["accepted_rescue"]
    assert transfer.conflicts("AB", "XY", "AB", True)["incorrect_veto"] == 1
    assert not transfer.conflicts("AB", "XY", "AB", False)["incorrect_veto"]
    assert not transfer.conflicts("XY", "XY", "AB", True)["agreed_correct"]
