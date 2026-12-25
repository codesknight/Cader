"""Synthetic, offline checks for competing word reads, glyph verification and local ownership."""

import importlib

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
arb = importlib.import_module("cader_mcp.text_arbitration")
verifier = importlib.import_module("cader_mcp.text_verifier")
train = importlib.import_module("cader_mcp.text_verifier_train")
guard = importlib.import_module("cader_mcp.small_guard")
trust = importlib.import_module("cader_mcp.text_trust")
vectors = importlib.import_module("cader_mcp.local_vectors")
ocr = importlib.import_module("cader_mcp.sheet_glyph_verify")


def example(a="K1", b="KI"):
    row = dict(
        binary=[a, 0.995],
        grayscale=[b, 0.95],
        hits=3,
        rotation=0,
        box=[10, 10, 26, 22],
        ambiguity=False,
        detector=0.8,
    )
    signals = dict(views=[(a, 0.991), (a, 0.994)], models=[], gap=1.4, visual={b: 0.14, a: 0.72})
    return row, signals


@pytest.mark.parametrize("reverse", [False, True])
def test_source_order_independent(reverse):
    row, s = example()
    if reverse:
        row["binary"], row["grayscale"] = row["grayscale"], row["binary"]
    winner = arb.decide(row, s)
    assert winner["value"] == "K1" and winner["eligible"]
    assert row["binary"][0] == ("KI" if reverse else "K1")


@pytest.mark.parametrize(
    "mod",
    [
        dict(views=[]),
        dict(views=[("K1", 0.99)]),
        dict(views=[("K1", 0.99), ("KI", 0.999)]),
        dict(views=[("Z3", 0.999), ("Z3", 0.999)]),
        dict(views=[("K1", 0.999), ("K1", float("nan"))]),
        dict(models=[("KI", 0.99, True)]),
        dict(gap=0.5),
        dict(visual={"KI": 0.81, "K1": 0.2}),
    ],
)
def test_conflict_and_fragments(mod):
    row, s = example()
    assert arb.decide(row, dict(s, **mod)) is None


def test_common_error_is_not_independent_evidence():
    row, s = example("123", "123")
    assert not arb.decide(row, s)["eligible"]
    s["models"] = [("123", 0.99, True)]
    assert arb.decide(row, s)["eligible"]
    assert arb.decide(dict(row, ambiguity=True), s) is None
    row, s = example("AB", "AB")
    assert not arb.decide(row, dict(s, visual={"AB": 0.15}))["eligible"]


def test_recommendation_does_not_imply_write():
    row, s = example()
    assert not arb.decide(row, dict(s, gap=0.65))["eligible"]
    assert not arb.decide(row, dict(s, visual={}))["eligible"]
    assert not arb.decide(row, dict(s, visual={"K1": 0.53, "KI": 0.64}))["eligible"]
    assert not arb.decide(dict(row, hits=1), s)


def test_views_and_bound_source(monkeypatch):
    row, _ = example()
    image = np.full((40, 60), 255, np.uint8)
    image[10:22, 12:23:4] = 0
    assert arb._eligible(row, image.shape)
    assert not arb._eligible(dict(row, box=[-1, 2, 9, 20]), image.shape)
    assert not arb._eligible(dict(row, rotation=180), image.shape)
    assert not arb._eligible(dict(row, detector=float("inf")), image.shape)
    with pytest.raises(ValueError, match="unbound"):
        list(arb.analyze(image, np.zeros_like(image), [row]))
    monkeypatch.setattr(ocr, "read_images", lambda batch: ())
    assert not arb.views(image, [row], [0])
    monkeypatch.setattr(ocr, "read_images", lambda batch: [("A", 0.99)] * len(batch))
    assert len(arb.views(image, [row], [0])[0]) == 2
    assert arb._view(image, row["box"], 270, wide=True).shape[0] == 48


def test_visual_classifier_uses_crop_only(monkeypatch):
    line = np.zeros((12, 18), np.uint8)
    line[1:-1, 2::5] = 1
    assert verifier.evidence(line * 255, "AB") is None
    assert verifier.evidence(line, "{}") is None
    monkeypatch.setattr(
        verifier,
        "fit",
        lambda image, text: [dict(style="CADER", score=0.88, ink_ratio=1.0, factor=1.0)],
    )
    monkeypatch.setattr(verifier, "shape", lambda *args: (line * 255, 10, 0))
    score, style = verifier.evidence(line, "K1")
    assert 0 <= score <= 1 and style["style"] == "CADER"
    assert verifier.evidence(line, "K2")[0] == score
    assert verifier.evidence(line, "K1")[0] > verifier.evidence(np.roll(line, 2, axis=1), "K1")[0]


def test_fit_only_uses_training_samples():
    samples = [("fit", i % 2, [i % 2, 1]) for i in range(10)]
    assert train.train(samples) == train.train(
        [*samples, ("validation", 1, [0, 10]), ("development", 0, [1, 2])]
    )


def test_review_can_only_downgrade(monkeypatch):
    row, _ = example()
    box = row["box"]
    ink = np.zeros((40, 46), np.uint8)
    ink[10:22, 10:26:3] = 1
    label = dict(type="TEXT", value="K1")
    monkeypatch.setattr(ocr, "read_images", lambda batch: [("K1", 0.999)] * len(batch))
    monkeypatch.setattr(trust, "isolate_rules", lambda image: image)
    monkeypatch.setattr(verifier, "evidence", lambda *args: (0.18, {}))
    assert trust.inspect(ink, ink, [label], [box])[1] == ["supported"]
    assert trust.inspect(ink, ink, [label], [box], verify_glyphs=True)[1] == ["uncertain"]
    monkeypatch.setattr(verifier, "evidence", lambda *args: (0.95, {}))
    monkeypatch.setattr(ocr, "read_images", lambda batch: [("KI", 0.99)] * len(batch))
    assert trust.inspect(ink, ink, [label], [box], verify_glyphs=True)[1] == ["conflict"]


def test_local_content_rechecks_original_competitors():
    row, s = example()
    choice = arb.decide(row, s)
    label = dict(type="TEXT", value="K1")
    prior = dict(label_targets=[], entities=[])
    edit = dict(index=0, label=label, box=row["box"], window=0, arbitration=choice)
    after = dict(label_targets=[row["box"]], entities=[dict(label, rotation=0)])

    def check(*reconciled):
        guard.validate_text(prior, after, [edit], [row], ["trial"], corroborated=set(reconciled))

    with pytest.raises(ValueError):
        check()
    check(0)
    choice["eligible"] = False
    with pytest.raises(ValueError):
        check(0)
    choice.update(eligible=True, value="K2")
    label["value"] = after["entities"][0]["value"] = "K2"
    with pytest.raises(ValueError):
        check(0)


def test_thick_caps_and_hidden_gaps():
    ink = np.ones((18, 22), np.uint8)
    pts = np.asarray([[5, 8], [16, 8]], np.int32)
    assert vectors._contained(pts, 7, ink)
    ink[8, 11] = 0
    assert not vectors._contained(pts, 7, ink)
    assert not vectors._contained(np.asarray([[1, 4], [7, 4]], np.int32), 5, ink)
