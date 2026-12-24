"""Synthetic checks for sealed P317 to P319 cohorts. Never assess real drawings here."""

import json

import pytest

ezdxf = pytest.importorskip("ezdxf")
pytest.importorskip("cv2")
h = pytest.importorskip("cader_mcp.corpus_holdout")
office = pytest.importorskip("cader_mcp.corpus_holdout_frames")
quality = pytest.importorskip("cader_mcp.corpus_holdout_quality")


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


@pytest.mark.parametrize("edition", [h.P317, h.P318, h.P319])
def test_no_reference_access_before_all_four_runs(tmp_path, monkeypatch, edition):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(h, "_inputs", lambda **kwargs: ([], {}))
    checked = []

    def require_four(root, items, info, edition):
        checked.append(root)
        if root.name == "supplement":
            raise ValueError("missing supplement")

    monkeypatch.setattr(h, "_verify_outputs", require_four)
    monkeypatch.setattr(h, "_verify_answers", lambda *a: pytest.fail("premature read"))
    with pytest.raises(ValueError, match="explicit"):
        h.score(edition=edition)
    with pytest.raises(ValueError, match="missing supplement"):
        h.score(unseal=True, edition=edition)
    assert len(checked) == 2


def test_office_requires_four_edges_and_an_unambiguous_title():
    doc = _layout()
    projects = [("site", (180, 9), 2)]
    units = [("firm", (150, 9), 2)]
    frame = office.office_frames(doc, projects, units)[0]
    assert frame["count"] == 12 and frame["border"] == "LWPOLYLINE"
    assert frame["project"] == "site"
    assert json.loads(json.dumps(frame)) == frame
    assert not office.office_frames(doc, projects, [("non-title", (80, 75), 2)])
    assert not office.office_frames(doc, projects, units + [("other", (79, 10), 2)])
    m = doc.modelspace()
    m.delete_entity(m.query("LWPOLYLINE").first)
    corners = [(0, 140), (200, 140), (200, 0), (0, 0)]
    for p, q in zip(corners[:-1], corners[1:], strict=True):
        m.add_line(p, q)
    assert not office.office_frames(doc, projects, units)
    m.add_line(corners[0], corners[-1])
    frame = office.office_frames(doc, [], units)[0]
    assert frame["border"] == "LINE" and frame["project"] is None


def test_unknown_project_does_not_establish_a_new_project_or_merge_offices():
    row = dict(family="a", frame=dict(project=None, units=["firm"]))
    other = dict(family="b", frame=dict(project=None, units=["other"]))
    assert h._office_group(row, True) and not h._office_group(row, False)
    assert not h._keyset(row) & h._keyset(other)
    row["frame"]["project"] = "site"
    assert not h._office_group(row, True) and h._office_group(row, False)
    other["frame"]["units"] = ["firm"]
    assert h._keyset(row) & h._keyset(other) == {"firm"}
    other["frame"]["units"] = []
    assert not h._office_group(other, True)


def test_detector_only_boxes_cannot_claim_transcription_or_native_recovery():
    ref = dict(
        transform=[1, 0, 0], labels=[dict(anchor=(n * 30, -10), value="T") for n in range(3)]
    )
    words = dict(detected=[dict(box=[0, 0, 90, 20])])
    earlier = {0: ("strict", 0), 1: ("unpaired_with_exact_reading", None), 2: ("strict", 1)}
    assignments = {0: ("strict", 0), 1: ("strict", 1), 2: ("same_text_shifted", 2)}
    report = office.paired_coverage(ref, words, assignments)
    assert report["covered"] == report["same"] == 0 and report["strict"] == 2
    words["local"] = [
        dict(text=word, quad=[[x, 10]] * 4) for x, word in [(0, "T"), (30, "T"), (60, "V")]
    ]
    report = office.paired_coverage(ref, words, assignments, earlier)
    assert report["covered"] == 3 and report["same_strict"] == report["same"] == 2
    assert report["retained"] == report["gained"] == report["lost"] == 1
    assert report["exact_unpaired_to_strict"] == 1
    with pytest.raises(ValueError, match="different reference"):
        office.paired_coverage(ref, words, assignments, {})


def _pattern():
    image = h.np.full((113, 165), 255, h.np.uint8)
    image[20:90:4, 10:142] = 0
    image[20:86, 12:17] = 0
    return h.base.cv2.imencode(".png", image)[1].tobytes()


def test_paired_quality_is_deterministic_and_does_not_change_the_projection():
    raw = _pattern()
    degraded = quality.degrade(raw)
    assert degraded != raw and quality.degrade(raw) == degraded
    result = h.base.cv2.imdecode(h.np.frombuffer(degraded, h.np.uint8), 0)
    assert result.shape == (113, 165)
    assert result[50, 14] < 30 and result[10, 14] > 240
    with pytest.raises(ValueError, match="invalid clean raster"):
        quality.degrade(b"not a PNG")


def test_paired_quality_rejects_different_source_truth_and_degradation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = h.P319.folder
    folder = root / "eligible/source"
    folder.mkdir(parents=True)
    (folder / "input.png").write_bytes(_pattern())
    (folder / "reference.json").write_bytes(b"synthetic")
    h.np.savez(folder / "profiles.npz", image=h.np.ones(3), geometry=h.np.ones(3))
    h.base._write(
        folder / "source.json",
        dict(
            source="source",
            family="family",
            frame=dict(project=None, units=["unit"]),
            png_sha256=h.base.digest(folder / "input.png"),
            answer_sha256=h.base.digest(folder / "reference.json"),
            features_sha256=h.base.digest(folder / "profiles.npz"),
        ),
    )
    inventory = {p.relative_to(root).as_posix(): h.base.digest(p) for p in folder.iterdir()}
    h.base._write(root / "source-freeze.json", dict(files=inventory, quality=quality.QUALITY))
    for file in (root / "baseline/identity.json", h.P319.previous / "benchmark/summary.json"):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"synthetic")
    with pytest.raises(ValueError, match="freeze_quality"):
        h.freeze(edition=h.P319)
    reports = quality.freeze_quality()
    assert reports[0]["manifest_sha256"] != reports[1]["manifest_sha256"]
    assert reports[0]["inventory"] == reports[1]["inventory"]
    a, b = [h.base.load_rows(p / "benchmark/cases.jsonl")[0] for p in (root, root / "supplement")]
    raw = _pattern()
    degraded = quality.degrade(raw)
    quality._verify_pair(a, b, raw, degraded)
    for bad in (dict(b, answer_sha256="different"), dict(b, row=dict(b["row"], source="another"))):
        with pytest.raises(ValueError, match="pairing"):
            quality._verify_pair(a, bad, raw, degraded)
    with pytest.raises(ValueError, match="pairing"):
        quality._verify_pair(a, b, raw, raw)
    (folder / "input.png").write_bytes(degraded)
    with pytest.raises(ValueError, match="inventory"):
        quality._inventory(root)
