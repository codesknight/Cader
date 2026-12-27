"""Four-file revision evidence is scoped and cannot sign off a conductor."""

import importlib
from collections import Counter
from hashlib import sha256
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_project_revision")


def _set(root, case):
    root.mkdir()
    files = {}
    for role in ("wiring", "catalog", "layout", "schedule"):
        doc = ezdxf.new()
        m = doc.modelspace()
        m.add_text(role, dxfattribs={"insert": (52, 47)})
        if role == "wiring":
            block = doc.blocks.new("PANEL")
            for x, y in [(0, 0), (10, 10)]:
                block.add_lwpolyline(
                    [(x, y), (420 - x, y), (420 - x, 297 - y), (x, 297 - y)], close=True
                )
            m.add_blockref("PANEL", (0, 0))
        if role in {"wiring", "layout"} and case != "empty":
            doc.blocks.new("CORE_END")
            for j in (1, 2):
                if case == "missing" and j == 2 and role == "layout":
                    continue
                block = m.add_blockref("CORE_END", (20 * j, 120))
                core = 3 - j if case == "swap" and role == "layout" else j
                for tag, text in zip(
                    ("CABLE", "CORE", "DEVICE", "TERMINAL"),
                    ("C", str(core), role, str(j)),
                    strict=True,
                ):
                    a = block.add_attrib(tag, text, insert=(20 * j, 120))
                    if case == "hidden" and role == "wiring" and j == 1 and tag == "CORE":
                        a.dxf.flags = 1
        path = root / (role + ".dxf")
        doc.saveas(path)
        files[role] = (path, sha256(path.read_bytes()).hexdigest())
    return files


@pytest.mark.parametrize(
    ("case", "state"),
    [
        ("empty", "unobserved"),
        ("full", "observations_equal"),
        ("hidden", "review"),
        ("missing", "review"),
    ],
)
def test_observations_without_complete_project(api, tmp_path, case, state):
    files = _set(tmp_path / "first", case)
    result = api.compare(files, files, expected_model_sheets=1)
    assert result["status"] == "insufficient"
    assert result["core_observations"] == state
    assert not result["core_connectivity_verified"]
    assert not result["engineering_verified"] and not result["write_authorized"]
    assert not result["signoff_verified"] and not result["changed_facts"]


def test_swapped_remote_ends_with_equal_counts(api, tmp_path):
    a = _set(tmp_path / "first", "full")
    b = _set(tmp_path / "second", "swap")
    result = api.compare(a, dict(a, layout=b["layout"]), expected_model_sheets=1)
    assert result["changed_sources"] == ["layout"]
    assert result["status"] == "different"
    assert result["core_observations"] == "changed"
    assert result["changed_facts"] == ["explicit_core_ends"]
    delta = result["facts"]["explicit_core_ends"]
    assert delta["counts"] == [4, 4]
    assert delta["lost"] == [("C", str(i), "layout", "layout", str(i)) for i in (1, 2)]
    assert delta["gained"] == [("C", str(i), "layout", "layout", str(3 - i)) for i in (1, 2)]


@pytest.mark.parametrize(
    "case", ["missing", "reused", "digest", "swapped", "frames", "bool", "changed_after"]
)
def test_four_file_binding(api, tmp_path, case, monkeypatch):
    a = _set(tmp_path / "first", "empty")
    b = dict(a)
    count = 1
    if case == "missing":
        del b["catalog"]
    elif case == "reused":
        b["catalog"] = b["layout"]
    elif case == "digest":
        b["catalog"] = (b["catalog"][0], "0" * 64)
    elif case == "swapped":
        b["schedule"], b["catalog"] = b["catalog"], b["schedule"]
    elif case == "frames":
        count = 2
    elif case == "bool":
        count = True
    else:
        b = _set(tmp_path / "second", "empty")
        snapshot = api._snapshot

        def late(paths, *args):
            result = snapshot(paths, *args)
            if paths["schedule"] == b["schedule"][0]:
                a["catalog"][0].write_bytes(b"stale")
            return result

        monkeypatch.setattr(api, "_snapshot", late)
    with pytest.raises(ValueError):
        api.compare(a, b, expected_model_sheets=count)


def _graph(handle, first="1", second="2"):
    link = dict(
        line=handle,
        pair=(("X", first), ("X", second)),
        review="rim_mismatch",
        intersections=[(1, 1), (2, 2)],
    )
    return dict(
        continuity=dict(links=[link]),
        contact_review=dict(
            terminals=[
                dict(
                    local=("X", "1"),
                    status="review",
                    cables=[dict(code="C", requires=[[handle]])],
                    pins=[dict(remote=("D", "3"), requires=[[]])],
                )
            ]
        ),
    )


def test_conditions_use_named_pairs_not_handles(api):
    a = api._contacts(_graph("123"))
    b = api._contacts(_graph("456", "2", "1"))
    c = api._contacts(_graph("123", "1", "3"))
    assert a == b
    assert a["reachable_pins"] == c["reachable_pins"]
    assert a["reachable_cables"] != c["reachable_cables"]
    graph = _graph("123")
    graph["continuity"]["links"] *= 2
    with pytest.raises(ValueError, match="repeated"):
        api._contacts(graph)


def test_gauge_and_multiplicity_survive_equal_heading_counts(api):
    graph = dict(
        sources={k: k for k in api.ROLES}, title_review=dict(catalog=dict(titles_match=True))
    )
    facts = {
        k: Counter({"x": 1}) for k in ("terminals", "direct_pins", "cable_ends", "terminal_groups")
    }
    facts.update(specifications=Counter({("C", 2, "S-1,2X1.5"): 2}), explicit_core_ends=Counter())
    meta = dict(rejected={}, unresolved=[])
    left = (graph, facts, meta)
    result = api._compare(left, left)
    assert result["status"] == "observations_equal"
    assert result["core_observations"] == "unobserved"
    current = facts["specifications"].copy()
    current[("C", 2, "S-1,2X1.5")] -= 1
    current[("C", 2, "S-1,2X2.5")] += 1
    right = (graph, dict(facts, specifications=current), meta)
    result = api._compare(left, right)
    assert result["status"] == "different" and not result["changed_sections"]
    assert result["facts"]["specifications"]["lost"] == [("C", 2, "S-1,2X1.5")]
    assert result["facts"]["specifications"]["gained"] == [("C", 2, "S-1,2X2.5")]


@pytest.mark.parametrize("alias", ["cable", "core", "device", "terminal"])
def test_complete_but_aliased_core_end_labels_are_unresolved(api, alias):
    docs = {}
    for role in ("wiring", "layout"):
        doc = ezdxf.new()
        doc.blocks.new("END")
        for i in ("1", "2"):
            b = doc.modelspace().add_blockref("END", (0, 0))
            fields = dict(cable="C", core=i, device="X", terminal=i)
            if i == "2":
                fields[alias] = {"cable": "Ｃ", "core": "１", "device": "ｘ", "terminal": "１"}[
                    alias
                ]
            if alias == "device":
                fields["terminal"] = "1"
            for k, text in fields.items():
                b.add_attrib(k.upper(), text)
        docs[role] = doc
    facts, issues = api._ends(docs)
    assert facts.total() == 4 and len(issues["unresolved"]) == 2


def test_placements_compare_code_positions_and_catalog_rows(api):
    docs = {k: ezdxf.new() for k in api.ROLES}
    row = docs["catalog"].modelspace().add_text("4")
    entry = dict(directory=[row.dxf.handle], count=3, title_matches=True)
    cat = dict(files={"wiring": dict(checks=[entry])})
    record = dict(code="C")
    for role in ("wiring", "layout"):
        tag = docs[role].modelspace().add_text("C", dxfattribs={"insert": (4, 8)})
        record[role] = [tag.dxf.handle]
    graph = dict(cables=[dict(evidence=record)], title_review=dict(catalog=cat))
    old = api._placements(docs, graph)
    tag.dxf.insert = (6, 8)
    entry["count"] = 2
    new = api._placements(docs, graph)
    assert old["directory_rows"] - new["directory_rows"] == Counter({("wiring", "4", 3, True): 1})
    assert new["cable_placements"] - old["cable_placements"] == Counter({("layout", "C", 6, 8): 1})
    tag.dxf.text = "D"
    with pytest.raises(ValueError, match="placement"):
        api._placements(docs, graph)
