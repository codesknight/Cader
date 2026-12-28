"""A second native identity scan is never an automatic retry of DWG export."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_identity_check as check
from cader_mcp.native_failure_summary import checked_digest

HANDLES = ["D3", "FF"]
PAIRS = {"0": (0, 2), "1": (2, 1)}
VALID = ["source.dwg", "0:1", "1:0", "END"]


@pytest.mark.parametrize(
    "lines",
    [
        ["wrong.dwg", *VALID[1:]],
        VALID[:-1],
        [*VALID, "END"],
        ["source.dwg", "0:0", "1:1", "END"],
        ["source.dwg", "0:1", "1:1", "END"],
        ["source.dwg", "0:1", "1:ABSENT", "END"],
        ["source.dwg", "0:1", "1:UNMATCHED", "END"],
        ["source.dwg", "0:1", "1:2", "END"],
        ["source.dwg", "0:1", "0:0", "END"],
        ["source.dwg", "1:0", "0:1", "END"],
    ],
)
def test_mapping_requires_exactly_one_token_per_identifier_and_correct_tail(lines):
    check._match(VALID, HANDLES, PAIRS, "1", "D3")
    with pytest.raises(ValueError):
        check._match(lines, HANDLES, PAIRS, "1", "D3")


@pytest.mark.parametrize(
    "mode",
    [
        "confirmed",
        "unsupported_first",
        "one_id_only",
        "not_model",
        "changed_first_state",
        "collision",
        "different_first_count",
        "unpaired",
        "different_second_ids",
        "different_second_state",
        "changed_observation",
        "changed_script",
        "unknown_outcome",
        "changed_targets",
        "missing_match",
        "duplicate_match",
        "changed_first_evidence",
        "changed_source",
    ],
)
def test_crosscheck_only_consumes_the_current_audit(tmp_path_factory, monkeypatch, mode):
    pytest.importorskip("ezdxf")
    from ezdxf.lldxf.const import DXFStructureError

    from cader_mcp import native_dwg as dwg
    from cader_mcp import native_truncation

    monkeypatch.chdir(tmp_path_factory.mktemp("id"))
    run = Path(".cader/runs/example").resolve()
    work = run / "dwg-read"
    first, second = work / "model-only", work / "identity-check"
    run.mkdir(parents=True)
    source = run / "source.dwg"
    source.write_bytes(b"AC1021" + b" " * 100)
    original = checked_digest(source)
    calls = []

    def location(path, survey, core, capture):
        capture.update(insert="D3", prefix=[("A", "LINE")])
        return dict(
            section="ENTITIES",
            owner_kind="paper_space" if mode == "not_model" else "model_space",
            entity="INSERT",
            interrupted_in_survey=False,
        )

    def simulate(console, directory, staged, commands):
        assert staged == directory / "source.dwg" and checked_digest(staged) == original
        calls.append(directory)
        if directory == work:
            (work / "database.dxf").write_bytes(b"AutoCAD Binary DXF\r\n\x1a\x00" + b"x" * 64)
            (work / "native.txt").write_text("source.dwg\nA:LINE\nEND\n")
            return
        assert commands.count("_.AUDIT") == 1 and commands[commands.index("_.AUDIT") + 1] == "_No"
        assert max(map(len, commands)) < 255
        assert all(cmd.count("(") == cmd.count(")") for cmd in commands)
        assert not any(
            part in "\n".join(commands) for part in ("_Yes", "SAVE", "DXFOUT", "entdel", "entmod")
        )
        if directory == second:
            assert (second / "dispatch.json").is_file()
            assert (second / "targets.txt").read_text().splitlines() == HANDLES
            assert commands.index("_.AUDIT") > next(
                i for i, command in enumerate(commands) if "(close nx-out)" in command
            )
            if mode == "unknown_outcome":
                raise OSError("unexpected stop")
            if mode == "changed_first_evidence":
                (first / "console.log").write_bytes(b"changed")
            if mode == "changed_source":
                staged.write_bytes(b"changed")
            if mode == "changed_script":
                commands = [c if c != "_No" else "_Yes" for c in commands]
            if mode == "changed_targets":
                (second / "targets.txt").write_text("D3\nAB\n")
            result = VALID if mode != "duplicate_match" else ["source.dwg", "0:1", "1:1", "END"]
            if mode != "missing_match":
                (second / "matches.txt").write_text("\n".join(result) + "\n")
        else:
            assert directory == first and not (first / "targets.txt").exists()
        data = "source.dwg\nU:S:0:ENTGET_NIL\nS:A:LINE\nU:S:2:ENTGET_NIL\n"
        data += "E:A:LINE:0,1,2\nU:E:1:ENTGET_NIL\nU:E:2:ENTGET_NIL\nEND\n"
        ticks = "source.dwg\nS:BEGIN:3\nS:0:ENTGET_NIL\nS:1:OK\nS:2:ENTGET_NIL\nS:END:3\n"
        ticks += "E:BEGIN\nE:0:OK\nE:1:ENTGET_NIL\nE:2:ENTGET_NIL\nE:END:3\nEND\n"
        ids = "source.dwg\nBOUND\nS:0:0:0\nS:2:1:1\nE:1:1:1\nE:2:0:0\nEND\n"
        if mode == "one_id_only":
            data = "source.dwg\nS:A:LINE\nU:S:1:ENTGET_NIL\nE:A:LINE:0,1,2\nU:E:1:ENTGET_NIL\nEND\n"
            ticks = (
                "source.dwg\nS:BEGIN:2\nS:0:OK\nS:1:ENTGET_NIL\nS:END:2\n"
                "E:BEGIN\nE:0:OK\nE:1:ENTGET_NIL\nE:END:2\nEND\n"
            )
            ids = "source.dwg\nBOUND\nS:1:0:1\nE:1:0:1\nEND\n"
        if mode == "unpaired":
            ids = ids.replace("E:2:0:0", "E:2:2:0")
        if mode == "changed_observation" and directory == second:
            data = data.replace("E:A:LINE:0,1,2", "E:A:LINE:1,2,3")
        (directory / "observations.txt").write_text(data)
        (directory / "slots.txt").write_text(ticks)
        (directory / "identity.txt").write_text(ids)
        (directory / "job.scr").write_text("\n".join([*commands, "_.QUIT", "_Y", ""]))
        changed = (mode == "changed_first_state" and directory == first) or (
            mode == "different_second_state" and directory == second
        )
        (directory / "identity-audit.txt").write_text(
            f"source.dwg:0:4\nsource.dwg:{int(changed)}:4\nEND\n"
        )
        other = "AB" if mode == "different_second_ids" and directory == second else "FF"
        if mode == "collision":
            other = "A"
        log = "_.AUDIT\n_No\nAcDbBlockReference(D3)\n BTR Id invalid\n"
        if mode not in ("one_id_only", "different_first_count"):
            log += f"AcDbBlockReference({other})\n BTR Id invalid\n"
        log += "共发现 2 个错误，已修复 0 个\n已删除 0 个对象\n_.QUIT"
        if mode == "unsupported_first":
            log = "_.AUDIT\n_No\nunknown\n_.QUIT"
        (directory / "console.log").write_text(log, encoding="utf-16le")

    def database(_):
        raise DXFStructureError("missing ENDSEC tag")

    monkeypatch.setattr(native_truncation, "diagnose", location)
    monkeypatch.setattr(dwg, "_database", database)
    monkeypatch.setattr(dwg, "_command", simulate)
    monkeypatch.setattr(dwg, "console_path", lambda: Path("unused"))
    with pytest.raises(DXFStructureError, match="missing ENDSEC"):
        dwg.extract(source, run, terminal_review=True)
    no_second = mode in {
        "unsupported_first",
        "one_id_only",
        "not_model",
        "changed_first_state",
        "collision",
        "different_first_count",
        "unpaired",
    }
    assert calls == ([work, first] if no_second else [work, first, second])
    assert (first / "entity-identity.json").is_file()
    assert checked_digest(source) == original
    assert (work / "model-observation-failure.json").is_file()
    for directory in (first, second):
        assert not (directory / "index.json").exists()
        assert not (directory / "summary.json").exists()
    assert not (work / "receipt.json").exists() and not (run / "manifest.json").exists()
    proof = second / "verification.json"
    if mode != "confirmed":
        assert not proof.exists()
        return
    report = json.loads(proof.read_bytes())
    assert report["source_sha256"] == original and report["matched_identifiers"] == 2
    assert report["initial_identity_sha256"] == checked_digest(first / "entity-identity.json")
    assert report["independent_identity_sha256"] == checked_digest(second / "entity-identity.json")
    assert report["matches_sha256"] == checked_digest(second / "matches.txt")
    assert report["same_audit_ids"] and report["same_slot_pairs"] and report["review_only"]
    assert not any(
        report[k]
        for k in ("ok", "retry", "complete_database", "write_authorized", "engineering_verified")
    )
