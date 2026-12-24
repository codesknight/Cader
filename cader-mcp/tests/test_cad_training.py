"""No native installation, private font bundle, paid services or user assets."""

import json

import pytest

from cader_mcp import cad_training as training


def test_fixed_sheets_are_bounded_and_no_user_data_is_accepted():
    for name, n in zip(training.BATCHES, (108, 1908, 1908, 1888), strict=True):
        data = training.plan(name)
        width, height = data["page"]
        assert len(data["labels"]) == n
        assert len(data["entities"]) == n + 8
        assert {r["style"] for r in data["entities"][:-8]} == set(training.FONTS)
        assert all(r["layer"] == "REGISTRATION" for r in data["entities"][-8:])
        windows = set()
        for r, e in zip(data["labels"], data["entities"][:-8], strict=True):
            x, y, w, h = r["window"]
            assert 0 < x < e["at"][0] < x + w < width
            assert 0 < y < -e["at"][1] < y + h < height
            assert e["rotation"] in (0, 90, 270)
            assert (x, y) not in windows
            windows.add((x, y))
            if e["style"] == "CADER_TXT":
                assert e["value"].isascii() and e["value"].isalnum()
    with pytest.raises(ValueError, match="unknown"):
        training.plan("../custom")
    with pytest.raises(ValueError, match="explicit"):
        training.generate("a")


def test_reject_direct_files_and_replay(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    training.ROOT.mkdir(parents=True)
    (training.ROOT / "a").write_text("reserved")
    with pytest.raises(ValueError, match="indirect"):
        training._root("a")
    with pytest.raises(ValueError):
        training._root("../etc")
    path = training.ROOT / "test.json"
    training.write_json(path, {"label": "甲"})
    with pytest.raises(FileExistsError):
        training.write_json(path, {})
    assert json.loads(path.read_bytes()) == {"label": "甲"}


@pytest.fixture
def audit():
    pytest.importorskip("cv2")
    return pytest.importorskip("cader_mcp.cad_training_audit")


def test_split_keeps_content_disjoint(audit):
    assert audit.split("pilot", "KA1") == "public_demo"
    assert audit.split("a", "XT1-02") == audit.split("b", "xt102")
    assert audit.split("a", "甲") == "train"
    groups = {"train": set(), "validation": set()}
    for batch in ("a", "b", "c"):
        for r in training.plan(batch)["entities"][:-8]:
            groups[audit.split(batch, r["value"])].add(r["value"])
    assert all(groups.values()) and not groups["train"] & groups["validation"]


def test_registration_and_bounds_reject_unaligned_ink(audit):
    np = audit.np
    ink = np.zeros((300, 500), dtype=bool)
    for x in (30, 470):
        for y in (30, 270):
            ink[y - 12 : y + 12, x - 1 : x + 1] = True
            ink[y - 1 : y + 1, x - 12 : x + 12] = True
    scale, offset, residual = audit.register(ink)
    np.testing.assert_allclose(scale, [1, 1])
    np.testing.assert_allclose(offset, [0, 0])
    assert residual == 0
    ink[:60, :60] = False
    with pytest.raises(ValueError, match="registration"):
        audit.register(ink)


def test_rotated_sample_and_quarantine(audit):
    np = audit.np
    img = np.full((110, 120), 255, np.uint8)
    img[40:70, 40:50] = 0
    img[40:45, 40:43] = 127
    row = dict(value="Q1", rotation=90, style="CADER_TXT", factor=1, height=10, at=[50, -70])
    label = dict(index=1, window=[0, 0, 120, 110])

    def sample(native):
        return audit._sample(row, label, "20", native, img, img < 224, np.ones(2), np.zeros(2), "c")

    r, raw = sample([0, 0, 30, 10])
    assert r["box"] == [40, 40, 10, 30]
    assert r["crop_box"] == [37, 37, 16, 36]
    assert r["max_edge_error"] == 0
    data = audit.cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
    assert data.shape == (16, 36)
    assert np.array_equal(data, np.rot90(img[37:73, 37:53], -1))
    bad, no = sample([0, 0, 55, 10])
    assert bad["reason"] == "inconsistent_textbox" and no is None
    img[:, :] = 255
    blank, no = sample([0, 0, 30, 10])
    assert blank["reason"] == "blank_or_sparse" and no is None


def test_handle_order_must_match_bounds(tmp_path, audit):
    (tmp_path / "created.ids").write_text("\n".join(f"{i:X}" for i in range(9)))
    p = tmp_path / "bounds.txt"
    p.write_text("0\n1\n2\n3\n4\n")
    assert audit._bounds(tmp_path, 1) == [("0", [1.0, 2.0, 3.0, 4.0])]
    p.write_text("1\n1\n2\n3\n4\n")
    with pytest.raises(ValueError, match="bounds"):
        audit._bounds(tmp_path, 1)


def test_offline_html_does_not_allow_data_to_break_script(tmp_path, audit):
    from cader_mcp import cad_training_preview as preview

    raw = preview.page([{"text": "</script><img src=https://example.org>"}], {}, {})
    assert b"</script><img" not in raw and b"connect-src 'none'" in raw
    p = tmp_path / "frame"
    p.write_text("one")
    with pytest.raises(ValueError, match="changed"):
        preview._read(tmp_path, "frame", "not-a-digest")
