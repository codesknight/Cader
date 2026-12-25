"""Synthetic CAD-only round trips. No corpus files or AutoCAD required."""

import importlib
import json
from collections import Counter

import pytest

ezdxf = pytest.importorskip("ezdxf")
b = importlib.import_module("cader_mcp.native_benchmark")
restore = importlib.import_module("cader_mcp.native_dim_arrows").restore_dim_arrows


def diagram():
    doc = ezdxf.new("R2000")
    block = doc.blocks.new("terminal")
    block.add_circle((0, 0), 0.25)
    block.add_attdef("ID", (0, 1), text="T1")
    model = doc.modelspace()
    model.add_line((0, 0), (2, 0))
    model.add_lwpolyline([(2, 0), (2, 1)])
    model.add_text("QF1").set_placement((1, 1))
    model.add_mtext("门\\P回路")
    model.add_blockref("terminal", (2, 0)).add_attrib("ID", "T3", (2, 2))
    doc.layouts.new("sheet2").add_text("notes")
    return doc


def test_real_disk_readback_and_source_unchanged(tmp_path):
    path = tmp_path / "drawing.dxf"
    diagram().saveas(path)
    sha = b.digest(path)
    r = b.evaluate((path, sha, tmp_path, True))
    assert r["ok"] and r["sha256"] == b.digest(path)
    assert b.digest(tmp_path / (sha + ".dxf")) == r["output"]
    counts = r["counts"]
    assert counts["texts"] == counts["same_texts"] == 5
    assert counts["junctions"] == counts["same_junctions"] == 1
    assert counts["same_geometry"] == counts["geometry"]
    assert counts["entities"] == counts["retained"]
    assert counts["blocks"] == counts["same_blocks"] == 1


def test_mutations_detected_even_if_counts_unchanged():
    doc = diagram()
    first = b.snapshot(doc)
    doc.modelspace().query("INSERT")[0].attribs[0].dxf.text = "T5"
    doc.modelspace().query("MTEXT")[0].text = "替换"
    doc.layouts.get("sheet2").query("TEXT")[0].dxf.text = "note"
    doc.modelspace().query("LINE")[0].dxf.end = (7, 0)
    doc.blocks.get("terminal").query("CIRCLE")[0].dxf.radius = 1.5
    result = b.compare(first, b.snapshot(doc))
    assert result["entities"] == result["retained"]
    assert result["same_texts"] == result["texts"] - 3
    assert result["same_geometry"] == result["geometry"] - 1
    assert result["same_junctions"] == 0
    assert result["new_junctions"] == 1
    assert result["same_blocks"] == 0


def test_changed_source(tmp_path):
    p = tmp_path / "a.dxf"
    p.write_text("wrong")
    r = b.evaluate((p, "0" * 64, tmp_path, True))
    assert not r["ok"] and r["stage"] == "input"
    assert not any(t != p for t in tmp_path.iterdir())


def test_arrow_reference_checked_against_handle(tmp_path):
    path = tmp_path / "arrows.dxf"
    doc = ezdxf.new("R2000")
    target = doc.blocks.new("_ARROW_T")
    target.add_line((0, 0), (0, 1))
    dim = doc.dimstyles.new("standard2", dxfattribs={"dimblk": "_ARROW_T"})
    doc.saveas(path)
    assert restore(doc, path) == 0
    dim.dxf.dimblk = "ARROW_T"
    assert restore(doc, path) == 1
    assert dim.dxf.dimblk == "_ARROW_T"
    dim.dxf.dimblk = "ARROW_K"
    doc.blocks.new("_ARROW_K")
    assert restore(doc, path) == 0


def test_legacy_dimstyle_never_default_or_ambiguous(tmp_path):
    path = tmp_path / "test.dxf"
    doc = ezdxf.new("R2000")
    doc.blocks.new("_A_CUSTOM")
    style = doc.dimstyles.new("s", dxfattribs={"dimblk": "A_CUSTOM"})
    path.write_text("0\nDIMSTYLE\n105\n" + style.dxf.handle + "\n5\nA_CUSTOM\n0\nENDSEC\n0\nEOF\n")
    assert restore(doc, path) == 0
    assert restore(doc, path, allow_legacy=True) == 1
    style.dxf.dimblk = "A_CUSTOM"
    doc.blocks.new("A_CUSTOM")
    assert restore(doc, path, allow_legacy=True) == 0


def test_only_manifest_attested_inputs(tmp_path):
    doc = diagram()
    src = tmp_path / "input"
    src.mkdir()
    path = tmp_path / "outside.dxf"
    doc.saveas(path)
    manifest = tmp_path / "source.jsonl"
    manifest.write_text(
        json.dumps({"dxf_sha256": b.digest(path), "paths": {"dxf": ["../outside.dxf"]}})
    )
    with pytest.raises(ValueError):
        b.benchmark(src, manifest, tmp_path / "result", workers=1)


def test_default_fields_distinct_from_changed_geometry():
    doc = diagram()
    ref = doc.modelspace().query("TEXT")[0]
    ref.dxf.extrusion = (0, 0, 1)
    ref.dxf.width = 1
    before = b.snapshot(doc)
    ref.dxf.discard("extrusion")
    ref.dxf.discard("width")
    after = b.snapshot(doc)
    raw, audit = b.compare(before, after), Counter()
    assert raw["changed"] == 1
    assert b.compare(before, after, audit)["changed"] == 0
    assert audit == {"TEXT.extrusion.default_removed": 1, "TEXT.width.default_removed": 1}
    ref.dxf.width = 1.2
    ref.dxf.extrusion = (1, 0, 0)
    assert b.compare(before, b.snapshot(doc), audit)["changed"] == 1
    assert audit["TEXT.width.changed"] == audit["TEXT.extrusion.changed"] == 1


def test_signed_mesh_indices_and_missing_block_member():
    doc = diagram()
    mesh = doc.modelspace().add_polyface()
    mesh.append_face([(0, 0, 0), (0, 1, 0), (0, 0, 1)])
    mesh.vertices[-1].dxf.vtx0 = -1
    first = b.snapshot(doc)
    mesh.vertices[-1].dxf.vtx0 = 1
    block = doc.blocks.get("terminal")
    block.delete_entity(block.query("CIRCLE")[0])
    result = b.compare(first, b.snapshot(doc), Counter())
    assert result["retained"] == result["entities"] - 1
    assert result["geometry"] == result["same_geometry"] + 2
    assert result["same_blocks"] == 0


def test_manifest_resume_and_sample_protection(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    path = src / "d.dxf"
    diagram().saveas(path)
    sha = b.digest(path)
    manifest, folder = tmp_path / "index", tmp_path / "out"
    manifest.write_text(json.dumps({"dxf_sha256": sha, "paths": {"dxf": [path.name]}}))
    summary = b.benchmark(src, manifest, folder, workers=1)
    assert summary["sheets"]["reopened"] == 1
    assert summary == b.benchmark(src, manifest, folder, workers=1, resume=True)
    with pytest.raises(FileExistsError):
        b.benchmark(src, manifest, folder, workers=1)
    (folder / f"{sha}.dxf").write_bytes(b"altered")
    with pytest.raises(ValueError, match="sample changed"):
        b.benchmark(src, manifest, folder, workers=1, resume=True)
    journal = folder / "results.jsonl"
    journal.write_bytes(journal.read_bytes() * 2)
    with pytest.raises(ValueError, match="duplicate"):
        b.read_results(journal)


def test_repeated_measurement_requires_matching_raw_profile(tmp_path):
    path = tmp_path / "example.dxf"
    diagram().saveas(path)
    sha = b.digest(path)
    original = b.evaluate((path, sha, tmp_path, False))
    changed = dict(original, counts={**original["counts"], "new_entities": 1})
    with pytest.raises(ValueError, match="inconsistent"):
        b.summarize({sha: original}, {sha: changed})
    with pytest.raises(ValueError, match="orphaned"):
        b.summarize({}, {sha: original})


def _with_placeholder(path, placeholder="  0\nVBA_PROJECT\n", section="OBJECTS"):
    diagram().saveas(path)
    data = path.read_text(encoding="cp1252")
    header = f"  2\n{section}\n"
    assert data.count(header) == 1
    path.write_text(data.replace(header, header + placeholder), encoding="cp1252")
    return b.digest(path)


def test_missing_vba_subclass_is_read_only(tmp_path):
    path = tmp_path / "orphan.dxf"
    sha = _with_placeholder(path)
    with pytest.raises(IndexError):
        ezdxf.readfile(path)
    doc, read_only = b.load_for_index(path)
    assert read_only and doc.filename is None
    assert doc.modelspace().query("TEXT")[0].dxf.text == "QF1"
    result = b.evaluate((path, sha, tmp_path, True))
    assert result["ok"] and result["read_only"] and result["output"] is None
    assert b.summarize({sha: result})["sheets"]["memory_only"] == 1
    assert list(tmp_path.iterdir()) == [path] and b.digest(path) == sha


@pytest.mark.parametrize(
    "placeholder",
    ["  0\nVBA_PROJECT\n  5\nABCD\n", "  0\nVBA_PROJECT\n" * 2],
)
def test_vba_project_with_handle_or_multiple_objects_cannot_be_filtered(tmp_path, placeholder):
    path = tmp_path / "invalid.dxf"
    _with_placeholder(path, placeholder)
    with pytest.raises(IndexError):
        b.load_for_index(path)
