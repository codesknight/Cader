import json

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from cader_mcp.sheet_preflight import dxf_preflight, intersects, preflight  # noqa: E402


def label(x, y, width, height, value="ABC"):
    r, b = x + width - 1, y + height - 1
    return dict(quad=[[x, y], [r, y], [r, b], [x, b]], text=value)


@pytest.mark.parametrize("transpose", [True, False])
def test_repeated_placeholders_and_tile_seams(transpose):
    ink = np.zeros((128, 1140), np.uint8)
    for y in range(6, 114, 28):
        for x in range(995, 1091, 16):
            cv2.rectangle(ink, (x, y), (x + 10, y + 14), 1)
    result = preflight(ink.T if transpose else ink)
    assert result["possible_runs"] == 4 and result["ring_glyphs"] == 24
    assert all(r["vertical"] == transpose for r in result["runs"])
    assert "possible_placeholder_runs" in result["warnings"]
    assert intersects(label(6, 995, 15, 11) if transpose else label(995, 6, 11, 15), result)
    assert not intersects(label(0, 0, 1, 1), result)
    assert not intersects(label(0, 0, 1110, 112), result)


def test_raster_risks_do_not_assume_missing_glyphs_from_zeros_or_absent_data():
    ink = np.zeros((100, 220), np.uint8)
    for y in range(10, 90, 20):
        for x in range(10, 207, 17):
            cv2.circle(ink, (x, y), 6, 1)
    assert preflight(ink)["warnings"] == ["no_text_size_evidence"]
    result = preflight(ink, [label(1, 1, 12, 60, "A\ufffd"), label(5, 5, 20, 18)])
    assert result["warnings"] == ["invalid_or_box_characters", "small_text"]
    assert result["under_14px"] == 1 and result["median_short_edge"] == 15
    with pytest.raises(ValueError):
        preflight(ink[:0])


def test_dxf_declared_missing_font_is_detected_even_for_ascii_in_a_block():
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new("R2010")
    doc.styles.add("NoFile", font="cader-nonexistent-20261224.ttf")
    block = doc.blocks.new("Test")
    block.add_text("Fixture123", dxfattribs={"style": "NoFile"})
    for i in (0, 1):
        doc.modelspace().add_blockref("Test", (0, i))
    result = dxf_preflight(doc)
    assert result["unavailable_style_or_font"] == 1
    assert result["labels"] + result["unresolved_font"] == 1
    assert "Fixture123" not in json.dumps(result)
