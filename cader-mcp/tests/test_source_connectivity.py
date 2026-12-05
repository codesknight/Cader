import pytest

from cader_mcp.source_connectivity import polyline_bodies, short_ink_bridges

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("skimage")


def scene():
    image = np.full((40, 80), 255, np.uint8)
    image[20, 10:71] = 0
    image[20, 39:42] = 180
    rendered = np.zeros_like(image)
    rendered[20, 10:39] = 255
    rendered[20, 42:71] = 255
    return image, rendered


def test_observed_weak_ink_connects_distinct_native_components_as_proposals_only():
    image, rendered = scene()
    rows = short_ink_bridges(image, rendered)
    assert rows
    assert all(r["status"] == "proposal" for r in rows)
    assert all(180 >= image[y, x] for r in rows for x, y in r["points"])
    points = {tuple(p) for r in rows for p in r["points"]}
    assert {(38, 20), (39, 20), (40, 20), (41, 20), (42, 20)} <= points
    assert short_ink_bridges(image, rendered) == rows


@pytest.mark.parametrize("case", ["white_gap", "one_component", "masked", "large_gap"])
def test_no_invented_connection_or_recount_of_already_connected_ink(case):
    image, rendered = scene()
    excluded = None
    if case == "white_gap":
        image[20, 39:42] = 255
    elif case == "one_component":
        rendered[20, 39:42] = 255
    elif case == "masked":
        excluded = np.zeros_like(image)
        excluded[18:23, 37:44] = 255
    else:
        rendered[20, 25:56] = 0
    assert short_ink_bridges(image, rendered, excluded) == []


def test_wide_polyline_body_does_not_add_rounded_native_end_caps():
    path = {"points": [[15, 20], [30, 20]], "closed": False, "stroke_width": 8}
    native = polyline_bodies((40, 50), [path])
    rounded = np.zeros_like(native)
    cv2.polylines(rounded, [np.array(path["points"])], False, 255, 8)
    assert native[20, 12] == 0
    assert rounded[20, 12] == 255
    assert native[20, 20] == 255
    assert native[30, 20] == 0


def test_large_projection_requires_bounded_tiles_instead_of_a_giant_buffer():
    with pytest.raises(ValueError, match="REQUIRES_TILING"):
        polyline_bodies((4000, 5000), [])


def test_faint_antialias_touch_does_not_bridge_separate_glyph_parts():
    image, rendered = scene()
    image[20, 39:42] = 221
    assert short_ink_bridges(image, rendered) == []
