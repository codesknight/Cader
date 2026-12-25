"""Independent synthetic grids. No project labels, OCR models or CAD required."""

from copy import deepcopy

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")


def ruled(nx, ny, width=200, height=64):
    ink = np.zeros((ny * height + 1, nx * width + 1), np.uint8)
    ink[:, ::width] = 1
    ink[::height, :] = 1
    return ink


def row(value, at, align=None):
    result = dict(type="TEXT", value=value, at=list(at), height=40, factor=1)
    if align:
        result.update(align=align)
    return result


@pytest.mark.parametrize("failure", [None, "open", "right", "centred", "different"])
def test_decimal_needs_three_prior_ends(monkeypatch, failure):
    from cader_mcp import sheet_residual_layout as module

    monkeypatch.setattr(module, "bounds", lambda *_: None)
    ink = ruled(4, 1)
    boxes = [[200 * i + 75, 12, 200 * i + 170, 52] for i in range(4)]
    rows = [row("232.1", (b[2], -51), "RIGHT") for b in boxes]
    rows[-1] = row("423.1", (675, -51))
    if failure == "open":
        ink[:, -1] = 0
    if failure == "right":
        del rows[2]["align"]
    if failure == "centred":
        rows[-1]["align"] = "MIDDLE_CENTER"
    if failure == "different":
        rows[-1]["value"] = "42.31"
    original = deepcopy(rows)
    edits = module.justify(ink, rows, boxes)
    if failure:
        assert not edits and rows == original
    else:
        assert len(edits) == 1 and rows[-1]["align"] == "RIGHT" and rows[-1]["at"] == [770, -51]
        assert rows[:-1] == original[:-1]
        assert not module.justify(ink, rows, boxes)


@pytest.mark.parametrize("vary", [False, True])
def test_tall_summary_needs_variable_widths(monkeypatch, vary):
    from cader_mcp import sheet_residual_layout as module

    monkeypatch.setattr(module, "bounds", lambda *_: None)
    # Leave a full intervening row between the remote evidence and the total.
    ink = ruled(6, 3, height=96)
    boxes, rows = [], []
    for j in (0, 2):
        for i in range(6):
            end = i * 200 + 170
            width = 100 if i % 2 and vary else 80
            boxes.append([end - width, 96 * j + 28, end, 96 * j + 68])
            rows.append(
                row(
                    "23.1" if width == 80 else "232.1",
                    (end if not j else end - width, -67 - 96 * j),
                    "RIGHT" if not j else None,
                )
            )
    edits = module.justify(ink, rows, boxes)
    assert len(edits) == (6 if vary else 0)


@pytest.mark.parametrize("mixed", [True, False])
def test_repeated_code_needs_both_identical_and_different_widths(mixed):
    from cader_mcp.sheet_residual_layout import justify

    ink = ruled(1, 4)
    boxes = [[30, 11 + i * 64, 170, 51 + i * 64] for i in range(4)]
    rows = [row("A-44444", (100, -32 - 64 * i), "MIDDLE") for i in range(3)]
    if mixed:
        boxes[1] = [50, 75, 150, 115]
        rows[1]["value"] = "A-4444"
    rows.append(row("A-44444", (30, -242)))
    assert bool(justify(ink, rows, boxes)) == mixed
    if mixed:
        assert rows[3]["at"] == [99.5, -224]


@pytest.mark.parametrize("mode", ["normal", "shared_left", "spare", "shifted"])
def test_ideographs_need_distributed_support_and_no_adjacent_ink(mode):
    from cader_mcp.sheet_residual_layout import justify

    ink = ruled(3, 3)
    rows, boxes = [], []
    for i in range(9):
        x = 200 * (i % 3) + (36 if mode == "shared_left" and i % 3 else 55)
        y = 64 * (i // 3) + 7
        width = 76 if mode == "shifted" and i == 8 else 90
        boxes.append([x, y, x + width, y + 40])
        ink[y : y + 40, x : x + width : 3] = 1
        rows.append(row("机电柜", (x, -y - 39)))
    if mode == "spare":
        ink[y : y + 40, x - 10 : x - 5] = 1
    before = ink.copy()
    edits = justify(ink, rows, boxes)
    assert np.array_equal(ink, before)
    assert all(r["value"] == "机电柜" for r in rows)
    assert (rows[-1].get("align") == "MIDDLE") == (mode == "normal")
    if mode == "normal":
        assert len(edits) == 9 and rows[-1]["at"] == [499.5, -160]
    if mode == "shared_left":
        assert not edits
