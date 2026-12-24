"""Exercise soft strokes without external OCR models or a CAD installation."""

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
low = pytest.importorskip("cader_mcp.sheet_lowres")


def synthetic(monkeypatch):
    gray = np.full((116, 170), 255, np.uint8)
    for x in [50, 65, 80, 95]:
        gray[40:68, x : x + 9] = 170
        gray[41:67, x + 1 : x + 8] = 20
    gray[52:54, :] = 0
    ink = (gray < 224).astype(np.uint8)
    used = np.zeros_like(ink)
    proposal = dict(text="AA", score=0.996, quad=[[46, 37], [107, 37], [107, 72], [46, 72]])
    targets = [[5, 5, 15, 15]]
    style = dict(score=0.87, ink_ratio=0.98, height=26.0, factor=0.85, style="CADER")
    monkeypatch.setattr(low, "fit", lambda *a, **kw: [style])
    return gray, ink, used, proposal, targets


def test_gray_reread_consumes_edges_but_never_the_crossing_line(monkeypatch):
    monkeypatch.setattr(low, "_repeated_layout", lambda boxes: True)
    gray, ink, used, word, targets = synthetic(monkeypatch)
    initial = ink.copy()
    calls = []

    def reader(images):
        calls.append(len(images))
        return [("AA", 0.996) for _ in images]

    rows, log = low.restore(
        ink, used, [], targets, dict(labels=[word, word]), None, gray=gray, reader=reader
    )
    assert calls == [1, 1] and len(rows) == 1
    assert log["labels"][0]["index"] == 1 and len(targets) == 2
    assert used[44, 50] and used[45, 52]
    assert not used[52:54].any()
    assert np.array_equal(initial, ink)
    assert not np.any(used > ink)


@pytest.mark.parametrize("kind", ["blank", "binary", "disagree", "occupied", "overlap", "port"])
def test_no_unconfirmed_or_overlapping_ink(monkeypatch, kind):
    gray, ink, used, word, targets = synthetic(monkeypatch)
    labels = [word]
    records = []
    if kind == "blank":
        gray = None
    if kind == "binary":
        gray = 255 - ink * 255
    if kind == "occupied":
        targets.append([46, 37, 107, 72])
    if kind == "overlap":
        labels.append(dict(word, text="BB"))
    if kind == "port":
        records = [dict(ports=[dict(start=(51, 38), end=(51, 74))])]
    n = len(targets)
    answers = iter(["AA", "AB" if kind == "disagree" else "AA"])

    def reader(images):
        result = next(answers)
        return [(result, 0.999)] * len(images)

    rows, log = low.restore(
        ink, used, records, targets, dict(labels=labels), None, gray=gray, reader=reader
    )
    assert not rows and log["counts"]["written"] == 0
    assert not used.any() and len(targets) == n


def test_rare_readings_do_not_mutate_existing_masks_or_labels(monkeypatch):
    gray, ink, used, word, targets = synthetic(monkeypatch)
    used[6:9, 6:9] = 1
    original = used.copy()
    rows, log = low.restore(
        ink,
        used,
        [],
        targets,
        dict(labels=[word]),
        None,
        gray=gray,
        reader=lambda frames: [("AA", 0.999)] * len(frames),
    )
    assert log["counts"]["deferred_layout"] == 1 and not rows and not log["labels"]
    assert np.array_equal(used, original) and targets == [[5, 5, 15, 15]]


def test_layout_needs_independent_rows_columns_and_consistent_sizes():
    grid = [(x, y, x + 20, y + 30) for x in (8, 46) for y in (12, 52, 92, 132)]
    assert low._repeated_layout(grid)
    assert low._repeated_layout(grid[:-1] + [(46, 132, 66, 165)])
    assert not low._repeated_layout(grid[:-1] + [(46, 132, 66, 166)])
    assert not low._repeated_layout(grid[:-1] * 3)
    assert not low._repeated_layout([(x, 2, x + 20, 32) for x in range(0, 300, 30)])
    assert not low._repeated_layout([(2, y, 22, y + 30) for y in range(0, 400, 40)])
