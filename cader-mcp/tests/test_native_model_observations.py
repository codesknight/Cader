"""Isolated observations never promote a broken native export into an editable model."""

import io
import json
from pathlib import Path

import pytest

from cader_mcp import native_dwg as dwg

SAMPLE = "source.dwg\nS:A:LINE\nS:B:OTHER\nE:B:OTHER:\nE:A:LINE:1,2,3\nEND\n"


@pytest.mark.parametrize(
    "invalid",
    [
        SAMPLE.replace("source.dwg", "wrong.dwg"),
        SAMPLE.replace("END\n", ""),
        SAMPLE + "S:C:LINE\n",
        SAMPLE.replace("E:B:OTHER:\n", ""),
        SAMPLE.replace("E:B:OTHER:", "E:C:OTHER:"),
        SAMPLE.replace("S:A:LINE", "S:A:LINE\nS:A:LINE"),
        SAMPLE.replace("E:B:OTHER:", "E:B:OTHER:\nE:B:OTHER:"),
        SAMPLE.replace("A:LINE", "A:TEXT"),
        SAMPLE.replace("A:LINE", "A:OTHER"),
        SAMPLE.replace("1,2,3", "1,nan,3"),
        SAMPLE.replace("1,2,3", "1,2"),
        "source.dwg\nEND\n",
    ],
)
def test_unbound_or_inconsistent_observations_rejected(tmp_path, invalid):
    path = tmp_path / "observations.txt"
    path.write_text(invalid, encoding="ascii")
    with pytest.raises(ValueError):
        dwg._model_rows(path, {"A": "LINE"})


@pytest.mark.parametrize(
    "mode",
    [
        "review",
        "ordinary",
        "has_eof",
        "ascii",
        "bad_survey",
        "incomplete_probe",
        "changed_probe",
        "changed_dxf",
        "probe_failure",
        "export_failure",
    ],
)
def test_partial_index_is_never_an_engineering_receipt(tmp_path, monkeypatch, mode):
    ezdxf = pytest.importorskip("ezdxf")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(dwg, "console_path", lambda: Path("fake.exe"))
    source = Path("input.dwg")
    source.write_bytes(b"AC1018" + b" " * 64)
    sha = dwg.digest(source)
    parent = Path(".cader/runs/local")
    parent.mkdir(parents=True)
    work = parent / "dwg-read"
    model = work / "model-only"
    doc = ezdxf.new()
    doc.modelspace().add_line((0, 0), (10, 0))
    buf = io.BytesIO()
    doc.write(buf, fmt="bin")
    data = buf.getvalue()
    broken = data[: data.rindex(b"\x00\x00ENDSEC\x00")]
    if mode == "has_eof":
        broken += b"\x00\x00EOF\x00"
    if mode == "ascii":
        text = io.StringIO()
        doc.write(text)
        data = text.getvalue().encode("utf8")
        broken = data[: data.rindex(b"  0\nENDSEC\n")]
    calls = []

    def simulate(console, folder, staged, lines):
        calls.append(folder.name)
        assert (folder / "dispatch.json").is_file()
        assert staged == folder / "source.dwg" and dwg.digest(staged) == sha
        assert all(line.count("(") == line.count(")") for line in lines)
        if folder == work.resolve():
            assert "_.DXFOUT" in lines and lines[-1] == "_Binary"
            (folder / "database.dxf").write_bytes(broken)
            (folder / "native.txt").write_text(
                "source.dwg\nA:LINE\n" + ("" if mode == "bad_survey" else "END\n")
            )
            if mode == "export_failure":
                raise OSError("unknown process status")
            return
        assert folder == model.resolve()
        script = " ".join(lines)
        assert "entnext" in script and "ssget" in script
        assert all(x not in script for x in ("DXFOUT", "SAVE", "entmod", "entdel"))
        if mode == "probe_failure":
            raise OSError("cannot open second copy")
        if mode == "changed_probe":
            staged.write_bytes(b"changed")
        if mode == "changed_dxf":
            (work / "database.dxf").write_bytes(b"changed")
        observed = SAMPLE.replace("END", "") if mode == "incomplete_probe" else SAMPLE
        (folder / "observations.txt").write_text(observed)

    monkeypatch.setattr(dwg, "_command", simulate)
    with pytest.raises(OSError if mode == "export_failure" else ezdxf.DXFStructureError):
        dwg.extract(source, parent, terminal_review=mode != "ordinary")
    assert not (work / "receipt.json").exists()
    assert dwg.digest(source) == dwg.digest(work / "source.dwg") == sha
    if mode != "changed_dxf":
        assert (work / "database.dxf").read_bytes() == broken
    if mode in {"ordinary", "has_eof", "ascii", "bad_survey", "export_failure"}:
        assert calls == ["dwg-read"] and not model.exists()
    else:
        assert calls == ["dwg-read", "model-only"]
    if mode != "review":
        assert not (model / "index.json").exists()
        return
    result = json.loads((model / "index.json").read_bytes())
    assert result["source_sha256"] == sha == dwg.digest(model / "source.dwg")
    assert result["survey_sha256"] == dwg.digest(work / "native.txt")
    assert result["incomplete_dxf_sha256"] == dwg.digest(work / "database.dxf")
    assert result["observations_sha256"] == dwg.digest(model / "observations.txt")
    assert result["selection_count"] == result["traversal_count"] == 2
    assert result["counts"] == {"LINE": 1, "OTHER": 1}
    assert result["rows"][1] == {"handle": "A", "type": "LINE", "group10": [1, 2, 3]}
    assert result["review_only"] and "block_definitions" in result["excluded"]
    assert not result["complete_database"] and not result["write_authorized"]
    assert not result["engineering_verified"]
