"""Synthetic no-fix audit logs. No native dispatch or drawing required."""

import pytest

from cader_mcp import native_block_graph as graph
from cader_mcp import native_entity_identity as identity
from cader_mcp import native_identity_check as check

MODES = ["source.dwg:0:4", "source.dwg:0:4", "END"]
FOCUS = {"insert": "A1"}
HIT = "AcDbBlockReference(A1)\n BTR Id invalid"
COUNT = "共发现 2 个错误，已修复 0 个"
ERASED = "已删除 0 个对象"
BARE = f"_.AUDIT\n_No\n{HIT}\n{COUNT}\n{ERASED}\n_.QUIT"
STATUS = "AcDbBlockReference(A1)   未修复。"
ECHO = f"""命令: (ni-mode)
"source.dwg:0:4"

命令: _.AUDIT

是否更正检测到的任何错误？[是(Y)/否(N)] <N>: _No
第 1 阶段图元核查
阶段 1 已核查 100    个对象AcDbHatch(B1)   显示了 0 条直线
AcDbHatch(B1)   未修复。
第 2 阶段图元核查
AcDbBlockReference(a2)   BTR Id invalid
AcDbBlockReference(a2)   未修复。
AcDbHatch(B1)   显示了 0 条直线
AcDbHatch(B1)   未修复。
AcDbBlockReference(A1)   BTR Id invalid
{STATUS}

共发现 4 个错误，已修复 0 个

{ERASED}

命令: (progn (ni-mode) (write-line "END" nia) (close nia) (princ))

命令: _.QUIT
_Y
"""


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
@pytest.mark.parametrize("block", [False, True])
def test_pair_status_and_count_diagnostics_without_using_hatches_as_references(eol, block):
    console = ECHO.replace("\n", eol)
    focus = FOCUS.copy()
    if block:
        focus["block"] = "33"
        console = console.replace("ni-mode", "cb-mode").replace("nia", "cba")
    assert graph._audit(MODES, console, focus) == {
        "dbmod": [0, 0],
        "errors": 4,
        "erased": 0,
        "repaired": 0,
        "invalid_block_references": ["A1", "A2"],
    }


@pytest.mark.parametrize(
    "console",
    [
        BARE.replace("_.QUIT", "").replace("_No", "_No\n_.QUIT"),
        BARE.replace("_No", "") + "\n_No",
        BARE.replace("_No", "").replace(COUNT, "_No\n" + COUNT),
        BARE.replace("_No", "_None"),
        BARE.replace("_No", "_No\n_No"),
        BARE.replace("_.AUDIT", "_.AUDITother"),
        BARE.replace("_.QUIT", "_.QUITother"),
        BARE + "\n_.QUIT",
        BARE + "\n_Yes",
        BARE.replace(HIT, "").replace(ERASED, ERASED + "\n" + HIT),
        BARE.replace(HIT, "") + "\n" + HIT,
        HIT + "\n" + BARE,
        BARE.replace(HIT, "noncommand" + HIT),
        BARE.replace("Id invalid", "Id invalidated"),
        BARE.replace(COUNT, "AcDbBlockReference(x) BTR Id invalid\n" + COUNT),
        BARE.replace(COUNT, "AcDbHatch(a1) 显示了 0 条直线\n" + COUNT),
        BARE.replace(HIT, HIT + "\nAcDbBlockReference(B) 未修复。"),
        BARE.replace(ERASED, "") + "\n" + ERASED,
        BARE.replace(COUNT + "\n" + ERASED, ERASED + "\n" + COUNT),
    ],
)
def test_substrings_and_reordered_lines_do_not_confirm_a_reference(console):
    with pytest.raises(ValueError):
        graph._audit(MODES, console, FOCUS)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("(ni-mode)", "(cb-mode)"),
        ("source.dwg:0:4", "source.dwg:1:4"),
        ("命令: _.AUDIT", "_.AUDIT"),
        ("命令: _.QUIT", "_.QUIT"),
        ("(close nia)", "(close cba)"),
        ("<N>: _No", "<N>: _No\n命令: _.LIST"),
        ("<N>: _No", "<N>: _None"),
        ("A1)   BTR Id invalid", "A1)   BTR Id invalidated"),
        ("AcDbBlockReference(A1)", "echo AcDbBlockReference(A1)"),
        (STATUS, ""),
        (STATUS, "\n" + STATUS),
        (STATUS, STATUS + "\n" + STATUS),
        (STATUS, "AcDbBlockReference(A2)   未修复。"),
        (STATUS, "AcDbHatch(A1)   未修复。"),
        (STATUS, "AcDbBlockReference(A1)   已修复。"),
        ("AcDbHatch(B1)   未修复。", ""),
        ("共发现 4 个", "共发现 3 个"),
        ("共发现 4 个", "共发现 5 个"),
    ],
)
def test_echo_requires_matching_mode_answer_type_handle_status_and_total(before, after):
    changed = ECHO.replace(before, after, 1)
    assert changed != ECHO
    with pytest.raises(ValueError):
        graph._audit(MODES, changed, FOCUS)


def test_same_id_different_class_prevents_second_probe_eligibility(tmp_path):
    (tmp_path / "identity-audit.txt").write_bytes("\n".join(MODES).encode("ascii"))
    location = dict(
        section="ENTITIES", owner_kind="model_space", entity="INSERT", interrupted_in_survey=False
    )
    pair = dict(one_to_one=True, tail_position_verified=True, paired=2)
    for text, expected in [(ECHO, True), (ECHO.replace("Hatch(B1)", "Hatch(A1)"), False)]:
        (tmp_path / "console.log").write_bytes(text.encode("utf-16le"))
        audit = identity._audit(tmp_path, FOCUS, {})
        assert "invalid_block_references" not in audit
        assert check._eligible(location, {"identity": pair, "audit": audit}) is expected
        if not expected:
            assert audit == {"status": "unconfirmed"}
