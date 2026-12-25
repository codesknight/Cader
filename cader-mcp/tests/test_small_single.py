"""Unit fixtures for abstention, cohort filtering and isolated glyph training."""

import importlib
import json

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
single = importlib.import_module("cader_mcp.small_single")
train = importlib.import_module("cader_mcp.small_single_train")
probe = importlib.import_module("cader_mcp.small_single_probe")
ocr = importlib.import_module("cader_mcp.cad_ocr")


def glyph():
    word = np.zeros((12, 10), np.uint8)
    word[:, [0, 2, 7, 9]] = 1
    word[[0, 11], :3] = 1
    word[[0, 11], 7:] = 1
    return word


def test_vote_does_not_use_proposed_content_to_segment_or_choose():
    word = glyph()
    assert len(ocr.segments(word)) == 2
    model = train.fit([("中", word), ("A", np.eye(12, dtype=np.uint8))])
    assert single.confirm(word, "中", model)
    for value in ("A", "", "B", "中A", None):
        assert not single.confirm(word, value, model)
    assert not single.confirm(word, "中", None)


def test_bound_numeric_model(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    model = train.fit([("中", glyph()), ("A", np.eye(12, dtype=np.uint8))])
    raw = ocr.encode(model, {})
    path = tmp_path / "single.bin"
    path.write_bytes(raw)
    sha = train.digest(raw)
    with pytest.raises(ValueError):
        single.load_model(path, "short")
    loaded = single.load_model(path, sha)
    assert single.confirm(glyph(), "中", loaded)
    path.write_bytes(raw[:-1])
    with pytest.raises(ValueError):
        single.load_model(path, sha)


@pytest.mark.parametrize(
    "line",
    [
        glyph().astype(float),
        np.ones((12, 12), np.uint8),
        np.zeros((12, 12), np.uint8),
        np.pad(glyph(), 1),
        glyph() * 255,
        np.zeros((12, 12, 3), np.uint8),
        np.zeros((12, 0), np.uint8),
    ],
)
def test_excludes_empty_uncropped_or_nonbinary(line):
    assert not single.eligible(line)


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_reject_adjacent_letter_but_keep_axial_rule(angle):
    ink = np.zeros((72, 72), np.uint8)
    ink[30:42, 31:41] = glyph()
    ink[:, 45] = 1
    box = [31, 30, 41, 42] if angle % 180 == 0 else [30, 31, 42, 41]
    assert single.isolated(np.rot90(ink, angle // 90), box, angle)
    ink[30:42, 49:59] = glyph()
    assert not single.isolated(np.rot90(ink, angle // 90), box, angle)
    assert not single.isolated(ink, box, 67)


def test_development_requires_each_alphabet():
    a = np.repeat(np.array([[0.9, 0.07, 1, 0]], dtype=float), 60, axis=0)
    with pytest.raises(ValueError):
        train.calibrate(a)
    b = a.copy()
    b[:, 3] = 1
    merged = np.vstack([a, b])
    t, m = train.calibrate(merged)
    assert train.score(merged, t, m)["ascii"]["kept"] == 60
    b[:3, 2] = 0
    with pytest.raises(ValueError):
        train.calibrate(np.vstack([a, b]))


def test_changed_split_blocked(tmp_path):
    key = "1" * 64
    item = dict(id=key, split="train", family="a", projects=["a"], png_sha256="b")
    (tmp_path / "index.jsonl").write_text(json.dumps(item))
    (tmp_path / "plan.jsonl").write_text(json.dumps(dict(item, split="holdout")))
    with pytest.raises(ValueError, match="split"):
        train.alphabet(tmp_path)
    (tmp_path / "plan.jsonl").write_text(json.dumps(item) + "\n" + json.dumps(item))
    with pytest.raises(ValueError, match="incomplete"):
        train.alphabet(tmp_path)


def test_conflicting_baseline_vetoes_even_a_strong_vote(monkeypatch):
    ink = np.pad(glyph(), 5)
    row = dict(
        box=[5, 5, 15, 17],
        rotation=0,
        binary=["中", 0.99],
        grayscale=["中", 1.0],
        detector=0.98,
        ambiguity=False,
    )
    monkeypatch.setattr(probe, "confirm", lambda *_: True)
    monkeypatch.setattr(ocr, "read_line", lambda _: {"text": "A"})
    monkeypatch.setattr(ocr, "accepted", lambda _: True)
    result = probe.inspect(row, ink, None)
    assert result["conflict"] and not result["added"] and not result["guarded"]
    assert probe.inspect(dict(row, ambiguity=True), ink, None) is None
    assert probe.inspect(dict(row, binary=["A", 0.99]), ink, None) is None
    ink[5, 4] = 1
    assert probe.inspect(row, ink, None) is None


def test_match_to_multi_character_reference_counts_as_error():
    ref = dict(
        transform=[1, 0, 20], labels=[dict(anchor=[8, 9], height=11, rotation=0, value="AB")]
    )
    row = dict(box=[8, 3, 15, 14], rotation=0, binary=["A", 0.99])
    vote = dict(prior=False, conflict=False, second=True, added=True, added_fit=True, guarded=False)
    stats = probe.groups(ref, {}, [row], [vote])
    assert stats["paired"]["added_fit_wrong"] == 1 and not stats["paired"]["guarded"]
    assert not stats["single"]["eligible"]
    with pytest.raises(ValueError):
        probe.groups(ref, {}, [row], [])


def test_reject_same_project_family_or_raster_even_with_different_source(monkeypatch, tmp_path):
    key = "1" * 64
    a = dict(
        id=key,
        split="train",
        family="a",
        projects=["x"],
        png_sha256="p",
        ok=True,
        sha256=train.digest(b"fixture"),
    )
    b = dict(id="2" * 64, split="holdout", family="b", projects=["y"], png_sha256="q")
    folder = tmp_path / "sheets"
    folder.mkdir()
    (folder / (key + ".jsonl.gz")).write_bytes(b"fixture")

    def only_train(_, sha):
        assert sha == key
        yield dict(split="train", eligible=True, plain="号")
        yield dict(split="train", eligible=False, plain="表")

    monkeypatch.setattr(train, "records", only_train)
    for duplicate in (None, "family", "projects", "png_sha256"):
        holdout = b.copy()
        if duplicate:
            holdout[duplicate] = a[duplicate]
        for name in ("plan", "index"):
            (tmp_path / (name + ".jsonl")).write_text(json.dumps(a) + "\n" + json.dumps(holdout))
        if duplicate:
            with pytest.raises(ValueError, match="shared"):
                train.alphabet(tmp_path)
        else:
            letters, counts = train.alphabet(tmp_path)
            assert counts["eligible"] == 1 and "号" in letters and "表" not in letters


def test_verify_rejects_replaced_votes(tmp_path, monkeypatch):
    from cader_mcp import corpus_benchmark

    monkeypatch.setattr(corpus_benchmark, "verify", lambda _: None)
    (tmp_path / "inputs").mkdir()
    item = {"id": "B0"}
    (tmp_path / "inputs/manifest.jsonl").write_text(json.dumps(item))
    sample = tmp_path / "B0.json"
    sample.write_text("[]")
    fingerprint = probe.digest(sample)
    out = tmp_path / "votes"
    out.mkdir()
    (out / "B0.json").write_text("[null]")
    page = dict(source=item, original=fingerprint, extended=fingerprint, result=fingerprint)
    (out / "frozen.json").write_text(json.dumps({"pages": [page]}))
    with pytest.raises(ValueError, match="changed predictions"):
        probe.score(tmp_path, tmp_path, tmp_path, tmp_path, out)
