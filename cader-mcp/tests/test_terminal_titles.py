"""Cross-file drawing IDs are observations, never revision or signoff evidence."""

import importlib
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_titles")


def drawing(number, *, scale=1, registered=True, split=False):
    d = ezdxf.new()
    m = d.modelspace()
    if registered:
        frame = d.blocks.new("FRAME")
        for a in (0, 10):
            frame.add_lwpolyline(
                [(a, a), (420 - a, a), (420 - a, 297 - a), (a, 297 - a)], close=True
            )
        m.add_blockref("FRAME", (0, 0))

    def pt(x, y):
        return ((x + 240) * scale, (y + 50) * scale)

    def word(x, y, t):
        return m.add_text(t, height=(5 if t == "图号" else 3) * scale).set_placement(pt(x, y))

    for x in (0, 21, 80, 90):
        m.add_line(pt(x, -11), pt(x, 21))
    for y in (0, 10):
        m.add_line(pt(110, y), pt(0, y))
    for y, left, right in [
        (-8, "图" if split else "图名", "日期"),
        (3, "工程项目", "图号"),
        (13, "工程名称", "代字"),
    ]:
        word(2, y, left)
        word(81, y, right)
    if split:
        word(12, -8, "名")
    word(40, -8, "私有样例")
    word(35, 3, "测试项目(P4)")
    word(92, 3, "例P4W-" + number)
    word(92, 13, "2026Z")
    return d


def files():
    return dict(
        wiring=drawing("03"),
        schedule=drawing("01"),
        layout=drawing("04", scale=100, registered=False, split=True),
    )


def review(api, docs):
    return api.project_titles(docs, api.inspect_model_sheets(docs["wiring"], 1))


def test_cross_file_number_gap_and_unregistered_scaled_sheet(api):
    result = review(api, files())
    assert result["consistent_identifiers"] and result["interior_gaps"] == 1
    assert result["files"]["layout"]["unregistered"] == 1
    for v in result["files"].values():
        (rec,) = v["records"]
        assert not rec["date_text"] and not rec["name_text"]
        assert len(rec["rules"]) == 6
    assert not result["signoff_verified"] and not result["write_authorized"]
    assert not any(t in str(result) for t in ("测试项目", "私有样例", "P4W", "2026Z"))


@pytest.mark.parametrize("mode", ["project", "code", "prefix", "qualifier", "duplicate", "name"])
def test_mixed_designations_do_not_pass(api, mode):
    docs = files()
    d = docs["layout"]

    def find(label):
        return next(e for e in d.modelspace().query("TEXT") if e.dxf.text == label)

    if mode == "project":
        find("测试项目(P4)").dxf.text = "另一个项目(P4)"
    elif mode == "code":
        find("例P4W-04").dxf.text = "例P3W-04"
    elif mode == "prefix":
        find("例P4W-04").dxf.text = "例P4S-04"
    elif mode == "qualifier":
        find("2026Z").dxf.text = "2025Z"
    elif mode == "name":
        for role, t in [("schedule", "甲"), ("wiring", "乙")]:
            docs[role].modelspace().add_text(t, height=2).set_placement((280, 64))
    else:
        find("例P4W-04").dxf.text = "例P4W-001"
    r = review(api, docs)
    assert not r["consistent_identifiers"]
    assert r["duplicate_numbers"] == int(mode == "duplicate")


@pytest.mark.parametrize(
    "mode", ["duplicate", "rotate", "hidden", "wall", "separator", "insert", "mtext", "owner"]
)
def test_incomplete_or_ambiguous_grid_vetoes_identity(api, mode):
    docs = files()
    d = docs["wiring"]
    m = d.modelspace()
    code = next(e for e in m.query("TEXT") if e.dxf.text == "例P4W-03")
    if mode == "duplicate":
        m.add_text("例P4W-03", height=3).set_placement((332, 53))
    elif mode == "rotate":
        code.dxf.rotation = 90
    elif mode == "hidden":
        code.dxf.invisible = 1
    elif mode == "wall":
        m.query("LINE")[2].translate(0.1, 0, 0)
    elif mode == "separator":
        m.add_line((240, 50), (350, 50))
    elif mode == "insert":
        d.blocks.new("NOTE").add_circle((0, 0), 1)
        m.add_blockref("NOTE", (332, 53))
    elif mode == "mtext":
        m.add_mtext("extra").set_location((333, 53))
    layout = api.inspect_model_sheets(d, 1)
    if mode == "owner":
        layout["owners"][code.dxf.handle] = "other"
    result = api.project_titles(docs, layout)
    assert not result["consistent_identifiers"]
    assert len(result["files"]["wiring"]["rejected"]) == 1


def test_identical_handles_do_not_hide_changed_title_and_uncovered_sheet(api):
    a, b = drawing("02"), drawing("02")

    def compare():
        return api.compare_titles([a, b], [api.inspect_model_sheets(d, 1) for d in (a, b)])

    r = compare()
    assert r["same_fields"] and r["complete_coverage"] and not r["signoff_verified"]
    name = next(e for e in b.modelspace().query("TEXT") if e.dxf.text == "私有样例")
    name.dxf.text = "内容变化"
    assert not compare()["same_fields"]
    name.dxf.text = "私有样例"
    for d in (a, b):
        d.modelspace().add_blockref("FRAME", (550, 0))
    r = compare()
    assert r["same_fields"] and not r["complete_coverage"]
    assert all(len(v["untitled"]) == 1 for v in r["views"])
