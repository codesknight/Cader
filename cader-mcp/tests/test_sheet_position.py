"""Closed-cell justification and incremental grid discovery on synthetic pixels."""

import pytest

np = pytest.importorskip("numpy")


def cell_pair(turn=0):
    ink = np.zeros((121, 121), np.uint8)
    ink[10:111, 10] = ink[10:111, 110] = 1
    ink[10, 10:111] = ink[60, 10:111] = ink[110, 10:111] = 1
    boxes = [[40, 25, 81, 46], [25, 75, 96, 96]]
    if turn:
        ink = ink.T
        boxes = [[y, x, b, r] for x, y, r, b in boxes]
    rows = [dict(type="TEXT", at=[x, 1 - b], rotation=turn) for x, y, r, b in boxes]
    return ink, rows, boxes


@pytest.mark.parametrize("angle", [0, 90, 270])
def test_two_measured_cells_keep_visual_centers_in_both_directions(angle):
    from cader_mcp.sheet_alignment import align, origin

    ink, rows, boxes = cell_pair(angle)
    changes = align(ink, rows, boxes, existing=2)
    assert len(changes) == 2
    for row, box, edit in zip(rows, boxes, changes, strict=True):
        assert edit["reason"] == "adjacent_cells" and edit["align"] == "MIDDLE_CENTER"
        x, y, r, b = box
        w, h = (b - y, r - x) if angle else (r - x, b - y)
        assert origin(row, w, h) == (x, y)


@pytest.mark.parametrize("fault", ["equal", "broken", "offcenter", "direction", "unrelated"])
def test_no_center_inference_from_one_cell_or_conflicting_stack(fault):
    from cader_mcp.sheet_alignment import align

    ink, rows, boxes = cell_pair()
    if fault == "equal":
        boxes[1] = [40, 75, 81, 96]
    if fault == "broken":
        ink[60, 12:22] = 0
    if fault == "offcenter":
        boxes[1] = [14, 75, 85, 96]
    if fault == "direction":
        rows[1]["rotation"] = 90
    if fault == "unrelated":
        ink[60, 10:111] = 0
    assert not align(ink, rows, boxes, existing=2)
    assert all("align" not in t for t in rows)


@pytest.mark.parametrize("angle", [0, 90])
def test_additional_windows_split_close_lines_and_preserve_previous_regions(monkeypatch, angle):
    pytest.importorskip("cv2")
    pytest.importorskip("ezdxf")
    from cader_mcp import sheet_discovery as d

    ink = np.zeros((100, 150), np.uint8)
    ink[12:72, 70] = ink[37, 25:105] = 1
    for x in [46, 58, 73, 85]:
        for y in [25, 39]:
            ink[y : y + 12, x : x + 2] = ink[y : y + 12, x + 6 : x + 8] = 1
            ink[y + 6 : y + 8, x : x + 8] = 1
    expected = [[46, 25, 66, 37], [73, 25, 93, 37], [46, 39, 66, 51], [73, 39, 93, 51]]
    if angle:
        ink = ink.T
        expected = [[y, x, b, r] for x, y, r, b in expected]
    x, y, r, b = expected[0]
    old = dict(
        text="HH",
        score=0.97,
        confirmed=False,
        angle=angle,
        quad=[[x, y], [r - 1, y], [r - 1, b - 1], [x, b - 1]],
    )
    prior = dict(source={}, discovery=[old])
    monkeypatch.setattr(d, "load_sheet", lambda *_: ink)

    def recognize(_, windows):
        assert sorted(windows) == sorted((box, angle) for box in expected[1:])
        return [dict(text="HH", box=box, angle=a, score=0.99) for box, a in windows]

    monkeypatch.setattr(d, "recognize", recognize)
    rows = d.discover(None, {}, prior)
    assert len(rows) == 4 and rows[0] == old and prior["discovery"] == [old]
