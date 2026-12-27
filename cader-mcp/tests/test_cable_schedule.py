"""Reference-register comparisons stay separate from terminal signoff."""

import hashlib
import json
import runpy
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")
api = runpy.run_path(str(Path(__file__).resolve().parents[2] / "benchmark/cable_schedule.py"))


def schedule(scale=1, space=False):
    doc = ezdxf.new()
    ms = doc.layout() if space else doc.modelspace()

    def pt(x, y):
        return ((x - 19) * scale, (y + 5) * scale)

    for x in (0, 20, 40, 60):
        ms.add_line(pt(x, 0), pt(x, 25))
    for y in (0, 5, 10, 15, 20, 25):
        ms.add_lwpolyline([pt(60, y), pt(0, y)])
    for r, values in enumerate(
        [
            ("电缆编号", "起 点", "终点"),
            ("A", "Q1", "P1"),
            ("B", "Q2", "P2"),
            ("C", "Q3", "P3"),
            ("D", "Q4", "P4"),
        ]
    ):
        for c, s in enumerate(values):
            where = pt(3 + c * 20, 22 - r * 5)
            if c == 1:
                ms.add_mtext(s, dxfattribs={"char_height": scale, "insert": where})
            else:
                ms.add_text(s, dxfattribs={"height": scale, "insert": where})
    return doc


def register(tmp_path, data):
    reg = tmp_path / "register.csv"
    reg.write_bytes(data.encode("utf8"))
    return reg, hashlib.sha256(reg.read_bytes()).hexdigest()


@pytest.mark.parametrize(("scale", "space"), [(0.01, True), (1, False), (42, False)])
def test_report_binds_source_and_literal_register_without_signoff(tmp_path, scale, space):
    src = tmp_path / "test.dxf"
    schedule(scale, space).saveas(src)
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    report = tmp_path / "out.json"
    ref, sha = register(tmp_path, "code,start,end\nA,Q1,P1\nB,P2,Q2\nC,Q3,P4\nE,Q5,P5\n")
    api["main"](src, report, ref, sha)
    data = json.loads(report.read_bytes())
    assert data["sha256"] == digest == hashlib.sha256(src.read_bytes()).hexdigest()
    assert not data["signoff_verified"] and not data["engineering_verified"]
    (table,) = data["tables"]
    assert [r["comparison"] for r in table["rows"]] == [
        "match",
        "reversed",
        "mismatch",
        "unexpected",
    ]
    assert data["cross_check"]["unresolved_codes"] == ["E"]
    with pytest.raises(FileExistsError):
        api["main"](src, report)
    with pytest.raises(ValueError, match="digest"):
        api["main"](src, tmp_path / "bad.json", ref, "0" * 64)
    assert not (tmp_path / "bad.json").exists()


@pytest.mark.parametrize("body", ["", "A,X,Y\na,Z,T\n", "B,C,C\n", "A, X,R\n", "A,X\n"])
def test_ambiguous_register_is_rejected(tmp_path, body):
    ref, sha = register(tmp_path, "code,start,end\n" + body)
    with pytest.raises(ValueError):
        api["compare"](api["inspect"](schedule()), ref, sha)


def test_ambiguous_row_blocks_otherwise_unique_duplicate(tmp_path):
    doc = schedule()
    ms = doc.modelspace()
    for e in ms.query("TEXT"):
        if e.dxf.text == "B":
            e.dxf.text = "a"
    ms.add_text("extra", dxfattribs={"insert": (7, 17), "height": 1})
    now = api["inspect"](doc)
    ref, sha = register(tmp_path, "code,start,end\nA,Q1,P1\n")
    match = api["compare"](now, ref, sha)
    rows = now["tables"][0]["rows"]
    assert "multiple" in rows[1]["issues"]
    assert all("repeated_code" in row["issues"] for row in rows[:2])
    assert match["unresolved_codes"] == ["A"] and match["counts"]["review"] == 2


def test_no_grid_or_duplicate_header_has_no_candidates():
    doc = schedule()
    ms = doc.modelspace()
    ms.add_text("终点", dxfattribs={"insert": (24, 27), "height": 1})
    assert not api["inspect"](doc)["tables"]
    other = schedule()
    for e in list(other.modelspace().query("LINE")):
        other.modelspace().delete_entity(e)
    assert not api["inspect"](other)["tables"]


def test_header_fragments_and_contiguous_grid_segments():
    doc = schedule()
    ms = doc.modelspace()
    for item in list(ms.query("LINE")):
        x = item.dxf.start.x
        ms.delete_entity(item)
        ms.add_line((x, 25), (x, 30))
        ms.add_line((x, 5), (x, 25))
    ms.delete_entity(ms.query("MTEXT").first)
    ms.add_text("起", dxfattribs={"insert": (4, 27), "height": 1})
    ms.add_text("点", dxfattribs={"insert": (16, 27), "height": 1})
    (table,) = api["inspect"](doc)["tables"]
    assert len(table["headers"]["start"]) == 2 and len(table["rows"]) == 4
    ms.add_text("点", dxfattribs={"insert": (15, 27), "height": 1})
    assert not api["inspect"](doc)["tables"]


def test_material_records_are_not_terminal_evidence():
    doc = ezdxf.new()
    ms = doc.modelspace()
    for x in range(0, 81, 20):
        ms.add_line((x, 0), (x, 10))
    for y in [0, 5, 10]:
        ms.add_line((0, y), (80, y))
    for y, words in [(7, ["设备名称", "规格型号", "单位", "数量"]), (2, ["X", "T", "个", "9"])]:
        for j, s in enumerate(words):
            ms.add_text(s, dxfattribs={"insert": (3 + 20 * j, y), "height": 1})
    data = api["inspect"](doc)
    assert not data["tables"] and not data["signoff_verified"]
    assert data["material_tables"][0]["rows"][0]["values"]["quantity"] == "9"


def test_related_text_witnesses_never_join_different_models(tmp_path):
    models = []
    for i, words in enumerate([["Ａ", "Q1", "B", "P2", "Q2"], ["A", "P1"]]):
        src = tmp_path / f"{i}.json"
        src.write_text(
            json.dumps(
                {
                    "drawing": {
                        "entities": [
                            {"handle": str(j), "plain_text": v} for j, v in enumerate(words)
                        ]
                    }
                }
            ),
            encoding="utf8",
        )
        models.append((src, hashlib.sha256(src.read_bytes()).hexdigest()))
    report = api["inspect"](schedule())
    result = api["related_models"](report, models)
    assert result["counts"] == dict(
        eligible=4, code_present=2, code_unique=1, all_fields_one_model=1
    )
    assert not result["connectivity_verified"] and not result["write_authorized"]
    assert len(report["tables"][0]["rows"][0]["text_hits"]["code"]) == 2
    with pytest.raises(ValueError, match="distinct"):
        api["related_models"](report, models + models)
    models[1][0].write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="digest"):
        api["related_models"](report, models)
