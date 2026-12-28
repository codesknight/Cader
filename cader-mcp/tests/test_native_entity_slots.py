"""No CAD execution. Readable subsets must not stand in for a full pair of scans."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_entity_slots as slots

SLOTS = """source.dwg
S:BEGIN:2
S:0:OK
S:1:OK
S:END:2
E:BEGIN
E:0:OK
E:1:SUBENTITY
E:2:OTHER_LAYOUT
E:3:OK
E:END:4
END
"""
OBSERVED = """source.dwg
S:A:LINE
S:B:INSERT
E:B:INSERT:0,1,2
E:A:LINE:3,2,1
END
"""


def _files(probe, ticks=SLOTS, observed=OBSERVED):
    commands = slots.commands(probe)
    (probe / "job.scr").write_text("\n".join([*commands, "_.QUIT", "_Y", ""]), encoding="ascii")
    (probe / "slots.txt").write_text(ticks, encoding="ascii")
    (probe / "observations.txt").write_text(observed, encoding="ascii")
    (probe / "console.log").write_text("_.QUIT", encoding="utf-16le")
    return commands


def test_fixed_selection_commands_do_not_expose_arbitrary_attributes():
    commands = slots.commands(Path("work"))
    assert all(c.isascii() and c.count("(") == c.count(")") and len(c) < 255 for c in commands)
    text = "\n".join(commands)
    for feature in ("(float i)", "ENTGET_NIL", "UNKNOWN_OWNER", "vl-catch-all-apply", "E:ABORT"):
        assert feature in text
    for action in ("_.AUDIT", "DXFOUT", "SAVE", "vl-load-com", "entdel", "entmod", "assoc 1 "):
        assert action not in text


@pytest.mark.parametrize(
    "tick,record",
    [
        ("S:BEGIN:2", "S:BEGIN:3"),
        ("S:BEGIN:2", "S:BEGIN:0"),
        ("S:BEGIN:2", f"S:BEGIN:{slots.LIMIT + 1}"),
        ("S:BEGIN:2", "S:ABORT"),
        ("S:1:OK", "S:0:OK"),
        ("S:1:OK", "S:2:OK"),
        ("S:1:OK", "S:1:SUBENTITY"),
        ("S:END:2", "S:END:1"),
        ("S:END:2\n", ""),
        ("E:BEGIN\n", ""),
        ("E:1:SUBENTITY", "E:1:SSNAME_ERROR"),
        ("E:2:OTHER_LAYOUT", "E:2:custom"),
        ("E:3:OK", "E:3:UNKNOWN_OWNER"),
        ("E:END:4", "E:ABORT:4"),
        ("E:END:4", "E:END:3"),
        ("E:END:4\n", ""),
        ("E:END:4\nEND", "E:END:4"),
        ("E:END:4\nEND", "E:END:4\nEND\nEND"),
        ("source.dwg", "different.dwg"),
    ],
)
def test_final_end_alone_does_not_prove_both_scans(tmp_path, tick, record):
    _files(tmp_path, SLOTS.replace(tick, record))
    with pytest.raises((ValueError, StopIteration)):
        slots._counts(tmp_path)


@pytest.mark.parametrize(
    "phase,reason",
    [
        ("S", "SSNAME_ERROR"),
        ("S", "NO_ENTITY"),
        ("S", "ENTGET_NIL"),
        ("S", "READ_ERROR"),
        ("E", "ENTGET_NIL"),
        ("E", "NO_ID"),
        ("E", "READ_ERROR"),
        ("E", "UNKNOWN_OWNER"),
    ],
)
def test_partial_slot_cannot_be_filtered_out_to_claim_success(tmp_path, phase, reason):
    probe = tmp_path / "model-only"
    probe.mkdir()
    marker = tmp_path / "truncation.json"
    marker.write_bytes(b"{}")
    if phase == "S":
        failed = "S:1:" + reason
        ticks = SLOTS.replace("S:BEGIN:2", "S:BEGIN:3").replace("S:END:2", "S:END:3")
        ticks = ticks.replace("S:1:OK", failed + "\nS:2:OK")
        raw = OBSERVED.replace("S:B:INSERT", "U:" + failed + "\nS:B:INSERT")
        key = "selection"
    else:
        failed = "E:2:" + reason
        ticks = SLOTS.replace("E:2:OTHER_LAYOUT", failed)
        raw = OBSERVED.replace("E:A:LINE", "U:" + failed + "\nE:A:LINE")
        key = "traversal"
    commands = _files(probe, ticks, raw)

    def no_read(*args):
        pytest.fail("unreadable slots cannot reach the model parser")

    report, parsed = slots.inspect(
        probe, commands, no_read, {}, "a" * 64, slots.checked_digest(marker)
    )
    assert parsed is None and report["status"] == "unreadable"
    counts = report["counts"][key]
    assert counts["readable"] == 2 and counts["unreadable"] == 1
    assert counts["failures"] == {reason: 1}
    assert not report["retry"] and not report["write_authorized"] and not report["ok"]
    (probe / "observations.txt").write_text(OBSERVED, encoding="ascii")
    report, parsed = slots.inspect(
        probe, commands, no_read, {}, "a" * 64, slots.checked_digest(marker)
    )
    assert parsed is None and report["status"] == "incomplete"


@pytest.mark.parametrize(
    "mode",
    ["complete", "mismatch", "aborted", "unreadable", "changed_script", "changed_diagnosis"],
)
def test_original_model_parser_still_required(tmp_path, monkeypatch, mode):
    pytest.importorskip("ezdxf")
    from cader_mcp import native_dwg as dwg
    from cader_mcp import native_truncation as truncation

    monkeypatch.chdir(tmp_path)
    work = Path(".cader/runs/test/dwg-read").resolve()
    work.mkdir(parents=True)
    probe = work / "model-only"
    source = work.parent / "source.dwg"
    source.write_bytes(b"AC1021" + b" " * 100)
    (work / "source.dwg").write_bytes(source.read_bytes())
    (work / "native.txt").write_text("source.dwg\nA:LINE\nB:INSERT\nEND\n")
    broken = work / "database.dxf"
    broken.write_bytes(b"truncated")
    monkeypatch.setattr(truncation, "diagnose", lambda *_: {"section": "ENTITIES"})
    sha = dwg.digest(source)
    receipt = dwg._truncation(source, work, sha, broken)

    def simulate(console, folder, staged, lines):
        assert folder == probe
        assert lines == [*dwg._model_prelude(probe), *slots.commands(probe)]
        ticks, raw = SLOTS, OBSERVED
        if mode == "mismatch":
            raw = OBSERVED.replace("E:A:LINE", "E:C:OTHER")
        if mode == "unreadable":
            ticks = SLOTS.replace("E:2:OTHER_LAYOUT", "E:2:UNKNOWN_OWNER")
            raw = OBSERVED.replace("E:A:LINE", "U:E:2:UNKNOWN_OWNER\nE:A:LINE")
        if mode == "aborted":
            ticks = SLOTS.replace("E:END:4", "E:ABORT:4")
        if mode == "changed_diagnosis":
            (work / "truncation.json").write_bytes(b"{}")
        _files(folder, ticks, raw)
        if mode != "changed_script":
            (folder / "job.scr").write_text(
                "\n".join([*lines, "_.QUIT", "_Y", ""]), encoding="ascii"
            )

    monkeypatch.setattr(dwg, "_command", simulate)
    args = (source, work, sha, Path("fake.exe"), broken, receipt)
    if mode == "complete":
        model, graph = dwg._model_index(*args)
        assert model[0]["selection_count"] == model[0]["traversal_count"] == 2
        assert not model[0]["complete_database"] and graph is None
    else:
        with pytest.raises(ValueError):
            dwg._model_index(*args)
        assert not (probe / "index.json").exists()
    assert not (work / "receipt.json").exists()
    if mode != "changed_diagnosis":
        data = json.loads((probe / "entity-slots.json").read_bytes())
        assert (
            data["status"]
            == {
                "complete": "enumerated",
                "mismatch": "inconsistent",
                "aborted": "incomplete",
                "unreadable": "unreadable",
                "changed_script": "incomplete",
            }[mode]
        )
        assert data["evidence"]["slots.txt"] == dwg.digest(probe / "slots.txt")
        assert data["evidence"]["observations.txt"] == dwg.digest(probe / "observations.txt")
