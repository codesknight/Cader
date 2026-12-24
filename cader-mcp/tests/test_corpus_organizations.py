"""Synthetic P315 fixtures. Never open installed drawings or use Core Console."""

import json
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")
pytest.importorskip("cv2")
o = pytest.importorskip("cader_mcp.corpus_organizations")
SECRET = b"test-only-key"
DESIGNER = "演示市甲方建筑设计研究院有限公司"
PROJECT = "样例综合楼配电工程"


def test_previously_used_collection_vs_unseen_subdirectory():
    old = [dict(originals=["pool/bucket/category/shelf/used/first.dwg"])]
    rows = [
        dict(path="pool/bucket/category/shelf/fresh/new.dwg", sha256="a" * 64),
        dict(path="pool/bucket/category/shelf/used/sub/second.dwg", sha256="b" * 64),
    ]
    assert not list(o.base._fresh(rows, old))
    assert [r["sha256"] for r in o.base._fresh(rows, old, depth=5)] == ["a" * 64]
    alias = dict(path="pool/bucket/category/shelf/used/alias.dwg", sha256="a" * 64)
    assert not list(o.base._fresh([*rows, alias], old, depth=5))


def test_remove_embedded_frames_without_opening_payload():
    class Model:
        def __init__(self):
            self.frames = [object(), object()]

        def query(self, kind):
            assert kind == "OLE2FRAME"
            return iter(self.frames)

        def delete_entity(self, entity):
            self.frames.remove(entity)

    model = Model()
    assert o._drop_embedded(model) == 2
    assert o._drop_embedded(model) == 0


def test_visible_title_pair_must_be_close_and_fresh():
    fields = [(DESIGNER, (10, 5), 3), (PROJECT, (60, 4), 2.5)]
    assert len(o._pair(fields, SECRET, set())) == 1
    observed = o._pair(fields, SECRET, set())[0]
    assert o._pair(fields, SECRET, {observed[1]}) == []
    assert o._pair(fields, SECRET, {observed[2]}) == []
    assert o._pair([fields[0], (PROJECT, (2000, 4000), 2.5)], SECRET, set()) == []
    assert o.evidence(DESIGNER, SECRET, set()) == o.evidence(
        "设计单位：" + DESIGNER.removesuffix("有限公司"), SECRET, set()
    )
    other = o.previous._identity(SECRET, DESIGNER.replace("有限公司", "有限责任公司"))
    assert o.evidence(DESIGNER, SECRET, {other}) is None
    assert not o.evidence("待核设备制造有限公司", SECRET, set())
    assert not o.evidence("本工程依据建筑规范实施工程", SECRET, set())


def test_empty_unplaced_and_hidden_titles_not_evidence():
    doc = ezdxf.new()
    model = doc.modelspace()
    block = doc.blocks.new("frame")
    block.add_text(DESIGNER, height=4).set_placement((5, 5))
    model.add_text(PROJECT, height=4).set_placement((25, 7))
    assert not o._pair(o._letters(doc, model), SECRET, set())
    ref = model.add_blockref("frame", (10, 10))
    match = o._pair(o._letters(doc, model), SECRET, set())
    assert match[0][3] == (15, 15)
    ref.dxf.invisible = 1
    assert not o._pair(o._letters(doc, model), SECRET, set())


def test_title_enclosed_by_real_frame():
    doc = ezdxf.new()
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (420, 0), (420, 297), (0, 297)], close=True)
    m.add_text(DESIGNER, height=4).set_placement((340, 20))
    m.add_text(PROJECT, height=4).set_placement((340, 30))
    m.add_text("out of bounds").set_placement((670, 80))
    assert o._crop(doc, dict(u=(340, 20), v=(340, 30), h=4))
    assert len(m.query("TEXT")) == 2
    assert not o._crop(doc, dict(u=(340, 20), v=(520, 310), h=4))


def test_snapshot_detects_changed_code_and_model(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = o.RUN.parent / "current" / "cader-mcp"
    src = path / "src" / "example.py"
    src.parent.mkdir(parents=True)
    src.write_bytes(b"synthetic")
    model = Path(".cader/skills/cad-character-ocr/characters.bin")
    model.parent.mkdir(parents=True)
    model.write_bytes(b"synthetic-model")
    identity = dict(files={"example.py": o.base.digest(src)}, model=o.base.digest(model))
    (path / "identity.json").write_text(json.dumps(identity))
    assert o._snapshot()[1] == identity["model"]
    model.write_bytes(b"different")
    with pytest.raises(ValueError, match="OCR model"):
        o._snapshot()
    src.write_bytes(b"changed")
    with pytest.raises(ValueError, match="source snapshot"):
        o._snapshot()


def test_both_variants_bind_model_before_score(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = o.RUN.parent / "current" / "cader-mcp"
    folder.mkdir(parents=True)
    (folder / "identity.json").write_text(json.dumps(dict(model="expected")))
    for root in (o.RUN, o.RUN / "degraded"):
        d = root / "p315"
        d.mkdir(parents=True)
        (d / "model.json").write_text(
            json.dumps(dict(sha256="invalid" if root != o.RUN else "expected"))
        )
        assert o.base._versions(root) == ("p314", "p315")
    assert o.base._versions(o.base.NEW_RUN) == ("p313", "p314")
    assert o.base._versions(o.base.RUN) == ("p312", "p313")
    monkeypatch.setattr(o.previous, "score", lambda **kw: pytest.fail("premature score"))
    with pytest.raises(ValueError, match="unbound"):
        o.score(unseal=True)
    with pytest.raises(ValueError, match="explicit"):
        o.score()


def test_four_receipts_must_bind_same_code_snapshot_per_version(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    src = tmp_path / "src"
    core = src / "cader_mcp" / "test.py"
    core.parent.mkdir(parents=True)
    core.write_bytes(b"synthetic")
    monkeypatch.setattr(o, "_baseline_snapshot", lambda: src)
    monkeypatch.setattr(o, "_snapshot", lambda: (src, "model"))
    for root in (o.RUN, o.RUN / "degraded"):
        for version in ("p314", "p315"):
            folder = root / version
            folder.mkdir(parents=True)
            receipt = folder / "freeze.json"
            receipt.write_text(json.dumps({"snapshot": {core.name: o.base.digest(core)}}))
    o._verify_code()
    receipt.write_text(json.dumps({"snapshot": {"test.py": "different"}}))
    with pytest.raises(ValueError, match="unbound code"):
        o._verify_code()
