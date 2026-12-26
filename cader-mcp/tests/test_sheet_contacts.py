"""Independent location and connectivity references for original synthetic schematics."""

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from cader_mcp.sheet_contacts import branch_center, circular_outline, solid_dot  # noqa: E402
from cader_mcp.sheet_semantics import network  # noqa: E402
from cader_mcp.sheet_structure import scan  # noqa: E402
from cader_mcp.sheet_wires import junction, restore, restore_dots  # noqa: E402


def board(pen, dot_row):
    a = np.zeros((740, 1080), np.uint8)
    rows = [98, 271, 439, 623]
    for y in rows:
        cv2.line(a, (55, y), (250, y), 1, pen)
        cv2.rectangle(a, (250, y - 16), (343, y + 16), 1, pen)
        cv2.line(a, (343, y), (801, y), 1, pen)
        cv2.circle(a, (831, y), 30, 1, pen)
        for i in (-1, 1):
            cv2.line(a, (810, y - i * 21), (852, y + i * 21), 1, pen)
        cv2.line(a, (861, y), (1030, y), 1, pen)
    cv2.line(a, (542, rows[0]), (542, rows[-1]), 1, pen)
    cv2.circle(a, (542, rows[dot_row]), 7, 1, -1)
    return a, rows


@pytest.mark.parametrize("pen", [1, 2, 3])
@pytest.mark.parametrize("transpose", [True, False])
@pytest.mark.parametrize("dot_row", [1, 2])
def test_complete_named_port_partition(pen, transpose, dot_row):
    a, rows = board(pen, dot_row)
    if transpose:
        a = a.T.copy()
    records, _ = scan(a)
    assert len(records) == 8
    mapping = {}
    for i, rec in enumerate(records):
        assert len(rec["ports"]) == 2
        for j, p in enumerate(rec["ports"]):
            x, y = p["start"][:: -1 if transpose else 1]
            assert y in rows
            refs = [k for k in (250, 343, 801, 861) if abs(x - k) <= 13]
            assert len(refs) == 1
            mapping[f"{i}.{j}"] = (rows.index(y), refs[0])
    assert len(set(mapping.values())) == 16
    _, g = restore(a, [], records)
    actual = network(a, records, g)["nets"]
    nets = {frozenset(mapping[key] for key in net["ports"]) for net in actual}
    outer = {frozenset([(i, x)]) for i in range(4) for x in (250, 861)}
    separate = frozenset([(3 - dot_row, 343), (3 - dot_row, 801)])
    bus = frozenset((i, x) for i in (0, dot_row, 3) for x in (343, 801))
    assert nets == outer | {separate, bus}


@pytest.mark.parametrize("width", [1, 3, 5])
@pytest.mark.parametrize("x", [34, 35])
def test_ring_matches_world_rounding_and_keeps_unmarked_axes_separate(width, x):
    src = np.zeros((74, 78), np.uint8)
    y = 35
    cv2.line(src, (x, 0), (x, 73), 1, width)
    cv2.line(src, (0, y), (77, y), 1, width)
    assert junction(src, x, y) == "crossing_unknown"
    drawn = src.copy()
    cv2.circle(src, (x, y), 7, 1, -1)
    assert junction(src, x, y) == "dot"
    nodes = [dict(at=[x, y], kind="dot")]
    [(ring, pen)] = list(restore_dots(src, drawn, nodes))
    cv2.polylines(drawn, [np.rint(ring).astype(np.int32)], True, 1, pen)
    assert junction(drawn, x, y) == "dot"
    assert not list(restore_dots(src, drawn, nodes))


def test_no_snapping_across_gap_or_parallel_traces():
    ink = np.zeros((68, 80), np.uint8)
    ink[33, :] = 1
    ink[:, 40:45] = 1
    assert branch_center(ink, 40, 33) == 42
    ink[33, 41] = 0
    assert branch_center(ink, 40, 33) == 40
    ink[33, 41] = 1
    ink[:, 46] = 1
    assert branch_center(ink, 40, 33) == 40
    assert branch_center(ink, 2, 33) == 2


def test_four_arm_square_and_hollow_ring_are_not_solid_round_markers():
    ink = np.zeros((61, 61), np.uint8)
    ink[30, :] = ink[:, 30] = 1
    cv2.circle(ink, (30, 30), 7, 1, 1)
    assert not solid_dot(ink, 30, 30)
    ink[24:37, 24:37] = 1
    assert not solid_dot(ink, 30, 30)


def test_circular_identifier_with_letter_does_not_gain_fallback_ports():
    crop = np.zeros((51, 51), np.uint8)
    cv2.circle(crop, (25, 25), 25, 1, 1)
    assert circular_outline(crop)
    cv2.putText(crop, "A", (18, 31), cv2.FONT_HERSHEY_SIMPLEX, 0.7, 1, 2)
    assert not circular_outline(crop)
