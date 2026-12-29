"""One-shot failure summaries. No AutoCAD installation or user files required."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_failure_summary as summary


def test_record_pins_the_bytes_written_and_never_overwrites(tmp_path):
    file = tmp_path / "index.json"
    report = {"review_only": True, "selection_count": 1}
    data, sha = summary.record(file, report)
    assert json.loads(file.read_bytes()) == data == report
    assert summary.checked_digest(file) == sha
    with pytest.raises(FileExistsError):
        summary.record(file, {})
    file.write_bytes(b"{}")
    assert summary.checked_digest(file) != sha


@pytest.mark.parametrize(
    "mode",
    [
        "audit",
        "unsupported_locale",
        "no_focus",
        "ordinary",
        "bad_graph",
        "bad_index",
        "bad_probe",
        "bad_export",
        "bad_native",
        "bad_graph_source",
        "conflicting_audit",
        "write_failure",
        "graph_write_failure",
        "marker_write_failure",
    ],
)
def test_failed_review_summary_is_partial_and_bound(tmp_path, monkeypatch, mode):
    pytest.importorskip("ezdxf")
    from ezdxf.lldxf.const import DXFStructureError

    from cader_mcp import native_dwg as dwg
    from cader_mcp import native_truncation as cut

    monkeypatch.chdir(tmp_path)
    run = Path(".cader/runs/example").resolve()
    run.mkdir(parents=True)
    source = run / "source.dwg"
    source.write_bytes(b"AC1018" + b" " * 64)
    sha = dwg.digest(source)
    work = run / "dwg-read"
    probe = work / "model-only"
    calls = []
    focus = dict(
        records={"1": True, "2": True, "3": False, "4": False}, owner="3", block="33", insert="A"
    )

    def diagnose(path, survey, core, capture):
        if mode == "no_focus":
            return None
        capture.update(focus)
        return {"section": "BLOCKS", "owner_kind": "block_definition"}

    monkeypatch.setattr(cut, "diagnose", diagnose)
    monkeypatch.setattr(dwg, "console_path", lambda: Path("fake.exe"))

    def broken(_):
        raise DXFStructureError("missing ENDSEC tag")

    def simulate(console, folder, staged, lines):
        calls.append(folder)
        if folder == work:
            (work / "database.dxf").write_bytes(b"AutoCAD Binary DXF\r\n\x1a\x00" + b"x" * 64)
            (work / "native.txt").write_text("source.dwg\nC:INSERT\nEND\n")
            return
        assert folder == probe
        (probe / "observations.txt").write_text(
            "source.dwg\nS:C:INSERT\nE:C:INSERT:3.14159,2,0\nEND\n"
        )
        if mode == "no_focus":
            return
        assert lines[lines.index("_.AUDIT") + 1] == "_No"
        (probe / "job.scr").write_text("\n".join([*lines, "_.QUIT", "_Y", ""]), encoding="ascii")
        (probe / "blocks.txt").write_text(
            "source.dwg\nF:3:BLOCK_RECORD:3:9:3\nF:33:BLOCK:33:3:3\n"
            "F:A:UNREADABLE:-:-:MISSING\nB:3:33:-:UNREADABLE\nU:3:FOCUS:NIL:NIL\n"
            "Z:3:1:UNREADABLE\nB:4:44:E:INSERT\nI:4:E:INSERT:3\nZ:4:1:END\n"
            "M:1:C:INSERT:4\nP:2:F:DIMENSION:3\nEND\n"
        )
        (probe / "audit.txt").write_text("source.dwg:0:4\nsource.dwg:1:4\nEND\n")
        log = (
            "_.AUDIT\n_No\nAcDbBlockReference(A)\n BTR Id invalid\n"
            "共发现 2 个错误，已修复 0 个\n已删除 0 个对象\n_.QUIT"
        )
        if mode == "unsupported_locale":
            log = "_.AUDIT\n_No\nunrecognized output\n_.QUIT"
        if mode == "conflicting_audit":
            log += "\nAcDbBlockReference(C)\n BTR Id invalid"
        (probe / "console.log").write_text(log, encoding="utf-16le")

    original = dwg._model_index

    def observe(*args):
        result = original(*args)
        changed = {
            "bad_index": probe / "index.json",
            "bad_graph": probe / "block-observations.json",
            "bad_graph_source": probe / "blocks.txt",
            "bad_probe": probe / "observations.txt",
            "bad_export": work / "database.dxf",
            "bad_native": work / "native.txt",
        }.get(mode)
        if changed:
            changed.write_bytes(changed.read_bytes() + b" ")
        return result

    record = dwg._record
    bind = summary.record

    def bind_observation(path, data):
        if mode == "graph_write_failure" and path.name == "block-observations.json":
            raise PermissionError()
        return bind(path, data)

    def publish(path, data):
        if mode == "write_failure" and path.name == "summary.json":
            raise PermissionError()
        if mode == "marker_write_failure" and path.name != "dispatch.json":
            raise PermissionError()
        record(path, data)

    monkeypatch.setattr(summary, "record", bind_observation)
    monkeypatch.setattr(dwg, "_model_index", observe)
    monkeypatch.setattr(dwg, "_record", publish)
    monkeypatch.setattr(dwg, "_database", broken)
    monkeypatch.setattr(dwg, "_command", simulate)
    with pytest.raises(DXFStructureError, match="missing ENDSEC"):
        dwg.extract(source, run, terminal_review=mode != "ordinary")
    assert calls == ([work] if mode == "ordinary" else [work, probe])
    assert not (work / "receipt.json").exists() and not (run / "manifest.json").exists()
    assert dwg.digest(source) == sha
    path = probe / "summary.json"
    if mode in {
        "ordinary",
        "bad_index",
        "bad_probe",
        "bad_export",
        "bad_native",
        "write_failure",
        "marker_write_failure",
    }:
        assert not path.exists()
        return
    # Exact shape prevents leaking coordinates, handles, paths, or console text.
    full = mode == "audit"
    assert json.loads(path.read_bytes()) == dict(
        schema="cader.native-failure-summary.v1",
        status="partial_model_and_block_audit" if full else "partial_model",
        ok=False,
        retry=False,
        review_only=True,
        write_authorized=False,
        complete_database=False,
        signoff_verified=False,
        engineering_verified=False,
        plot_verified=False,
        source_sha256=sha,
        incomplete_dxf_sha256=dwg.digest(work / "database.dxf"),
        model_index_sha256=dwg.digest(probe / "index.json"),
        block_graph_sha256=dwg.digest(probe / "block-observations.json") if full else None,
        model=dict(main_entities=1, survey_core=1),
        blocks=dict(
            definitions=2,
            unreadable_definitions=1,
            unreadable_slots=1,
            readable_edges=3,
            invalid_reference_ids=1,
            audit_errors=2,
            repaired=0,
            erased=0,
            reachable_model_roots=1,
            reachable_paper_roots=1,
            readable_parent_definitions=1,
        )
        if full
        else None,
    )
