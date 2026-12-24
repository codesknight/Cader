"""Independent fixtures for compact rotated terminal labels."""

import pytest

np = pytest.importorskip("numpy")


def bank(turn, kind, size=3):
    ink = np.zeros((140, 240), np.uint8)
    rows, boxes = [], []
    for i in range(size):
        x, y = 20 + 42 * i, 54
        r, b = x + 16, y + 16
        at = [r - 1, 1 - b] if turn == 90 else [x, -y]
        rows.append(dict(type="TEXT", value="K2", rotation=turn, height=16, factor=0.8, at=at))
        boxes.append([x, y, r, b])
        a, c = (0, 6) if kind == "biased" else (3, 3)
        if turn == 270:
            a, c = c, a
        ink[:, x - 1 - a] = ink[:, r + c] = 1
    ink[37, :] = ink[86, :] = 1
    return ink, rows, boxes


@pytest.mark.parametrize("turn", [90, 270])
def test_side_bias_needs_two_distinct_supports_and_never_moves_old_rows(turn):
    from cader_mcp.sheet_alignment import align

    ink, rows, boxes = bank(turn, "biased")
    prior = rows[-1].copy()
    changes = align(ink, rows, boxes, supplementary=1, detected=1)
    assert [row.get("align") for row in rows] == ["CENTER", "CENTER", None]
    assert rows[-1] == prior
    assert [edit["index"] for edit in changes] == [0, 1]
    # Keep the initial center hypothesis if there is only one supporting cell.
    ink, rows, boxes = bank(turn, "biased", size=2)
    align(ink, rows, boxes, supplementary=1, detected=1)
    assert rows[-1]["align"] == "CENTER"


@pytest.mark.parametrize("turn", [90, 270])
def test_balanced_cells_use_fixed_centered_witnesses(turn):
    from cader_mcp.sheet_alignment import origin
    from cader_mcp.sheet_anchor import refine

    ink, rows, boxes = bank(turn, "balanced", size=4)
    for row in rows[:2]:
        row.update(align="MIDDLE_CENTER")
    earlier = [r.copy() for r in rows]
    log = refine(ink, rows, boxes, 2, [])
    assert [entry["index"] for entry in log] == [2, 3]
    assert rows[:2] == earlier[:2]
    for row, box in zip(rows[2:], boxes[2:], strict=True):
        assert row["align"] == "MIDDLE_CENTER"
        assert origin(row, 16, 16) == tuple(box[:2])
    # Opposite rotations, open cells and duplicate boxes cannot corroborate a center.
    earlier[1]["rotation"] = 360 - turn
    assert not refine(ink, earlier, boxes, 2, [])
    earlier[1]["rotation"] = turn
    assert not refine(np.zeros_like(ink), earlier, boxes, 2, [])
    assert not refine(ink, earlier, [boxes[1], *boxes[1:]], 2, [])
