"""Local masks and fixture classifiers only. No remote data, fonts or live OCR."""

import hashlib
import importlib
import json

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
regions = importlib.import_module("cader_mcp.small_regions")
transfer = importlib.import_module("cader_mcp.small_transfer")
read = importlib.import_module("cader_mcp.small_read")
evaluate = importlib.import_module("cader_mcp.small_assess")
measure = importlib.import_module("cader_mcp.small_segmentation_eval")
writeback = importlib.import_module("cader_mcp.small_writeback")
review = importlib.import_module("cader_mcp.small_review")
trial = importlib.import_module("cader_mcp.small_trial")


def mask():
    ink = np.zeros((42, 54), np.uint8)
    for x in (8, 16, 24):
        cv2.rectangle(ink, (x, 12), (x + 5, 22), 1, 1)
    ink[31, :] = 1
    return ink


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_character_rotation_and_bounds(angle):
    ink = mask()
    ink[31] = 0
    actual = np.rot90(ink, angle // 90)
    x, y, w, h = cv2.boundingRect(actual)
    boxes, cuts = regions.character_boxes(actual, [x, y, x + w, y + h], angle)
    assert not cuts
    assert len(boxes) == 3
    assert measure.hits(boxes, boxes) == 3
    for i, box in enumerate(boxes):
        assert np.array_equal(
            regions.upright(actual, box, angle), ink[12:23, 8 + i * 8 : 14 + i * 8]
        )
    assert measure.hits([boxes[0]] * 2, [boxes[0]]) == 1


def test_touch_and_rule():
    ink = mask()
    ink[17, 14:16] = 1
    cleaned = regions.without_rules(ink)
    assert not cleaned[31].any()
    assert cleaned[17, 14]
    parts, cuts = regions.boundaries(cleaned[12:23, 8:30])
    assert len(parts) == 3 and len(cuts) == 1
    assert any(row["box"] == [8, 12, 30, 23] for row in regions.score_rows(cleaned))


@pytest.mark.parametrize(
    "angle,anchor", [(0, (4, 14)), (90, (14, 14)), (180, (14, 4)), (270, (4, 4))]
)
def test_projection(angle, anchor):
    assert transfer.placement([4, 4, 14, 14], angle, "LEFT") == anchor
    assert transfer.placement([4, 4, 14, 14], angle, "MIDDLE") == (9, 9)


def test_weak_labels_require_one_target_and_project_split():
    region = {"box": [8, 12, 30, 23], "rotation": 0}
    source = dict(
        eligible=True,
        split="train",
        type="TEXT",
        plain="QF1",
        scope="model",
        oblique=0,
        handle="A",
        rotation=0,
        anchor=[8, -23, 0],
        width=1,
        height=11,
        alignment="LEFT",
    )
    for attrs in [
        dict(eligible=False),
        dict(scope="block"),
        dict(split="project_holdout"),
        dict(split="holdout"),
        dict(type="MTEXT"),
        dict(rotation=35),
    ]:
        assert transfer._annotation(dict(source, **attrs), [1, 0, 0], 1) is None
    annotation = transfer._annotation(source, [1, 0, 0], 1)
    assert transfer.association(region, transfer._anchors([annotation]))[1] == "A"
    labels = [annotation, dict(annotation, handle="B")]
    assert transfer.association(region, transfer._anchors(labels)) is None
    assert transfer.association(region, {}) is False


def test_calibration_and_duplicate_suppression():
    ranked = transfer.fit([[0, 1], [1, 1], [0, 1], [2, 1]], [0, 1, 0, 1])
    values = transfer.scores([[0, 1], [1, 1]], ranked)
    assert values[0] < 0.5 < values[1]
    with pytest.raises(ValueError):
        transfer.fit([[1], [2]], [1, 1])
    a = dict(box=[10, 10, 40, 20], hits=3, features=[1, 1], rotation=0)
    b = dict(a, box=[12, 10, 20, 20], hits=1)
    assert len(read.select([a, b], ranked, 10)) == 1


def test_pair_content_cannot_select_a_different_ground_truth():
    base = dict(anchor=[10, 10], height=10, rotation=0, value="2")
    reference = dict(
        transform=[1, 0, 20], labels=[base, dict(base, value="1"), dict(base, height=15)]
    )
    data = [dict(box=[10, 0, 18, 10], rotation=0, binary=["1", 0.99], grayscale=["1", 0.99])]
    scores = evaluate.compare(reference, data, {})
    assert scores["all"]["paired"] == 1 and scores["all"]["reference"] == 2
    assert not scores["all"]["binary"] and scores["unpaired_all"]["agree"] == 1


def test_disagreement_and_no_detection_are_not_overwritten(monkeypatch):
    monkeypatch.setattr(
        read,
        "_read",
        lambda ims: [["AB", 0.99] if im.shape[0] < 30 else ["AC", 0.91] for im in ims],
    )
    rows = [dict(box=[8, 12, 30, 23], hits=3, rotation=0, detector=0.99)]
    words = read.recognize(255 - mask() * 255, mask(), rows)
    assert words[0]["binary"][0] == "AB" and words[0]["grayscale"][0] == "AC"
    assert len(words[0]["characters"]) == 3
    with pytest.raises(ValueError):
        read.detect(mask().astype(float), {})


def test_review_model_digest_and_read_only(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    p = tmp_path / "ranker.json"
    p.write_text('{"model":{"test":1}}')
    monkeypatch.setattr(review, "RANKER", p)
    with pytest.raises(ValueError):
        review.load_model()
    monkeypatch.setattr(review, "PINNED", hashlib.sha256(p.read_bytes()).hexdigest())
    assert review.load_model() == {"test": 1}
    p.write_text("{}")
    with pytest.raises(ValueError):
        review.load_model()


def test_ink_reservations_and_independent_confirmation(monkeypatch):
    from cader_mcp import cad_ocr, sheet_fonts

    monkeypatch.setattr(cad_ocr, "read_line", lambda image: None)
    monkeypatch.setattr(
        sheet_fonts,
        "fit",
        lambda *args: [dict(style="CADER", height=11, score=0.9, factor=0.9, ink_ratio=1)],
    )
    row = dict(
        box=[8, 12, 30, 23],
        rotation=0,
        binary=["QF1", 0.99],
        grayscale=["QF1", 0.999],
        ambiguity=False,
        detector=0.99,
    )
    for change in [
        dict(ambiguity=True),
        dict(grayscale=["XYZ", 0.99]),
        dict(detector=0),
        dict(binary=["1", 1], grayscale=["1", 1]),
        dict(rotation=180),
    ]:
        ink = mask()
        used = np.zeros_like(ink)
        assert not writeback.restore(ink, used, [], [], [dict(row, **change)])[0]
        assert not used.any()
    ink = mask()
    used = np.zeros_like(ink)
    records = [dict(ports=[dict(start=[10, 4], end=[10, 24])])]
    assert not writeback.restore(ink, used, records, [], [row])[0]
    ink[17, :9] = 1
    assert not writeback.restore(ink, used, [], [], [row])[0]
    assert not used.any()
    result, proof = writeback.restore(mask(), used, [], [], [row, row])
    assert len(result) == len(proof["accepted"]) == 1
    assert used[31].sum() == 0


def test_trial_refuses_changed_prediction(tmp_path):
    item = {"id": "B0"}
    for suffix in (".json", ".cad.json"):
        (tmp_path / ("B0" + suffix)).write_text(json.dumps(item))
    trial.record(tmp_path, tmp_path, tmp_path, item, 0)
    assert trial.verify_trial(tmp_path, tmp_path, tmp_path, item)[0] is None
    (tmp_path / "B0.json").write_text("{}")
    with pytest.raises(ValueError, match="binding"):
        trial.verify_trial(tmp_path, tmp_path, tmp_path, item)


def test_small_review_is_rejected_for_native_files(tmp_path):
    from cader_mcp import engineering

    source = tmp_path / "sheet.dxf"
    source.write_bytes(b"0\nSECTION\n")
    with pytest.raises(ValueError, match="requires an image"):
        engineering.build(source, tmp_path, engineering.digest(source), small_text=True)
    assert not (tmp_path / "small-text.json").exists()


def test_review_writes_source_bound_evidence_without_editing_dxf(monkeypatch, tmp_path):
    import ezdxf

    from cader_mcp import engineering

    source = tmp_path / "sheet.png"
    source.write_bytes(cv2.imencode(".png", mask() * 255)[1].tobytes())
    material = tmp_path / "base.dxf"
    doc = ezdxf.new()
    doc.modelspace().add_line((1, 1), (4, 2))
    doc.saveas(material)
    original = material.read_bytes()
    monkeypatch.setattr(engineering, "raster_dxf", lambda *_: material)
    monkeypatch.setattr(review, "load_model", lambda: {"test": 1})

    def detect(gray, model, *, limit):
        assert limit == 960
        assert np.array_equal(gray, 255 - mask() * 255)
        assert model == {"test": 1}
        return [], []

    monkeypatch.setattr(read, "detect_review", detect)
    digest = engineering.digest(source)
    run = engineering.build(source, tmp_path, digest, small_text=True)
    file = tmp_path / "small-text.json"
    result = json.loads(file.read_bytes())
    meta = run["sheets"][0]["route"]["small_text"]
    assert result["source_sha256"] == digest
    assert result["pixels_sha256"] == engineering.digest(tmp_path / "pixels.png")
    assert meta["review_only"] and result["review_only"] and meta["candidates"] == 0
    assert meta["oblique_candidates"] == 0 and not result["oblique_rows"]
    assert meta["tall_candidates"] == 0 and not result["tall_rows"]
    assert meta["sha256"] == engineering.digest(file)
    assert (tmp_path / "sheet-1" / "drawing.dxf").read_bytes() == original


def test_screen_validates_source_before_using_key(tmp_path):
    with pytest.raises(ValueError, match="sheet id"):
        trial._screen(tmp_path, tmp_path, tmp_path, {"id": "../elsewhere", "sha256": "0" * 64})


def test_last_window_stage_is_mutually_exclusive():
    from cader_mcp.small_failures import _bounds, explain

    hit = _bounds([dict(box=[0, 0, 11, 22], rotation=90)])
    miss = _bounds([])
    stages = [hit, hit, hit, hit]
    assert explain((7, 10), 90, *stages) == "already_assigned"
    assert explain((7, 10), 270, *stages) == "orientation"
    assert explain((7, 10), 0, *stages) == "axis"
    assert explain((7, 10), 90, hit, hit, miss, miss) == "window_limit"
    assert explain((7, 10), 90, hit, miss, miss, miss) == "threshold_or_overlap"
    assert explain((26, 10), 90, *stages) == "no_region"
