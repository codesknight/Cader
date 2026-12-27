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


def directory():
    doc = ezdxf.new()
    m = doc.modelspace()

    def label(x, y, s):
        return m.add_text(s, height=1).set_placement((x, y))

    for x, s in [(1, "序号"), (8, "图纸名称"), (27, "图号"), (47, "张数")]:
        label(x, 4, s)
    for x in [4, 25, 35, 40, 45, 50]:
        m.add_line((x, 6), (x, -10))
    rows = []
    for j in range(6):
        y = 1 - 2 * j
        m.add_line((0, y - 1), (60, y - 1))
        row = [label(1, y, str(j + 1))]
        if j < 5:
            row += [
                label(6, y, "私有样例" if j else "图纸目录"),
                label(26, y, "例P4W-" + (f"{j:02}" if j else "M")),
                label(47, y, "2" if j == 3 else "1"),
            ]
        rows.append(row)
    return doc, rows


def indexed_files():
    docs = files()
    d = docs["wiring"]
    m = d.modelspace()
    # One additional top-row sheet before the lower sheet's sole title.
    m.add_blockref("FRAME", (0, 320))
    m.add_circle((20, 340), 3)
    docs["catalog"], rows = directory()
    return docs, rows


def test_directory_groups_are_candidates_not_new_title_blocks(api):
    docs, _ = indexed_files()
    m = docs["catalog"].modelspace()
    m.add_line((60, -4), (0, -4))
    report = review(api, docs)
    cat = report["catalog"]
    assert cat["listed"] == 4 and cat["titles_match"]
    assert len(cat["evidence"]["separators"][2]) == 2
    wiring = cat["files"]["wiring"]
    (group,) = wiring["groups"]
    assert group["cross_row"] and len(group["sheets"]) == 2
    assert group["title_sheet"] == group["sheets"][-1]
    assert group["directory"] == wiring["checks"][0]["directory"]
    assert report["files"]["wiring"]["untitled"] == group["sheets"][:1]
    assert cat["files"]["layout"]["groups"] == []
    assert (
        cat["candidate_groups_only"] and not cat["signoff_verified"] and not cat["write_authorized"]
    )
    assert "私有样例" not in str(report) and "例P4W" not in str(report)


@pytest.mark.parametrize(
    "change",
    [
        "self",
        "ordinal",
        "gap",
        "prefix",
        "zero",
        "extra",
        "blank",
        "hidden",
        "angle",
        "cross_cell",
        "header",
        "wall",
        "separator",
        "different_length",
        "mtext",
        "partial",
    ],
)
def test_malformed_directory_does_not_claim_sheet_groups(api, change):
    docs, rows = indexed_files()
    m = docs["catalog"].modelspace()
    if change == "self":
        rows[0][1].dxf.text = "其他目录"
    elif change == "ordinal":
        rows[3][0].dxf.text = "5"
    elif change == "gap":
        rows[2][2].dxf.text = "例P4W-01"
    elif change == "prefix":
        rows[2][2].dxf.text = "例P5W-02"
    elif change == "zero":
        rows[1][3].dxf.text = "0"
    elif change == "extra":
        m.add_entity(rows[2][1].copy())
    elif change == "blank":
        for e in rows[2][1:]:
            e.dxf.invisible = 1
    elif change == "hidden":
        rows[1][2].dxf.invisible = 1
    elif change == "angle":
        rows[1][1].dxf.rotation = 90
    elif change == "cross_cell":
        rows[3][3].translate(-2, 0, 0)
    elif change == "header":
        m.query("TEXT")[0].dxf.invisible = 1
    elif change == "wall":
        m.query("LINE")[1].dxf.invisible = 1
    elif change == "separator":
        m.query("LINE")[-1].dxf.invisible = 1
    elif change == "different_length":
        m.add_line((0, -4), (62, -4))
    elif change == "mtext":
        m.add_mtext("x").set_location((47, -5))
    else:
        m.add_text("extra", height=1).set_placement((47, -9))
    r = review(api, docs)
    assert r["consistent_identifiers"]
    assert not r["catalog"]["recognized"] and not r["catalog"]["files"]


@pytest.mark.parametrize("change", ["title", "count", "stagger", "empty", "trailing"])
def test_matching_drawing_id_alone_cannot_group_pages(api, change):
    docs, rows = indexed_files()
    m = docs["wiring"].modelspace()
    if change == "title":
        rows[3][1].dxf.text = "另一张图"
    elif change == "count":
        rows[3][3].dxf.text = "1"
    elif change == "stagger":
        m.query("INSERT")[-1].translate(-450, -300, 0)
        m.query("CIRCLE")[0].translate(-450, -300, 0)
    elif change == "empty":
        m.query("CIRCLE")[0].dxf.invisible = 1
    else:
        m.add_blockref("FRAME", (450, 0))
        m.add_circle((480, 60), 3)
    result = review(api, docs)["catalog"]
    assert result["recognized"] and result["titles_match"] == (change != "title")
    assert not result["files"]["wiring"]["groups"]


def test_optional_catalog_is_a_separate_pinned_input(api, tmp_path):
    from hashlib import sha256

    project = importlib.import_module("terminal_project")
    docs, _ = indexed_files()
    paths = {k: tmp_path / (k + ".dxf") for k in docs}
    for k, d in docs.items():
        d.saveas(paths[k])
    ids = {k: sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}
    with pytest.raises(ValueError, match="count"):
        project.reconstruct(paths, ids)
    result = project.reconstruct(paths, ids, expected_model_sheets=2)
    assert result["title_review"]["catalog"]["titles_match"]
    assert result["sources"] == ids and not result["write_authorized"]
    with pytest.raises(ValueError, match="distinct"):
        project.reconstruct(paths, dict(ids, catalog=ids["layout"]), expected_model_sheets=2)
    with pytest.raises(ValueError, match="digest"):
        project.reconstruct(paths, dict(ids, catalog="0" * 64), expected_model_sheets=2)


@pytest.mark.parametrize(
    "mode",
    [
        "ok",
        "missing",
        "mixed",
        "wrong_tag",
        "different_port",
        "stale",
        "owner",
        "same_sheet",
        "no_groups",
    ],
)
def test_catalog_positions_require_each_page_owner(api, mode):
    from terminal_catalog import _locations

    files = {
        "schedule": dict(groups=[dict(sheets=["a"], title_sheet="a")]),
        "wiring": dict(
            groups=[dict(sheets=["b", "c"], title_sheet="c"), dict(sheets=["d"], title_sheet="d")]
        ),
    }
    # Handles can repeat across files. A sheet always belongs to one role.
    layouts = {
        "schedule": dict(owners={"1": "a", "2": "a", "3": "a"}),
        "wiring": dict(owners={**dict.fromkeys("12345678", "b"), **dict.fromkeys("9AB", "d")}),
    }
    evidence = dict(schedule=dict(code=["1"], start=["2"], end=["3"]), wiring=["1", "2"])
    pin = dict(local=["X", "1"], evidence=list("7389AB"))
    port = dict(local=["X", "1"], path=list("34561"), pin=pin)
    cable = dict(evidence=evidence, terminals=[port])
    if mode == "missing":
        layouts["schedule"]["owners"].pop("1")
    elif mode == "mixed":
        layouts["wiring"]["owners"]["4"] = "c"
    elif mode == "wrong_tag":
        port["path"][-1] = "2"
    elif mode == "different_port":
        pin["local"][1] = "2"
    elif mode == "stale":
        pin["evidence"][1] = "5"
    elif mode == "owner":
        layouts["wiring"]["owners"]["9"] = "c"
    elif mode == "same_sheet":
        layouts["wiring"]["owners"].update(dict.fromkeys("9AB", "b"))
    elif mode == "no_groups":
        files["wiring"]["groups"] = []
    rows = _locations(files, layouts, [cable])
    if mode in ("missing", "no_groups"):
        assert not rows
        return
    (row,) = rows
    assert row["schedule"] == dict(sheet="a", title_sheet="a")
    assert row["wiring"] == dict(sheet="b", title_sheet="c")
    if mode in ("mixed", "wrong_tag"):
        assert not row["positions"]
    else:
        (position,) = row["positions"]
        assert position["terminal"] == 0
        assert position["pin"] == (dict(sheet="d", title_sheet="d") if mode == "ok" else None)


@pytest.mark.parametrize("mode", ["ok", "swapped", "gap", "wall_cut"])
def test_catalog_page_order_and_last_slot_boundary(api, mode):
    from terminal_catalog import _groups, _index

    if mode == "wall_cut":
        d, _ = directory()
        d.modelspace().query("LINE")[0].dxf.start = (4, -8, 0)
        assert _index(d) is None
        return
    layout = dict(
        issues={},
        frames={
            "b": dict(outer=(440, 0, 860, 297), entities=2),
            "a": dict(outer=(0, 0, 420, 297), entities=2),
        },
    )
    numbers = {"ok": (1, 2), "swapped": (2, 1), "gap": (1, 3)}[mode]
    anchors = {k: (n, dict(count=1, handles=[k])) for k, n in zip("ab", numbers, strict=True)}
    assert bool(_groups(layout, anchors)) == (mode == "ok")
