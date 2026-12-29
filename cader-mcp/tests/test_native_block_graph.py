"""Synthetic truncated block observations. No AutoCAD invocation or production DWG."""

import json
from pathlib import Path

import pytest
from test_native_truncation_blocks import _block_prefix

from cader_mcp import native_block_graph as graph
from cader_mcp import native_dwg as dwg
from cader_mcp import native_truncation as cut

FOCUS = dict(
    records={"1": True, "2": True, "3": False, "4": False}, owner="3", block="33", insert="A"
)
MODEL = [dict(type="INSERT", handle="C"), dict(type="TEXT", handle="D")]
SURVEY = """source.dwg
F:3:BLOCK_RECORD:3:9:3
F:33:BLOCK:33:3:3
F:A:UNREADABLE:-:-:MISSING
B:3:33:-:UNREADABLE
U:3:FOCUS:NIL:NIL
I:3:B:INSERT:4
Z:3:2:UNREADABLE
B:4:44:E:INSERT
I:4:E:INSERT:3
Z:4:1:END
M:1:C:INSERT:4
P:2:F:DIMENSION:3
T:D:2:0:2,3,0
END
"""
MODES = "source.dwg:0:4\nsource.dwg:1:4\nEND\n"
AUDIT = """_.AUDIT
_No
AcDbBlockReference(A)
    BTR Id invalid
共发现 1 个错误，已修复 0 个
已删除 0 个对象
_.QUIT
"""


def test_reverse_dependencies_preserve_all_instance_paths_and_stop_at_cycles():
    observed = graph._inspect(SURVEY.splitlines(), FOCUS, MODEL)
    assert observed["unreadable_by_definition"] == {"3": 1}
    assert set(observed["reverse"]["links"]) == {"B", "C", "E", "F"}
    assert sorted(observed["reverse"]["layout_instances"]) == ["C", "F"]
    assert observed["model_text_alignment"]["D"]["group11"] == [2, 3, 0]
    assert graph._audit(MODES.splitlines(), AUDIT, FOCUS)["invalid_block_references"] == ["A"]


@pytest.mark.parametrize(
    "survey",
    [
        SURVEY.replace("F:A:", "F:E:"),
        SURVEY.replace("B:3:33:", "B:3:55:"),
        SURVEY.replace("U:3:FOCUS", "U:4:FOCUS"),
        SURVEY.replace("NIL:NIL", "NIL:READABLE"),
        SURVEY.replace("Z:3:2", "Z:3:1"),
        SURVEY.replace("I:4:E:", "I:3:E:"),
        SURVEY.replace("I:4:E:", "I:4:B:"),
        SURVEY.replace("M:1:C:", "M:3:C:"),
        SURVEY.replace("M:1:C:INSERT:4\n", ""),
        SURVEY.replace("P:2:F:DIMENSION:3", "P:2:F:DIMENSION:7"),
        SURVEY.replace("T:D:2:0:2", "T:D:2:0:nan"),
        SURVEY.replace("Z:4:1:END", "Z:4:1:LIMIT"),
        SURVEY.replace("Z:4:1:END\n", ""),
        SURVEY.removesuffix("END\n"),
    ],
)
def test_reject_unbound_or_partial_graph(survey):
    with pytest.raises(ValueError):
        graph._inspect(survey.splitlines(), FOCUS, MODEL)


@pytest.mark.parametrize(
    "console",
    [
        AUDIT.replace("_No", "_Yes"),
        AUDIT.replace("已修复 0", "已修复 1"),
        AUDIT.replace("已删除 0", "已删除 1"),
        AUDIT.replace("(A)", "(B)"),
        AUDIT.replace("_.QUIT", ""),
        AUDIT.replace("共发现 1", "共发现 0"),
    ],
)
def test_unconfirmed_or_changed_audit_is_rejected(console):
    with pytest.raises(ValueError):
        graph._audit(MODES.splitlines(), console, FOCUS)


def test_prefix_binds_only_to_a_known_unfinished_insert():
    rows = _block_prefix()
    capture = {}
    assert cut._locate(rows, {}, dwg.CORE, capture) and capture == FOCUS
    for change in ((2, "named"), (330, "9"), (5, 'A")'), (5, "3"), (0, "LINE")):
        trial = [change if pair[0] == change[0] else pair for pair in rows[-1]]
        if change[0] == 2:
            trial.append(change)
        assert cut._locate([*rows[:-1], trial], {}, dwg.CORE) is None
    assert cut._locate([*rows, [(0, "ENDBLK")]], {}, dwg.CORE) is None


@pytest.mark.parametrize("mode", ["matched", "language", "changed_script"])
def test_failed_block_probe_cannot_discard_model_index(tmp_path, monkeypatch, mode):
    monkeypatch.chdir(tmp_path)
    work = Path(".cader/runs/mock/dwg-read").resolve()
    work.mkdir(parents=True)
    source = work.parent / "source.dwg"
    source.write_bytes(b"AC1018" + b" " * 100)
    (work / "source.dwg").write_bytes(source.read_bytes())
    (work / "native.txt").write_text("source.dwg\nC:INSERT\nD:TEXT\nEND\n")
    broken = work / "database.dxf"
    broken.write_bytes(b"incomplete")

    def diagnose(path, survey, core, capture):
        return cut._locate(_block_prefix(), survey, core, capture)

    monkeypatch.setattr(cut, "diagnose", diagnose)

    def simulate(console, folder, staged, lines):
        assert lines[lines.index("_.AUDIT") + 1] == "_No"
        assert not any(x in str(lines) for x in ("_Yes", "SAVE", "ERASE", "DXFOUT"))
        assert all(line.count("(") == line.count(")") for line in lines)
        (folder / "observations.txt").write_text(
            "source.dwg\nS:C:INSERT\nS:D:TEXT\nE:C:INSERT:0,0,0\nE:D:TEXT:1,1,0\nEND\n"
        )
        (folder / "blocks.txt").write_text(SURVEY)
        (folder / "audit.txt").write_text(MODES)
        log = AUDIT if mode != "language" else "_.AUDIT\n_No\nUnsupported format\n_.QUIT"
        (folder / "console.log").write_text(log, encoding="utf-16le")
        command = "\n".join([*lines, "_.QUIT", "_Y", ""])
        if mode == "changed_script":
            command = command.replace("_No", "_Yes")
        (folder / "job.scr").write_text(command, encoding="ascii")

    monkeypatch.setattr(dwg, "_command", simulate)
    sha = dwg.digest(source)
    interruption = dwg._truncation(source, work, sha, broken)
    dwg._model_index(source, work, sha, Path("fake.exe"), broken, interruption)
    folder = work / "model-only"
    assert json.loads((folder / "index.json").read_bytes())["selection_count"] == 2
    assert not (work / "receipt.json").exists()
    result = folder / "block-observations.json"
    if mode == "matched":
        report = json.loads(result.read_bytes())
        assert report["audit"]["errors"] == 1
        assert not report["engineering_verified"] and not report["write_authorized"]
        assert not report["complete_database"] and report["review_only"]
        assert report["evidence"]["index.json"] == dwg.digest(folder / "index.json")
    else:
        assert not result.exists()
        failure = json.loads((folder / "block-observation-failure.json").read_bytes())
        assert failure["error"] == ("UnsupportedAudit" if mode == "language" else "ValueError")
        assert not failure["block_evidence_verified"] and not failure["retry"]
