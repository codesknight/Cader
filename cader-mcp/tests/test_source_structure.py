import hashlib

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("skimage")
from cader_mcp.source_geometry_fidelity import geometry_fidelity  # noqa: E402
from cader_mcp.source_structure import (  # noqa: E402
    circular,
    discover,
    reconstruct,
    signature,
    vertices,
)


def symbols():
    ink = np.zeros((112, 300), np.uint8)
    for x in (55, 155, 255):
        cv2.line(ink, (x, 0), (x, 34), 255)
        cv2.line(ink, (x, 76), (x, 111), 255)
        cv2.polylines(
            ink,
            [
                np.array(
                    [[x, 34], [x - 15, 38], [x - 19, 69], [x, 76], [x + 20, 65], [x + 14, 46]],
                    np.int32,
                )
            ],
            True,
            255,
        )
        cv2.line(ink, (x - 15, 38), (x + 20, 65), 255)
    return ink


def test_discovery_and_reuse_need_fresh_evidence_without_library(tmp_path, monkeypatch):
    from cader_mcp import drawing_priors

    monkeypatch.setattr(drawing_priors, "ASSET", tmp_path / "v1.json")
    ink = symbols()
    raw = cv2.imencode(".png", 255 - np.pad(ink, 16))[1].tobytes()
    path = tmp_path / "fixture.png"
    path.write_bytes(raw)
    request = dict(
        source=dict(width=332, height=144, sha256=hashlib.sha256(raw).hexdigest()),
        bounds=[16, 16, 316, 128],
        observations_only=True,
        items=[],
    )
    parent = geometry_fidelity(path, request)
    assert not parent["geometry_supported"]
    assert "symbol_hypothesis" not in parent
    [group] = parent["structure_regions"]
    assert len(group) == 3
    first = geometry_fidelity(path, dict(request, bounds=group[0]))["structure_hypothesis"]
    assert first["not_source_approval"] and first["shapes"] and not first["reused"]
    for box in group[1:]:
        observed = geometry_fidelity(
            path, dict(request, bounds=box, known_structure_keys=[first["key"]])
        )
        hint = observed["structure_hypothesis"]
        assert hint["key"] == first["key"] and hint["reused"] and not hint["shapes"]
        assert not observed["geometry_supported"]
    del request["observations_only"]
    report = geometry_fidelity(path, request)
    assert "structure_hypothesis" not in report and "structure_regions" not in report
    assert path.read_bytes() == raw


def test_changed_ink_does_not_reuse_even_if_topology_is_unchanged():
    ink = symbols()[:, 30:82].copy()
    first = reconstruct(ink)
    y, x = np.argwhere(ink > 0)[12]
    ink[y, x] -= 1
    after = reconstruct(ink, [first["key"]])
    assert after and not after["reused"] and after["key"] != first["key"]
    assert signature((ink > 0).astype(np.uint8))[0][2] == [[0, 1]]


def test_arc_follows_junctions_and_rejects_flat_chain():
    t = np.linspace(-1.1, 1.1, 16)
    xy = np.column_stack([20 + 11 * np.cos(t), 15 + 11 * np.sin(t)])
    arc = circular(xy, False)
    assert arc["kind"] == "arc" and arc["radius"] == pytest.approx(11)
    pts, closed = vertices(arc)
    assert not closed and np.allclose(pts[[0, -1]], xy[[0, -1]])
    t = np.linspace(0, 2 * np.pi, 18, endpoint=False)
    circle = circular(np.column_stack([20 + 11 * np.cos(t), 15 + 11 * np.sin(t)]), True)
    assert circle["kind"] == "circle"
    assert circular([[x, 3] for x in range(10)], False) is None


def test_plain_wires_and_isolated_glyphs_abstain():
    for pen in (1, 2, 3):
        a = np.zeros((112, 112), np.uint8)
        cv2.line(a, (0, 50), (111, 50), 255, pen)
        cv2.line(a, (40, 0), (40, 111), 255, pen)
        assert reconstruct(a) is None and not discover(a, (0, 0))
        for ch in "RJOVY":
            a.fill(0)
            cv2.putText(a, ch, (20, 80), 0, 2, 255, pen)
            assert reconstruct(a) is None and not discover(a, (0, 0))
    assert reconstruct(np.zeros((48, 481), np.uint8)) is None


def test_sheet_seams_ocr_and_conservative_peer_links():
    from cader_mcp.sheet_structure import scan, sheet_hints

    ink = np.zeros((260, 740), np.uint8)
    for x in [120, 360, 610]:
        cv2.circle(ink, (x, 100), 25, 1)
    cv2.line(ink, (0, 100), (739, 100), 1)
    before = ink.copy()
    rows, _ = scan(ink, edge=120)
    assert len(rows) == 3
    assert rows == scan(ink)[0]
    assert rows[0]["ports"][1]["peer"] == 1
    assert rows[1]["ports"][0]["peer"] == 0
    assert rows[2]["prototype"] == 0
    hints = sheet_hints(ink, [dict(bounds=[330, 70, 390, 131])])
    assert len(hints) == 2 and not any("shapes" in row for row in hints)
    assert np.array_equal(before, ink)
    ink[100, 220] = 0
    cv2.line(ink, (480, 0), (480, 240), 1)
    after, _ = scan(ink, edge=120)
    assert len(after) == 3 and not any("peer" in p for r in after for p in r["ports"])
    assert after[0]["ports"][1]["stop"] == "gap"
    assert after[1]["ports"][1]["stop"] == "branch"


def test_reuse_scaled_rotated_ink_with_local_noise_but_never_a_new_hole():
    from cader_mcp.sheet_structure import fit_instances

    def symbol(r):
        z = r + 6
        a = np.zeros((2 * z + 1, 2 * z + 1), np.uint8)
        cv2.rectangle(a, (6, 6), (2 * z - 6, 2 * z - 6), 1)
        cv2.line(a, (0, z), (2 * z, z), 1)
        return a

    a = symbol(18)
    b = np.rot90(symbol(15)).copy()
    b[len(b) // 2, 7] = 1
    canvas = np.zeros((100, 210), np.uint8)
    canvas[: len(a), : len(a)] = a
    canvas[: len(b), 100 : 100 + len(b)] = b
    boxes = [[0, 0, len(a), len(a)], [100, 0, 100 + len(b), len(b)]]
    items = [dict(bounds=box) for box in boxes]
    fit_instances(canvas, items)
    assert items[1]["prototype"] == 0 and items[1]["rotation"] == 90
    assert items[1]["shapes"] != items[0]["shapes"]
    cv2.line(canvas, (106, 21), (136, 21), 1)
    items = [dict(bounds=box) for box in boxes]
    fit_instances(canvas, items)
    assert "prototype" not in items[1]


def test_sheet_scoring_is_one_to_one_and_distinguishes_text_anchors():
    from cader_mcp.sheet_benchmark import score

    ref = dict(
        transform=[1, 0, 50],
        segments=[[[0, 50], [30, 20]]],
        symbol_groups=[[[0], [0]]],
        labels=[dict(anchor=[10, 45])],
    )
    result = score(dict(records=[dict(bounds=[0, 0, 30, 30], ports=[])], rejected=[]), ref)
    assert result["instances"] == 2 and result["selected_iou50"] == 1
    assert result["selected_anchor"] == 1 and result["fitted"] == 0


def test_fine_graph_recovers_a_boundary_tip_and_preserves_both_voids():
    from cader_mcp.source_structure import compatible, fine_graph

    a = np.zeros((40, 60), np.uint8)
    cv2.rectangle(a, (5, 8), (50, 32), 1)
    cv2.line(a, (28, 8), (28, 32), 1)
    a[20, 0:6] = 1
    a[19:22, 0:2] = 1
    topology = signature(a)
    result = fine_graph(a, topology)
    assert topology[0][:2] == (1, 2) and topology[1] == [(2, 20)]
    assert result and compatible(a, topology, result) is not None


def test_sheet_dxf_readback_uses_real_transferred_paths(tmp_path):
    pytest.importorskip("ezdxf")
    import json

    from cader_mcp.sheet_dxf import redraw
    from cader_mcp.sheet_structure import scan

    ink = np.zeros((130, 450), np.uint8)
    for x in (80, 280):
        cv2.circle(ink, (x, 60), 25, 1)
    cv2.line(ink, (0, 60), (449, 60), 1)
    raw = cv2.imencode(".png", 255 - ink * 255)[1].tobytes()
    sha = hashlib.sha256(raw).hexdigest()
    key = "B" + sha[:12]
    item = dict(id=key, sha256=sha)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / (key + ".png")).write_bytes(raw)
    rows, _ = scan(ink)
    (tmp_path / (key + ".json")).write_text(json.dumps(dict(source=item, records=rows)))
    result = redraw((inputs, item, tmp_path))
    assert result["layers"]["REUSE_HINT"] > 0 and result["continuous"] == result["leads"] == 4
    assert result["recalled"] > 0.95 * result["reference_ink"]
