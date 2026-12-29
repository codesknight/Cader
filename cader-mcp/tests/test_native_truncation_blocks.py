"""Synthetic, one-pass BLOCKS interruption binding. Never launch a CAD host."""

import json
from pathlib import Path

import pytest
from test_native_truncation import CORE, SURVEY, _prefix

from cader_mcp import native_dwg as dwg
from cader_mcp import native_truncation as cut


def _block_prefix():
    rows = _prefix("BLOCKS", "3")
    rows[8].extend([(5, "D1"), (330, "0"), (100, "AcDbSymbolTable"), (70, 2)])
    rows.insert(12, [(0, "BLOCK_RECORD"), (5, "4"), (2, "aux")])
    for i in range(9, 13):
        row = rows[i]
        row[2:2] = [(330, "D1"), (100, "AcDbSymbolTableRecord"), (100, "AcDbBlockTableRecord")]
        if i >= 11:
            row.append((340, "0"))
        if i == 12:
            row.extend([(102, "{BLKREFS"), (331, "34"), (102, "}")])
        row.extend([(70, 0), (280, 1), (281, 0)])
    for row in rows:
        if row[0] == (0, "BLOCK"):
            name = dict(row)[2]
            row[3:3] = [(100, "AcDbEntity"), (8, "secret"), (100, "AcDbBlockBegin")]
            row.extend([(70, 0), (10, 0.0), (20, 0.0), (30, 0.0), (3, name), (1, "")])
            if name == "private":
                row[1] = (5, "33")
        elif row[0] == (0, "ENDBLK"):
            row.extend([(100, "AcDbEntity"), (8, "secret"), (100, "AcDbBlockEnd")])
    rows[-1][1] = (5, "A")
    rows.insert(
        -1,
        [
            (0, "INSERT"),
            (5, "34"),
            (330, "3"),
            (100, "AcDbEntity"),
            (8, "secret"),
            (100, "AcDbBlockReference"),
            (2, "aux"),
            (10, 1.0),
            (20, 2.0),
        ],
    )
    return rows


def test_only_complete_block_bindings_supply_private_focus():
    rows = _block_prefix()
    capture = {}
    result = cut._locate(rows, SURVEY, CORE, capture)
    assert result["section"] == "BLOCKS" and result["owner_kind"] == "block_definition"
    assert capture == dict(
        records={"1": True, "2": True, "3": False, "4": False}, owner="3", block="33", insert="A"
    )
    assert not result["visibility_verified"] and not result["source_field_loss_verified"]
    assert not ({"owner", "block", "insert", "records", "target"} & result.keys())
    assert "private" not in json.dumps(result)
    capture.clear()
    assert cut._locate(_prefix("BLOCKS", "3"), SURVEY, CORE, capture)["section"] == "BLOCKS"
    assert not capture


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r[8].__setitem__(-1, (70, 1)),
        lambda r: r.insert(14, [(0, "TABLE"), (2, "BLOCK_RECORD")]),
        lambda r: r[11].__setitem__(2, (330, "D2")),
        lambda r: r[11].insert(2, (330, "D1")),
        lambda r: r[11].__setitem__(4, (100, "AcDbEntity")),
        lambda r: r[12].__setitem__(5, (2, "PRIVATE")),
        lambda r: r[10].__setitem__(6, (340, "A1")),
        lambda r: r[10].__setitem__(6, (340, "A")),
        lambda r: r[10].__setitem__(6, (340, "3")),
        lambda r: r[10].__setitem__(6, (340, "41")),
        lambda r: r[10].__setitem__(6, (340, "00")),
        lambda r: r[12].insert(-4, (331, "34")),
        lambda r: r[12].insert(-4, (331, "32")),
        lambda r: r[12].insert(-4, (331, "A")),
        lambda r: r[12].__setitem__(-5, (331, "CC")),
        lambda r: r[-4].__setitem__(5, (100, "AcDbBlockEnd")),
        lambda r: r[-4].__setitem__(-2, (3, "other")),
        lambda r: r[-4].insert(6, (2, "other")),
        lambda r: r[-4].append((3, "private")),
        lambda r: r[-4].insert(2, (330, "1")),
        lambda r: r[-5].__setitem__(-1, (100, "AcDbBlockBegin")),
        lambda r: r[-2].__setitem__(6, (2, "missing")),
        lambda r: r[-2].__setitem__(6, (2, "*Paper_Space")),
        lambda r: r[-2].__setitem__(6, (2, "private")),
        lambda r: r[-2].insert(6, (2, "aux")),
        lambda r: r[-2].append((20, 2.0)),
        lambda r: r[-1].insert(1, (5, "B")),
        lambda r: r[-1].insert(2, (330, "2")),
        lambda r: r[-1].__setitem__(1, (5, "32")),
        lambda r: r[-1].append((10, 0.0)),
    ],
)
def test_ambiguous_table_block_or_reference_never_publishes_focus(change):
    rows = _block_prefix()
    change(rows)
    capture = {}
    assert cut._locate(rows, SURVEY, CORE, capture) is None
    assert not capture


def test_dimstyle_identity_is_105_not_legacy_arrow_field():
    rows = _block_prefix()
    rows[8:8] = [
        [(0, "TABLE"), (2, "DIMSTYLE")],
        [(0, "DIMSTYLE"), (105, "B1"), (5, "A")],
        [(0, "ENDTAB")],
    ]
    capture = {}
    assert cut._locate(rows, SURVEY, CORE, capture) and capture["insert"] == "A"
    rows[9][1] = (105, "A")
    assert cut._locate(rows, SURVEY, CORE) is None


def test_unseen_reverse_entry_may_not_contradict_a_surveyed_type():
    rows = _block_prefix()
    rows[12].insert(-4, (331, "41"))
    assert cut._locate(rows, {"41": "INSERT"}, CORE)
    assert cut._locate(rows, {"41": "LINE"}, CORE) is None


@pytest.mark.parametrize(
    "mode", ["bound", "ambiguous", "changed_prefix", "changed_survey", "changed_report"]
)
def test_block_probe_uses_only_a_bound_diagnosis(tmp_path, monkeypatch, mode):
    pytest.importorskip("ezdxf")
    from ezdxf.lldxf import types

    from cader_mcp import native_snapshot_bytes as wire

    monkeypatch.chdir(tmp_path)
    work = Path(".cader/runs/local/dwg-read").resolve()
    work.mkdir(parents=True)
    source = work.parent / "source.dwg"
    source.write_bytes(b"AC1021" + b"x" * 80)
    (work / "source.dwg").write_bytes(source.read_bytes())
    survey = work / "native.txt"
    survey.write_text("source.dwg\n41:LINE\nEND\n", encoding="ascii")
    broken = work / "database.dxf"
    rows = _block_prefix()
    if mode == "ambiguous":
        rows[-1].insert(2, (330, "2"))
    binary = wire._MAGIC + b"".join(wire._encoded(row, types) for row in rows)
    broken.write_bytes(binary)
    sha = dwg.digest(source)
    bound = dwg._truncation(source, work, sha, broken)
    marker = work / "truncation.json"
    assert (bound is None) == (mode == "ambiguous")
    report = json.loads(marker.read_bytes())
    assert report["status"] == ("insufficient" if mode == "ambiguous" else "located")
    assert not report["ok"] and not report["retry"] and not report["write_authorized"]
    if mode == "changed_prefix":
        broken.write_bytes(binary + b"x")
    elif mode == "changed_survey":
        survey.write_text("source.dwg\nEND\n", encoding="ascii")
    elif mode == "changed_report":
        marker.write_text("{}", encoding="ascii")

    calls = []

    def simulate(console, probe, staged, commands):
        calls.append("_.AUDIT" in commands)
        raise OSError("simulated probe failure")

    monkeypatch.setattr(dwg, "_command", simulate)
    changed = mode.startswith("changed_")
    with pytest.raises(ValueError if changed else OSError):
        dwg._model_index(source, work, sha, Path("mock"), broken, bound)
    assert calls == ([] if changed else [mode == "bound"])
    assert (work / "model-only/dispatch.json").exists() == (not changed)
    assert (work / "model-only/focus.txt").exists() == (mode == "bound")
    assert not (work / "receipt.json").exists()
