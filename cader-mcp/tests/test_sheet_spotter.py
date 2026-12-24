"""Synthetic pixels and injected readers only. No private weights, API or CAD."""

import hashlib
from collections import Counter
from importlib import import_module

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
det = import_module("cader_mcp.cad_text_detector")
train = import_module("cader_mcp.cad_text_detector_train")
spot = import_module("cader_mcp.sheet_spotter")
read = import_module("cader_mcp.sheet_spot_read")
native = import_module("cader_mcp.sheet_spot_native")
diagnose = import_module("cader_mcp.sheet_diagnostics").diagnose


def dummy():
    return (
        np.zeros(208, np.float32),
        np.ones(208, np.float32),
        *[np.zeros(s, np.float32) for s in det.SHAPES[:-1]],
        np.array([8.0], np.float32),
    )


def sheet():
    ink = np.zeros((124, 174), np.uint8)
    for x, y in [(28, 23), (28, 72)]:
        cv2.putText(ink, "K2", (x, y + 19), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 1, 2)
    cv2.line(ink, (1, 58), (166, 58), 1, 1)
    return ink


def test_fixed_graph_and_private_weights_fail_closed(tmp_path, monkeypatch):
    ink = sheet()
    matrix = np.stack([det.features(ink)])
    assert matrix.shape == (1, 208)
    raw = det.encode(dummy())
    digest = hashlib.sha256(raw).hexdigest()
    assert det.predict(matrix, det.decode(raw, digest))[0] > 0.99
    for broken in (raw[:16], raw + b"!", bytes(len(raw))):
        with pytest.raises(ValueError):
            det.decode(broken, digest)
    poison = np.full(len(raw) // 4, np.nan, dtype="<f4").tobytes()
    with pytest.raises(ValueError):
        det.decode(poison, hashlib.sha256(poison).hexdigest())
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "weights.bin"
    monkeypatch.setattr(det, "MODEL", path)
    monkeypatch.setattr(det, "PINNED_SHA256", digest)
    prior = {}
    spot.locate(ink, prior)
    assert not prior
    path.write_bytes(raw)
    assert det.current() is not None
    path.write_bytes(raw[:20])
    assert not spot.detect(ink, {})


def test_synthetic_fit_and_numeric_export():
    x = np.stack([np.full(208, n % 2, np.float32) for n in range(20)])
    y = x[:, 0]
    model = train.fit(x, y)
    scores = det.predict(x, model)
    assert scores[1] > 0.9 and scores[0] < 0.1
    assert train.evaluate(scores, np.array(["a", "b"] * 10), 0.5)["a"]["detected"] == 0


def test_detector_cannot_reanchor_previous_supplementary_text(monkeypatch):
    alignment = import_module("cader_mcp.sheet_alignment")

    def mutate(ink, rows, boxes, existing):
        for row in rows:
            row["at"] = [len(rows), 0]
        return [dict(index=i, size=len(rows)) for i in range(len(rows))]

    monkeypatch.setattr(alignment, "_align", mutate)
    rows = [{}, {}, {}, {}]
    changes = alignment.align(None, rows, [None] * 4, existing=1, supplementary=2, detected=1)
    assert [r["at"][0] for r in rows] == [2, 2, 3, 4]
    assert [t["size"] for t in changes] == [2, 2, 3, 4]
    with pytest.raises(ValueError):
        alignment.align(None, rows, [None] * 4, existing=1, supplementary=1, detected=2)


@pytest.mark.parametrize("angle", (0, 1, -1))
def test_proposals_retire_covered_text_and_preserve_table_rule(angle):
    ink = np.ascontiguousarray(np.rot90(sheet(), angle))
    orig = ink.copy()
    regions = spot.detect(ink, {}, dummy())
    assert len(regions) == 2
    assert all(t["turns"] for t in regions)
    x, y, r, b = regions[0]["box"]
    prior = {"local": [dict(quad=[[x, y], [r - 1, y], [r - 1, b - 1], [x, b - 1]])]}
    assert spot.detect(ink, prior, dummy()) == regions[1:]
    assert np.array_equal(ink, orig)
    assert spot.isolate_rules(ink).sum() < ink.sum()


def test_repeated_crops_read_once_and_returned_to_the_correct_rows():
    ink = sheet()
    regions = [dict(box=[24, y, 68, y + 27], turns=[[0, 0.98]]) for y in (20, 69)]
    calls = []

    def reader(images):
        calls.extend(images)
        return [("K2", 0.97)] * len(images)

    records, n = read.read_turns(ink, regions, reader)
    assert n == len(calls) == 1
    labels = read.choose(regions, records)
    assert len(labels) == 2
    assert [t["quad"][0][1] for t in labels] == [20, 69]
    assert all(t["text"] == "K2" for t in labels)
    assert read.batched(calls, lambda _: []) == [("", 0.0)]
    assert read.batched(calls, lambda _: [("A\\P", 0.999)]) == [("", 0.0)]
    assert read.batched(calls, lambda _: [("K2", float("nan"))]) == [("", 0.0)]


def test_direction_witnesses_can_disambiguate_repeated_caps():
    regions = [dict(box=[10, 5, 31, 40]) for _ in range(13)]
    votes = [[dict(text="K2", confidence=0.99, angle=270, region=0.92)] for _ in regions]
    votes[-1].append(dict(text="2K", confidence=0.999, angle=90, region=0.95))
    chosen = read.choose(regions, votes)
    assert chosen[-1]["angle"] == 270 and chosen[-1]["direction_margin"] > 0.02


def test_unread_windows_do_not_game_ocr_coverage():
    ref = dict(
        transform=[1, 0, 20],
        labels=[dict(value="K2", anchor=[10, 10], height=12, rotation=0)],
    )
    proposals = dict(labels=[], detected=[dict(box=[0, 0, 32, 32])])
    assert diagnose(ref, [], [], proposals)["unpaired_without_ocr_box"] == 1
    proposals["instances"] = [dict(text="X", quad=[[0, 0], [31, 0], [31, 31], [0, 31]])]
    assert diagnose(ref, [], [], proposals)["unpaired_with_other_reading"] == 1
    proposals["instances"][0]["text"] = "K2"
    assert diagnose(ref, [], [], proposals)["unpaired_with_exact_reading"] == 1


def test_audit_distinguishes_region_reading_and_direction():
    measure = import_module("cader_mcp.sheet_detection_audit").measure
    ref = dict(
        transform=[1, 0, 20], labels=[dict(value="Q2", anchor=[8, 8], height=12, rotation=90)]
    )
    old = {0: ("unpaired_without_ocr_box", None)}
    ocr = dict(detected=[dict(box=[2, 3, 20, 32])])
    assert measure(ref, old, old, ocr)["hit"] == 1
    assert measure(ref, old, old, ocr)["read"] == 0
    ocr["instances"] = [dict(quad=[[2, 3], [19, 3], [19, 31], [2, 31]], angle=0, text="Q2")]
    score = measure(ref, old, old, ocr)
    assert score["same"] == 1 and score["directed"] == 0
    with pytest.raises(ValueError):
        measure(ref, {}, old, ocr)


def test_route_uses_pinned_print_specialist_for_numbers_and_small_labels(monkeypatch):
    called = []
    monkeypatch.setattr(native.cad_print, "current", lambda: True)
    monkeypatch.setattr(native.cad_sequence, "current", lambda: True)

    def vote(line, *, sequence=None):
        called.append(sequence)
        return dict(accepted=bool(sequence))

    monkeypatch.setattr(native, "vote", vote)
    audit = Counter()
    line = np.ones((21, 61), np.uint8)
    native.routed(line, audit)
    native.routed(line, audit, numbered=True)
    native.routed(line[:18], audit)
    assert called == [None, native.printed, native.printed]
    assert audit == {"print_route": 2, "sequence_route": 1}


@pytest.mark.parametrize(
    "reason", ("blocked", "ambiguous", "conflict", "fragment", "unconfirmed", "reread", "clear")
)
def test_no_consumption_without_complete_confirmation(monkeypatch, reason):
    ink = sheet()
    used = np.zeros_like(ink)
    x, y, w, h = cv2.boundingRect(ink[:52])
    box = [x, y, x + w, y + h]
    proposal = dict(
        text="K2",
        angle=0,
        score=0.95 if reason == "unconfirmed" else 0.99,
        region=0.97,
        direction_margin=0.01 if reason == "ambiguous" else 0.17,
        quad=[[x, y], [x + w - 1, y], [x + w - 1, y + h - 1], [x, y + h - 1]],
    )
    monkeypatch.setattr(
        native,
        "fitted",
        lambda *_: dict(style="CADER", score=0.9, ink_ratio=1, height=16, factor=0.8),
    )
    monkeypatch.setattr(native, "adjacent", lambda *a, **k: reason == "fragment")
    monkeypatch.setattr(
        native, "batched", lambda xs: [("K3" if reason == "reread" else "K2", 0.99)] * len(xs)
    )
    monkeypatch.setattr(
        native, "routed", lambda *a, **k: dict(text="K3", accepted=reason == "conflict", angle=0)
    )
    targets = []
    rows = native.review(
        ink, used, [box] if reason == "blocked" else [], targets, [], Counter(), [proposal], None
    )
    assert len(rows) == len(targets) == int(reason == "clear")
    assert bool(used.any()) == (reason == "clear")
    assert not used[58].any()
