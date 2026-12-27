"""End labels can be corroborated without joining two distinct cables."""

import importlib
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("terminal_endpoints")


def sample(code="123XA-C9", name="车间(123)甲柜"):
    rows, cables, words, owners = [], [], [], {}
    for i, (key, start, end, caption) in enumerate(
        [
            (code, name, "B", "来自车间甲柜"),
            ("C9-123XA", "B", name, "引至车间甲柜"),
            ("K2", "车间乙柜", "B", "来自车间乙柜"),
            ("K3", "车间丙柜", "B", "来自车间丙柜"),
            ("K4", "B", "车间丁柜", "引至车间丁柜"),
            ("K5", "B", "车间戊柜", "引至车间戊柜"),
        ]
    ):
        tag, label = f"tag{i}", f"label{i}"
        values = dict(code=key, start=start, end=end)
        handles = {field: [f"{field}{i}"] for field in values}
        rows.append(
            dict(
                values=values,
                fields={k: [v] for k, v in values.items()},
                handles=handles,
                issues=[],
            )
        )
        cables.append(
            dict(
                evidence=dict(code=key, schedule=deepcopy(handles), wiring=[tag, label]),
                ends=[start, end],
                terminals=[{}] * (1 + i),
            )
        )
        words.extend([(0, i * 10, key, tag, 90, 1), (2.5, i * 10, caption, label, 90, 1)])
        owners[tag] = owners[label] = f"P{i}"
    return rows, cables, words, owners


def replace_text(words, i, name):
    words[i] = (*words[i][:2], name, *words[i][3:])


def test_independent_evidence_retains_original_records_and_no_direction_inference(api):
    args = sample()
    previous = deepcopy(args)
    report = api.review_endpoints(*args)
    assert previous == args
    assert not report["write_authorized"] and not report["signoff_verified"]
    a, b, *exact = report["entries"]
    assert len(exact) == 4 and all(t["state"] == "exact" for t in exact)
    assert a["state"] == b["state"] == "omitted_number"
    assert a["text_field"] == "start" and b["text_field"] == "end"
    assert a["text_cell"] == "start0" and b["text_cell"] == "end1"
    assert len(a["witnesses"]) == len(b["witnesses"]) == 2
    assert all(t["connection_state"] == "unknown" and "core" not in t for t in report["entries"])
    (pair,) = report["reciprocal"]
    assert pair == dict(
        codes=["123XA-C9", "C9-123XA"],
        descriptions=["label0", "label1"],
        same_prefix=False,
        same_body=True,
        counts=[1, 2],
    )
    args[0].reverse()
    args[2].reverse()
    assert api.review_endpoints(*args) == report


@pytest.mark.parametrize(
    "change",
    [
        "weak",
        "duplicate_name",
        "collision",
        "invalid_row_collision",
        "prefix",
        "body",
        "both",
        "tag",
        "stale",
        "other_page",
        "missing_page",
        "duplicate_label",
        "duplicate_row",
        "duplicate_cable",
    ],
)
def test_no_assignment_from_partial_evidence(api, change):
    rows, cables, words, owners = sample()
    if change == "weak":
        words.pop(7)
    elif change in ("duplicate_name", "collision", "invalid_row_collision", "both"):
        i = 0 if change == "both" else 3
        field = "end" if change == "both" else "start"
        name = {"duplicate_name": "车间乙柜", "both": "车间甲柜"}.get(change, "车间(456)甲柜")
        rows[i]["fields"][field] = [name]
        rows[i]["values"][field] = name
        cables[i]["ends"][int(field == "end")] = name
        if change == "invalid_row_collision":
            rows[i]["issues"] = ["other"]
        if change == "duplicate_name":
            replace_text(words, 7, "来自车间乙柜")
    elif change in ("prefix", "body"):
        replace_text(words, 1, "未知车间甲柜" if change == "prefix" else "来自其他柜")
    elif change == "tag":
        cables[0]["evidence"]["wiring"][0] = "other"
    elif change == "stale":
        rows[0]["handles"]["end"] = ["elsewhere"]
    elif change == "other_page":
        owners["label0"] = "P1"
    elif change == "missing_page":
        owners.pop("tag0")
    elif change == "duplicate_label":
        words.append(words[1])
    elif change == "duplicate_row":
        rows.append(deepcopy(rows[0]))
    else:
        cables.append(deepcopy(cables[0]))
    item = api.review_endpoints(rows, cables, words, owners)["entries"][0]
    assert item["state"] in {"unverified", "unresolved"}
    assert "text_field" not in item


@pytest.mark.parametrize(
    ("code", "status"),
    [
        ("124XA-C9", "number_conflict"),
        ("1234XA-C9", "number_unchecked"),
        ("Z123-C9", "number_unchecked"),
        ("A-123XA-C9", "number_unchecked"),
        ("123-C9", "omitted_number"),
        ("123XA5-C9", "omitted_number"),
    ],
)
def test_compares_only_the_matching_side_and_complete_digits(api, code, status):
    first = api.review_endpoints(*sample(code))["entries"][0]
    assert first["state"] == status
    assert first["text_cell"] == "start0" and first["connection_state"] == "unknown"


@pytest.mark.parametrize(
    "change", ["order", "extra", "missing", "altered", "same_prefix", "different_body"]
)
def test_reciprocal_requires_two_unique_codes_and_reversed_raw_endpoints(api, change):
    rows, cables, words, owners = sample()
    if change == "order":
        rows[1]["values"].update(start="车间(123)甲柜", end="B")
        cables[1]["ends"].reverse()
    elif change == "extra":
        rows.append(deepcopy(rows[1]))
    elif change == "missing":
        del cables[1]
    elif change == "altered":
        rows[1]["values"]["end"] = "车间(124)甲柜"
        cables[1]["ends"][1] = "车间(124)甲柜"
    else:
        replace_text(words, 3, "来自车间甲柜" if change == "same_prefix" else "引至其他电柜")
    for key in ("start", "end"):
        rows[1]["fields"][key] = [rows[1]["values"][key]]
    report = api.review_endpoints(rows, cables, words, owners)
    if change in ("same_prefix", "different_body"):
        (pair,) = report["reciprocal"]
        assert pair["same_prefix"] == (change == "same_prefix")
        assert pair["same_body"] == (change != "different_body")
    else:
        assert not report["reciprocal"]


def test_repeated_exact_name_is_one_stable_witness(api):
    rows, cables, words, owners = sample()
    row = deepcopy(rows[2])
    row["fields"]["code"] = ["K0"]
    row["values"]["code"] = "K0"
    row["handles"] = {key: [key + "6"] for key in row["fields"]}
    rows.append(row)
    words.extend([(0, 60, "K0", "tag6", 90, 1), (2.5, 60, "来自车间乙柜", "label6", 90, 1)])
    owners.update(tag6="P6", label6="P6")
    a = api.review_endpoints(rows, cables, words, owners)
    b = api.review_endpoints(rows[::-1], cables, words[::-1], owners)
    assert a == b
    assert len(a["entries"][0]["witnesses"]) == 2


def test_unknown_code_split_does_not_prefer_a_rotation(api):
    assert api._reverse("A-B-C", Counter(["B-C-A"])) == "B-C-A"
    assert api._reverse("A-B-C", Counter(["C-A-B"])) == "C-A-B"
    assert api._reverse("A-B-C", Counter(["C-A-B", "B-C-A"])) is None
    assert api._reverse("A-B", Counter(["B-A", "B-A"])) is None
    assert api._reverse("A--B", Counter(["B-A-"])) is None
    assert api._reverse("A-A", Counter(["A-A"])) is None
