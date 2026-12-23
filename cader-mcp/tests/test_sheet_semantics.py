"""Independent synthetic cases. No network, application or real OCR calls."""

import pytest

from cader_mcp.sheet_live import entity


def test_audit_checks_duplicates_and_positions_and_rejects_unbound_path(tmp_path):
    from cader_mcp.sheet_audit import compare_rows, expected_row, saved_snapshot

    row = expected_row(dict(type="AcDbLine", layer="A", start_point=[0, 0, 0], end_point=[1, 2, 0]))
    other = expected_row(dict(type="AcDbCircle", layer="B", center=[1, 1, 0], radius=1))
    compare_rows([row, other], [list(map(str, other)), list(map(str, row))])
    for changed in ([row], [row, row], [other, row, row], [other, (*row[:-1], 1)]):
        with pytest.raises(ValueError):
            compare_rows([row, other], changed)
    with pytest.raises(ValueError):
        saved_snapshot(tmp_path, "../another")


def test_closed_insert_and_rotation_schema():
    row = dict(type="INSERT", layer="DEVICES", at=[12, 5], name="CADER_RELAY_" + "a" * 20)
    assert "AcDbBlockReference" in entity(row)
    with pytest.raises(ValueError):
        entity(dict(row, name='A") (command'))
    assert "1.5707963" in entity(
        dict(type="TEXT", layer="LABELS", at=[1, 1], rotation=90, height=2, value="KA1", factor=1)
    )


def vision():
    pytest.importorskip("cv2")
    return pytest.importorskip("numpy")


def test_adjacent_tags_one_body_and_ambiguous_cases():
    vision()
    from cader_mcp.sheet_semantics import identify

    ports = [dict(start=[20, 40], end=[1, 40]), dict(start=[60, 40], end=[89, 40])]
    body = dict(bounds=[20, 20, 61, 82], ports=ports)
    pad = dict(body, bounds=[20, 20, 61, 61])

    def check(tag, records, score=0.98):
        return identify(
            records, [dict(quad=[[19, 6], [54, 6], [54, 17], [19, 17]], text=tag, score=score)]
        )

    for tag, kind in [
        ("QF2", "breaker"),
        ("ＫＡ３", "relay"),
        ("KM7", "contactor"),
        ("XT1:2", "terminal"),
    ]:
        assert check(tag, [pad if kind == "terminal" else body])[0]["kind"] == kind
    assert not check("QF2", [pad])
    assert not check("KM1", [dict(body, ports=ports + ports)])
    assert not check("X1", [body])
    assert not check("KM2", [body, body])
    assert not check("K1", [body])
    assert not check("KA3", [body], 0.4)
    assert not check("QF2", [dict(body, ports=[])])


def test_network_keeps_crossing_axes_separate_and_only_repairs_source_supported_gap():
    np = vision()
    import cv2

    from cader_mcp.sheet_repair import repair_nets
    from cader_mcp.sheet_semantics import compare, network

    ink = np.zeros((65, 65), np.uint8)
    ink[32, 8:57] = ink[8:57, 32] = 1
    records = [
        dict(bounds=box, ports=[dict(start=p, end=[32, 32], stop="branch")])
        for box, p in [
            ([0, 26, 9, 39], [8, 32]),
            ([56, 26, 65, 39], [56, 32]),
            ([26, 0, 39, 9], [32, 8]),
            ([26, 56, 39, 65], [32, 56]),
        ]
    ]
    graph = dict(nodes=[dict(at=[32, 32], kind="crossing_unknown")])
    expected = network(ink, records, graph)
    assert [n["ports"] for n in expected["nets"]] == [["0.0", "1.0"], ["2.0", "3.0"]]
    drawn = ink.copy()
    drawn[32, 18:21] = 0
    assert compare(expected, network(drawn, records, graph))["missing"] == [("0.0", "1.0")]

    def emit(layer, path, closed, pen):
        cv2.polylines(drawn, [path], closed, 1, pen)

    assert not repair_nets(drawn.copy(), drawn, records, graph, expected, emit)
    assert len(repair_nets(ink, drawn, records, graph, expected, emit)) == 1
    assert np.array_equal(ink, drawn)
    drawn[29:36, 29:36] = 1
    joined = network(drawn, records, graph)
    assert len(compare(expected, joined)["unexpected"]) == 4
    assert not repair_nets(ink, drawn, records, graph, expected, emit)


def test_block_reuse_and_readback(tmp_path):
    np = vision()
    pytest.importorskip("skimage")
    ezdxf = pytest.importorskip("ezdxf")
    from cader_mcp.sheet_dxf import flattened, typed_export
    from cader_mcp.sheet_semantics import insert_body

    doc = ezdxf.new()
    for x in [30, 90]:
        rec = dict(bounds=[x, 10, x + 10, 21])
        insert_body(doc, rec, "relay", [(np.array([[x, 10], [x + 8, 20]]), False, 1)])
    doc.saveas(tmp_path / "check.dxf")
    doc = ezdxf.readfile(tmp_path / "check.dxf")
    result = typed_export(doc, {})
    assert len(result["blocks"]) == 1 and len(result["entities"]) == 2
    assert [e.get_points("xy")[0] for e in flattened(doc.modelspace())] == [(30, -10), (90, -10)]


def test_retains_table_border_and_recovers_rotated_glyphs(monkeypatch):
    np = vision()
    from PIL import ImageFont

    from cader_mcp import sheet_text

    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 100)
    except OSError:
        font = ImageFont.load_default(size=100)
    monkeypatch.setattr(sheet_text, "face", lambda: font)
    ink = np.zeros((160, 160), np.uint8)
    sheet_text.paint_text(
        ink, dict(type="TEXT", value="QF1", height=24, factor=1, at=[19, -14], rotation=270)
    )
    import cv2

    x, y, w, h = cv2.boundingRect(ink)
    ink[:, x - 2] = 1
    label = dict(
        text="QF1", score=0.99, quad=[[x - 2, y], [x + w, y], [x + w, y + h], [x - 2, y + h]]
    )
    rows, used = sheet_text.select_text(ink, [], [label], True)
    assert len(rows) == 1 and rows[0]["rotation"] == 270
    assert not used[:, x - 2].any()
