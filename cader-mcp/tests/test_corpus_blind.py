"""Synthetic local fixtures only. No real CAD, model, source drawing or network."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
ezdxf = pytest.importorskip("ezdxf")
pytest.importorskip("cv2")
b = pytest.importorskip("cader_mcp.corpus_blind")


def _row(name, n):
    return dict(path=name, sha256=f"{n:064x}", bytes=20000)


def test_rejects_old_group_alias_sequence_and_duplicate_dwg():
    prior = [
        dict(
            originals=["source/archive/topic/project/old/LONG-SERIES001.dwg"],
            dwg_sha256=f"{1:064x}",
            dxf_sha256=f"{2:064x}",
        )
    ]
    records = [
        _row("source/archive/topic/new/drawing.dwg", 1),
        _row("source/archive/topic/new/image.dxf", 2),
        _row("source/archive/topic/project/new/other.dwg", 3),
        _row("source/archive/topic/new/LONG-SERIES005.dwg", 4),
        _row("source/archive/topic/new/copy.dwg", 5),
        _row("source/archive/topic/project/alias.dwg", 5),
        _row("source/archive/topic/new/sheet.dwg", 6),
        _row("source/archive/topic/new/../bad.dwg", 7),
    ]
    fresh = list(b._fresh(records, prior))
    assert [r["sha256"] for r in fresh] == [f"{6:064x}"]


def test_similarity_or_is_inclusive():
    v = np.array([1.0, 0.0])
    other = np.array([0.0, 1.0])
    assert b._similar((v, v), ([v * 0.93], [other]))
    assert b._similar((v, v), ([other], [v * 0.96]))
    assert not b._similar((v, v), ([v * 0.929], [v * 0.959]))


def test_independent_render_has_exact_margins_and_y_flip():
    doc = ezdxf.new()
    m = doc.modelspace()
    for x in range(13):
        m.add_line((x + 10, 100), (x + 10, 200))
    m.add_line((10, 200), (70, 200))
    m.add_text("QF1", height=2).set_placement((18, 105))
    png, transform = b.render(doc, 900, 640, 25)
    ink = np.asarray(b.raster(png))
    assert ink.shape == (900, 640)
    xy = b.projected([(10, 100), (10, 200), (70, 200)], transform)
    assert xy[0, 1] == pytest.approx(874)
    assert xy[1, 1] == pytest.approx(25)
    assert xy[1, 0] + xy[2, 0] == pytest.approx(639)
    assert all(ink[y, x] > 100 for x, y in np.rint(xy).astype(int))


def test_manifest_requires_private_location_and_explicit_permission(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    outside = tmp_path / "manifest.json"
    outside.write_text("{}")
    with pytest.raises(ValueError, match="authorization"):
        b.convert_batch(outside)
    with pytest.raises(ValueError, match="private"):
        b.convert_batch(outside, authorize=True)
    b.RUN.mkdir(parents=True)
    job = b.RUN / "batch.json"
    job.write_text(json.dumps(dict(root="//host/remote", drawings=["a" * 64])))
    with pytest.raises(ValueError, match="local source"):
        b.convert_batch(job, authorize=True)
    with pytest.raises(ValueError):
        b._local(b.RUN / ".." / "other.json")


def test_conversion_stages_only_fresh_private_copy(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "in.dwg"
    raw = b"AC1032" + bytes(128)
    source.write_bytes(raw)
    sig = b.sha(raw)
    row = dict(sha256=sig)
    calls = []

    def console(args, *, cwd, **options):
        calls.append(args)
        assert str(source) not in args
        assert (cwd / "source.dwg").read_bytes() == raw
        assert cwd == tmp_path / b.RUN / "converted" / sig
        assert options["timeout"] <= 90
        assert "DXFOUT" in (cwd / "export.scr").read_text()
        (cwd / "source.dxf").write_bytes(bytes(256))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(b.subprocess, "run", console)
    monkeypatch.setattr(b.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    b._convert(source, row, Path("fake-console.exe"))
    assert (b.RUN / "converted" / sig / "converted.json").is_file()
    with pytest.raises(FileExistsError):
        b._convert(source, row, Path("fake-console.exe"))
    assert len(calls) == 1
    assert source.read_bytes() == raw
    with pytest.raises(ValueError):
        b._convert(source, dict(sha256="../bad"), Path("fake-console.exe"))


def _fixture(root):
    bench = root / "benchmark"
    inputs = bench / "inputs"
    truth = bench / "reference"
    inputs.mkdir(parents=True)
    truth.mkdir()
    payload = b"opaque input"
    sha = b.sha(payload)
    key = "B" + sha[:12]
    item = dict(id=key, sha256=sha)
    (inputs / (key + ".png")).write_bytes(payload)
    b._write(inputs / "manifest.jsonl", item)
    labels = [dict(value=str(i), anchor=[i, 0], rotation=0, height=10) for i in range(10)]
    ref = dict(
        labels=labels,
        segments=[[[0, 0], [10, 0]]] * 60,
        support=1,
        probes=210,
        symbol_groups=[],
        registration_delta=1,
        transform=[1, 0, 0],
        pixels=[32, 32],
    )
    b._write(truth / (key + ".json"), ref)
    case = dict(
        id=key,
        category="blind",
        family="unique",
        row=dict(png_sha256=sha),
        answer_sha256=b.digest(truth / (key + ".json")),
    )
    b._write(bench / "cases.jsonl", case)
    manifest = b.digest(inputs / "manifest.jsonl")
    b._write(
        bench / "summary.json",
        dict(count=1, manifest_sha256=manifest, cases_sha256=b.digest(bench / "cases.jsonl")),
    )
    return item, manifest


def _submission(folder, item, manifest):
    final = folder / "final"
    ocr = folder / "ocr"
    final.mkdir(parents=True)
    ocr.mkdir()
    key = item["id"]
    b._write(ocr / (key + ".json"), dict(source=item, labels=[]))
    b._write(final / (key + ".json"), dict(source=item))
    b._write(final / (key + ".cad.json"), dict(source=item, entities=[], label_targets=[]))
    b._write(final / (key + ".metrics.json"), dict(id=key, layers={}))
    b._write(final / (key + ".semantic.json"), dict(source=item))
    b._write(
        final / (key + ".graph.json"),
        dict(nodes=[], breaks=[], merged=0, extended=0, straightened=0),
    )
    ezdxf.new().saveas(final / (key + ".dxf"))
    files = {
        f.relative_to(folder).as_posix(): b.digest(f) for sub in (final, ocr) for f in sub.iterdir()
    }
    b._write(folder / "freeze.json", dict(files=files, manifest_sha256=manifest))


def test_dual_submission_gate_and_score_no_p1_quota_override(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = b.RUN
    item, manifest = _fixture(root)
    _submission(root / "p312", item, manifest)
    with pytest.raises(ValueError, match="unsealing"):
        b.score()
    with pytest.raises(FileNotFoundError):
        b.score(unseal=True)
    assert not (root / "scores.json").exists()
    _submission(root / "p313", item, manifest)
    result = b.score(unseal=True)
    assert result["p312"]["diagnostics"]["reference"] == 10
    assert result["p313"]["diagnostics"]["strict"] == 0
    with pytest.raises(FileExistsError):
        b.score(unseal=True)
    (root / "p313" / "final" / (item["id"] + ".dxf")).write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed frozen output"):
        b._verify_membership(root)
