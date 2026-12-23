"""Local pixels only. Never starts AutoCAD or loads OCR weights."""

import pytest

from cader_mcp.sheet_live import drawing_script, entity, verify_entities


def test_console_accepts_typed_values_only_and_checks_saved_attributes(tmp_path):
    label = dict(type="TEXT", at=[10, 15], value="K1", height=4, layer="LABELS", factor=1)
    assert '(1 . "K1")' in entity(label)
    for change in (
        dict(value='x"\n'),
        dict(value="%<field>%"),
        dict(height=float("nan")),
        dict(at=[0, 1e20]),
        dict(type="RAW"),
        dict(layer="X)"),
    ):
        with pytest.raises(ValueError):
            entity({**label, **change})
    script = "\n".join(drawing_script({"TEXT": 1}))
    assert "DWGTITLED" in script and "(entmod d)" in script
    (tmp_path / "readback.txt").write_text("TEXT\nLABELS\n4\nK1\n10\n15\nEND\n")
    verify_entities(tmp_path, [label])
    with pytest.raises(ValueError):
        verify_entities(tmp_path, [dict(label, value="K2")])
    with pytest.raises(ValueError):
        verify_entities(tmp_path, [dict(label, at=[11, 15])])


def vision():
    np = pytest.importorskip("numpy")
    cv2 = pytest.importorskip("cv2")
    pytest.importorskip("skimage")
    return np, cv2


def test_blade_with_two_leads_and_symmetric_split_body():
    np, cv2 = vision()
    from cader_mcp.sheet_parts import assemblies

    ink = np.zeros((240, 360), np.uint8)
    cv2.line(ink, (0, 50), (85, 50), 1)
    cv2.line(ink, (140, 50), (275, 50), 1)
    cv2.line(ink, (80, 78), (140, 50), 1)
    for sample in (ink, ink.T):
        [candidate] = assemblies(sample, [])
        assert candidate["assembly"] == "open_contact"
        assert not assemblies(sample, [candidate])
    ink[50, 85:141] = 1
    assert not any(r["assembly"] == "open_contact" for r in assemblies(ink, []))
    ink.fill(0)
    cv2.line(ink, (135, 0), (135, 239), 1)
    cv2.polylines(ink, [np.array([[120, 100], [150, 100], [135, 136]])], True, 1, 3)
    assert assemblies(ink, [])[0]["assembly"] == "split_body"


def test_no_invented_connection_at_gap_frame_or_crossing():
    np, cv2 = vision()
    from cader_mcp.sheet_wires import junction, restore, restore_dots

    ink = np.zeros((90, 90), np.uint8)
    ink[45, :] = 1
    ink[:, 45] = 1
    paths = [
        ("LINES", np.array(p), False, 1)
        for p in (
            [[0, 45], [45, 45]],
            [[45, 45], [89, 45]],
            [[45, 0], [45, 45]],
            [[45, 45], [45, 89]],
        )
    ]
    result, graph = restore(ink, paths, [])
    assert len(result) == 2 and graph["nodes"] == [dict(at=[45, 45], kind="crossing_unknown")]
    assert len(restore(ink, paths, [], [[45, 45, 80, 80]])[0]) == 4
    drawn = ink.copy()
    cv2.circle(ink, (45, 45), 4, 1, -1)
    result, graph = restore(ink, paths, [])
    assert len(result) == 4 and graph["nodes"][0]["kind"] == "dot"
    for pts, pen in restore_dots(ink, drawn, graph["nodes"]):
        cv2.polylines(drawn, [np.rint(pts).astype(np.int32)], True, 1, pen)
    assert junction(drawn, 45, 45) == "dot"
    ink.fill(0)
    ink[45, :] = 1
    ink[45:, 45] = 1
    assert junction(ink, 45, 45) == "tee"
    ink[:, 45] = 0
    split = [("LINES", np.array([[a, 45], [b, 45]]), False, 1) for a, b in ((0, 44), (46, 89))]
    result, graph = restore(ink, split, [])
    assert len(result) == 2 and graph["breaks"] == [[[44, 45], [46, 45]]]
    with pytest.raises(ValueError, match="source evidence"):
        restore(ink, [], [dict(ports=[dict(start=[0, 45], end=[89, 45])])])


def test_label_removal_is_confined_to_isolated_supported_ink(monkeypatch):
    np, cv2 = vision()
    from cader_mcp import sheet_text

    class Font:
        def getbbox(self, text):
            return (0, 0, len(text) * 50, 65)

    monkeypatch.setattr(sheet_text, "face", Font)
    ink = np.zeros((120, 120), np.uint8)
    cv2.putText(ink, "R82", (24, 55), 0, 1, 1)
    label = dict(text="R82", score=0.99, quad=[[24, 30], [86, 30], [86, 57], [24, 57]])
    rows, mask = sheet_text.select_text(ink, [], [label, label])
    assert len(rows) == 1 and rows[0]["type"] == "TEXT" and np.array_equal(mask, ink)
    assert not sheet_text.select_text(ink, [], [dict(label, score=0.94)])[0]
    assert not sheet_text.select_text(ink, [dict(shapes=[], bounds=[20, 30, 50, 60])], [label])[0]
    ink[44, :] = 1
    rows, mask = sheet_text.select_text(ink, [], [label])
    assert not rows and not mask.any()
