"""Pixel masks, vetoes and real DXF round trips without access to any local project."""

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def label(text="A3"):
    return dict(text=text, score=0.998, quad=[[39, 39], [110, 39], [110, 90], [39, 90]])


def scene():
    ink = np.zeros((130, 150), np.uint8)
    for x in (45, 80):
        cv2.rectangle(ink, (x, 44), (x + 23, 85), 1, 3)
    ink[63:65, :] = 1
    ink[:, 68] = 1
    return ink


def test_crossing_is_not_consumed():
    from cader_mcp.sheet_writeback import split

    ink = scene()
    original = ink.copy()
    (x, y, r, b), glyph, separated = split(ink, [39, 39, 111, 91])
    assert separated and np.array_equal(original, ink)
    ink[y:b, x:r] -= glyph
    assert ink[63:65].all() and ink[:, 68].all()
    assert ink.sum() == 2 * 150 + 128
    # A diagonal conductor entering the source window is not a removable rule.
    raw = scene()
    raw[63:65, :] = 0
    cv2.line(raw, (0, 0), (51, 50), 1, 2)
    assert split(raw, [39, 39, 111, 91]) is None


@pytest.mark.parametrize(
    "block",
    [
        "lead",
        "device",
        "reserved",
        "second",
        "placeholder",
        "model",
        "digit",
        "conflict",
        "unsafe",
        "none",
    ],
)
def test_writeback_guard(monkeypatch, block):
    from cader_mcp import sheet_writeback as m

    def mock_fit(*args, **kwargs):
        return [dict(score=0.91, style="CADER", height=40, factor=1.0, ink_ratio=1)]

    monkeypatch.setattr(m, "fit", mock_fit)
    ink = scene()
    used = np.zeros_like(ink)
    targets = []
    data = dict(labels=[label()])
    records = []
    risk = None
    region = [42, 50, 50, 52]
    if block == "lead":
        records.append(dict(ports=[dict(start=[50, 51], end=[42, 51])]))
    elif block == "device":
        records.append(dict(shapes=[], bounds=region))
    elif block == "reserved":
        targets.append(region)
    elif block == "second":
        data["second"] = [label()]
    elif block == "placeholder":
        risk = dict(warnings=["possible_placeholder_runs"], runs=[dict(box=region)])
    elif block == "conflict":
        data["local"] = [label("A8")]
    elif block == "unsafe":
        data["labels"] = [label("%%U")]

    def reader(images):
        if block == "model":
            return ()
        return [("A8" if block == "digit" else "A3", 0.99)] * len(images)

    before = list(targets)
    rows, report = m.restore(ink, used, records, targets, data, risk, reader=reader)
    if block == "none":
        assert len(rows) == len(targets) == 1
        assert report["labels"][0]["cross"] and rows[0]["value"] == "A3"
        assert used.any() and not used[:, 68].any() and not used[63:65].any()
    else:
        assert not used.any() and targets == before and rows == []


def table():
    from cader_mcp.sheet_cell import justify

    ink = np.zeros((320, 390), np.uint8)
    boxes = []
    rows = []
    for x in (10, 190):
        for y in range(10, 275, 72):
            cv2.rectangle(ink, (x, y), (x + 180, y + 72), 1)
            boxes.append([x + 55, y + 11, x + 126, y + 52])
            rows.append(dict(type="TEXT", value="X1", at=[x + 55, -y - 51], height=41))
    return ink, rows, boxes, justify


def test_closed_cells_with_shared_descent(tmp_path):
    ezdxf = pytest.importorskip("ezdxf")
    from cader_mcp.sheet_alignment import origin, placement

    ink, rows, boxes, justify = table()
    assert not justify(ink, rows, boxes, existing=len(rows))
    edits = justify(ink, rows, boxes)
    assert len(edits) == 8 and edits[0]["witnesses"] == 4
    assert rows[0]["align"] == "MIDDLE" and rows[0]["at"] == [100, -46]
    assert origin(rows[0], 71, 41) == (65, 26)
    doc = ezdxf.new()
    doc.modelspace().add_text("X1").set_placement(
        rows[0]["at"], align=ezdxf.enums.TextEntityAlignment.MIDDLE
    )
    doc.saveas(tmp_path / "middle.dxf")
    entity = ezdxf.readfile(tmp_path / "middle.dxf").modelspace()[0]
    assert placement(entity) == ([100, -46], dict(align="MIDDLE"))


def test_independent_witnesses_required():
    ink, rows, boxes, justify = table()
    ink[:, 10] = 0
    assert not justify(ink, rows, boxes)
    ink, rows, boxes, justify = table()
    assert not justify(ink, rows[:4], boxes[:4])
    assert not justify(ink, rows[:5] + [rows[4].copy()], boxes[:5] + [boxes[4]])
    assert not justify(ink, rows, [[x, y + 5, r, b + 5] for x, y, r, b in boxes])


def test_identical_ocr_crops_are_not_two_models(monkeypatch):
    from cader_mcp import cad_ocr
    from cader_mcp import sheet_writeback as m

    monkeypatch.setattr(
        m,
        "fit",
        lambda *args, **kw: [dict(score=0.90, ink_ratio=1, style="CADER", height=42, factor=1)],
    )
    monkeypatch.setattr(m, "adjacent", lambda *args, **kw: False)
    monkeypatch.setattr(cad_ocr, "current", lambda: None)
    ink = scene()
    used = np.zeros_like(ink)
    rows, proof = m.restore(
        ink, used, [], [], dict(labels=[label("3")]), None, reader=lambda x: [("3", 1)]
    )
    assert not rows and not used.any() and proof["counts"]["character_veto"] == 1


def test_held_out_audit_counts_corrections_and_extras_separately():
    from cader_mcp.sheet_writeback_audit import score

    def row(x):
        return dict(type="TEXT", value="A3", at=[x, -66])

    ref = dict(
        transform=[1, 0, 0], labels=[dict(value="A3", rotation=0, anchor=[39, -66], height=20)]
    )
    before = dict(source="a", entities=[row(52)], label_targets=[[39, 39, 111, 91]])
    after = dict(
        source="a",
        entities=[row(39), row(220)],
        label_targets=before["label_targets"] + [[220, 40, 265, 90]],
    )
    audit, added = score(ref, before, after, dict(source="a", labels=[label()]), detected=1)
    assert audit["offset_restored_in_place"] == audit["gained"] == audit["added_extra"] == 1
    assert added[0]["result"] == "extra"
    with pytest.raises(ValueError, match="unbound"):
        score(ref, before, after, dict(source="b"))
