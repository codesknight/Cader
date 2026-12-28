"""Private-project evidence paths exercised on invented geometry only."""

import importlib
from pathlib import Path

import pytest

from cader_mcp.terminal_review import review

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_details"), importlib.import_module("terminal_joint")


def test_schedule_with_same_baseline_in_neighbor_table(api):
    details, _ = api
    doc = ezdxf.new()
    m = doc.modelspace()
    for x in range(0, 21, 5):
        wall = m.add_line((x, 0), (x, -6))
    for y in range(0, -7, -2):
        m.add_line((20, y), (0, y))
        m.add_line((22, y), (40, y))

    def cell(i, j, label):
        return m.add_text(label, dxfattribs=dict(insert=(5 * i + 0.5, -1 - 2 * j), height=1))

    for i, name in enumerate(("外接", "线号", "端子号", "内接")):
        cell(i, 0, name)
    for i in (1, 2):
        cell(1, i, f"0{i}")
        t = cell(2, i, str(i))

    def tables():
        return details.inspect_details(doc)["tables"]

    assert [r["wire_label"] for r in tables()[0]["rows"]] == ["01", "02"]
    report = review(doc, "a" * 64, "b" * 64)
    assert report["summary"]["schedule_entries"] == 2
    assert report["tables"] == tables() and not report["candidates"]
    t.dxf.text = "1"
    assert not tables()
    (question,) = review(doc, "a" * 64, "b" * 64)["unresolved"]
    assert question["reason"] == "missing_or_ambiguous_detail"
    t.dxf.text = "2"
    duplicate = cell(1, 1, "01")
    assert not tables()
    duplicate.dxf.invisible = 1
    assert tables()
    wall.dxf.invisible = 1
    assert not tables()


def test_ground_bar_requires_unique_leader_and_frame(api):
    details, _ = api
    doc = ezdxf.new()
    m = doc.modelspace()
    z = -1e-14
    m.add_text("接地端子", dxfattribs=dict(insert=(0, 0, z), height=1, rotation=0.8))
    m.add_line((0, -0.5, z), (4, -0.5, z))
    leader = m.add_line((4, -0.5, z), (6, 4.5, z))
    for x in (3, 6, 9):
        m.add_circle((x, 5, z), 0.5)
    for a, b in [((1, 4), (1, 6)), ((1, 4), (11, 4)), ((11, 4), (11, 6)), ((1, 6), (11, 6))]:
        m.add_line((*a, z), (*b, z))

    def bars():
        return details.inspect_details(doc)["ground_bars"]

    assert len(bars()[0]["holes"]) == 3
    report = review(doc, "a" * 64, "b" * 64)
    assert report["summary"]["ground_bars"] == 1
    assert report["summary"]["contacts"] == 0 and not report["annotation_paths"]
    assert report["ground_bars"] == bars() and not report["candidates"]
    leader.dxf.end = (6, 4.5, 0.01)
    assert not bars()
    leader.dxf.end = (6, 4.5, z)
    m.add_circle((6, 5, z), 0.5)
    assert not bars()


def test_project_bridge_rejects_extra_contact_and_split_sheet(api):
    _, joint = api
    doc = ezdxf.new()
    m = doc.modelspace()
    report = dict(ports=[], edges=[])
    owners = {}
    for i, x in enumerate([0, 12]):
        h = m.add_circle((x, 0), 1).dxf.handle
        owners[h] = "sheet"
        report["ports"].append(
            dict(strip="X1", terminal=str(i), issues=[], marker=dict(x=x, y=0, r=1, handle=h))
        )
    chord = m.add_line((1, 0), (11, 0)).dxf.handle
    owners[chord] = "other"

    def check():
        return joint._project_bridge(report, doc, owners, chord)

    with pytest.raises(ValueError, match="common frame"):
        check()
    owners[chord] = "sheet"
    assert check() == [("X1", "0"), ("X1", "1")]
    m.add_circle((5, 0), 1)
    with pytest.raises(ValueError, match="obstructed"):
        check()


def test_project_swap_requires_two_remote_pages(api):
    _, joint = api
    doc = ezdxf.new()
    before = dict(ports=[], edges=[])
    after = dict(edges=[])
    owners = {}
    for i in (1, 2):
        text = doc.modelspace().add_text(f"K-{3 - i}-A1")
        h = text.dxf.handle
        before["ports"].append(
            dict(strip="X1", terminal=str(i), reference_handles=[h], reference=f"K-{i}-A1")
        )
        for state, j in ((before, i), (after, 3 - i)):
            source = [h] * 3
            remote = [f"pin{j}"] * 3
            owners[h] = "panel"
            owners[remote[0]] = f"remote{j}"
            state["edges"].append(
                dict(local=["X1", str(i)], remote=[f"K-{j}", "A1"], evidence=source + remote)
            )

    def check():
        return joint._project_swap(before, after, dict(owners=owners), doc)

    assert [op["text"] for op in check()] == ["K-1-A1", "K-2-A1"]
    owners["pin2"] = "remote1"
    with pytest.raises(ValueError, match="swap"):
        check()
