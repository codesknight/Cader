import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")
pytest.importorskip("ezdxf")


def test_projection_boxes_preserve_joined_ink_and_rotation():
    from cader_mcp.sheet_specialist import glyph_boxes

    line = np.zeros((10, 22), np.uint8)
    line[:, 0:9] = line[:, 13:22] = 1
    assert glyph_boxes(line, [0, 0, 22, 10], 0, "K2") == [[0, 0, 9, 10], [13, 0, 22, 10]]
    assert glyph_boxes(np.rot90(line), [0, 0, 10, 22], 90, "K2") == [[0, 13, 10, 22], [0, 0, 10, 9]]
    line[4, :] = 1
    assert not glyph_boxes(line, [0, 0, 22, 10], 0, "K2")


def test_bounded_disputes_and_no_remote_text_injection():
    from cader_mcp.sheet_decision import resolve
    from cader_mcp.sheet_lines import requests_for

    words = [
        dict(box=[8, y, 60, y + 18], score=0.9, text="QF2", angle=0) for y in range(8, 400, 40)
    ]
    assert len(requests_for(dict(words=words))) == 3
    assert not requests_for(dict(words=[dict(words[0], score=0.999)]))
    assert resolve(words[0], "QF3", None) == ("QF2", "conflict")
    assert resolve(words[0], "QF2", None) == ("QF2", "line_agrees")
    assert resolve(words[0], "<script>", None)[1] == "conflict"
    t = dict(words[0], readings=[("Q", 0.98), ("F", 0.99), ("3", 0.98)])
    assert resolve(t, "QF2", None)[1] == "conflict"


def test_strict_disjoint_one_to_one_categories():
    from cader_mcp.sheet_diagnostics import diagnose

    ref = dict(
        transform=[1, 0, 0],
        labels=[
            dict(value=s, rotation=0, height=12, anchor=[x, 0])
            for x, s in [(0, "Q"), (2, "Q"), (100, "B"), (200, "C"), (300, "D"), (400, "E")]
        ],
    )
    rows = [
        dict(value=s, at=[x, 0], rotation=a)
        for x, s, a in [(1, "Q", 0), (112, "B", 0), (200, "C", 90), (300, "Z", 0), (412, "Y", 90)]
    ]
    counts = diagnose(ref, rows, [])
    for k in (
        "strict",
        "same_text_shifted",
        "same_text_rotated",
        "different_text_close",
        "multiple_differences",
        "unpaired",
    ):
        assert counts[k] == 1
    assert counts["content_bag"] == 3
    empty = diagnose(ref, [], [], {"labels": []})
    assert empty["strict"] == 0
    assert empty["unpaired_without_ocr_box"] == 6


def test_style_allowlist_and_native_readback(tmp_path):
    from cader_mcp.sheet_live import entity, verify_entities

    row = dict(
        type="TEXT", layer="LABELS", value="ABC", at=[0, 0], height=12, factor=1, style="CADER_ISO"
    )
    assert '(7 . "CADER_ISO")' in entity(row)
    with pytest.raises(ValueError):
        entity(dict(row, style='bad"'))
    data = "TEXT\nLABELS\n12\nABC\nCADER_ISO\n0\n1\n0\n0\nEND\n"
    (tmp_path / "readback.txt").write_text(data)
    verify_entities(tmp_path, [row], layout=True)
    with pytest.raises(ValueError):
        verify_entities(tmp_path, [dict(row, style="CADER_SONG")], layout=True)


def test_correct_only_when_both_scaled_and_native_support(monkeypatch):
    from cader_mcp import sheet_decision as d
    from cader_mcp import sheet_text as t
    from cader_mcp.sheet_decision import repair_rows

    ink = np.ones((20, 40), np.uint8)
    rows = [dict(type="TEXT", value="MP", height=20, at=[0, -19], factor=1)]
    votes = [
        dict(
            text="NP",
            score=0.99,
            angle=0,
            confirmed=False,
            quad=[[0, 0], [39, 0], [39, 19], [0, 19]],
        )
    ]
    monkeypatch.setattr(
        d,
        "fit",
        lambda glyph, s: [
            dict(style="CADER", score=0.95 if s == "NP" else 0.5, descent=0, height=20, factor=1)
        ],
    )
    monkeypatch.setattr(t, "paint_text", lambda canvas, row: None)
    monkeypatch.setattr("cader_mcp.sheet_fonts.raster", lambda *_: np.zeros_like(ink))
    assert not repair_rows(ink, rows, [[0, 0, 40, 20]], votes)
    assert rows[0]["value"] == "MP"
    monkeypatch.setattr("cader_mcp.sheet_fonts.raster", lambda *_: ink)
    assert len(repair_rows(ink, rows, [[0, 0, 40, 20]], votes)) == 1
    assert rows[0]["value"] == "NP"
