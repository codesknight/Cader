import json
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

ezdxf = pytest.importorskip("ezdxf")
np = pytest.importorskip("numpy")

from cader_mcp import corpus_benchmark as bench  # noqa: E402
from cader_mcp.corpus_score import score  # noqa: E402


def test_family_transitivity_and_series():
    rows = [{"key": f"a/{i}", "group": i, "originals": [f"{i}/a.dwg"]} for i in range(6)]
    rows[4]["key"] = "a/substation-1"
    rows[5]["key"] = "b/substation-2"
    image = np.eye(6)
    geom = np.eye(6)
    image[2] = image[1]
    geom[3] = geom[2]
    alias = {"group": 0, "originals": ["1/b.dwg"], "key": "c"}
    groups = bench.families(rows, image, geom, [alias])
    assert len(set(groups[:4])) == 1
    assert groups[4] == groups[5] != groups[0]


def test_category_filters():
    row = {
        "key": "控制回路",
        "entity_count": 600,
        "types": {
            "TEXT": 130,
            "LINE": 410,
            "INSERT": 30,
            "ARC": 10,
            "CIRCLE": 10,
            "LWPOLYLINE": 10,
        },
    }
    assert set(bench.priorities(row, 6)) == set(bench.QUOTAS)
    row["key"] = "drawing"
    assert set(bench.priorities(row, 5)) == {"mixed", "text"}


def test_reference_and_registration():
    doc = ezdxf.new()
    model = doc.modelspace()
    image = Image.new("L", (900, 900), 255)
    draw = ImageDraw.Draw(image)
    for i in range(90):
        model.add_line((0, i * 10), (890, i * 10))
        draw.line([(5, 894 - i * 10), (895, 894 - i * 10)], fill=0)
    for i in range(12):
        model.add_text("A", height=12).set_placement((10, i * 20))
    data = BytesIO()
    image.save(data, "PNG")
    row = {"types": {"TEXT": 12, "LINE": 90}}
    ref = bench.reference(doc, row, data.getvalue(), "mixed")
    assert ref["support"] == 1
    assert len(ref["segments"]) == 90
    assert ref["labels"][0]["anchor"] == [10, 0]
    assert np.allclose(bench.projected([10, 0], ref["transform"]), [15, 894])
    with pytest.raises(ValueError, match="few_repetitions"):
        bench.reference(doc, row, data.getvalue(), "symbols")
    with pytest.raises(ValueError, match="type_mismatch"):
        bench.reference(doc, {"types": {}}, data.getvalue(), "text")
    with pytest.raises(ValueError, match="registration"):
        bench.align(ref["segments"], diagonal_ink())


def diagonal_ink():
    ink = Image.new("L", (900, 900), 0)
    ImageDraw.Draw(ink).line([(5, 4), (895, 894)], fill=255)
    return ink


def test_scoring_missed_strokes_duplicate_labels_and_wrong_text():
    ref = {
        "transform": [2, 0, 100],
        "segments": [[[0, 0], [10, 0]], [[0, 0], [0, 10]]],
        "labels": [{"value": "Q", "anchor": [20, 10]}, {"value": "B", "anchor": [0, 0]}],
        "symbol_groups": [[[0, 1]]],
    }
    item = {"value": "Q", "anchor": [43, 84]}
    result = score(
        ref,
        {
            "segments": [[[20, 100], [0, 100]]],
            "labels": [item, item, {"value": "D", "anchor": [0, 100]}],
        },
    )
    assert result["matched_labels"] == result["matched_segments"] == 1
    assert result["unmatched_predictions"] == 2
    assert result["covered_instances"] == 0
    with pytest.raises(ValueError):
        score(ref, {"segments": [[[float("nan"), 0], [0, 0]]], "labels": []})


def test_freeze_verify(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "QUOTAS", {"symbols": 1})
    name = "B123456789abc"
    png = tmp_path / "inputs" / f"{name}.png"
    ref = tmp_path / "reference" / f"{name}.json"
    png.parent.mkdir()
    ref.parent.mkdir()
    png.write_bytes(b"frozen")
    ref.write_text(
        json.dumps({"labels": [], "segments": [], "support": 1, "probes": 210, "symbol_groups": []})
    )
    row = {"key": "test", "png_sha256": bench.digest(png)}
    case = {
        "id": name,
        "row": row,
        "category": "symbols",
        "answer_sha256": bench.digest(ref),
        "family": 1,
        "labels": 0,
        "segments": 0,
    }
    manifest = tmp_path / "cases.jsonl"
    manifest.write_text(json.dumps(case))
    (tmp_path / "summary.json").write_text(json.dumps({"cases_sha256": bench.digest(manifest)}))
    (tmp_path / "holdout.jsonl").write_text(json.dumps(row))
    (png.parent / "manifest.jsonl").write_text(
        json.dumps({"id": name, "sha256": bench.digest(png)})
    )
    assert bench.verify(tmp_path) == [case]
    (png.parent / "answers.json").write_text("{}")
    with pytest.raises(ValueError, match="membership"):
        bench.verify(tmp_path)
    (png.parent / "answers.json").unlink()
    png.write_bytes(b"changed")
    with pytest.raises(ValueError, match="artifact"):
        bench.verify(tmp_path)
