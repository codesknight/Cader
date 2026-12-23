"""Synthetic repeated labels, enclosed strips and competing edge evidence."""

import pytest

np = pytest.importorskip("numpy")


def strip(lengths, turn=90, mid=70, pattern="QF"):
    rows, boxes = [], []
    for i, width in enumerate(lengths):
        x = 20 + 40 * i
        y = mid - width // 2
        r, b = x + 16, y + width
        at = [r - 1, 1 - b] if turn == 90 else [x, -y]
        rows.append(
            dict(type="TEXT", value=pattern + str(i), rotation=turn, height=16, factor=0.8, at=at)
        )
        boxes.append([x, y, r, b])
    return rows, boxes


@pytest.mark.parametrize("turn", [90, 270])
def test_equal_width_labels_use_independent_varied_bank(turn):
    from cader_mcp.sheet_alignment import align, origin

    ink = np.zeros((300, 180), np.uint8)
    rows, boxes = strip([40, 60, 80], turn)
    copies, targets = strip([40, 40, 40], turn, mid=200)
    rows.extend(copies)
    boxes.extend(targets)
    prior = [r.copy() for r in rows]
    log = align(ink, rows, boxes, existing=6)
    assert [e["index"] for e in log] == list(range(6))
    assert [e["reason"] for e in log] == ["rotated_group"] * 3 + ["rotated_pattern"] * 3
    for row, box, old, entry in zip(rows, boxes, prior, log, strict=True):
        x, y, r, b = box
        assert entry["prior"] == old["at"]
        assert row == dict(old, at=entry["at"], align="MIDDLE_CENTER")
        assert origin(row, b - y, r - x) == (x, y)


@pytest.mark.parametrize(
    "fault", ["no_witness", "wrong_family", "wrong_angle", "height", "mtext", "edge"]
)
def test_refuse_conflicting_or_unrelated_pattern(fault):
    from cader_mcp.sheet_rotated import infer

    ink = np.zeros((300, 300), np.uint8)
    rows, boxes = strip([40] * 6)
    for row in rows[:2]:
        row["align"] = "MIDDLE_CENTER"
    if fault == "no_witness":
        del rows[0]["align"]
    if fault == "wrong_family":
        rows[0]["value"] = "QF-1"
    if fault == "wrong_angle":
        rows[0]["rotation"] = 270
    if fault == "height":
        boxes[0][2] += 8
    if fault == "mtext":
        rows[0]["type"] = "MTEXT"
    if fault == "edge":
        boxes[-1][1] -= 20
    assert not list(infer(ink, rows, boxes))


def test_dense_strip_requires_rules_and_multiple_centered_peers():
    from cader_mcp.sheet_rotated import infer

    ink = np.zeros((150, 520), np.uint8)
    rows, boxes = strip([40] * 12)
    for row in rows[:3]:
        row.update(value="端子", align="MIDDLE_CENTER")
    assert not list(infer(ink, rows, boxes))
    for x, _, r, _ in boxes:
        ink[:, x - 5] = ink[:, r + 4] = 1
    changes = list(infer(ink, rows, boxes))
    assert changes == [(i, "MIDDLE_CENTER", "rotated_rails") for i in range(3, 12)]
    rows[0].pop("align")
    # The first label can borrow two matching peers. That new inference
    # cannot become a third seed for unrelated labels in the same pass.
    assert list(infer(ink, rows, boxes)) == [(0, "MIDDLE_CENTER", "rotated_pattern")]


@pytest.mark.parametrize("turn", [90, 270])
def test_conflicting_edges_in_symmetric_cell_keep_the_baseline(turn):
    from cader_mcp.sheet_rotated import infer

    rows, boxes = strip([40] * 6, turn)
    for row in rows[:2]:
        row["align"] = "CENTER"
    boxes[-1][1] -= 18
    ink = np.zeros((160, 280), np.uint8)
    x, y, r, b = boxes[3]
    ink[y - 10, :] = ink[b + 9, :] = 1
    ink[:, x - 4] = ink[:, r + 3] = 1
    assert list(infer(ink, rows, boxes)) == [(3, "CENTER", "rotated_baseline")]
    ink[b + 9, :] = 0
    assert not list(infer(ink, rows, boxes))


def test_table_cells_alone_do_not_justify_an_adjacent_strip():
    from cader_mcp.sheet_alignment import align

    ink = np.zeros((300, 180), np.uint8)
    rows, boxes = strip([40] * 3)
    for x, y, r, b in boxes:
        ink[y - 5 : b + 5, [x - 5, r + 4]] = 1
        ink[[y - 5, b + 4], x - 5 : r + 5] = 1
    copies, targets = strip([40] * 3, mid=200)
    log = align(ink, rows + copies, boxes + targets)
    assert [e["reason"] for e in log] == ["cell"] * 3
    assert all("align" not in r for r in copies)


@pytest.mark.parametrize("supplementary", [3, 4])
def test_supplementary_votes_only_affect_the_recovered_suffix(supplementary):
    from cader_mcp.sheet_alignment import align

    ink = np.zeros((300, 180), np.uint8)
    rows, boxes = strip([40] * 3)
    copies, targets = strip([40, 60, 80], mid=200)
    rows.extend(copies)
    boxes.extend(targets)
    prior = [r.copy() for r in rows]
    split = len(rows) - supplementary
    log = align(ink, rows, boxes, existing=1, supplementary=supplementary)
    assert rows[:split] == prior[:split]
    assert [e["index"] for e in log] == list(range(split, 6))
    assert [e["reason"] for e in log][-3:] == ["rotated_group"] * 3
    if supplementary == 4:
        assert log[0]["reason"] == "rotated_pattern"  # Uses the protected group's boxes.
    assert all(rows[e["index"]]["at"] == e["at"] for e in log)


def test_supplementary_edge_cannot_cancel_existing_center():
    from cader_mcp.sheet_alignment import align

    ink = np.zeros((150, 200), np.uint8)
    rows, boxes = strip([40, 60, 80, 40])
    boxes[-1][1] -= 20
    original = [r.copy() for r in rows[:3]]
    expected = align(ink, original, boxes[:3], existing=3)
    assert len(expected) == 3
    log = align(ink, rows, boxes, existing=3, supplementary=1)
    assert rows[:3] == original
    assert [e for e in log if e["index"] < 3] == expected
    with pytest.raises(ValueError, match="supplementary"):
        align(ink, rows, boxes, existing=3, supplementary=2)
