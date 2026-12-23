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
def test_both_first_run_and_cached_discovery_do_fine_pass(monkeypatch, prefilled):
    from cader_mcp import sheet_discovery as d

    prior = {"source": {}}
    if prefilled:
        prior["discovery"] = []
    monkeypatch.setattr(d, "load_sheet", lambda *_: cells())
    monkeypatch.setattr(d, "windows", lambda *_: [])
    known = {"quad": [[13, 20], [31, 20], [31, 33], [13, 33]]}
    monkeypatch.setattr(d, "supplement", lambda *_: [known])
    monkeypatch.setattr(d, "read_candidates", lambda _, c: list(c))
    result = d.discover(None, {}, prior)
    assert result[0] == known
    assert result[1:] and all(box[0] >= 40 for box, _ in result[1:])
