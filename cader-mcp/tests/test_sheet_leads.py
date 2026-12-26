"""Native lead alignment is stricter than raster coverage by thick line caps."""

import hashlib
import json

import pytest

np = pytest.importorskip("numpy")

from cader_mcp.sheet_leads import align_leads, terminal_ends  # noqa: E402


def sample(width=3, start=(12, 19), end=(70, 20), layer="LINES"):
    ink = np.zeros((100, 100), dtype=np.uint8)
    ink[19:22, 10:71] = 1
    residual = ink.copy()
    residual[:, :11] = 0
    path = (layer, np.array([start, end]), False, width)
    port = dict(start=[10, 20], end=[70, 20], stop="gap")
    return ink, residual, [path], [port]


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("vertical", [False, True])
@pytest.mark.parametrize("sign", [-1, 1])
def test_preserve_far_end_and_keep_source_untouched(reverse, vertical, sign):
    ink, rest, paths, terminals = sample(layer="OUTLINES")
    layer, pts, closed, width = paths[0]
    if vertical:
        pts, ink, rest = pts[:, ::-1], ink.T, rest.T
        for name in ("start", "end"):
            terminals[0][name].reverse()
    if sign < 0:
        pts = 99 - pts
        ink, rest = ink[::-1, ::-1], rest[::-1, ::-1]
        for name in ("start", "end"):
            terminals[0][name] = [99 - x for x in terminals[0][name]]
    if reverse:
        pts = pts[::-1]
    paths = [(layer, pts, closed, width)]
    old = pts.copy()
    result, evidence = align_leads(ink, rest, paths, terminals)
    assert len(evidence) == 1 and evidence[0]["before"] == old.tolist()
    assert np.array_equal(pts, old)
    assert result[0][1][int(reverse)].tolist() == terminals[0]["start"]
    assert result[0][1][1 - int(reverse)].tolist() == terminals[0]["end"]
    assert result[0][0] == "OUTLINES" and result[0][3] == width
    assert not align_leads(ink, rest, result, terminals)[1]


@pytest.mark.parametrize(
    "case",
    ["break", "crop", "far", "curved", "closed", "text", "duplicate", "branch", "short", "offset"],
)
def test_refuse_unsupported_alignment(case):
    ink, rest, paths, terminals = sample()
    layer, points, closed, width = paths[0]
    if case == "break":
        ink[20, 11] = 0
    if case == "crop":
        rest[20, 33] = 0
    if case == "far":
        points[0, 0] = 13
    if case == "curved":
        points = np.array([[12, 19], [13, 18], [70, 20]])
    if case == "closed":
        closed = True
    if case == "text":
        layer = "TEXT_HINT"
    if case == "duplicate":
        terminals.append(terminals[0])
    if case == "branch":
        paths.append((layer, np.array([[12, 19], [12, 33]]), False, 1))
    if case == "short":
        points[1, 0] = 18
    if case == "offset":
        points[1, 1] = 21
    paths[0] = (layer, points, closed, width)
    result, evidence = align_leads(ink, rest, paths, terminals)
    assert not evidence and result[0][1] is points


def test_one_straight_wire_can_reach_two_ports_across_a_bare_crossing():
    ink, rest, paths, _ = sample(1, (11, 20), (69, 20))
    rest[:, 70] = 0
    rest[:, 34] = ink[:, 34] = 1
    terminals = [dict(start=[x, 20], end=[34, 20], stop="branch") for x in (10, 70)]
    paths.append(("LINES", np.array([[34, 1], [34, 97]]), False, 1))
    result, evidence = align_leads(ink, rest, paths, terminals)
    assert len(evidence) == 1
    assert result[0][1].tolist() == [[10, 20], [70, 20]]
    assert result[1] is paths[1]
    # An off-axis fragment cannot move a crossing.
    paths[0][1][0, 1] = 19
    assert not align_leads(ink, rest, paths, terminals)[1]


def test_only_one_physical_block_endpoint_can_support_a_port():
    record = {"ports": [dict(start=[10, 20], end=[80, 20])]}
    segment = np.array([[3, 20], [10, 20]])
    path = (segment, False, 1)
    assert terminal_ends(record, [path]) == record["ports"]
    assert not terminal_ends(record, [path, path])
    assert not terminal_ends(record, [(segment, True, 1)])
    assert not terminal_ends(record, [(segment - [1, 0], False, 1)])


def test_reciprocal_ports_only_move_together_when_both_centres_are_offset():
    ink, rest, paths, _ = sample(3, (12, 19), (68, 21))
    rest[:, 70] = 0
    pair = [dict(start=[x, 20], end=[80 - x, 20], stop="peer") for x in (10, 70)]
    result, changes = align_leads(ink, rest, paths, pair)
    assert len(changes) == 1
    assert result[0][1].tolist() == [[10, 20], [70, 20]]
    for trial in (pair[:1], pair[1:], pair + [pair[0]]):
        assert not align_leads(ink, rest, paths, trial)[1]
    rest[20, 11] = 0
    assert not align_leads(ink, rest, paths, pair)[1]


def test_an_endpoint_between_distinct_nearby_ports_cannot_choose_by_iteration_order():
    ink, rest, paths, terminals = sample()
    neighbour = dict(start=[11, 20], end=[70, 20], stop="gap")
    for trial in (terminals + [neighbour], [neighbour, *terminals]):
        assert not align_leads(ink, rest, paths, trial)[1]


@pytest.mark.parametrize("pen", [1, 2, 3])
@pytest.mark.parametrize("vertical", [True, False])
def test_readback_uses_same_endpoints_in_block_and_model_space(tmp_path, pen, vertical):
    cv2 = pytest.importorskip("cv2")
    ezdxf = pytest.importorskip("ezdxf")
    from cader_mcp.sheet_benchmark import predict
    from cader_mcp.sheet_dxf import redraw

    # No template, labels, network or desired endpoints enter the redraw.
    raw = np.full((260, 920), 255, np.uint8)
    cv2.rectangle(raw, (221, 95), (311, 133), 0, pen)
    cv2.rectangle(raw, (600, 95), (690, 133), 0, pen)
    for start, stop in [(22, 221), (311, 600), (690, 888)]:
        cv2.line(raw, (start, 114), (stop, 114), 0, pen)
    image = cv2.imencode(".png", raw.T if vertical else raw)[1].tobytes()
    sha = hashlib.sha256(image).hexdigest()
    key = "B" + sha[:12]
    source = dict(id=key, sha256=sha)
    (tmp_path / (key + ".png")).write_bytes(image)
    ocr = tmp_path / "ocr"
    ocr.mkdir()
    (ocr / (key + ".json")).write_text(json.dumps(dict(source=source, labels=[])))
    predict((tmp_path, source, tmp_path))
    redraw((tmp_path, source, tmp_path, ocr, True))
    doc = ezdxf.readfile(tmp_path / (key + ".dxf"))
    inserts = list(doc.modelspace().query("INSERT"))
    assert len(inserts) == 2

    def endpoints(lines):
        positions = set()
        for e in lines:
            if not e.closed:
                points = e.get_points("xy")
                for x, y in (points[0], points[-1]):
                    positions.add((-y, x) if vertical else (x, -y))
        return positions

    tips = endpoints(line for ref in inserts for line in ref.virtual_entities())
    external = endpoints(doc.modelspace().query("LWPOLYLINE"))
    shared = sorted(tips & external)
    assert len(shared) == 4
    for (u, v), edge in zip(shared, (221, 311, 600, 690), strict=True):
        assert abs(u - edge) <= 10 and v == 114
    report = json.loads((tmp_path / (key + ".semantic.json")).read_bytes())
    assert report["aligned_endpoints"] == 4
    assert not report["quality_accepted"]


def test_reopened_line_caps_cannot_conceal_stale_block_or_wire_endpoint():
    ezdxf = pytest.importorskip("ezdxf")
    from cader_mcp.sheet_leads import verify_alignment

    doc = ezdxf.new()
    model = doc.modelspace()
    block = doc.blocks.new("D")
    block.add_lwpolyline([(0, 0), (5, 0)], dxfattribs={"const_width": 4})
    part = model.add_blockref("D", (10, -20))
    wire = model.add_lwpolyline(
        [(15, -20), (65, -20)], dxfattribs={"const_width": 4, "layer": "LINES"}
    )
    change = [dict(before=[[16, 20], [65, 20]], path=[[15, 20], [65, 20]])]
    assert verify_alignment(model, change) == 1
    part.dxf.insert = (9.99, -20)
    with pytest.raises(ValueError, match="block terminal"):
        verify_alignment(model, change)
    part.dxf.insert = (10, -20)
    wire[0] = (15.01, -20)
    with pytest.raises(ValueError, match="wire missing"):
        verify_alignment(model, change)
