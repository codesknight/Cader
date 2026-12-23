"""Synthetic ground truth, no CAD service, PDF binaries, OCR weights or answers."""

import json

import pytest

from cader_mcp.sheet_live import plot_page
from cader_mcp.sheet_series import manifest


def test_bind_unique_private_manifest(tmp_path):
    item = {"id": "B" + "1" * 12, "sha256": "1" * 64}
    (tmp_path / (item["id"] + ".png")).write_bytes(b"fixture")
    path = tmp_path / "manifest.jsonl"
    path.write_text(json.dumps(item))
    assert manifest(tmp_path) == [item]
    path.write_text((json.dumps(item) + "\n") * 2)
    with pytest.raises(ValueError):
        manifest(tmp_path)


def test_plot_disables_object_snap():
    script = "\n".join(plot_page(6622, 9362))
    assert script.index("OSMODE") < script.index("_Window")
    assert "_Portrait" in script and "OSNAPCOORD" in script


def test_portrait_proof(tmp_path, monkeypatch):
    cv2 = pytest.importorskip("cv2")
    import numpy as np

    from cader_mcp import sheet_feedback as feedback

    def render(args, **kwargs):
        assert "-scale-dimension-before-rotation" in args
        w = int(args[args.index("-scale-to-x") + 1])
        h = int(args[args.index("-scale-to-y") + 1])
        assert h > w
        image = np.full((h, w), 255, np.uint8)
        image[h // 2, w // 2] = 0
        return type("Result", (), {"stdout": cv2.imencode(".png", image)[1].tobytes()})

    monkeypatch.setattr(feedback.subprocess, "run", render)
    monkeypatch.setattr(feedback.shutil, "which", lambda *args, **kwargs: "renderer")
    assert feedback.raster(tmp_path, "draft", (42, 61)).shape == (61, 42)


def test_stubs_stop_at_source_gap():
    pytest.importorskip("cv2")
    import numpy as np

    from cader_mcp.sheet_repair import port_stubs

    src = np.zeros((24, 36), np.uint8)
    src[12, 2:29] = 1
    record = dict(bounds=[12, 6, 29, 20], ports=[dict(start=[12, 12], end=[2, 12])])
    target = src.copy()
    target[12, 13:16] = 0
    src[12, 14] = 0
    assert not list(port_stubs(src, target, record))
    src[12, 14] = 1
    assert len(list(port_stubs(src, target, record))) == 1
    assert np.array_equal(src, target)


def test_route_proof_and_ocr_exclusion():
    pytest.importorskip("cv2")
    import numpy as np

    from cader_mcp.sheet_repair import restore_routes
    from cader_mcp.sheet_semantics import compare, network

    src = np.zeros((60, 100), np.uint8)
    src[25, 10:91] = 1
    records = [
        dict(bounds=box, ports=[dict(start=[x, 25], end=[50, 25], stop="end")])
        for x, box in [(10, [2, 15, 11, 31]), (90, [90, 15, 99, 31])]
    ]
    graph = dict(nodes=[])
    expected = network(src, records, graph)
    trial = src.copy()
    trial[25, 22:44] = 0
    protected = np.zeros_like(src)
    protected[25, 30] = 1
    assert compare(expected, network(trial, records, graph))["missing"]
    paths = []

    def emit(layer, path, *_):
        assert layer == "REPAIR"
        paths.append(path)

    assert restore_routes(src, trial, records, graph, expected, emit, protected) == []
    assert not paths and not trial[25, 25]
    protected.fill(0)
    restored = restore_routes(src, trial, records, graph, expected, emit, protected)
    assert len(restored) == 1 and np.array_equal(trial, src)
    assert not compare(expected, network(trial, records, graph))["missing"]


def test_strict_small_label_matching():
    pytest.importorskip("cv2")
    from cader_mcp.sheet_review import labels

    ref = dict(
        transform=[2, 0, 0], labels=[dict(value="QF2", height=10, rotation=90, anchor=[10, 4])]
    )
    hit = labels(ref, [dict(value="QF2", at=[20, 8], rotation=90)], [])
    assert hit["small_matched"] == 1 and hit["designator_matched"] == 1
    assert labels(ref, [dict(value="QF2", at=[20, 8], rotation=0)], [])["small_matched"] == 0
