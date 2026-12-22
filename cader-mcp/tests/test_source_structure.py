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
