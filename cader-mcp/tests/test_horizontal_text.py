"""Geometry, typed CAD serialization and bearings on synthetic labels."""

import pytest

np = pytest.importorskip("numpy")


def label(x, y, w=30, h=20, value="12"):
    return dict(type="TEXT", layer="LABELS", at=[x, 1 - y - h], height=h, factor=1, value=value), [
        x,
        y,
        x + w,
        y + h,
    ]


@pytest.mark.parametrize(
    ("rule", "kind", "code", "yy"),
    [
        ("over", "TOP_CENTER", 3, -70),
        ("under", "BOTTOM_CENTER", 1, -93),
        ("both", "MIDDLE_CENTER", 2, -79.5),
    ],
)
def test_single_rule_and_independent_native_readback(tmp_path, rule, kind, code, yy):
    ezdxf = pytest.importorskip("ezdxf")
    from cader_mcp.sheet_alignment import align, origin, placement
    from cader_mcp.sheet_live import entity, verify_entities

    ink = np.zeros((220, 320), np.uint8)
    row, box = label(50, 70)
    peer, other = label(150, 70)
    peer["height"] = 30
    ink[75:83, 40] = ink[75:83, 89] = 1
    ink[63, 50:80] = ink[96, 50:80] = 1
    if rule == "over":
        ink[96, 50:79] = 0
    if rule == "under":
        ink[63, 50:79] = 0
    changes = align(ink, [row, peer], [box, other], existing=2)
    assert len(changes) == 1 and row["align"] == kind
    assert row["at"] == [64.5, yy] and origin(row, 30, 20) == (50, 70)
    assert f"(73 . {code})" in entity(row)
    d = ezdxf.new("R2010")
    d.modelspace().add_text("12").set_placement(
        row["at"], align=ezdxf.enums.TextEntityAlignment[kind]
    )
    d.saveas(tmp_path / "a.dxf")
    copy = ezdxf.readfile(tmp_path / "a.dxf").modelspace()[0]
    assert placement(copy) == ([64.5, yy], {"align": kind})
    (tmp_path / "readback.txt").write_text(
        f"TEXT\nLABELS\n20\n12\n0\n1\n1\n{code}\n64.5\n{yy}\nEND\n"
    )
    verify_entities(tmp_path, [row], True)
    with pytest.raises(ValueError):
        verify_entities(tmp_path, [dict(row, align="CENTER")], True)
    if code != 2:
        with pytest.raises(ValueError):
            entity(dict(row, rotation=90))


@pytest.mark.parametrize("tight", [True, False])
def test_number_grid_needs_aligned_peers_and_balanced_walls(tight):
    from cader_mcp.sheet_horizontal import horizontal_centers

    ink = np.zeros((260, 360), np.uint8)
    gap = 4 if tight else 8
    rows, boxes = map(
        list, zip(label(60, 30), label(60, 90), label(60, 150), label(155, 90), strict=True)
    )
    ink[90 - gap - 1, 41:107] = ink[110 + gap, 41:107] = 1
    ink[90 - gap - 1 : 111 + gap, 45] = ink[90 - gap - 1 : 111 + gap, 104] = 1
    assert list(horizontal_centers(ink, rows, boxes)) == [
        (1, "MIDDLE_CENTER" if tight else "CENTER", "numeric_grid")
    ]
    ink[90:110, 104] = 0
    assert not list(horizontal_centers(ink, rows, boxes))


def test_competing_left_edge_and_existing_justification_are_preserved():
    from cader_mcp.sheet_horizontal import horizontal_centers

    ink = np.zeros((260, 360), np.uint8)
    rows, boxes = map(
        list, zip(label(60, 30, w=42), label(60, 90), label(60, 150), label(155, 90), strict=True)
    )
    ink[95:103, 52] = ink[95:103, 97] = 1
    ink[86, 61] = ink[118, 61] = 1
    assert not list(horizontal_centers(ink, rows, boxes))
    rows[1]["align"] = "CENTER"
    rows[0]["rotation"] = 90
    assert not list(horizontal_centers(ink, rows, boxes))


def test_column_dispersion_and_different_widths():
    from cader_mcp.sheet_horizontal import horizontal_centers

    ink = np.zeros((230, 220), np.uint8)
    ink[:, 35] = ink[:, 104] = 1
    rows, boxes = map(
        list,
        zip(
            *(label(70 - w // 2, 30 + i * 50, w=w, value="QF") for i, w in enumerate([28, 42, 38])),
            strict=True,
        ),
    )
    assert len(list(horizontal_centers(ink, rows, boxes))) == 3
    assert not list(horizontal_centers(ink, rows, [boxes[0]] * 3))
    assert not list(horizontal_centers(ink, [], []))


def test_calibration_uses_visible_ink_not_advance(monkeypatch):
    pytest.importorskip("cv2")
    from cader_mcp import sheet_metrics as m

    row, box = label(60, 50, w=40)
    metrics = m.Bounds(10, 10, 200, 100, 96, 218)
    monkeypatch.setattr(m, "bounds", lambda *_: metrics)
    rows = [row, dict(row, align="CENTER"), dict(row, rotation=90), dict(row, type="MTEXT")]
    edits = m.calibrate(rows, [box] * 4)
    assert len(edits) == 1 and edits[0]["advance"] == 43.6
    assert row["at"] == [58, -67] and row["height"] == 19.2
    assert all(r["at"] == [60, -69] for r in rows[1:])
    assert not m.calibrate([row], [box])
    assert not m.refit(row, box, metrics._replace(left=120))
    assert not m.refit(row, box, metrics._replace(width=160))
    assert not m.refit(row, box, metrics._replace(cap=50))


def test_run_bounds_and_preview_use_real_mask_offsets(monkeypatch):
    pytest.importorskip("cv2")
    pytest.importorskip("PIL")
    from PIL import ImageFont

    from cader_mcp import sheet_fonts as fonts
    from cader_mcp import sheet_metrics as m

    try:
        face = ImageFont.load_default(size=100)
    except TypeError:
        pytest.skip("scalable PIL font unavailable")
    monkeypatch.setattr(m, "face_for", lambda *_: face)
    monkeypatch.setattr(fonts, "face_for", lambda *_: face)
    m.bounds.cache_clear()
    fonts.shape.cache_clear()
    try:
        assert m.bounds("CADER_TXT", "42") is None
        a = m.bounds("CADER", "QFy")
        assert a.descent > 0 and a.advance > 0
        row = dict(type="TEXT", value="QFy", at=[10, -95], height=a.cap, factor=1)
        canvas = np.zeros((220, 320), np.uint8)
        assert m.paint(canvas, row) and canvas[96:].any()
        assert not m.paint(canvas, dict(row, style="CADER_TXT"))
    finally:
        m.bounds.cache_clear()
        fonts.shape.cache_clear()
