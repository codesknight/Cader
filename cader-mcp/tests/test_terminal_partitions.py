"""Local continuity hypotheses must remain separate from a signed global netlist."""

import csv
import importlib
import json
from collections import defaultdict
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

import pytest

pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_partitions")


def point(n):
    return ("X", str(n))


def sample():
    def edge(n, a, b, pending):
        return dict(
            line=str(n),
            pair=[point(a), point(b)],
            review="rim_mismatch" if pending else None,
            intersections=[[0, 0], [1, 0]],
            gaps=[-0.1, 0],
        )

    terms = [
        dict(local=point(i), contacts=["2", "3"], excluded=[], status="review", sheet="F")
        for i in (1, 4)
    ]
    return dict(
        sources=dict(wiring="input", layout="layout"),
        contact_review=dict(terminals=terms),
        continuity=dict(links=[edge(1, 1, 2, False), edge(2, 2, 3, True), edge(3, 3, 4, True)]),
    )


def frozen(path):
    return path, sha256(path.read_bytes()).hexdigest()


def registers(api, root, nets):
    scope = ["P", "D", "Rev0", "S"]
    page = dict(sheet="S")
    for key, fields in (("devices", api.DEVICE), ("network", api.NETWORK)):
        path = root / (key + ".csv")
        with path.open("w", encoding="utf8", newline="") as stream:
            w = csv.writer(stream)
            w.writerow(fields)
            for i, net in enumerate(nets, 1):
                state = ["connected", net] if net else ["unconnected", ""]
                w.writerow(scope + list(point(i)) + (["strip"] if key == "devices" else state))
        page[key] = frozen(path)
    return dict(scope=scope[:3], wiring_sha256="input", pages={"F": page})


@pytest.mark.parametrize(
    ("nets", "count", "blocked"),
    [
        ("NNNN", 4, []),
        ("NNMM", 2, ["2"]),
        ("NNMN", 1, ["2", "3"]),
        (["N", "N", "", "N"], 1, ["2", "3"]),
    ],
)
def test_external_nets_can_exclude_but_not_require_local_contacts(
    api, tmp_path, nets, count, blocked
):
    data = registers(api, tmp_path, nets)
    result = api.review(sample(), registers=data)
    (part,) = result["components"]
    assert part["register_supplied"] and len(part["classes"]) == count
    assert part["blocked"] == blocked
    assert any(not any(t["answers"]) for t in part["classes"])
    assert not result["write_authorized"] and not result["core_connectivity_verified"]
    assert not result["engineering_verified"] and not result["signoff_verified"]


def test_contradictory_strict_links_stop_component(api, tmp_path):
    result = api.review(sample(), registers=registers(api, tmp_path, "NMNN"))
    (part,) = result["components"]
    assert part["status"] == "strict_conflict" and "checks" not in part
    assert result["terminals"] == {"strict_conflict": 2}
    assert not api.pair_template(result)["rows"]


@pytest.mark.parametrize(
    "change", ["inventory", "scope", "wiring", "sheet", "page", "stale", "reuse"]
)
def test_invalid_bindings(api, tmp_path, change):
    data = registers(api, tmp_path, "NNN" if change == "inventory" else "NNNN")
    page = data["pages"]["F"]
    if change == "scope":
        data["scope"][2] = "Rev1"
    if change == "wiring":
        data["wiring_sha256"] = "stale"
    if change == "sheet":
        page["sheet"] = "T"
    if change == "page":
        data["pages"] = {"other": page}
    if change == "stale":
        page["network"][0].write_text("corrupted")
    if change == "reuse":
        page["network"] = page["devices"]
    with pytest.raises(ValueError):
        api.review(sample(), registers=data)


def test_excluded_lines_never_generate_checks(api):
    graph = sample()
    graph["continuity"]["links"][0]["review"] = "duplicate_link"
    del graph["contact_review"]["terminals"][0]
    graph["contact_review"]["terminals"][0]["excluded"] = ["1"]
    report = api.review(graph)
    assert report["terminals"] == {"excluded_contact": 1}
    assert api.pair_template(report)["rows"] == []


def test_inconsistent_evidence_rejected(api):
    for key, value in (
        ("status", "limit"),
        ("contacts", []),
        ("sheet", "other"),
        ("local", point(1)),
    ):
        graph = sample()
        graph["contact_review"]["terminals"][-1][key] = value
        with pytest.raises(ValueError):
            api.review(graph)


def test_partial_and_stale_forms(api, tmp_path):
    report = api.review(sample())
    answers = api.pair_template(report)
    assert len(answers["rows"]) == 2
    doc = tmp_path / "pairs.json"

    def submit(data):
        doc.write_text(json.dumps(data))
        return api.review_pairs(report, frozen(doc))

    for i, k in enumerate([4, 2, 1]):
        score = submit(answers)
        assert score["answered"] == i and score["results"][0]["contact_assignments"] == k
        assert not score["write_authorized"] and not score["signoff_verified"]
        if i < 2:
            answers["rows"][i]["connected"] = bool(i)
    answers["rows"][0]["connected"] = 1
    with pytest.raises(ValueError, match="isolated"):
        submit(answers)
    answers["rows"][0]["connected"] = True
    answers["rows"].reverse()
    with pytest.raises(ValueError, match="stale"):
        submit(answers)
    answers["rows"].reverse()
    report["sources"]["layout"] = "v2"
    with pytest.raises(ValueError, match="stale"):
        submit(answers)
    doc.write_text('{"rows":[], "rows":[]}')
    with pytest.raises(ValueError, match="duplicate"):
        api.review_pairs(report, frozen(doc))


def test_triangle_ambiguity_and_impossible_answers(api):
    graph = sample()
    graph["continuity"]["links"].append(
        dict(graph["continuity"]["links"][1], pair=[point(1), point(4)], line="4")
    )
    for term in graph["contact_review"]["terminals"]:
        term["contacts"].append("4")
    (comp,) = api.review(graph)["components"]
    assert len(comp["classes"]) == 5
    assert api.isolated_matches(comp, [True, True, False]) == []
    (idx,) = api.isolated_matches(comp, [True] * 3)
    assert len(comp["classes"][idx]["settings"]) == 4


def test_all_four_node_graphs_against_independent_transitive_closure(api):
    # Every edge is absent, strict, or optional. Strict contraction can create
    # parallel edges, cycles and redundant contacts. Compare all possible pairs.
    nodes = set(range(4))
    pairs = list(combinations(range(4), 2))
    for labels in product(range(3), repeat=6):
        graph = defaultdict(list)
        varying = {}
        for h, (a, b) in enumerate(pairs):
            if not labels[h]:
                continue
            link = dict(line=h, review=labels[h] == 2)
            graph[a].append((b, link))
            graph[b].append((a, link))
            if labels[h] == 2:
                varying[h] = (a, b)
        result = api._classes(nodes, graph, varying, None)
        keys = [row["pair"] for row in result["checks"]]
        oracle = defaultdict(list)
        for flags in product((False, True), repeat=len(varying)):
            enabled = {h for h, v in zip(varying, flags, strict=True) if v}
            reach = [{v} for v in range(4)]
            for i, (a, b) in enumerate(pairs):
                if labels[i] == 1 or i in enabled:
                    reach[a].add(b)
                    reach[b].add(a)
            for v in range(4):
                for group in reach:
                    if v in group:
                        group.update(reach[v])
            oracle[tuple(b in reach[a] for a, b in pairs)].append(sorted(enabled))
        actual = {tuple(t["answers"]): sorted(t["settings"]) for t in result["classes"]}
        assert len(actual) == len(oracle) == len(result["classes"])
        assert actual == {
            tuple(row[pairs.index(key)] for key in keys): sorted(choices)
            for row, choices in oracle.items()
        }
        # No smaller set of pair checks, even among nonadjacent terminals.
        if keys:
            assert all(
                len({tuple(row[k] for k in columns) for row in oracle}) < len(oracle)
                for columns in combinations(range(6), len(keys) - 1)
            )
