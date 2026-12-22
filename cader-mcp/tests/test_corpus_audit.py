import json
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from cader_mcp.corpus_audit import SOURCE, audit, classify

BATCH = "_P3_staging_batch1"


def put(root, path, data):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def fixture(root: Path, name="private.a", batch=BATCH, value=1):
    image = BytesIO()
    Image.new("L", (3, 2), value).save(image, "PNG")
    png = put(root, f"qa_and_png/P3_oda_output/{name}.png", image.getvalue())
    dwg = f"AC1027-{value}".encode()
    put(root, f"{SOURCE}/sub/{name}-{batch}.DWG", dwg)
    put(root, f"dwg_staging/{batch}/{name}.dwg", dwg)
    dxf = f"{batch}/{name}.dxf"
    put(root, f"dxf_staging/{dxf}", f"0\nSECTION\n2\nENTITIES\n{value}\n0\nEOF\n".encode())
    doc = {"relative_source": dxf.replace("/", "\\"), "entities": [{"type": "LINE", "id": value}]}
    path = put(root, f"raw_json/{batch}/{name}.json", json.dumps(doc).encode())
    return path, png


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_inventory_dedup_and_reproducibility(tmp_path):
    root = tmp_path / "input"
    fixture(root)
    fixture(root, "other")
    put(root, "qa_and_png/P3_oda_output/unused.png", b"")
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    out = tmp_path / "one"
    summary = audit(root, out)
    assert summary["source_distinct"] == {"dwg": 1}
    assert summary["multiple_originals"] == 2
    assert summary["status"] == {"candidate": 1, "duplicate": 1}
    assert summary["unmatched_images"] == 1
    assert "private" not in json.dumps(summary)
    row = read(out / "candidate.jsonl")[0]
    assert row["pixels"] == [3, 2]
    assert row["key"] == read(out / "duplicate.jsonl")[0]["representative"]
    second = tmp_path / "two"
    audit(root, second)
    assert all(file.read_bytes() == (second / file.name).read_bytes() for file in out.iterdir())
    with pytest.raises(FileExistsError):
        audit(root, out)
    with pytest.raises(ValueError):
        audit(root, root / "out")
    assert before == {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_merged_image_namespace_does_not_break_batch_pairing(tmp_path):
    root = tmp_path / "input"
    fixture(root)
    fixture(root, batch="_P3_staging_batch2", value=2)
    out = tmp_path / "out"
    summary = audit(root, out)
    assert summary["status"] == {"quarantine": 2}
    assert summary["issues"] == {"ambiguous_png": 2}
    assert summary["entity_sequences"] == 2


@pytest.mark.parametrize(
    ("data", "issue"),
    [
        (b"{", "invalid_json"),
        (b'{"entities":[]}', "empty_entities"),
        (b'{"entities":[{}]}', "invalid_json"),
        (b'{"entities":[{"type":"TEXT"}]}', "source_mismatch"),
        (b'{"entities":[{"type":"TEXT","x":NaN}]}', "invalid_json"),
    ],
)
def test_quarantine(tmp_path, data, issue):
    root = tmp_path / "input"
    path, png = fixture(root)
    path.write_bytes(data)
    png.write_bytes(png.read_bytes()[:-3])
    put(root, f"dwg_staging/{BATCH}/orphan.dwg", b"AC1027-missing")
    summary = audit(root, tmp_path / "out")
    assert summary["status"] == {"quarantine": 2}
    for reason in (
        issue,
        "invalid_png",
        "unmatched_dwg",
        "missing_png",
        "missing_json",
        "missing_dxf",
    ):
        assert summary["issues"][reason] == 1


def test_linked_groups_choose_first_eligible_member():
    rows = [
        {"key": "a", "dwg_sha256": "a", "issues": []},
        {"key": "b", "dwg_sha256": "b", "issues": ["missing_png"]},
        {"key": "c", "dwg_sha256": "b", "entities_sha256": "e", "issues": []},
        {"key": "d", "dwg_sha256": "a", "entities_sha256": "e", "issues": []},
    ]
    classify(rows)
    assert [r["status"] for r in rows] == ["candidate", "quarantine", "duplicate", "duplicate"]
    assert rows[2]["representative"] == "a"
