"""Anonymous rotated grids, project evidence, shared anchors and proof margins."""

import importlib
from hashlib import sha256
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return tuple(
        importlib.import_module("terminal_" + s)
        for s in ("strip", "grid", "project", "revision", "frame")
    )


def grid_doc(angle, labels=True):
    d = ezdxf.new()
    m = d.modelspace()

    def xy(x, y):
        return ((x, y), (-y, x), (-x, -y), (y, -x))[angle // 90]

    for x in (0, 4):
        m.add_line(xy(x, 0), xy(x, 10))
    for y in (0, 2, 5, 8, 10):
        m.add_line(xy(-1, y), xy(5, y))
    for i, y in zip([1, 2, 4, 5], [9, 6.5, 3.5, 1], strict=True):
        m.add_text(str(i), height=1, rotation=angle).set_placement(xy(1, y))
        if labels:
            m.add_mtext(
                "K" + str(i), dxfattribs={"insert": xy(6, y), "rotation": angle, "char_height": 1}
            )
    return d


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_grid_variation_and_collisions(modules, angle):
    strip, *_ = modules
    d = grid_doc(angle)
    report = strip.analyze(d)
    assert report["referenced_grid_indices"] == [0]
    (row,) = report["grids"]
    assert row["rotation"] == angle and row["variable_pitch"] and row["skipped"] == 1
    assert all(len(t["edges"]) == 4 for t in row["cells"])
    d.modelspace().add_entity(d.modelspace().query("TEXT").first.copy())
    assert not strip.analyze(d)["grids"]


def test_table_and_cross_sheet_collisions(modules):
    strip, grid, *_ = modules
    a = strip.analyze(grid_doc(0, False))
    assert a["grids"] and not a["referenced_grid_indices"]
    b = strip.analyze(grid_doc(90))["grids"]
    c = strip.analyze(grid_doc(0))["grids"]
    assert len(grid.cross_references({"a": b, "b": c})[0]) == 4
    assert not grid.cross_references({"a": b, "b": c, "c": b})


def test_edges_keep_provenance_and_parallel_cables(modules):
    _, _, project, *_ = modules
    rows = []
    matches = []
    bundles = []
    for i, (a, b) in enumerate([("A", "B"), ("A", "B"), ("C", "D")]):
        k = str(i)
        handles = {"code": [k]}
        rows.append(
            dict(
                issues=[],
                fields=dict(code=[k]),
                handles=handles,
                values=dict(code=k, start=a, end=b),
            )
        )
        matches.append(dict(code=k, schedule=handles, wiring=["w"], layout=["l"]))
        bundles.append(
            dict(
                code=k,
                schedule=handles,
                local=["X", k],
                evidence=["p", "w"],
                layout=["l"],
                level="cross_drawing",
            )
        )
    bundles[-1]["evidence"] = ["stale"]
    res = project._graph(rows, matches, bundles, [[["strip", "X", "0"]]])
    assert len(res["cables"]) == 3 and res["label_components"] == [["A", "B"], ["C", "D"]]
    assert res["cables"][0]["terminals"][0]["net"] == 0
    assert not res["cables"][-1]["terminals"] and not res["core_links"]
    assert not res["write_authorized"]
    rows.append(rows[1])
    assert project._graph(rows, matches, bundles, [])["unmatched_codes"] == ["1"]


def test_project_rejects_changed_or_shared_source(modules, tmp_path):
    _, _, project, *_ = modules
    paths = {k: tmp_path / (k + ".dxf") for k in ["wiring", "layout", "schedule"]}
    for k, p in paths.items():
        d = ezdxf.new()
        d.modelspace().add_text(k)
        d.saveas(p)
    pinned = {k: sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}
    assert not project.reconstruct(paths, pinned)["cables"]
    with pytest.raises(ValueError, match="distinct"):
        project.reconstruct(paths, dict(pinned, wiring=pinned["layout"]))
    paths["schedule"].write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        project.reconstruct(paths, pinned)


def test_same_anchor_requires_non_bridge_assignment(modules):
    revision = modules[3]
    points = [("X", str(i)) for i in range(4)]
    ports = [
        dict(strip=s, terminal=t, issues=[], marker=dict(x=10 * int(t), y=0, r=1, handle=t))
        for s, t in points
    ]
    pairs = [points[:2], points[1:3]]
    baseline = [(1, 0, 9, 0, "a", "0"), (11, 0, 19, 0, "b", "0")]
    changed = [(1, 0, 29, 0, "1", "0"), (11, 0, 19, 0, "5", "0"), (19, 0, 1, 0, "9", "0")]
    for current in (changed, changed[::-1]):
        res = revision.reconcile(ports, baseline, current, dict(pairs=pairs, isolated=points[3:]))
        assert res["status"] == "simulated" and res["remove"][0]["handle"] == "1"
        assert res["edits"][0]["handle"] == "9" and not res["write_authorized"]
        assert not revision.reconcile(ports, baseline, current, pairs)["remove"]


def test_equal_prints_can_both_be_out_of_frame(modules):
    np = pytest.importorskip("numpy")
    frame = modules[-1]
    image = np.full((297, 420), 255, dtype=np.uint8)

    def box(x, y):
        image[[y, -y - 1], x : 420 - x] = 0
        image[y : 297 - y, [x, -x - 1]] = 0

    box(10, 10)
    assert frame.inspect_frames(image, 1)["ok"]
    assert not frame.inspect_frames(image, 2)["ok"]
    image[105, 406:413] = 0
    assert frame.inspect_frames(image, 1)["frames"][0]["issues"] == ["right"]
    image[105, 406:413] = 255
    box(10, 10)
    assert not frame.inspect_nested_sheet(image)["ok"]
    box(40, 25)
    image[50:80, 35] = 0
    assert frame.inspect_nested_sheet(image)["ok"]
    image[3, 200] = 210
    assert frame.inspect_nested_sheet(image)["exterior"]["top"] == 1


def test_nested_model_sheets_have_exclusive_ownership(modules):
    frame = modules[-1]
    d = ezdxf.new()
    block = d.blocks.new("PANEL")
    for x, y in [(0, 0), (10, 10)]:
        block.add_lwpolyline([(x, y), (420 - x, y), (420 - x, 297 - y), (x, 297 - y)], close=True)
    m = d.modelspace()
    refs = [m.add_blockref("PANEL", (x, 0)) for x in (0, 500)]
    paths = [[m.add_line((x + k, 20), (x + k, 25)).dxf.handle for k in range(3)] for x in (40, 550)]
    m.add_text("")
    check = frame.inspect_model_sheets(d, 2)
    assert check["ok"] and check["empty_text"] == 1
    source, target = paths
    report = dict(edges=[dict(local=["X", "1"], remote=["Y", "2"], evidence=source + target)])
    (link,) = frame.sheet_references(check, report)["paths"]
    assert link["target_sheet"] == refs[1].dxf.handle
    del check["owners"][source[0]]
    assert frame.sheet_references(check, report)["unresolved"] == 1
    m.add_line((20, 20), (600, 20))
    m.add_line((0, 3), (50, 3))
    m.add_line((471, 100), (484, 100))
    check = frame.inspect_model_sheets(d, 2)
    assert not check["ok"] and check["frames"][refs[0].dxf.handle]["margin"]
    assert set(check["issues"]) == {"outside", "crossing"}
    refs[1].dxf.insert = (50, 0)
    assert "overlap" in frame.inspect_model_sheets(d, 2)["issues"]


def test_guarded_full_border_with_real_line_weight_and_blank_margin(modules):
    np = pytest.importorskip("numpy")
    frame = modules[-1]
    layout = dict(outer=(100, -297, 520, 0), inner=(125, -292, 515, -5))
    image = np.full((608, 860), 255, dtype=np.uint8)

    def box(x, y, u, v, t):
        image[y - t : y + t + 1, x - t : u + t + 1] = 0
        image[v - t : v + t + 1, x - t : u + t + 1] = 0
        image[y - t : v + t + 1, x - t : x + t + 1] = 0
        image[y - t : v + t + 1, u - t : u + t + 1] = 0

    box(10, 7, 850, 601, 0)
    box(60, 17, 840, 591, 1)
    image[100:151, 100:118] = 0
    check = frame.inspect_guarded_frame(image, layout)
    assert check["inner_clear"] and check["guarded_outer_clear"]
    assert not check["outer_clipping_verified"]
    assert check["outer_box"] == [10, 7, 850, 601]
    for y, x in [(7, 10), (7, 850), (601, 850), (601, 10), (401, 850), (7, 100)]:
        damaged = image.copy()
        damaged[y, x] = 255
        bad = frame.inspect_guarded_frame(damaged, layout)
        assert bad["inner_clear"] and not bad["guarded_outer_clear"]
    image[0, 172] = 200
    check = frame.inspect_guarded_frame(image, layout)
    assert check["outside_pixels"] == 1 and not check["guarded_outer_clear"]


def test_edge_evidence_is_not_inferred_from_inner_frame(modules):
    np = pytest.importorskip("numpy")
    frame = modules[-1]
    image = np.full((594, 840), 255, dtype=np.uint8)
    image[0, :] = 0
    image[:, -1] = 0
    assert frame.paper_edge_review(image) == ["bottom", "left"]
    image[:, 0] = 0
    image[-1, :] = 0
    assert not frame.paper_edge_review(image)
    image[0, 55] = 255
    assert frame.paper_edge_review(image) == ["top"]
