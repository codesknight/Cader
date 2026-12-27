"""Observed bundle size and directed cross-page number comparisons."""

import importlib
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_cable_review").review


def sample(size="AA-1,2×1.5"):
    doc = ezdxf.new()
    m = doc.modelspace()
    for x in range(0, 101, 25):
        m.add_line((x, 0), (x, 20))
    for y in [0, 10, 20]:
        m.add_line((0, y), (100, y))
    for x, v in enumerate(["电缆编号", "起点", "终点", "电缆规格"]):
        m.add_text(v, height=1).set_placement((x * 25 + 1, 17))
    cells = [
        m.add_text(v, height=1).set_placement((i * 25 + 1, 5))
        for i, v in enumerate(["C1", "A", "B", size])
    ]
    schedule = {k: [cells[i].dxf.handle] for i, k in enumerate(("code", "start", "end"))}
    evidence = dict(code="C1", schedule=schedule, wiring=["tag", "description"])
    paths = [
        dict(local=[s, "1"], path=["n" + s, "v" + s, "bar", "leader", "tag"]) for s in ("X", "Y")
    ]
    owners = {h: "p" for t in paths for h in t["path"]}
    bundles = [dict(local=t["local"], code="C1", evidence=t["path"]) for t in paths]
    return doc, [dict(evidence=evidence, terminals=paths)], bundles, owners, cells[-1]


@pytest.mark.parametrize("n,relation", [(1, "above"), (2, "equal"), (8, "below")])
def test_count_across_strips_is_never_a_core_assignment(check, n, relation):
    d, c, b, o, cell = sample(f"X2-1,{n}x1.5")
    result = check(d, c, b, o, [])
    (item,) = result["comparisons"]
    assert item["relation"] == relation and item["observed"] == 2
    assert item["spec"]["factor"] == n and item["spec"]["cell"] == cell.dxf.handle
    assert not result["signoff_verified"] and not result["write_authorized"]
    assert not any("core" in t for t in c[0]["terminals"])


@pytest.mark.parametrize(
    "size", ["2(X-1,2X1.5)", "X-1,2X1.5+3", "X-1,0X1.5", "X-1,9X0.00", "X-1,1 2X1", "X-1,02X2"]
)
def test_compound_or_invalid_specs_are_not_interpreted(check, size):
    d, c, b, o, _ = sample(size)
    (item,) = check(d, c, b, o, [])["comparisons"]
    assert item["spec"] is None and item["relation"] is None


@pytest.mark.parametrize(
    "change",
    [
        "cell",
        "hidden",
        "extra",
        "frame",
        "stem",
        "bar",
        "tag",
        "same_terminal",
        "hidden_grid",
        "duplicate_bundle",
        "wrong_code",
    ],
)
def test_damaged_evidence_vetoes_comparison(check, change):
    d, c, b, o, cell = sample()
    t = c[0]["terminals"]
    if change == "cell":
        c[0]["evidence"]["schedule"]["end"] = ["other"]
    elif change == "hidden":
        cell.dxf.invisible = 1
    elif change == "duplicate_bundle":
        b.append(b[0])
    elif change == "wrong_code":
        b[0]["code"] = "C2"
    elif change == "hidden_grid":
        d.modelspace().query("LINE")[4].dxf.invisible = 1
    elif change == "extra":
        d.modelspace().add_text("other", height=1).set_placement((85, 5))
    elif change == "frame":
        o["nX"] = "q"
    elif change == "stem":
        t[0]["path"][1] = "vY"
    elif change == "bar":
        t[0]["path"][2] = "second"
        o["second"] = "p"
    elif change == "tag":
        c[0]["evidence"]["wiring"][0] = "wrong"
    else:
        t[1]["local"] = t[0]["local"]
    (item,) = check(d, c, b, o, [])["comparisons"]
    assert item["relation"] is None


def test_bar_mismatch_keeps_path_provenance_and_missing_side(check):
    d, c, b, o, _ = sample()
    numbers = [dict(strip="X", source_sheet="p", mismatches=[dict(local=("X", "1"), printed="2")])]
    path = ["n2", "v2", "new", "u2", "t2"]
    o.update(dict.fromkeys(path, "p"))
    b.append(dict(local=["X", "2"], code="C2", evidence=path))
    (row,) = check(d, c, b, o, numbers)["conflicts"]
    assert row["bar_relation"] == "different"
    assert row["referenced"]["project"] and not row["printed_group"]["project"]
    b.append(b[-1])
    (row,) = check(d, c, b, o, numbers)["conflicts"]
    assert row["printed_group"] is None and row["bar_relation"] is None


@pytest.mark.parametrize("change", ["ok", "owner", "number", "duplicate", "wrong_bar"])
def test_interval_review_distinguishes_incidental_and_displaced_slots(check, change):
    d, c, b, o, _ = sample()
    numbers = [dict(strip="X", source_sheet="p", mismatches=[])]
    spans = [
        dict(
            index_label="a", terminals=["1", "2"], numbers=["nX", "n2"], printed=["1"], agrees=False
        ),
        dict(index_label="b", terminals=["3"], numbers=["n3"], printed=["2", "3"], agrees=False),
        dict(index_label="c", terminals=["4"], numbers=["n4"], printed=["4"], agrees=True),
        dict(index_label="d", terminals=["5"], numbers=["n5"], printed=["4", "9"], agrees=False),
    ]
    if change == "owner":
        o["nX"] = "other"
    elif change == "number":
        spans[0]["numbers"][0] = "changed"
    elif change == "duplicate":
        b.append(b[0])
    elif change == "wrong_bar":
        c[0]["terminals"][1]["path"][2] = "elsewhere"
    result = check(d, c, b, o, numbers, intervals=[dict(strip="X", spans=spans)])
    rows = {p["local"][1]: p for p in result["interval_positions"]}
    assert len(rows) == 6
    assert not rows["1"]["membership_differs"] and not rows["3"]["membership_differs"]
    assert rows["2"]["membership_differs"] and rows["2"]["reverse"] == ["b"]
    assert rows["4"]["forward"] == ["c"] and rows["4"]["reverse"] == ["c", "d"]
    assert not rows["5"]["reverse"]
    assert not rows["9"]["forward"] and rows["9"]["number"] is None
    if change in {"owner", "number", "duplicate"}:
        assert rows["1"]["bundle"] is None
    else:
        assert rows["1"]["bundle"]["project"] is (change == "ok")
    assert not result["write_authorized"]


@pytest.mark.parametrize("case", ["ordinary", "parallel", "hidden", "overlaid"])
def test_unparsed_specification_comparison_preserves_limits(check, case):
    from terminal_cable_review import _specifications

    size = "X-1,2X1.5" if case == "ordinary" else "2(X-1,2X1.5)"
    doc, cables, bundles, owners, cell = sample(size)
    if case == "hidden":
        cell.dxf.invisible = 1
    if case == "overlaid":
        doc.modelspace().add_text("second", height=1).set_placement((85, 5))
    raw = _specifications(doc, include_unparsed=True)
    if case in {"ordinary", "parallel"}:
        assert raw["C1"]["cell"] == cell.dxf.handle
        assert raw["C1"]["factor"] == (2 if case == "ordinary" else None)
        assert raw["C1"]["schedule"] == cables[0]["evidence"]["schedule"]
    else:
        assert raw == {}
    row = check(doc, cables, bundles, owners, [])["comparisons"][0]
    assert bool(row["spec"]) == (case == "ordinary")
