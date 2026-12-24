"""Synthetic checks for the two sealed P317 cohorts. Never assess real drawings here."""

import json

import pytest

ezdxf = pytest.importorskip("ezdxf")
pytest.importorskip("cv2")
h = pytest.importorskip("cader_mcp.corpus_holdout")


def _layout(last=0, closed=True):
    doc = ezdxf.new()
    m = doc.modelspace()
    m.add_lwpolyline([(0, 140), (200, 140), (200, 0), (last, 0)], close=closed)
    for n in range(12):
        m.add_text("T", height=2).set_placement((10 * n + 5, 50))
    m.add_text("outside", height=2).set_placement((205, 10))
    return doc


def test_frame_needs_repeated_project_or_nearby_confirmed_firm():
    doc = _layout()
    fields = [("first", (180, 5), 2)]
    assert h._frames(doc, fields, []) == []
    assert not h._frames(doc, fields, [("firm", (310, 5), 2)])
    both = h._frames(doc, fields, [("firm", (150, 10), 2)])
    assert both[0]["units"] == ["firm"]
    assert both[0]["count"] == 12
    other = fields + [("first", (410, 5), 2)]
    only = h._frames(doc, other, [])[0]
    assert only["copies"] == 2 and not only["units"]
    h._crop(doc, only)
    assert len(doc.modelspace().query("TEXT")) == 12


def test_open_page_checks_corners_and_external_objects():
    projects = [("first", (175, 7), 2), ("first", (385, 8), 2)]
    doc = _layout(5, False)
    frame = h._frames(doc, projects, [])[0]
    assert not h._frames(_layout(15, False), projects, [])
    doc.modelspace().new_entity("OLE2FRAME", dxfattribs={})
    with pytest.raises(ValueError, match="external"):
        h._crop(doc, frame)


def test_overlap_uses_fifth_level_project_and_firm_without_merging_parent_collection():
    def keys(family, project, units):
        return h._keyset(
            dict(family=family, parent_family="shared", frame=dict(project=project, units=units))
        )

    first = keys("a", "one", ["firm"])
    assert not first & keys("b", "two", [])
    assert first & keys("a", "two", [])
    assert first & keys("b", "one", [])
    assert first & keys("b", "two", ["firm"])


def test_png_only_manifest_rejects_injected_fields_and_wrong_bytes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    inputs = h.RUN / "benchmark/inputs"
    inputs.mkdir(parents=True)
    digest = h.base.sha(b"synthetic")
    key = "B" + digest[:12]
    path = inputs / (key + ".png")
    path.write_bytes(b"synthetic")

    def manifest(**extra):
        p = inputs / "manifest.jsonl"
        p.write_text(json.dumps(dict(id=key, sha256=digest, **extra)))
        (inputs.parent / "summary.json").write_text(
            json.dumps(dict(count=1, manifest_sha256=h.base.digest(p)))
        )

    manifest()
    assert h._inputs()[0][0]["id"] == key
    manifest(leak=True)
    with pytest.raises(ValueError, match="unbound"):
        h._inputs()
    manifest()
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="unbound"):
        h._inputs()


def test_separate_code_and_model_binding(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = h.RUN / "current"
    src = directory / "src/module.py"
    src.parent.mkdir(parents=True)
    src.write_bytes(b"synthetic")
    model = tmp_path / "local.bin"
    model.write_bytes(b"model")
    h.base._write(
        directory / "identity.json",
        dict(files={"module.py": h.base.digest(src)}, models={str(model): h.base.digest(model)}),
    )
    assert h._snapshot("p317")[0] == src.parent.resolve()
    model.write_bytes(b"different")
    with pytest.raises(ValueError, match="snapshot"):
        h._snapshot("p317")
    with pytest.raises(ValueError, match="unknown"):
        h.run("../override")


def test_no_reference_access_before_all_four_runs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(h, "_inputs", lambda **kwargs: ([], {}))
    checked = []

    def require_four(root, items, info):
        checked.append(root)
        if root.name == "supplement":
            raise ValueError("missing supplement")

    monkeypatch.setattr(h, "_verify_outputs", require_four)
    monkeypatch.setattr(h, "_verify_answers", lambda *a: pytest.fail("premature read"))
    with pytest.raises(ValueError, match="explicit"):
        h.score()
    with pytest.raises(ValueError, match="missing supplement"):
        h.score(unseal=True)
    assert len(checked) == 2
