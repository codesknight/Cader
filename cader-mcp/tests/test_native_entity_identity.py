"""Synthetic same-process equality observations. No live CAD or private drawing."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_entity_identity as identity
from cader_mcp import native_entity_slots as slots
from cader_mcp.native_failure_summary import checked_digest, record

FOCUS = {"insert": "ABCDEF", "prefix": [("A", "LINE")]}
PAIRS = """source.dwg
BOUND
S:0:0:0
S:2:1:1
E:1:1:1
E:2:0:0
END
"""
EXPECTED = [("S", "0"), ("S", "2"), ("E", "1"), ("E", "2")]
READS = """source.dwg
U:S:0:ENTGET_NIL
S:A:LINE
U:S:2:ENTGET_NIL
E:A:LINE:0,1,2
U:E:1:ENTGET_NIL
U:E:2:ENTGET_NIL
END
"""
TICKS = """source.dwg
S:BEGIN:3
S:0:ENTGET_NIL
S:1:OK
S:2:ENTGET_NIL
S:END:3
E:BEGIN
E:0:OK
E:1:ENTGET_NIL
E:2:ENTGET_NIL
E:END:3
END
"""
AUDIT = """_.AUDIT
_No
AcDbBlockReference(abcdef)
 BTR Id invalid
AcDbBlockReference(FF)
 BTR Id invalid
共发现 2 个错误，已修复 0 个
已删除 0 个对象
_.QUIT
"""


def test_class_matching_does_not_depend_on_slot_order_or_imply_position():
    assert identity._pairs(PAIRS.splitlines(), EXPECTED, True) == dict(
        selection_nil=2,
        traversal_nil=2,
        paired=2,
        one_to_one=True,
        handle_resolved=True,
        tail_in_both=True,
        tail_first_in_traversal=True,
        prefix_agrees=True,
        tail_position_verified=True,
    )
    unbound = identity._pairs(PAIRS.splitlines(), EXPECTED, False)
    assert unbound["one_to_one"] and not unbound["tail_position_verified"]
    different = PAIRS.replace("E:1:1:1", "E:1:2:0")
    result = identity._pairs(different.splitlines(), EXPECTED, True)
    assert result["paired"] == 1 and not result["one_to_one"] and not result["tail_in_both"]
    unresolved = PAIRS.replace("BOUND", "ABSENT").replace(":1:1\n", ":1:0\n")
    result = identity._pairs(unresolved.splitlines(), EXPECTED, True)
    assert result["one_to_one"] and not result["handle_resolved"] and not result["tail_in_both"]


@pytest.mark.parametrize(
    "bad",
    [
        PAIRS.replace("source.dwg", "other.dwg"),
        PAIRS.replace("BOUND", "ABSENT"),
        PAIRS.replace("S:2", "S:1"),
        PAIRS.replace("E:1:1:1", "E:1:1:0"),
        PAIRS.replace("S:2:1:1", "S:2:0:0"),
        PAIRS.replace("S:2:1:1", "S:2:2:1"),
        PAIRS.replace(":0:0\n", ":0:1\n"),
        PAIRS.replace("E:2:0:0", "E:2:0:yes"),
        PAIRS.replace("E:2:0:0", "E:2:1:1"),
        PAIRS.replace("END", "OVERFLOW"),
        PAIRS.replace("E:1:1:1\n", ""),
        PAIRS + "END\n",
    ],
)
def test_reject_ambiguous_or_incomplete_identity_evidence(bad):
    with pytest.raises(ValueError):
        identity._pairs(bad.splitlines(), EXPECTED, True)


def test_native_target_is_data_only_and_acquired_before_nonrepair_audit(tmp_path):
    commands = [
        *identity.prepare(tmp_path, FOCUS),
        *slots.commands(tmp_path, identity=True),
        *identity.commands(tmp_path),
    ]
    assert (tmp_path / "identity-target.txt").read_text("ascii").splitlines() == [FOCUS["insert"]]
    assert all(line.count("(") == line.count(")") for line in commands)
    assert commands.count("_.AUDIT") == 1 and commands[commands.index("_.AUDIT") + 1] == "_No"
    text = "\n".join(commands)
    assert text.index("(close nsf)") < text.index("(handent") < text.index("_.AUDIT")
    assert text.index("(close ni-out)") < text.index("_.AUDIT")
    assert "(equal e (cadr p))" in text and "(equal e ni-target)" in text
    assert all(s not in text for s in (FOCUS["insert"], "_Yes", "SAVEAS", "entmod", "entdel"))
    with pytest.raises(ValueError):
        identity.prepare(tmp_path, {"insert": 'A")'})


def _simulate(probe, commands, audit):
    (probe / "job.scr").write_text("\n".join([*commands, "_.QUIT", "_Y", ""]), encoding="ascii")
    (probe / "observations.txt").write_text(READS)
    (probe / "slots.txt").write_text(TICKS)
    (probe / "identity.txt").write_text(PAIRS)
    (probe / "identity-audit.txt").write_text("source.dwg:0:4\nsource.dwg:1:4\nEND\n")
    (probe / "console.log").write_text(audit, encoding="utf-16le")


@pytest.mark.parametrize(
    "audit,status",
    [
        (AUDIT, "confirmed"),
        ("_.AUDIT\n_No\nunknown locale\n_.QUIT", "unsupported"),
        (AUDIT.replace("_No", "_Yes"), "unconfirmed"),
        (AUDIT.replace("abcdef", "1122"), "unconfirmed"),
        (AUDIT.replace("已修复 0", "已修复 1"), "unconfirmed"),
        (AUDIT.replace("已删除 0", "已删除 1"), "unconfirmed"),
        (AUDIT.replace("_.QUIT", ""), "unconfirmed"),
    ],
)
def test_identity_is_independent_of_audit_language_or_missing_proof(tmp_path, audit, status):
    probe = tmp_path / "model-only"
    probe.mkdir()
    commands = identity.prepare(probe, FOCUS)
    _simulate(probe, commands, audit)
    _, sha = record(tmp_path / "truncation.json", {"status": "located"})
    ticks, parsed = slots.inspect(probe, commands, None, {}, "b" * 64, sha)
    assert parsed is None and ticks["status"] == "unreadable"
    _, pinned = record(probe / "entity-slots.json", ticks)
    result = identity.inspect(probe, FOCUS, ticks, pinned)
    assert result["identity"]["one_to_one"]
    assert result["identity"]["tail_position_verified"]
    assert result["audit"]["status"] == status
    assert result["audit"].get("tail_confirmed") is (True if status == "confirmed" else None)
    assert FOCUS["insert"] not in json.dumps(result)
    assert not any(result[k] for k in ("ok", "retry", "write_authorized", "engineering_verified"))
    assert all(checked_digest(probe / name) == sha for name, sha in result["evidence"].items())
    (probe / "identity-target.txt").write_text("00\n")
    with pytest.raises(ValueError):
        identity.inspect(probe, FOCUS, ticks, pinned)


@pytest.mark.parametrize("changed", [False, True])
def test_identity_never_authorizes_an_index(tmp_path, monkeypatch, changed):
    pytest.importorskip("ezdxf")
    from cader_mcp import native_dwg as dwg
    from cader_mcp import native_truncation as truncation

    monkeypatch.chdir(tmp_path)
    work = Path(".cader/runs/case/dwg-read").resolve()
    work.mkdir(parents=True)
    probe = work / "model-only"
    source = work.parent / "source.dwg"
    source.write_bytes(b"AC1021" + b" " * 100)
    (work / "source.dwg").write_bytes(source.read_bytes())
    (work / "native.txt").write_text("source.dwg\nA:LINE\nEND\n")
    broken = work / "database.dxf"
    broken.write_bytes(b"truncated")

    def locate(path, survey, core, capture):
        capture.update(FOCUS)
        return {"section": "ENTITIES", "owner_kind": "model_space"}

    def simulate(console, directory, staged, commands):
        assert directory == probe and "_.AUDIT" in commands
        _simulate(probe, commands, AUDIT)
        if changed:
            (probe / "identity.txt").write_text(PAIRS.replace("S:0:", "S:1:"))

    monkeypatch.setattr(truncation, "diagnose", locate)
    monkeypatch.setattr(dwg, "_command", simulate)
    sha = dwg.digest(source)
    receipt = dwg._truncation(source, work, sha, broken)
    with pytest.raises(ValueError):
        dwg._model_index(source, work, sha, Path("fake.exe"), broken, receipt)
    assert (probe / "entity-identity.json").exists() is not changed
    assert (probe / "entity-identity-failure.json").exists() is changed
    assert (probe / "entity-slots.json").exists()
    assert not (probe / "index.json").exists() and not (probe / "summary.json").exists()
    assert not (work / "receipt.json").exists()
