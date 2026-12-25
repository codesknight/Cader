"""Synthetic masks and local receipts only. No native answers in the proposal tests."""

import hashlib
import importlib
import json

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
rescue = importlib.import_module("cader_mcp.small_rescue")
audit = importlib.import_module("cader_mcp.small_rescue_eval")


def example(angle=0, height=10):
    line = np.zeros((height, 12), np.uint8)
    for x in (0, 7):
        cv2.rectangle(line, (x, 0), (x + 4, height - 1), 1, 1)
    glyph = np.rot90(line, angle // 90)
    h, w = glyph.shape
    ink = np.zeros((60, 100), np.uint8)
    rows = []
    for x, score in ((12, 0.95), (62, 0.998)):
        ink[15 : 15 + h, x : x + w] = glyph
        rows.append(
            dict(
                box=[x, 15, x + w, 15 + h],
                binary=["AA", score],
                grayscale=["AA", 0.999],
                rotation=angle,
                ambiguity=False,
                detector=0.94,
            )
        )
    return ink, rows


@pytest.fixture
def stylize(monkeypatch):
    def set_fit(score):
        style = dict(style="CADER", height=10, factor=1, ink_ratio=1, score=score)
        monkeypatch.setattr(rescue, "fit", lambda *args: [style])

    monkeypatch.setattr(rescue.cad_ocr, "current", lambda: True)
    monkeypatch.setattr(rescue.cad_ocr, "read_line", lambda line: None)
    monkeypatch.setattr(rescue, "shape", lambda *args: None)
    set_fit(0.84)
    return set_fit


def generate(ink, rows, reasons=None, targets=None):
    return rescue.propose(
        ink,
        dict(label_targets=targets or []),
        [],
        None,
        rows,
        ["uncertain", "trial"] if reasons is None else reasons,
    )


@pytest.mark.parametrize("angle", [0, 90, 270])
def test_repeat_requires_disjoint_location_and_preserves_orientation(stylize, angle):
    ink, rows = example(angle)
    original = ink.copy()
    packet = generate(ink, rows)
    assert packet["outcomes"] == ["trial", "excluded"]
    (entry,) = packet["accepted"]
    assert entry["witness"] == "repeat" and entry["window"] == 0
    assert entry["label"].get("rotation", 0) == angle
    assert np.array_equal(ink, original)
    rows[1]["box"] = rows[0]["box"]
    assert not generate(ink, rows, ["uncertain", "fit"])["accepted"]
    assert not generate(ink, rows)["accepted"]


def test_do_not_compound_weak_shape_and_weak_confidence(stylize):
    ink, rows = example()
    stylize(0.798)
    assert not generate(ink, rows)["accepted"]
    rows[0]["binary"][1] = 0.99
    assert generate(ink, rows, ["fit", "trial"])["accepted"]
    stylize(0.77)
    assert not generate(ink, rows, ["fit", "trial"])["accepted"]


@pytest.mark.parametrize(
    "change",
    [
        dict(ambiguity=True),
        dict(detector=0.2),
        dict(binary=["BB", 0.998]),
        dict(rotation=180),
        dict(binary=["A", 0.96], grayscale=["A", 0.97]),
        dict(binary=["AA", float("nan")]),
        dict(grayscale=["AA", float("nan")]),
    ],
)
def test_weak_or_disagreeing_observations_cannot_use_repeat(stylize, change):
    ink, rows = example()
    rows[0].update(change)
    assert not generate(ink, rows)["accepted"]


def test_line_and_fragment_and_protected_regions(stylize):
    ink, rows = example()
    target = rows[0]["box"]
    assert generate(ink, rows, targets=[target])["outcomes"][0] == "protected"
    ink[14, :] = 1
    assert generate(ink, rows)["accepted"][0]["contact"]
    ink[17, :] = 1
    assert generate(ink, rows)["outcomes"][0] == "inseparable"
    ink, rows = example()
    ink[15:25, 29:31] = 1
    assert generate(ink, rows)["outcomes"][0] == "fragment"
    assert generate(*example(height=17))["outcomes"][0] == "size"


def test_cannot_bypass_contradiction_guard_with_missing_model(monkeypatch, stylize):
    monkeypatch.setattr(rescue.cad_ocr, "current", lambda: None)
    with pytest.raises(ValueError, match="missing pinned"):
        generate(*example())


def test_strong_model_contradiction_veto(monkeypatch, stylize):
    ink, rows = example()
    monkeypatch.setattr(rescue.cad_ocr, "read_line", lambda line: dict(text="AB"))
    monkeypatch.setattr(rescue.cad_ocr, "accepted", lambda vote: True)
    assert generate(ink, rows)["outcomes"][0] == "contradiction"


@pytest.mark.parametrize(("strong", "witness"), [(False, "corroborated"), (True, "model")])
def test_matching_third_read_requires_evidence(monkeypatch, stylize, strong, witness):
    ink, rows = example()
    rows = rows[:1]
    vote = dict(text="AA", score=0.92, margin=0.06)
    monkeypatch.setattr(rescue.cad_ocr, "read_line", lambda line: vote)
    monkeypatch.setattr(rescue.cad_ocr, "accepted", lambda vote: strong)
    result = generate(ink, rows, ["uncertain"])
    assert result["accepted"][0]["witness"] == witness
    stylize(0.785)
    assert not generate(ink, rows, ["uncertain"])["accepted"]


def test_independent_segments_and_confusable_competitor(monkeypatch):
    ink, _ = example()
    line = ink[15:25, 12:24]
    monkeypatch.setattr(rescue, "shape", lambda *args: True)
    monkeypatch.setattr(rescue, "raster", lambda *args: line[:, :5])
    assert rescue.glyph_support(line, "AA", "fixture")
    assert not rescue.glyph_support(line, "AAA", "fixture")
    assert not rescue.glyph_support(line, "A0", "fixture")


def test_frozen_replay_binds_image_windows_and_label(monkeypatch, stylize, tmp_path):
    ink, rows = example()
    data = cv2.imencode(".png", 255 - ink * 255)[1].tobytes()
    signature = hashlib.sha256(data).hexdigest()
    key = "B" + signature[:12]
    item = dict(id=key, sha256=signature)
    raw, pred, frozen = (tmp_path / f for f in ("raw", "pred", "frozen"))
    raw.mkdir()
    pred.mkdir()
    (raw / (key + ".png")).write_bytes(data)
    (raw / "manifest.jsonl").write_text(json.dumps(item))
    (raw / (key + ".json")).write_text(json.dumps(dict(source=item, records=[])))
    (raw / (key + ".cad.json")).write_text(json.dumps(dict(source=item, label_targets=[])))
    (raw / (key + ".text.json")).write_text(json.dumps(dict(source=item, preflight=None)))
    observations = pred / (key + ".json")
    observations.write_text(json.dumps(dict(source=item, rows=rows, model=rescue.PINNED)))
    prior = {s: rescue.digest(raw / (key + s)) for s in (".cad.json", ".text.json")}
    receipt = dict(
        source=item,
        prior=prior,
        observations=rescue.digest(observations),
        outcomes=["uncertain", "trial"],
        model=rescue.SINGLE,
    )
    (raw / (key + ".receipt.json")).write_text(json.dumps(receipt))
    args = (raw, raw, pred, raw, frozen)
    rescue.freeze(*args)
    assert len(rescue.verified(*args, item, recompute=True)) == 1
    file = frozen / (key + ".json")
    packet = rescue.read(file)
    packet["accepted"][0]["label"]["at"][0] += 1
    file.write_text(json.dumps(packet))
    with pytest.raises(ValueError, match="changed rescue evidence"):
        rescue.verified(*args, item)
    manifest = dict(files={key: rescue.digest(file)}, accepted=1)
    (frozen / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="replay mismatch"):
        rescue.verified(*args, item, recompute=True)
    observations.write_text(json.dumps(dict(source=item, rows=[], model=rescue.PINNED)))
    with pytest.raises(ValueError, match="unbound rescue"):
        rescue.verified(*args, item)


def test_post_freeze_scores_wrong_and_unknown_separately(stylize):
    ink, rows = example()
    packet = generate(ink, rows)
    ref = dict(labels=[], transform=[1, 0, 0])

    def counts():
        return audit.measure(ref, rows, {}, ["uncertain", "trial"], packet)[0]

    assert counts()["small_unconfirmed"] == 1
    label = dict(value="AB", rotation=0, height=10, anchor=[12, -24])
    ref["labels"].append(label)
    assert counts()["small_different"] == 1
    label["value"] = "AA"
    assert counts()["target_strict"] == 1
    label["anchor"] = [22, -24]
    assert counts()["target_shifted"] == 1
