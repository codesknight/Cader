import json

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
pytest.importorskip("ezdxf")


def cells():
    image = np.zeros((140, 160), np.uint8)
    for x in (13, 24, 42, 53):
        image[20:34, x : x + 2] = 1
        image[20:34, x + 6 : x + 8] = 1
        image[26:28, x : x + 8] = 1
    image[:, 37:39] = 1
    image[16:18, :] = 1
    image[40:42, :] = 1
    return image


@pytest.mark.parametrize("angle", [0, 90])
def test_keep_native_grid_barrier_and_direction(angle):
    from cader_mcp.sheet_discovery import separate, windows

    image = np.rot90(cells(), angle // 90)
    clean = separate(image, 61)
    result = windows(clean, image - clean, np.zeros_like(image))
    assert len(result) == 2 and all(a == angle for _, a in result)
    assert sorted(box for box, _ in result) == (
        [[13, 20, 32, 34], [42, 20, 61, 34]]
        if angle == 0
        else [[20, 99, 34, 118], [20, 128, 34, 147]]
    )


def test_fine_single_glyphs_and_coarser_word_are_not_both_dispatched():
    from cader_mcp.sheet_discovery import clusters, windows

    image = np.zeros((120, 140), np.uint8)
    cv2.putText(image, "A B", (14, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 1, 1)
    grid = np.zeros_like(image)
    assert len(list(clusters(image, grid, grid, 0, 5))) == 2
    assert len(list(clusters(image, grid, grid, 0, 15))) == 1
    assert windows(image, grid, grid.copy()) == [([14, 78, 39, 90], 0)]


@pytest.mark.parametrize("source", ["labels", "local"])
def test_discovery_ignores_prior_labels_and_preserves_private_binding(monkeypatch, source):
    from cader_mcp import sheet_discovery as d

    item = {"id": "sample"}
    prior = {"source": item, source: [dict(quad=[[12, 19], [32, 19], [32, 35], [12, 35]])]}
    monkeypatch.setattr(d, "load_sheet", lambda *_: cells())

    def stub(_, candidates):
        assert candidates == [([42, 20, 61, 34], 0)]
        for text, score in [("字", 0.98), ("Q", 0.71), ("A\\B", 0.99), ("X", float("nan"))]:
            yield dict(box=candidates[0][0], angle=0, text=text, score=score)

    monkeypatch.setattr(d, "recognize", stub)
    assert d.discover(None, item, prior) == [
        dict(
            text="字",
            score=0.98,
            angle=0,
            confirmed=False,
            quad=[[42, 20], [60, 20], [60, 33], [42, 33]],
        )
    ]
    with pytest.raises(ValueError, match="source"):
        d.discover(None, {}, prior)


def test_empty_sheet_skips_model_and_windows_respect_budget(monkeypatch):
    from cader_mcp import sheet_discovery as d

    monkeypatch.setattr(d, "load_sheet", lambda *_: np.zeros((64, 80), np.uint8))
    monkeypatch.setattr(d, "recognize", lambda *_: pytest.fail("empty sheet called OCR"))
    assert not d.discover(None, {}, dict(source={}))
    monkeypatch.setattr(d, "LIMIT", 4)
    image = np.tile(cells(), (2, 2))
    clean = d.separate(image, 61)
    result = d.windows(clean, image - clean, np.zeros_like(clean))
    assert len(result) == 4


@pytest.mark.parametrize("prefilled", [True, False])
def test_first_run_and_partial_discovery_do_fine_pass(monkeypatch, prefilled):
    from cader_mcp import sheet_discovery as d

    prior = {"source": {}}
    if prefilled:
        prior["discovery"] = []
    monkeypatch.setattr(d, "load_sheet", lambda *_: cells())
    monkeypatch.setattr(d, "windows", lambda *_: [])
    known = {"quad": [[13, 20], [31, 20], [31, 33], [13, 33]]}
    monkeypatch.setattr(d, "supplement", lambda *_: [known])

    def recognize(_, candidates):
        assert candidates and all(box[0] >= 40 for box, _ in candidates)
        return [dict(box=box, angle=angle, score=0.99, text="HH") for box, angle in candidates]

    monkeypatch.setattr(d, "recognize", recognize)
    result = d.discover(None, {}, prior)
    assert result[0] == known
    assert result[1:] and all(t["quad"][0][0] >= 40 for t in result[1:])


@pytest.mark.parametrize("cached", [False, True])
def test_dense_pass_appends_once_and_preserves_frozen_fields(monkeypatch, tmp_path, cached):
    from cader_mcp import sheet_discovery as d

    item = {"id": "unit"}
    first = dict(quad=[[13, 20], [31, 20], [31, 33], [13, 33]], text="AA", angle=0)
    prior = dict(source=item, labels=[], local=[], specialist={"evidence": []})
    calls = []
    if cached:
        prior.update(discovery=[first], second=[])
    monkeypatch.setattr(d, "load_sheet", lambda *_: cells())
    monkeypatch.setattr(d, "windows", lambda *_: calls.append("base") or [])
    monkeypatch.setattr(d, "supplement", lambda *_: calls.append("extra") or [first])
    monkeypatch.setattr(d, "fine_windows", lambda *_: calls.append("fine") or [])

    def dense(ink, covered):
        calls.append("dense")
        assert covered[20:34, 13:32].all() and not covered[20:34, 42:61].any()
        return ink, [([42, 20, 61, 34], 0)]

    monkeypatch.setattr(d, "dense_windows", dense)
    monkeypatch.setattr(
        d,
        "recognize",
        lambda _, windows: [dict(box=windows[0][0], angle=0, text="BB", score=0.99)],
    )
    out, merged = tmp_path / "out", tmp_path / "merged"
    out.mkdir()
    merged.mkdir()
    src = tmp_path / "unit.json"
    src.write_text(json.dumps(prior))
    d.work((None, tmp_path, out, item, merged))
    result = json.loads((out / src.name).read_bytes())
    assert calls == (["dense"] if cached else ["base", "extra", "fine", "dense"])
    assert result["source"] == item and result["local"][0] == first
    assert len(result["local"]) == 2 and not result["local"][1]["confirmed"]
    assert json.loads((merged / src.name).read_bytes()) == dict(prior, discovery=result["local"])
    assert json.loads(src.read_bytes()) == prior


@pytest.mark.parametrize("angle", [0, 90])
def test_neighboring_tiles_own_a_crossing_word_once(monkeypatch, angle):
    from cader_mcp import sheet_dense as dense

    image = np.zeros((500, 500), np.uint8)
    for x in (341, 353):
        image[30:43, x : x + 2] = image[30:43, x + 6 : x + 8] = 1
        image[35:37, x : x + 8] = 1
    if angle:
        image = image.T
    coords = [(x - dense.MARGIN, -dense.MARGIN) for x in (0, dense.STRIDE)]
    if angle:
        coords = [(y, x) for x, y in coords]
    monkeypatch.setattr(dense, "tiles", lambda _: coords)

    def local(patch):
        x, y, w, h = cv2.boundingRect(patch)
        box = np.array([[x - 1, y - 1], [x + w, y - 1], [x + w, y + h], [x - 1, y + h]])
        return [box, box]

    monkeypatch.setattr(dense, "detect", local)
    clean, candidates = dense.dense_windows(image, np.zeros_like(image))
    assert np.array_equal(clean, image)
    assert candidates == [([30, 341, 43, 361] if angle else [341, 30, 361, 43], angle)]


def test_dense_pass_enforces_tile_and_read_budgets_and_skips_rules(monkeypatch):
    from cader_mcp import sheet_dense as dense

    monkeypatch.setattr(dense, "TILE_LIMIT", 2)
    monkeypatch.setattr(dense, "READ_LIMIT", 1)
    image = np.zeros((120, dense.STRIDE * 3), np.uint8)
    image[50:52, :] = 1
    assert not list(dense.tiles(image))
    for i in range(3):
        x = i * dense.STRIDE
        image[:100, x : x + 100] |= cells()[:100, :100]
    assert len(list(dense.tiles(image))) == 2
    duplicate = (1, [42, 20, 61, 34], 0)
    monkeypatch.setattr(dense, "crop_windows", lambda *_: [(2, [13, 20, 32, 34], 0), duplicate])
    clean, candidates = dense.dense_windows(image, np.zeros_like(image))
    assert len(candidates) == 1 and not clean[50:52, :].any()


def test_zoom_maps_detector_points_back_to_source_scale(monkeypatch):
    from types import SimpleNamespace

    from cader_mcp import sheet_dense as dense
    from cader_mcp import sheet_ocr

    def detector(image):
        assert image.shape == (736, 736, 3)
        return SimpleNamespace(boxes=[[[92, 92], [184, 92], [184, 138], [92, 138]]])

    monkeypatch.setattr(
        sheet_ocr, "engine", lambda: SimpleNamespace(_load_det_model=lambda: detector)
    )
    (box,) = dense.detect(np.zeros((dense.SIDE, dense.SIDE), np.uint8))
    assert box.tolist() == [[60, 60], [120, 60], [120, 90], [60, 90]]


def test_cut_or_covered_regions_never_reach_recognition(monkeypatch):
    from cader_mcp import sheet_dense as dense

    ink = np.zeros((500, 500), np.uint8)
    ink[101:115, 103:105] = ink[101:115, 133:135] = 1
    covered = np.zeros_like(ink)
    covered[101:115, 119:120] = 1
    monkeypatch.setattr(dense, "tiles", lambda _: [(0, 0)])
    monkeypatch.setattr(
        dense,
        "detect",
        lambda _: [
            np.array([[0, 100], [120, 100], [120, 115], [0, 115]]),
            np.array([[101, 100], [136, 100], [136, 115], [101, 115]]),
        ],
    )
    assert not dense.dense_windows(ink, covered)[1]
