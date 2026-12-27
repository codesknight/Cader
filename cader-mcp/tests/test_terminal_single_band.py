"""A second terminal layout with no contact circles or resolved pin labels."""

import importlib
from hashlib import sha256
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return [importlib.import_module("terminal_" + k) for k in ("strip", "grid", "project")]


def wiring(labels=True):
    d = ezdxf.new()
    frame = d.blocks.new("F")
    for a in (0, 10):
        frame.add_lwpolyline([(a, a), (420 - a, a), (420 - a, 297 - a), (a, 297 - a)], close=True)
    m = d.modelspace()
    m.add_blockref("F", (-40, -40))

    def text(v, x, y):
        return m.add_text(v, height=1, rotation=90).set_placement((x, y))

    text("X1", -1, 8)
    for x in range(0, 11, 2):
        m.add_line((x, 0), (x, 16))
    for y in [0, 7, 9, 16]:
        m.add_line((0, y), (10, y))
    for j in range(5):
        text(str(j + 1), 2 * j + 1, 8)
        if labels:
            text(f"R-1-{j + 1}", 2 * j + 1, 1)
    for x in (1, 3):
        m.add_line((x, 16), (x, 17.5))
    m.add_lwpolyline([(1, 17.5), (3, 17.5)])
    m.add_lwpolyline([(2, 17.5), (2, 26)])
    text("C1", 1.37, 18.4)
    text("LOAD", 3.87, 18.4)
    return d


def three_files(tmp_path, d):
    layout = ezdxf.new()
    layout.modelspace().add_text("C1")
    schedule = ezdxf.new()
    m = schedule.modelspace()
    for x in range(0, 101, 25):
        m.add_line((x, 0), (x, 20))
    for y in (0, 10, 20):
        m.add_line((0, y), (100, y))
    for y, words in [
        (17, ["电缆编号", "起点", "终点", "电缆规格"]),
        (5, ["C1", "LOAD", "SOURCE", "AX-1,4X1.5"]),
    ]:
        for j, v in enumerate(words):
            m.add_text(v, height=1).set_placement((25 * j + 1, y))
    paths = {}
    for role, doc in dict(layout=layout, schedule=schedule, wiring=d).items():
        paths[role] = tmp_path / (role + ".dxf")
        doc.saveas(paths[role])
    return paths, {k: sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}


@pytest.mark.parametrize("labels", [True, False])
def test_grid_ports_join_without_assigning_pins(modules, tmp_path, labels):
    _, _, project = modules
    paths, hashes = three_files(tmp_path, wiring(labels))
    baseline = project.reconstruct(paths, hashes)
    assert not baseline["cables"][0]["terminals"]
    graph = project.reconstruct(paths, hashes, expected_model_sheets=1)
    ports = graph["single_band"]["ports"]
    assert len(ports) == 5 and all(bool(p["annotation"]) == labels for p in ports)
    t = graph["cables"][0]["terminals"]
    assert [v["local"] for v in t] == [["X1", "1"], ["X1", "2"]]
    assert all(v["net"] is None and v["pin"] is None for v in t)
    assert graph["cable_review"]["comparisons"][0]["relation"] == "below"
    assert graph["continuity"] == baseline["continuity"]
    assert not graph["core_links"] and not graph["write_authorized"]


@pytest.mark.parametrize(
    "change",
    [
        "hidden",
        "duplicate",
        "side",
        "wall",
        "end",
        "short",
        "skipped",
        "reverse",
        "sheet",
        "existing",
    ],
)
def test_invalid_or_partial_single_band_does_not_join(modules, change):
    strip, grid, _ = modules
    d = wiring()
    m = d.modelspace()
    if change == "hidden":
        m.query("TEXT")[0].dxf.invisible = 1
    elif change == "duplicate":
        m.add_text("X1", height=1, rotation=90).set_placement((60, 1))
    elif change == "side":
        m.add_text("R-1-2", height=1, rotation=90).set_placement((1, 3))
    elif change == "wall":
        m.query("LINE")[1].dxf.end = (2, 14)
    elif change == "end":
        m.query("TEXT")[9].dxf.invisible = 1
    elif change == "short":
        m.query("LINE")[9].dxf.end = (8, 16)
    elif change == "skipped":
        m.query("TEXT")[9].dxf.text = "7"
    elif change == "reverse":
        for j in range(5):
            m.query("TEXT")[1 + 2 * j].dxf.text = str(5 - j)
    words, lines, _ = strip.primitives(d)
    r = strip.analyze(d)
    owners = {v.dxf.handle: "P" for v in m}
    if change == "sheet":
        owners[m.query("LINE")[2].dxf.handle] = "Q"
    if change == "existing":
        r["ports"].append(dict(strip="X1"))
    assert not grid.single_band_ports(r, words, lines, owners)


@pytest.mark.parametrize("offset", [0, 1e-10, 2e-4])
def test_never_pick_a_bar_by_handle(modules, tmp_path, offset):
    _, _, project = modules
    d = wiring()
    d.modelspace().add_lwpolyline([(3, 17.5 + offset), (1, 17.5 + offset)])
    graph = project.reconstruct(*three_files(tmp_path, d), expected_model_sheets=1)
    assert not graph["cables"][0]["terminals"]
    reviews = graph["single_band"]["coincident_bars"]
    if offset > 1e-6:
        assert not reviews
    else:
        assert len(reviews) == 2
        for item in reviews:
            a, b = item["paths"]
            assert a[:2] == b[:2] and a[2] != b[2] and a[3:] == b[3:]
    assert graph["cable_review"]["comparisons"][0]["relation"] is None
