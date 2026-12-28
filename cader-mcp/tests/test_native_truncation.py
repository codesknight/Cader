"""Evidence about a failed export is not an imported drawing or a repair plan."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_truncation as location


def _prefix(section="ENTITIES", owner="1"):
    rows = [
        [(0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1021")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "CLASSES")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "TABLES")],
        [(0, "TABLE"), (2, "LAYER")],
        [(0, "LAYER"), (2, "secret")],
        [(0, "ENDTAB")],
        [(0, "TABLE"), (2, "BLOCK_RECORD")],
        [(0, "BLOCK_RECORD"), (5, "1"), (2, "*Model_Space"), (340, "A1")],
        [(0, "BLOCK_RECORD"), (5, "2"), (2, "*Paper_Space"), (340, "A2")],
        [(0, "BLOCK_RECORD"), (5, "3"), (2, "private")],
        [(0, "ENDTAB")],
        [(0, "ENDSEC")],
        [(0, "SECTION"), (2, "BLOCKS")],
        [(0, "BLOCK"), (5, "11"), (330, "1"), (2, "*Model_Space")],
        [(0, "ENDBLK"), (5, "12"), (330, "1")],
        [(0, "BLOCK"), (5, "21"), (330, "2"), (2, "*Paper_Space")],
        [(0, "ENDBLK"), (5, "22"), (330, "2")],
        [(0, "BLOCK"), (5, "31"), (330, "3"), (2, "private")],
        [(0, "LINE"), (5, "32"), (330, "3")],
    ]
    if section == "ENTITIES":
        rows += [
            [(0, "ENDBLK"), (5, "33"), (330, "3")],
            [(0, "ENDSEC")],
            [(0, "SECTION"), (2, "ENTITIES")],
            [(0, "LINE"), (5, "41"), (330, "1")],
            [(0, "HATCH"), (5, "42"), (330, "1")],
        ]
    rows.append(
        [
            (0, "INSERT"),
            (5, "ABCDEF"),
            (330, owner),
            (100, "AcDbEntity"),
            (8, "secret"),
            (100, "AcDbBlockReference"),
        ]
    )
    return rows


SURVEY = {"61": "INSERT", "41": "LINE"}
CORE = {"LINE", "INSERT"}


def _binary(rows):
    return b"AutoCAD Binary DXF\r\n\x1a\x00" + b"".join(
        code.to_bytes(2, "little") + value.encode("ascii") + b"\0"
        for row in rows
        for code, value in row
    )


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.insert(-1, [(0, "EOF")]),
        lambda r: r.insert(-1, [(0, "ENDTAB")]),
        lambda r: r.insert(-1, [(0, "CLASS"), (5, "1000"), (330, "1")]),
        lambda r: r.insert(-1, [(0, "TABLE"), (2, "LAYER")]),
        lambda r: r.insert(-1, [(0, "BLOCK_RECORD"), (5, "1000"), (330, "1")]),
        lambda r: r.insert(1, [(0, "EOF")]),
        lambda r: r.insert(3, [(0, "BLOCK")]),
        lambda r: r.insert(7, [(0, "STYLE")]),
        lambda r: r[-3].insert(1, (5, "ABCDEF")),
        lambda r: r[-2].append((5, "42")),
        lambda r: r[-5].append((5, "ABCDEF")),
    ],
)
def test_reject_control_records_and_shadowed_ids_in_binary_stream(tmp_path, change):
    pytest.importorskip("ezdxf")
    rows = _prefix()
    change(rows)
    file = tmp_path / "prefix.dxf"
    file.write_bytes(_binary(rows))
    assert location.diagnose(file, SURVEY, CORE) is None


@pytest.mark.parametrize(
    "section,owner,scope,matched",
    [
        ("BLOCKS", "3", "block_definition", 0),
        ("ENTITIES", "1", "model_space", 1),
        ("ENTITIES", "2", "paper_space", 1),
    ],
)
def test_recognizes_only_bound_scopes_without_drawing_values(section, owner, scope, matched):
    result = location._locate(_prefix(section, owner), SURVEY, CORE)
    assert result == dict(
        section=section,
        owner_kind=scope,
        entity="INSERT",
        last_subclass="AcDbBlockReference",
        missing_export_fields=["block_name", "insertion_point"],
        source_field_loss_verified=False,
        visibility_verified=False,
        survey_scope="all_layouts_core_types",
        survey_core=2,
        matched_before_break=matched,
        interrupted_in_survey=False,
        survey_absent_from_prefix=2 - matched,
    )


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r[-1].append((66, 1)),
        lambda r: r[-1].append((10, 1.0)),
        lambda r: r[-1].append((2, "target")),
        lambda r: r[-1].insert(2, (330, "2")),
        lambda r: r[-1].insert(1, (5, "11")),
        lambda r: r[-1].insert(4, (100, "AcDbBlockReference")),
        lambda r: r[-1].__setitem__(1, (5, "32")),
        lambda r: r[-1].__setitem__(2, (330, "3")),
        lambda r: r[-1].__setitem__(4, (8, "other")),
        lambda r: r[-1].__setitem__(5, (100, "AcDbEntity")),
        lambda r: r[-2].__setitem__(0, (0, "INSERT")),
        lambda r: r[-3].__setitem__(1, (5, "51")),
        lambda r: r[-3].__setitem__(2, (330, "3")),
        lambda r: r[-4].__setitem__(1, (2, "OBJECTS")),
        lambda r: r.pop(-5),
        lambda r: r.pop(-6),
    ],
)
def test_reject_ambiguous_tail_or_unbound_records(change):
    rows = _prefix()
    change(rows)
    assert location._locate(rows, SURVEY, CORE) is None


def test_do_not_infer_fault_record_presence_or_order_from_survey():
    survey = {**SURVEY, "ABCDEF": "INSERT"}
    result = location._locate(_prefix(), survey, CORE)
    assert result["interrupted_in_survey"] and result["survey_absent_from_prefix"] == 1
    assert location._locate(_prefix("BLOCKS", "3"), survey, CORE) is None
    assert location._locate(_prefix(), {"41": "INSERT"}, CORE) is None
    assert location._locate(_prefix(), {**SURVEY, "32": "LINE"}, CORE) is None


@pytest.mark.parametrize("mode", ["located", "ordinary", "extra", "wrong_survey", "io_failure"])
def test_location_survives_independent_model_probe_failure(tmp_path, monkeypatch, mode):
    pytest.importorskip("ezdxf")
    from ezdxf.lldxf.const import DXFStructureError

    from cader_mcp import native_dwg as dwg

    monkeypatch.chdir(tmp_path)
    run = Path(".cader/runs/sample").resolve()
    run.mkdir(parents=True)
    src = run / "source.dwg"
    src.write_bytes(b"AC1021" + b"x" * 64)
    work = run / "dwg-read"
    target = work / "truncation.json"
    binary = _binary(_prefix())
    if mode == "extra":
        binary += b"\x02\x00partial"
    calls = []

    def simulate(console, folder, staged, lines):
        calls.append(folder)
        if folder != work:
            raise OSError("unavailable model probe")
        (folder / "database.dxf").write_bytes(binary)
        kind = "INSERT" if mode == "wrong_survey" else "LINE"
        (folder / "native.txt").write_text(f"source.dwg\n61:INSERT\n41:{kind}\nEND\n")
        if mode == "io_failure":
            target.mkdir()

    def incomplete(_):
        raise DXFStructureError("missing ENDSEC tag")

    monkeypatch.setattr(dwg, "_command", simulate)
    monkeypatch.setattr(dwg, "_database", incomplete)
    monkeypatch.setattr(dwg, "console_path", lambda: Path("unused"))
    with pytest.raises(DXFStructureError):
        dwg.extract(src, run, terminal_review=mode != "ordinary")
    assert not (work / "receipt.json").exists()
    assert not (work / "model-only/summary.json").exists()
    if mode == "ordinary":
        assert calls == [work] and not target.exists()
        return
    assert calls == [work, work / "model-only"]
    assert (work / "model-observation-failure.json").exists()
    if mode == "io_failure":
        assert target.is_dir()
        return
    report = json.loads(target.read_bytes())
    assert report["source_sha256"] == dwg.digest(src)
    assert report["incomplete_dxf_sha256"] == dwg.digest(work / "database.dxf")
    assert report["survey_sha256"] == dwg.digest(work / "native.txt")
    assert report["review_only"] and not any(
        report[k]
        for k in (
            "ok",
            "retry",
            "write_authorized",
            "complete_database",
            "engineering_verified",
            "plot_verified",
            "signoff_verified",
        )
    )
    if mode == "located":
        assert report["status"] == "located" and report["location"]["matched_before_break"] == 1
    else:
        assert report["status"] == "insufficient" and report["location"] is None
