import json

import pytest
from PIL import Image, ImageDraw

ezdxf = pytest.importorskip("ezdxf")
np = pytest.importorskip("numpy")

from cader_mcp import corpus_dataset as dataset  # noqa: E402
from cader_mcp import corpus_extract as extract  # noqa: E402
from cader_mcp import corpus_layers as layers  # noqa: E402
from cader_mcp import corpus_symbols as symbols  # noqa: E402


def test_p2_fit_keeps_overlapping_text_out_of_removal_votes():
    from cader_mcp.compile_drawing_priors import fit_table
    from cader_mcp.drawing_priors import features

    line = np.zeros((32, 96), dtype=bool)
    line[5, :] = True
    idx = features(line)[5, 5]
    assert fit_table([(line, line)] * 16)[idx] == 0
    assert fit_table([(np.zeros_like(line), line)] * 16)[idx] >= 88


def test_rebuild_holdout_including_aliases(tmp_path, monkeypatch):
    def row(key, group):
        return {"key": key, "group": group}

    index = tmp_path / "candidate.jsonl"
    index.write_text("fixture")
    bench = tmp_path / "benchmark"
    bench.mkdir()
    (bench / "summary.json").write_text(
        json.dumps({"index_sha256": extract.digest(index), "excluded_candidates": 2})
    )
    held, peer, other, alias = row("a", 0), row("b", 1), row("c", 2), row("d", 1)
    monkeypatch.setattr(extract, "verify", lambda _: [{"row": held}])
    monkeypatch.setattr(
        extract, "pool_for", lambda *_: ([held, peer, other], [8, 8, 9], [], [alias])
    )
    path = bench / "holdout.jsonl"
    path.write_text("\n".join(map(json.dumps, [held, peer, alias])))
    assert extract.eligible(index, tmp_path) == [(other, 9)]
    path.write_text(json.dumps(held))
    with pytest.raises(ValueError, match="holdout"):
        extract.eligible(index, tmp_path)


def test_nested_transforms_layers_and_label_anchor():
    doc = ezdxf.new()
    doc.layers.add("hide").off()
    block = doc.blocks.new("INNER")
    block.add_line((0, 0), (3, 0))
    block.add_circle((0, 0), 1)
    block.add_line((0, 0), (0, 5), dxfattribs={"layer": "hide"})
    outer = doc.blocks.new("OUTER")
    outer.add_blockref("INNER", (1, 0))
    model = doc.modelspace()
    model.add_blockref("OUTER", (5, 1), dxfattribs={"rotation": 90})
    model.add_text("Q").set_placement((2, 4), align=ezdxf.enums.TextEntityAlignment.MIDDLE_RIGHT)
    result = extract.extract(doc)
    assert len(result["lines"]) == 37
    assert np.allclose(result["lines"][0], [[5, 2], [5, 5]])
    assert result["labels"][0]["align"] == "MIDDLE_RIGHT"
    assert result["labels"][0]["anchor"] == [2, 4]
    assert result["blocks"][0]["range"] == [0, 37]
    doc.layout().add_line((0, 0), (1, 1))
    with pytest.raises(ValueError, match="paper_space"):
        extract.extract(doc)


def test_canonical_similarity_preserves_handedness():
    lines = np.array([[[0, 0], [4, 0]], [[4, 0], [4, 1]]])
    rotated = lines[..., ::-1] * [-2, 2] + [33, 51]
    key = symbols.canonical(lines)[0]
    assert key == symbols.canonical(rotated[::-1, ::-1])[0]
    assert key != symbols.canonical(lines * [-1, 1])[0]
    assert symbols.canonical([[[0, 0], [5, 0]]]) is None


@pytest.mark.parametrize(("distance", "kind"), [(0, "overlap"), (3, "near"), (4, "separate")])
def test_classify_and_reject_broken_union(distance, kind):
    line = Image.new("L", (15, 15))
    text = Image.new("L", line.size)
    ImageDraw.Draw(line).line((4, 1, 4, 14), 255)
    text.putpixel((4 + distance, 6), 255)
    rgb, original = layers.paired(line, line, text)
    packed = Image.new("L", (60, 15))
    for i, panel in enumerate((original, *rgb.split())):
        packed.paste(panel, (15 * i, 0))
    assert dataset.split_strip(packed, kind)[1].tobytes() == text.tobytes()
    packed.putpixel((45, 0), 255)
    with pytest.raises(ValueError, match="union"):
        dataset.split_strip(packed, kind)


def test_publish_and_readback(tmp_path):
    source = "f" * 64
    sheet = {"id": source, "family": 1, "transform": [1, 0, 0], "support": 1}
    output = tmp_path / "dataset"
    output.mkdir()
    path = tmp_path / "layers" / source / "000.png"
    path.parent.mkdir(parents=True)
    Image.new("L", (40, 10), 255).save(path)
    sample = {"file": source + "/000.png", "sha256": extract.digest(path), "relation": "overlap"}
    sheet["samples"] = [sample, sample]
    assert dataset.export_layers(tmp_path, output, [sheet]) == {"overlap": 1}
    shapes = tmp_path / "symbols"
    shapes.mkdir()
    key = "a" * 24
    shape = {"id": key, "edges": [[[0, 0], [10, 0]], [[10, 0], [10, 4]]], "instances": 1}
    (shapes / "shapes.jsonl").write_text(json.dumps(shape))
    inst = {"source": source, "shape": key, "block": {"handle": "1"}}
    (shapes / "instances.jsonl").write_text(json.dumps(inst))
    sheet["supported_blocks"] = [["1", 0.95]]
    result = dataset.export_symbols(tmp_path, output, [sheet], {key: "shape"})
    assert result[0]["registered"] == 1
    assert dataset.verify_exports(tmp_path, {source: 1}) == (1, 1)
    with pytest.raises(ValueError, match="source"):
        dataset.verify_exports(tmp_path, {})
    Image.new("L", (10, 10)).save(next((output / "text").glob("*.png")))
    with pytest.raises(ValueError, match="changed layer"):
        dataset.verify_exports(tmp_path, {source: 1})


def test_ocr_manifest_separates_raw_label_and_mixed_input(tmp_path):
    item = {
        "id": "abcd",
        "file": "a/000.png",
        "label": {"raw": "  Q  ", "value": "  Q  "},
        "family": 7,
        "relation": "near",
    }
    dataset.text_index(tmp_path, [item])
    [record] = dataset.load_rows(tmp_path / "ocr.jsonl")
    assert record["raw_dxf"] == "  Q  "
    assert record["rendered_value"] == "Q"
    assert record["input"] == "mixed/abcd.png"
    assert record["reference_only"] == "source/abcd.png"
