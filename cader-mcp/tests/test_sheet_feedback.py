"""Native plotting boundary and synthetic image differences, without AutoCAD."""

import json

import pytest

from cader_mcp.sheet_live import plot_page


@pytest.mark.parametrize("size", [(0, 100), (9000, 9000), ("x", 320), (50000, 200)])
def test_plot_bounds(size):
    with pytest.raises(ValueError):
        plot_page(*size)


def test_source_bound_once(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    from cader_mcp import sheet_batch

    monkeypatch.chdir(tmp_path)
    folder = tmp_path / ".cader/runs" / ("vector-" + "1" * 36)
    folder.mkdir(parents=True)
    (folder / "source.png").write_bytes(b"wrong")
    monkeypatch.setattr(sheet_batch.shutil, "which", lambda name: name)
    monkeypatch.setattr(sheet_batch, "os", type("Mock", (), {"name": "nt"}))
    with pytest.raises(ValueError, match="wrong input"):
        sheet_batch.build(folder, "0" * 64)
    assert not (folder / "dispatch.json").exists()


def test_local_feedback(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    import numpy as np

    from cader_mcp import sheet_feedback as f

    original = np.zeros((96, 220), np.uint8)
    for y in (16, 56):
        for x in range(22, 171, 10):
            original[y + 2 : y + 21, x : x + 2] = 1
    draft = np.roll(original, 2, axis=1)
    trial = original.copy()
    trial[50:] = draft[50:]
    boxes = [[20, y, 170, y + 24] for y in (16, 56)]
    rows = [dict(type="MTEXT", height=22, at=[20, -y]) for y in (16, 56)]
    assert not list(f.proposals(original, original, rows, boxes))
    assert not list(
        f.proposals(
            original, draft, [dict(rows[0], rotation=90), dict(rows[1], type="TEXT")], boxes
        )
    )
    monkeypatch.setattr(f, "raster", lambda _, name, size: draft if name == "draft" else trial)
    calls = []
    f.feedback(tmp_path, original, rows, boxes, calls.append)
    assert calls == ["draft", "trial"]
    changes = json.loads((tmp_path / "changes.json").read_bytes())
    assert changes["rolled_back"] == 1
    assert [c["index"] for c in changes["accepted"]] == [0]
    # Both offsets align within the one-pixel scoring tolerance.
    assert rows[0]["at"] in ([18, -16], [19, -16])
    assert changes["accepted"][0]["after"] > changes["accepted"][0]["before"]
    assert rows[1]["at"] == [20, -56]
    assert (tmp_path / "rollback.dat").read_text().splitlines()[0] == "1"
    with pytest.raises(ValueError):
        f.coverage(original, np.zeros_like(original))


@pytest.mark.parametrize("index,height", [(0, float("nan")), (-1, 20), ("0\\n20", 20), (0, -2)])
def test_no_unchecked_commands(tmp_path, index, height):
    pytest.importorskip("cv2")
    from cader_mcp.sheet_feedback import respond

    with pytest.raises(ValueError, match="invalid edit"):
        respond(tmp_path, "changes", [dict(index=index, height=height, at=[1, 2])])
    assert not (tmp_path / "changes.dat").exists()
