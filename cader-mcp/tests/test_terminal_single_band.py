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


@pytest.mark.parametrize(
    "change",
    [
        "none",
        "annotated",
        "missing_label",
        "wrong_label",
        "same_sheet",
        "rotate",
        "duplicate",
        "numbered_elsewhere",
        "cut",
        "skip",
        "other_grid",
        "other_sheet",
        "multi_page",
        "not_direct",
        "overlap",
        "missing_number",
        "shift",
    ],
)
def test_bare_heading_requires_independent_page_and_grid_evidence(modules, change):
    strip, grid, _ = modules
    identity = importlib.import_module("terminal_identity")
    d = wiring(labels=change == "annotated")
    m = d.modelspace()
    heading = m.query("TEXT")[0]
    heading.dxf.text = "XT"
    label = m.add_text("XT", height=120).set_placement((-100, 0))
    if change == "missing_label":
        label.dxf.invisible = 1
    elif change == "wrong_label":
        label.dxf.text = "XR"
    elif change == "rotate":
        heading.dxf.rotation = 0
    elif change in ("duplicate", "numbered_elsewhere"):
        m.add_text("XT" if change == "duplicate" else "XT1").set_placement((100, 0))
    elif change == "cut":
        m.query("LINE")[2].dxf.end = (4, 15)
    elif change == "skip":
        m.query("TEXT")[5].dxf.text = "6"
    elif change == "missing_number":
        m.query("TEXT")[1].dxf.invisible = 1
    elif change == "shift":
        for j in range(5):
            m.query("TEXT")[1 + j].dxf.text = str(2 + j)
    words, lines, _ = strip.primitives(d)
    report = strip.analyze(d)
    owners = {v.dxf.handle: "P" for v in m}
    if change != "same_sheet":
        del owners[label.dxf.handle]
    if change == "other_grid":
        report["grids"] *= 2
    if change == "other_sheet":
        owners[m.query("LINE")[1].dxf.handle] = "Q"
    sheets = ["P", "Q"] if change == "multi_page" else ["P"]
    rows = [dict(sheets=sheets, title_sheet="Q" if change == "not_direct" else "P")]
    if change == "overlap":
        rows *= 2
    exterior = [dict(handle=label.dxf.handle, sheets=["P"])]
    groups = identity._families(rows, exterior, words, owners, {})
    ports = identity._standalone(groups, report, words, lines, owners)
    assert not grid.single_band_ports(report, words, lines, owners)
    if change == "none":
        assert groups[0]["supported"] and groups[0]["role"] == "standalone_strip"
        assert groups[0]["by_sheet"] == {"P": [heading.dxf.handle]}
        assert [p["terminal"] for p in ports] == list("12345")
        assert {p["strip"] for p in ports} == {"XT"}
        assert not identity._pairings(groups, {label.dxf.handle: "XT"})
    else:
        assert not ports and not groups[0]["supported"]


@pytest.mark.parametrize(
    "change", ["join", "missing", "duplicate", "bars", "other_sheet", "other_path"]
)
def test_band_review_keeps_failed_joins_separate(modules, change):
    _, _, project = modules
    path = ["number", "stem", "bar", "leader", "tag"]
    owners = {h: "A" for h in [*path, "bar2"]}
    if change == "other_sheet":
        owners["leader"] = "B"
    labels = [(1, 2, "Z", "tag", 90, 3)]
    layout = [(1, 2, "Z", "location", 0, 3)]
    schedule = [dict(fields={"code": ["Z"]}, handles={"code": ["cell"]})]
    local = ["XT", "2"]
    paths = [dict(local=local, evidence=path, code="Z")]
    reviews = []
    graph = []
    if change == "missing":
        schedule.clear()
        layout.clear()
    elif change == "duplicate":
        schedule.append(dict(fields={"code": ["Z"]}, handles={"code": ["cell2"]}))
        layout.append((1, 2, "Z", "other", 0, 3))
    elif change == "bars":
        reviews = [dict(local=local, paths=[path, [*path[:2], "bar2", *path[3:]]], code="Z")]
        paths.clear()
    elif change in ("join", "other_path"):
        actual = path if change == "join" else [*path[:2], "bar2", *path[3:]]
        graph = [dict(evidence=dict(code="Z"), terminals=[dict(local=local, path=actual)])]
    result = project._band_review(schedule, labels, layout, owners, paths, reviews, graph)
    assert not result["signoff_verified"] and not result["write_authorized"]
    if change == "other_sheet":
        assert not result["candidates"]
        return
    (item,) = result["candidates"]
    assert len(item["schedule_cells"]) == len(item["layout_labels"]) == len(schedule)
    assert len(item["paths"]) == (2 if change == "bars" else 1)
    assert item["in_project_graph"] == (change == "join")
    assert item["connection_state"] == "unknown" and "core" not in item


def test_standalone_rule_duplicates_are_all_retained(modules):
    strip, grid, _ = modules
    d = wiring(labels=False)
    m = d.modelspace()
    m.query("TEXT")[0].dxf.text = "XT"
    owners = {v.dxf.handle: "P" for v in m}
    label = m.add_text("XT", height=120).set_placement((-100, 0)).dxf.handle
    original = m.query("LINE")[7].dxf.handle
    copy = m.add_line((10, 7), (0, 7)).dxf.handle
    owners[copy] = "P"

    def read():
        words, lines, _ = strip.primitives(d)
        return grid.standalone_band(strip.analyze(d), words, lines, owners, "P", label)

    ports = read()
    assert len(ports) == 5
    assert all(p["edge_options"][0] == sorted([original, copy]) for p in ports)
    for key in (original, copy):
        owners[key] = "other"
        assert not read()
        owners[key] = "P"
        d.entitydb[key].dxf.invisible = 1
        assert len(read()) == 5
        d.entitydb[key].dxf.invisible = 0
    for key in (original, copy):
        d.entitydb[key].dxf.invisible = 1
    assert not read()
