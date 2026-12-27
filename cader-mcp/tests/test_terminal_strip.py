"""Anonymous template fixtures. No real drawing, signoff, model or CAD required."""

import json
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def tools(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    import terminal_jumper
    import terminal_strip

    return terminal_strip, terminal_jumper


def drawing():
    doc = ezdxf.new()
    m = doc.modelspace()
    for x in range(0, 29, 7):
        m.add_line((x, 0), (x, 56))
    m.add_line((7, 0), (7, 56))
    for y in (20, 28, 36):
        m.add_line((0, y), (28, y))

    def text(t, x, y, angle=90):
        m.add_text(t, dxfattribs={"insert": (x, y), "height": 2, "rotation": angle})

    text("X1", -3, 24)
    text("D-1", 0, 80, 0)
    for i in range(4):
        x = 7 * i + 3
        text(str(i + 1), x, 30)
        m.add_circle((x, 24), 0.7)
        if i < 2:
            text(f"D-1-A{i}", x, 1)
            text(f"A{i}", 20 + 10 * i, 83)
            m.add_circle((15 + 10 * i, 84), 2.5)
    text("D-1-A0", 3, 1)
    m.add_line((3.7, 24), (9.3, 24))
    m.add_line((16.3, 24), (10.7, 24))
    return doc


def test_readonly_reconstruction_and_conflicts(tools, tmp_path):
    ts, j = tools
    doc = drawing()
    path = tmp_path / "input.dxf"
    out = tmp_path / "out.json"
    doc.saveas(path)
    original = path.read_bytes()
    ts.main(path, out)
    r = json.loads(out.read_bytes())
    assert len(r["ports"]) == 4 and len(r["edges"]) == 2
    assert len(r["nets"]) == 1 and len(r["nets"][0]) == 5
    assert not r["signoff_verified"] and not r["write_authorized"]
    with pytest.raises(FileExistsError):
        ts.main(path, out)
    assert path.read_bytes() == original
    doc.modelspace().add_text("D-1-A1", dxfattribs={"insert": (3, 1), "rotation": 90})
    assert len(ts.reconstruct(doc)["edges"]) == 1
    doc.modelspace().add_circle((25, 84), 2.5)
    assert not ts.reconstruct(doc)["edges"]


def test_mixed_without_locations(tools):
    ts, j = tools
    doc = drawing()
    declarations = [h["pair"] for h in ts.analyze(doc)["hits"]]
    m = doc.modelspace()
    a, b = list(m.query("LINE"))[-2:]
    a.dxf.end = (9.1, 24)
    b.dxf.start = (23.3, 24)
    m.add_line((17.7, 24), (23.3, 24))
    d = ts.analyze(doc, declarations)["diagnosis"]
    assert len(d["missing"]) == len(d["unexpected"]) == 2
    assert not d["bridges"] and not d["edits"]
    assert len(d["open_candidates"]) == 1
    assert len(d["miswire_candidates"]) == 1
    d = ts.analyze(doc, dict(pairs=declarations, isolated=[["X1", "4"]]))["diagnosis"]
    assert len(d["bridges"]) == 2 and not d["edits"]
    with pytest.raises(ValueError):
        ts.analyze(doc, dict(pairs=declarations, isolated=[["X1", "1"]]))
    with pytest.raises(ValueError):
        ts.analyze(doc, declarations * 2)


def test_propose_only_single_anchored_unobstructed_gap(tools):
    ts, j = tools
    doc = drawing()
    declarations = [h["pair"] for h in ts.analyze(doc)["hits"]]
    m = doc.modelspace()
    line = list(m.query("LINE"))[-1]
    line.dxf.start = (16.1, 24)
    d = ts.analyze(doc, declarations)["diagnosis"]
    assert len(d["edits"]) == 1 and not d["write_authorized"]
    assert d["edits"][0]["endpoint"]["start"] == pytest.approx([16.3, 24, 0])
    assert line.dxf.start.x == 16.1
    m.add_line((16.2, 23), (16.2, 26))
    assert not ts.analyze(doc, declarations)["diagnosis"]["edits"]
    m.delete_entity(list(m.query("LINE"))[-1])
    m.add_line((16.1, 24), (10.7, 24))
    assert not ts.analyze(doc, declarations)["diagnosis"]["edits"]


def test_schedule_duplicates_and_opposite_label(tools):
    ts, _ = tools
    rows = [
        dict(
            values=dict(code="C01", start="FAN", end="BOX"),
            fields=dict(code=["C01"]),
            handles=["10"],
            issues=[],
        )
    ]
    wiring = [(0, 0, "C01", "1", 90, 2), (5, 0, "FAN1", "2", 90, 2)]
    plan = [(0, 0, "C01", "3", 0, 5), (100, 100, "BOX", "4", 0, 5)]
    assert ts.correspondence(rows, wiring, plan)[0]["level"] == "opposite_label_candidate"
    assert not ts.correspondence(rows, wiring, plan * 2)
    assert not ts.correspondence(
        rows + [dict(fields=dict(code=["C01"]), issues=["conflict"])], wiring, plan
    )
    assert ts.correspondence(rows, wiring, plan[:1])[0]["level"] == "description_candidate"
