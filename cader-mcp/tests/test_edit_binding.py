"""The private engineering process must consume precisely the approved edit bytes."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

from cader_mcp import engineering as eng


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = Path(".cader/runs") / ("engineering-" + "1" * 36)
    folder.mkdir(parents=True)
    source = folder / "source.dxf"
    source.write_bytes(b"  0\nSECTION\n  2\nHEADER\n")
    sha = eng.digest(source)
    path = folder / "edits.json"
    path.write_bytes(json.dumps({"sha256": sha, "edits": [{"handle": "A"}]}).encode("utf-8-sig"))
    monkeypatch.setattr(sys, "argv", ["engineering", str(folder), sha, "--authorize-write"])
    return folder, source, path, sha


@pytest.mark.parametrize(
    "options",
    [
        ["--edits"],
        ["--edits-sha256", "a" * 64],
        ["--edits", "--edits-sha256", "g" * 64],
        ["--edits", "--edits-sha256", "0" * 63],
        ["--edits", "--edits-sha256", "0" * 64, "--edits-sha256", "1" * 64],
        ["--edits", "--edits", "--edits-sha256", "1" * 64],
    ],
)
def test_process_requires_a_single_pair(snapshot, options):
    folder, *_ = snapshot
    sys.argv.extend(options)
    with pytest.raises(SystemExit) as failure:
        eng.main()
    assert failure.value.code == 2 and not (folder / "claim.json").exists()


@pytest.mark.parametrize("change", ["space", "bom", "invalid_json", "content"])
def test_dispatch_rejects_changed_bytes_before_decoding_or_writing(snapshot, change):
    folder, _, path, _ = snapshot
    sys.argv.extend(["--edits", "--edits-sha256", eng.digest(path)])
    raw = path.read_bytes()
    path.write_bytes(
        {
            "space": raw + b"\n",
            "bom": raw[3:],
            "invalid_json": b"{",
            "content": raw.replace(b'"A"', b'"B"'),
        }[change]
    )
    with pytest.raises(ValueError, match="edit plan changed"):
        eng.main()
    assert not (folder / "sheet-1").exists()
    assert not json.loads((folder / "failure.json").read_bytes())["retry"]


def test_native_dispatch_stops_before_extraction(snapshot, monkeypatch):
    from cader_mcp import native_dwg

    folder, _, path, _ = snapshot
    dwg = folder / "source.dwg"
    dwg.write_bytes(b"AC1032" + b" " * 80)
    sha = eng.digest(dwg)
    path.write_text(json.dumps({"sha256": sha, "edits": [{"handle": "A"}]}))
    approved = eng.digest(path)
    path.write_bytes(path.read_bytes() + b"\n")
    monkeypatch.setattr(native_dwg, "extract", lambda *_: pytest.fail("unexpected CAD"))
    with pytest.raises(ValueError, match="edit plan changed"):
        eng.build(dwg, folder, sha, edits=path, edits_sha256=approved, autocad=True)


def test_matching_bom_plan_decodes_the_exact_bytes_hashed(snapshot, monkeypatch):
    _, _, path, sha = snapshot
    expected = eng.patch(path, sha)
    original = path.read_bytes()
    approved = eng.digest(path)
    sha256 = hashlib.sha256

    def replace_after_hashing(raw):
        assert raw == original
        result = sha256(raw)
        path.write_bytes(raw.replace(b'"A"', b'"B"'))
        return result

    monkeypatch.setattr(hashlib, "sha256", replace_after_hashing)
    assert eng.patch(path, sha, edits_sha256=approved) == expected
    assert path.read_bytes() != original


def test_successful_binding_preserves_source_and_size_checks(snapshot):
    _, _, path, sha = snapshot
    with pytest.raises(ValueError, match="bind this input"):
        eng.patch(path, "0" * 64, edits_sha256=eng.digest(path))
    with pytest.raises(ValueError, match="missing bound"):
        eng.patch(None, sha, edits_sha256=eng.digest(path))
    path.write_bytes(b" " * (1024**2 + 1))
    with pytest.raises(ValueError, match="invalid edit plan"):
        eng.patch(path, sha, edits_sha256=eng.digest(path))
