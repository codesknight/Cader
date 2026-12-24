"""No model, CAD or network dependencies for local arbitration fixtures."""

from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")


def pair():
    image = np.zeros((60, 116), np.uint8)
    for x in (35, 50):
        image[21:39, x : x + 2] = image[21:39, x + 9 : x + 11] = 1
        image[28:30, x : x + 11] = 1
    return image


def result(text="AB", *, angle=0, accepted=True, score=1.0):
    return dict(text=text, angle=angle, accepted=accepted, score=score, mean=score, margin=0.5)


@pytest.fixture
def dual(monkeypatch):
    from cader_mcp import sheet_dual

    def classify(images):
        return [dict(text=c, score=0.96, margin=0.12) for c in "AB"[: len(images)]]

    model = SimpleNamespace(classify=classify, accepts=lambda row: True)
    monkeypatch.setattr(sheet_dual.cad_ocr, "current", lambda: model)
    return sheet_dual


@pytest.mark.parametrize("turn", [0, 1, 2, 3])
def test_framed_word_uses_separated_read_and_preserves_wire(dual, turn):
    image = pair()
    image[:2] = 1
    raw = np.rot90(image, turn)
    before = raw.copy()

    def read(ink):
        assert ink.dtype == np.uint8 and ink.ndim == 2
        if ink.shape == before.shape:
            return result("XY", accepted=False)
        return result(angle=90 * turn)

    v = dual.vote(raw, sequence=read)
    assert v["route"] == "separated" and v["accepted"]
    assert v["text"] == "AB" and v["angle"] == turn * 90 and v["conflict"]
    assert v["raw"]["text"] == "XY" and v["character"]["text"] == v["text"]
    assert not v["crossed"] and not v["rapid"] and np.array_equal(before, raw)


def test_tall_single_digit_preserved_for_review_only(dual):
    image = pair()
    image[:, 49:] = 0
    image[5, :] = image[0, :] = 1
    readings = iter([result("5"), result("91", angle=90)])
    v = dual.vote(image, sequence=lambda ink: next(readings))
    assert v["route"] == "raw" and v["text"] == "5"
    assert v["separated"]["text"] == "91" and not v["accepted"]


def test_crossing_and_calibrated_disagreements_cannot_authorize(dual):
    image = pair()
    image[26] = 1
    crossed = dual.vote(image, sequence=lambda ink: result())
    assert crossed["crossed"] and not crossed["accepted"]
    framed = pair()
    framed[0] = 1
    seq = iter([result("XY"), result()])
    v = dual.vote(framed, sequence=lambda ink: next(seq))
    assert v["conflict"] and not v["accepted"]


def test_optional_reader_cannot_upgrade_weak_or_disputed_result(dual):
    image = pair()
    v = dual.vote(image, sequence=lambda ink: result(accepted=False), rapid=lambda ink: result())
    assert v["rapid"]["text"] == "AB" and not v["accepted"]
    image[0] = 1
    seq = iter([result("X", accepted=False), result()])
    v = dual.vote(image, sequence=lambda ink: next(seq), rapid=lambda ink: result("CD"))
    assert v["reason"] == "rapid_conflict" and not v["accepted"]


def test_no_duplicate_or_optional_read_on_unambiguous_ink(dual):
    image = pair()
    image[27, 30:63] = 1
    reads = iter([result()])
    v = dual.vote(
        image,
        sequence=lambda ink: next(reads),
        rapid=lambda ink: pytest.fail("unexpected local OCR call"),
    )
    assert v["accepted"] and v["separated"] is None and v["rapid"] is None


def test_default_sequence_uses_own_gate_and_abstains_without_character(dual, monkeypatch):
    meta = dict(alphabet="AB", score=0.999, margin=0.30)
    monkeypatch.setattr(dual.cad_sequence, "current", lambda: (None, meta))
    monkeypatch.setattr(dual.cad_sequence, "infer", lambda ink, model: result(accepted=False))
    assert dual.vote(pair())["accepted"]
    monkeypatch.setattr(dual.cad_sequence, "infer", lambda ink, model: result(score=0.92))
    assert not dual.vote(pair())["accepted"]
    monkeypatch.setattr(dual.cad_ocr, "current", lambda: None)
    assert not dual.vote(pair(), sequence=lambda ink: result())["accepted"]
    monkeypatch.setattr(dual.cad_sequence, "current", lambda: None)
    assert dual.vote(pair()) is None


def test_character_and_rapid_suggestions_cannot_authorize(dual):
    v = dual.vote(pair(), sequence=lambda ink: result("AX", accepted=False, score=0.4))
    assert v["reason"] == "character" and v["text"] == "AB" and not v["accepted"]
    v = dual.vote(
        pair(), sequence=lambda ink: result("AX", accepted=False), rapid=lambda ink: result("AC")
    )
    assert v["reason"] == "rapid" and v["text"] == "AC" and not v["accepted"]


def test_rapid_local_adapter_reads_only_rotations_of_input(dual, monkeypatch):
    from cader_mcp import sheet_glyph_verify

    def recognize(images):
        assert len(images) == 2 and all(img.shape[2] == 3 for img in images)
        return [("A", 0.1), ("AB", 0.99)]

    monkeypatch.setattr(sheet_glyph_verify, "read_images", recognize)
    v = dual.rapid_reader(pair())
    assert v["text"] == "AB" and v["angle"] == 180 and v["margin"] == pytest.approx(0.89)
    monkeypatch.setattr(sheet_glyph_verify, "read_images", lambda images: ())
    assert dual.rapid_reader(pair()) is None


def test_invalid_masks_or_metadata_abstain(dual):
    for bad in (None, [], np.zeros((3, 5, 2)), np.zeros((1001, 1000)), np.full((5, 5), np.nan)):
        assert dual.vote(bad) is None
    for bad in (None, result(""), result("X\nX"), result(angle=11), result(score=float("nan"))):
        assert dual.vote(pair(), sequence=lambda ink, bad=bad: bad) is None
