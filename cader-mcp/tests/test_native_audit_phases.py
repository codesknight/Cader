"""Paired console replay only. Synthetic v7/v8 audit bodies need no CAD or DXF reader."""

import json
from uuid import UUID

import pytest
from test_native_reverse_refs import study

TAIL = [
    "(ni-mode)",
    "_.AUDIT",
    "_No",
    '(progn (ni-mode) (write-line "END" nia) (close nia) (princ))',
    "_.QUIT",
    "_Y",
]
HATCHES = ["F1", "F2", "F3", "F4", "F5", "F6", "F7"]
INVALID = ["A1", "A2", "A3", "A4", "A5"]
ORDER = HATCHES[:4] + INVALID[:2] + ["F5"] + INVALID[2:] + HATCHES[5:]
MODE = b"source.dwg:0:4\r\n" * 2 + b"END\r\n"


def _phase(step, order):
    lines = [f"第 {step} 阶段图元核查"]
    for h in order:
        kind = "AcDbHatch" if h in HATCHES else "AcDbBlockReference"
        problem = "BTR Id invalid"
        if h in HATCHES:
            problem = "无闭合的图案填充边界环" if h not in HATCHES[-2:] else "显示了 0 条直线"
        prefix = f"阶段 {step} 已核查 1100    个对象" if h == "F6" else ""
        lines.extend([prefix + f"{kind}({h})   {problem}", f"{kind}({h})   未修复。"])
    return [*lines, f"阶段 {step} 已核查 5200    个对象"]


def _console(script, order=ORDER):
    text = [
        "命令: 输入 BACKSPACE 以终止脚本。",
        *["命令: " + line for line in script[:-5]],
        '"source.dwg:0:4"',
        "",
        "命令: _.AUDIT",
        "",
        "是否更正检测到的任何错误？[是(Y)/否(N)] <N>: _No",
        "CoreHeartBeat",
        "核查表头",
        "核查表",
        *_phase(1, [h for h in order if h in HATCHES]),
        *_phase(2, order),
        "核查块",
        " 已核查 51      个块",
        "正在核查 AcDsRecords",
        "共发现 19 个错误，已修复 0 个",
        "已删除 0 个对象",
        "命令: " + script[-3],
        "命令: _.QUIT",
        "_Y",
        "是否确实要放弃对图形所做的全部修改？? <N> _Y",
        "LogFilePath has been restored to ''.",
        "",
    ]
    return "\r\n".join(text)


def _fixture(tmp_path, monkeypatch, order=ORDER):
    monkeypatch.setattr(study, "ROOT", tmp_path)
    run = f"engineering-{UUID(int=31)}"
    work = tmp_path / run / "dwg-read"
    for stage in ("model-only", "identity-check"):
        (work / stage).mkdir(parents=True)
    ev = study.Evidence(run)
    # The E ordinals include excluded positions. Neither list is a source
    # for recovering the identity of a nil read from its neighbours.
    positions = {h: (ORDER[::-1].index(h), 2 * ORDER.index(h)) for h in INVALID}
    observations = ["source.dwg"]
    for tag, seq in (("S", ORDER[::-1]), ("E", ORDER)):
        for h in seq:
            if h in INVALID:
                i = positions[h][int(tag == "E")]
                observations.append(f"U:{tag}:{i}:ENTGET_NIL")
            else:
                observations.append(f"{tag}:{h}:OTHER" + (":0" if tag == "E" else ""))
    observations.append("END")
    for folder in (ev.first, ev.second):
        commands = [f'(open "secret/{folder.name}")', *TAIL]
        (folder / "job.scr").write_bytes(("\r\n".join(commands) + "\r\n").encode())
        (folder / "console.log").write_bytes(_console(commands, order).encode("utf-16le"))
        (folder / "identity-audit.txt").write_bytes(MODE)
        (folder / "observations.txt").write_bytes(("\r\n".join(observations) + "\r\n").encode())
    return {
        "evidence": ev,
        "summary": {
            "audited_references": 5,
            "audited_without_reverse_link": 5,
            "block_records": 53,
            "native_reverse_controls": {
                "unmatched_audit_tokens": 5,
                "record_classes": 51,
                "other_types": {"hatch_in_both_audits": 7},
            },
        },
        "tail": INVALID[0],
        "ids": set(INVALID),
        "audit_slots": positions,
        "roles": {"model": dict.fromkeys(HATCHES, "HATCH")},
    }


def test_paired_summary_cli_is_explicit_aggregate_only_and_failed(tmp_path, monkeypatch, capsys):
    case = _fixture(tmp_path, monkeypatch)
    calls = []

    def replay(run, **options):
        calls.append((run, options))
        return case

    monkeypatch.setattr(study, "_study", replay)
    for args in [[], ["first", "second"], ["--other-types", "first"]]:
        assert study.main(["--audit-phases", *args]) == 1
        assert json.loads(capsys.readouterr().out) == {"status": "unverified"}
    name = case["evidence"].run.name
    assert study.main(["--audit-phases", name]) == 0
    assert calls == [(name, {"role_changes": True})]
    raw = capsys.readouterr().out
    assert all(value not in raw for value in (name, "secret", *HATCHES, *INVALID))
    result = json.loads(raw)
    assert result["schema"] == "cader.native-audit-phases.v1"
    assert result["audits"] == 2
    assert result["per_audit"] == {
        "first_phase": {"open_loop": 5, "zero_displayed_lines": 2, "invalid_references": 0},
        "second_phase": {"open_loop": 5, "zero_displayed_lines": 2, "invalid_references": 5},
        "distinct_hatches": 7,
        "distinct_objects": 12,
        "diagnostics": 19,
        "matched_unrepaired_statuses": 19,
        "repaired": 0,
        "erased": 0,
        "checked_blocks": 51,
    }
    assert result["same_ordered_diagnostics"]
    assert result["audited_subset_matches_traversal_and_reversed_selection"]
    assert result["nonlayout_record_count_matches"]
    assert result["review_only"] is True
    for key in (
        "source_btr_state_verified",
        "target_block_verified",
        "source_field_loss_verified",
        "complete_database",
        "engineering_verified",
        "write_authorized",
        "ok",
        "retry",
    ):
        assert result[key] is False


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("AcDbBlockReference(A1)   未修复。", "AcDbBlockReference(A2)   未修复。"),
        ("AcDbBlockReference(A1)   未修复。", ""),
        ("AcDbBlockReference(A1)   未修复。", "AcDbBlockReference(A1)   已修复。"),
        ("AcDbBlockReference(A1)   未修复。", "\r\nAcDbBlockReference(A1)   未修复。"),
        ("AcDbBlockReference(A1)   未修复。", "AcDbHatch(A1)   未修复。"),
        ("AcDbHatch(F2)   未修复。", "AcDbHatch(F2)   未修复。\r\nAcDbHatch(F2)   未修复。"),
        ("AcDbBlockReference(A1)   BTR", "echo AcDbBlockReference(A1)   BTR"),
        ("BTR Id invalid", "BTR Id invalid EXTRA"),
        ("BTR Id invalid", "BTR Id valid"),
        ("无闭合的图案填充边界环", "显示了 0 条直线"),
        ("显示了 0 条直线", "显示了 1 条直线"),
        ("第 2 阶段图元核查", "第 1 阶段图元核查"),
        ("阶段 1 已核查 1100    个对象", ""),
        ("阶段 2 已核查 1100", "阶段 2 已核查 1200"),
        ("阶段 1 已核查 5200", "阶段 1 已核查 600"),
        ("阶段 1 已核查 5200", "阶段 2 已核查 5200"),
        ("已核查 51      个块", "已核查 51      个块 EXTRA"),
        ("核查表头", "核查表"),
        ("共发现 19 个错误", "共发现 20 个错误"),
        ("已修复 0 个", "已修复 1 个"),
        ("已删除 0 个对象", "已删除 1 个对象"),
        ("AcDsRecords", "AcDsRecords\r\ninjected"),
        ("<N>: _No", "<N>: _Yes"),
        ("命令: _.AUDIT", "命令: _.AUDIT\r\n命令: _.AUDIT"),
        ("命令: _.QUIT", "命令: _.SAVE\r\n命令: _.QUIT"),
        ("命令: (ni-mode)", "命令: (wrong-mode)"),
        ('"source.dwg:0:4"', '"source.dwg:1:4"'),
        ("CoreHeartBeat", "CoreHeartBeat\r\nAcDbHatch(F1)   未修复。"),
        ("<N> _Y", "<N> _N"),
        ("LogFilePath has been restored to ''.", ""),
        ("secret", "wrong-run"),
        ("\r\n", "\n"),
    ],
)
def test_disallow_incomplete_or_contradictory_transcripts(before, after):
    cmd = ['(open "secret")', *TAIL]
    raw = _console(cmd)
    changed = raw.replace(before, after, 1)
    assert changed != raw
    with pytest.raises(ValueError):
        study._audit_transcript(changed.encode("utf-16le"), cmd)


@pytest.mark.parametrize(
    "change",
    [
        "status_order",
        "duplicate_id",
        "hatch_order",
        "two_wrong_hatches",
        "two_wrong_references",
        "append_after_quit",
        "before_command",
        "cut_utf16",
        "skip_terminal_newline",
        "bad_job_tail",
    ],
)
def test_ambiguous_phase_boundaries_and_order(tmp_path, monkeypatch, change):
    order = ORDER.copy()
    if change in ("two_wrong_hatches", "two_wrong_references", "duplicate_id"):
        if change == "two_wrong_hatches":
            order[:2] = order[1::-1]
        elif change == "two_wrong_references":
            order[5], order[7] = order[7], order[5]
        else:
            order[2] = order[1]
        case = _fixture(tmp_path, monkeypatch, order)
        with pytest.raises(ValueError):
            study._audit_summary(case)
        return
    cmd = ["(setup)", *TAIL]
    raw = _console(cmd)
    if change == "status_order":
        rows = raw.split("\r\n")
        k = rows.index("AcDbHatch(F3)   未修复。")
        rows[k], rows[k + 1] = rows[k + 1], rows[k]
        raw = "\r\n".join(rows)
    elif change == "hatch_order":
        raw = raw.replace("AcDbHatch(F1)", "AcDbHatch(FF)", 2)
    elif change == "append_after_quit":
        raw += "AcDbBlockReference(A1)   未修复。\r\n"
    elif change == "before_command":
        raw = "AcDbBlockReference(A1)   BTR Id invalid\r\n" + raw
    elif change == "skip_terminal_newline":
        raw = raw.rstrip()
    elif change == "bad_job_tail":
        cmd[-4] = "_Yes"
    data = raw.encode("utf-16le")
    with pytest.raises(ValueError):
        study._audit_transcript(data[:-1] if change == "cut_utf16" else data, cmd)


@pytest.mark.parametrize(
    "change",
    [
        "progress_differs",
        "foreign_console",
        "stale_digest",
        "block_count",
        "layout_count",
        "wrong_record_count",
        "other_type",
        "wrong_hatch_count",
        "audit_mode",
        "second_stage_missing",
        "unreadable_identity",
        "slot_swap",
        "slot_missing",
        "duplicate_slot",
        "wrong_tail",
        "unknown_role",
        "not_all_unlinked",
        "wrong_s_order",
        "wrong_e_order",
        "unexpected_slot",
        "artifact_appeared",
    ],
)
def test_inconsistent_inputs_are_never_released(tmp_path, monkeypatch, capsys, change):
    case = _fixture(tmp_path, monkeypatch)
    ev = case["evidence"]
    console = ev.second / "console.log"
    observations = ev.second / "observations.txt"
    controls = case["summary"]["native_reverse_controls"]
    if change == "progress_differs":
        console.write_bytes(
            console.read_bytes().decode("utf-16le").replace("5200", "5100").encode("utf-16le")
        )
    elif change == "foreign_console":
        console.write_bytes((ev.first / "console.log").read_bytes())
    elif change == "stale_digest":
        ev.bind(console)
        console.write_bytes(
            console.read_bytes().replace(b"5\x002\x000\x000\x00", b"5\x001\x000\x000\x00")
        )
    elif change == "block_count":
        console.write_bytes(
            console.read_bytes()
            .decode("utf-16le")
            .replace("已核查 51", "已核查 52")
            .encode("utf-16le")
        )
    elif change == "layout_count":
        case["summary"]["block_records"] = 51
    elif change == "wrong_record_count":
        controls["record_classes"] = 52
    elif change == "wrong_hatch_count":
        controls["other_types"]["hatch_in_both_audits"] = 6
    elif change == "other_type":
        case["roles"]["model"]["F1"] = "ACAD_TABLE"
    elif change == "unknown_role":
        case["roles"]["model"].pop("F1")
    elif change == "audit_mode":
        (ev.first / "identity-audit.txt").write_bytes(MODE.replace(b"0:4", b"1:4", 1))
    elif change == "second_stage_missing":
        console.unlink()
    elif change == "unreadable_identity":
        case["ids"].remove("A3")
    elif change == "slot_swap":
        pair = case["audit_slots"]
        pair["A2"], pair["A3"] = pair["A3"], pair["A2"]
    elif change == "slot_missing":
        case["audit_slots"].pop("A4")
    elif change == "duplicate_slot":
        case["audit_slots"]["A4"] = case["audit_slots"]["A3"]
    elif change == "wrong_tail":
        case["tail"] = "A2"
    elif change == "not_all_unlinked":
        case["summary"]["audited_without_reverse_link"] = 4
    elif change == "wrong_s_order":
        observations.write_bytes(observations.read_bytes().replace(b"S:F1:", b"S:F2:"))
    elif change == "wrong_e_order":
        observations.write_bytes(observations.read_bytes().replace(b"E:F1:", b"E:F2:"))
    elif change == "unexpected_slot":
        observations.write_bytes(
            observations.read_bytes().replace(b"E:F1:OTHER:0", b"U:E:0:ENTGET_NIL")
        )
    elif change == "artifact_appeared":
        (ev.run / "manifest.json").write_text("{}")
    monkeypatch.setattr(study, "_study", lambda run, **options: case)
    assert study.main(["--audit-phases", ev.run.name]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "unverified"}
