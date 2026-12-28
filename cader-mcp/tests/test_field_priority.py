"""Small independent local contact graphs. These are not field observations."""

import importlib
import json
from hashlib import sha256
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("field_priority")


def chain():
    edges = [
        {
            "line": str(i),
            "pair": [["S", str(i)], ["S", str(i + 1)]],
            "review": "rim_mismatch",
            "intersections": [[0, 0], [1, 0]],
            "gaps": [0, 0],
        }
        for i in range(3)
    ]
    terms = [
        {
            "local": ["S", str(i)],
            "status": "review",
            "contacts": ["0", "1", "2"],
            "excluded": [],
            "sheet": "F",
            "cables": [{"requires": [[str(k) for k in range(i)]]}],
            "pins": [{"requires": [[str(k) for k in range(j, i)]]} for j in (0, 1)],
        }
        for i in (2, 3)
    ]
    return {
        "sources": {"wiring": "source"},
        "contact_review": {"terminals": terms},
        "continuity": {"links": edges},
    }


def form(api, data, tmp_path, readings=()):
    template = importlib.import_module("terminal_partitions").pair_template(api.review(data))
    for i, answer in readings:
        template["rows"][i]["connected"] = answer
    path = tmp_path / "form.json"
    path.write_text(json.dumps(template), encoding="utf8")
    return path, sha256(path.read_bytes()).hexdigest()


def test_distinguish_exact_candidates_from_joint_presence(api, tmp_path):
    graph = chain()
    targets = [("S", "2"), ("S", "3")]
    plan = api.prioritize(graph, form(api, graph, tmp_path), targets, offset=4)
    assert plan["check_rows"] == [5, 6, 7] and len(plan["branches"]) == 8
    for row in plan["branches"]:
        a, b, c = row["answers"]
        for subject, access in zip(row["targets"], (b, b and c), strict=True):
            assert subject["cables"] == ([0] if a and access else [])
            assert subject["pins"] == ([0, 1] if a and access else [1] if access else [])
    full = plan["candidate_sets"]
    assert full["minimum_fixed_sets"] == [[5, 6, 7]]
    assert full["decision"]["check"] == 6 and full["decision"]["open"] is None
    assert full["total_queries"] == 16 and full["worst_queries"] == 3
    assert plan["joint_presence"]["total_queries"] == 14
    assert not plan["core_connectivity_verified"] and not plan["write_authorized"]
    assert not plan["signoff_verified"] and not plan["engineering_verified"]
    assert "source" not in json.dumps(plan)


def test_answered_pair_removes_irrelevant_checks_without_inferring_a_core(api, tmp_path):
    graph = chain()
    frozen = form(api, graph, tmp_path, [(1, False)])
    plan = api.prioritize(graph, frozen, [("S", "2"), ("S", "3")])
    assert len(plan["branches"]) == 4
    assert plan["candidate_sets"]["decision"] is None
    assert plan["candidate_sets"]["minimum_fixed_sets"] == [[]]
    assert not plan["core_connectivity_verified"]


def test_distinct_equal_size_sets_still_need_a_check(api, tmp_path):
    graph = chain()
    graph["contact_review"]["terminals"][0]["pins"] = [
        {"requires": [["0"]]},
        {"requires": [["1"]]},
    ]
    plan = api.prioritize(graph, form(api, graph, tmp_path), [("S", "2")])
    assert plan["candidate_sets"]["minimum_fixed_sets"] == [[1, 2]]


@pytest.mark.parametrize("error", ["digest", "stale", "unknown", "bad_route", "non_bool"])
def test_invalid_input_does_not_produce_an_order(api, tmp_path, error):
    graph = chain()
    frozen = form(api, graph, tmp_path, [(0, 1)] if error == "non_bool" else ())
    targets = [("S", "2")]
    if error == "digest":
        frozen = frozen[0], "0" * 64
    elif error == "stale":
        graph["sources"]["wiring"] = "changed"
    elif error == "unknown":
        targets.append(("S", "99"))
    elif error == "bad_route":
        graph["contact_review"]["terminals"][0]["pins"][0]["requires"] = [["unknown"]]
    with pytest.raises(ValueError):
        api.prioritize(graph, frozen, targets)
