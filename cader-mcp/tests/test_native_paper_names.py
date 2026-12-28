"""Isolated paper-space predicates and aggregate-only offline comparison."""

import json
import re
from pathlib import Path

import pytest
from test_native_reverse_refs import study

from cader_mcp import native_paper_names as paper
from cader_mcp.native_failure_summary import checked_digest

MODE = "source.dwg:0:4"
PRIVATE = ["office", "shop", "cabinet A", "cable", "wire"]
AUDIT = {"1": "A1", "0": "A2"}


def example():
    flag = dict.fromkeys(PRIVATE, 2) | {"external": 4, "*dynamic": 0}
    names = [*PRIVATE, "office", "external", "*dynamic"]
    controls = {f"{i + 32:X}": label for i, label in enumerate(names)}
    pairs = [(0, 0), (1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4)]
    rows = ["1:C:0:", "2:T:1:", "4:C:1:", "5:T:0:"]
    previous = [
        r + ("1001" if i == 0 else "0110" if i == 2 else "0101") for i, r in enumerate(rows)
    ]
    rows.extend(f"P:{h}:{k}:" for h, k in zip(controls, [0, 1, 2, 3, 4, 0, "-", "-"], strict=True))
    bits = [
        "".join("10" if k in pair else "01" for pair in pairs)
        for k in (-1, 2, -1, -1, 0, 1, 2, 3, 4, 0, -1, -1)
    ]
    headers = []
    for i, (a, b) in enumerate(pairs):
        yes = sum(row[2 * i] == "1" for row in bits)
        headers.append(f"F:{a}:{b}:{yes}:{len(bits) - yes}")
    raw = [MODE, *headers, *(r + m for r, m in zip(rows, bits, strict=True)), "DONE", MODE, "END"]
    return (
        raw,
        previous,
        controls,
        flag,
        dict(tested={"model"}, skipped=set(), matches={}),
        AUDIT.copy(),
    )


def test_paper_program_is_bounded_and_only_uses_live_literals_as_data():
    folder = Path("case")
    commands = paper.commands(folder)
    assert all(
        line.isascii() and len(line) < 255 and line.count("(") == line.count(")")
        for line in commands
    )
    text = "\n".join(commands)
    assert text.count(folder.as_posix() + "/") == 1
    assert not re.search(
        r"\((?:command|entmod|entdel|entmake|eval|read |load |startapp|vlax-)", text
    )
    assert text.count("ssget") == 2 and "(ng-check)" in text and "(nr-bound)" in text
    assert "(67 . 1)" in text and "(assoc 70 b)" in text and "(nm-safe s)" in text
    assert "(nw-ascii s)" in text and "(nw-pair a a)" in text and "(nw-pair a b)" in text
    assert len({m.group(1) for m in re.finditer(r"\(defun (\S+) ", text)}) == text.count("(defun ")
    assert "(ng-time)" in text and "'nw-complete" in text
    assert "(< i 1046)" in text and "(ng-emit)" in text and "(nw-start)" in text


def test_paired_responses_are_never_reported_as_an_individual_hit():
    one, result = study._paper(*example())
    assert result == dict(
        paper_controls=8,
        excluded_controls=2,
        single_name_tests=1,
        paired_name_tests=6,
        names_in_pairs=4,
        single_name_hits=0,
        pair_responses=1,
        negative_for_tested_filters=1,
        target_block_verified=False,
    )
    summary = study._common_paper(one, one)
    assert summary == dict(
        shared_single_name_tests=1,
        shared_names_in_pairs=4,
        same_filter_response=2,
        target_block_verified=False,
    )
    assert not any(name in json.dumps([summary, result]) for name in PRIVATE)
    for changed in [(set(), one[1], one[2]), (one[0], set(), one[2]), (one[0], one[1], {})]:
        with pytest.raises(ValueError):
            study._common_paper(one, changed)


@pytest.mark.parametrize(
    "fault",
    [
        "swapped",
        "wrong_control",
        "duplicate",
        "header",
        "count",
        "wrong_target",
        "extra",
        "xref",
        "unsafe",
        "prior",
        "model_hit",
        "excluded",
        "target_conflict",
        "positive",
        "both",
        "neither",
        "end",
        "deactivated",
        "missing",
        "start",
        "previous_failure",
        "ambiguous",
    ],
)
def test_paper_rejects_unbound_or_ambiguous_observations(fault):
    args = example()
    raw, prior, controls, flags, catalog, tokens = args
    if fault == "swapped":
        raw[9], raw[11] = raw[11], raw[9]
    elif fault == "wrong_control":
        raw[12] = raw[12].replace(":0:", ":1:")
    elif fault == "duplicate":
        raw[13] = raw[12]
    elif fault == "header":
        raw[2] = raw[2].replace("F:1:2", "F:2:1")
    elif fault == "count":
        raw[1] = "F:0:0:1:11"
    elif fault == "wrong_target":
        tokens["1"] = "A2"
    elif fault == "extra":
        raw.insert(1, raw[1])
    elif fault == "xref":
        flags["external"] = 0
    elif fault == "unsafe":
        controls["27"] = "office"
    elif fault == "prior":
        prior[1] = "2:T:0:0101"
    elif fault == "model_hit":
        catalog["matches"]["A1"] = "model"
    elif fault == "excluded":
        raw[-4] = raw[-4][:-2] + "10"
    elif fault == "target_conflict":
        raw[9] = raw[9][:6] + "10" + raw[9][8:]
        raw[1] = "F:0:0:3:9"
    elif fault == "positive":
        raw[8] = raw[8][:-2] + "10"
    elif fault == "both":
        raw[11] = raw[11][:-2] + "11"
    elif fault == "neither":
        raw[11] = raw[11][:-2] + "00"
    elif fault == "end":
        raw[-3] = "BUDGET"
    elif fault == "deactivated":
        flags["cable"] = 8
    elif fault == "missing":
        del controls["20"]
    elif fault == "start":
        raw[0] = "other.dwg:0:4"
    elif fault == "previous_failure":
        raw[8] = prior[0] = "1:C:-:01010101010101"
    else:
        catalog["tested"].add("shop")
    with pytest.raises(ValueError):
        study._paper(*args)


def test_paper_uses_only_top_level_331_controls():
    rows = [
        [(0, "BLOCK_RECORD"), (2, "paper"), (331, "A1"), (331, "A2"), (331, "A3")],
        [(0, "BLOCK"), (2, "paper"), (70, 2)],
    ]
    survey = {"A1": "INSERT", "A2": "INSERT", "A4": "LINE"}
    assert study._paper_controls(rows, survey, {"A2": "F"}) == ({"A1": "paper"}, {"paper": 2})
    for extra in [[(331, "A1")], [(331, "A1"), (331, "A1")]]:
        with pytest.raises(ValueError):
            study._paper_controls([rows[0] + extra, rows[1]], survey, {"A2": "F"})
    with pytest.raises(ValueError):
        study._paper_controls(rows, dict(survey, A5="INSERT"), {})


@pytest.mark.parametrize(
    "fault", ["ok", "missing", "stale", "parent", "truncated", "model", "survey", "other", "mode"]
)
def test_seal_is_bound_to_survey_parent_and_raw_bytes(tmp_path, fault):
    probe = tmp_path / "scan"
    probe.mkdir()
    files = ["selection.json", "job.scr", "model-names.json", "verification.json", "selection.txt"]
    for f in files:
        (probe / f).write_bytes(f.encode())
    raw = probe / "paper-names.txt"
    raw.write_text("\n".join(example()[0]) + "\n")
    survey = tmp_path / "native.txt"
    survey.write_bytes(b"independent")
    stamp = checked_digest(survey)
    tx = dict(
        result={"status": "confirmed"},
        script_sha256=checked_digest(probe / "job.scr"),
        target_count=2,
        source_sha256="a" * 64,
        verification_sha256=checked_digest(probe / "verification.json"),
    )
    bound = (
        (tx, checked_digest(probe / "selection.json")),
        {k: checked_digest(probe / k) for k in files if k != "model-names.json"},
    )
    if fault == "missing":
        raw.unlink()
    if fault == "stale":
        (probe / "selection.txt").write_bytes(b"new")
    if fault == "parent":
        tx["result"]["status"] = "unverified"
    if fault == "truncated":
        raw.write_text(MODE + "\nDONE\n")
    if fault == "model":
        (probe / "model-names.json").unlink()
    if fault == "survey":
        survey.write_bytes(b"changed")
    if fault == "other":
        raw.write_text(raw.read_text().replace("source.dwg", "other.dwg"))
    if fault == "mode":
        raw.write_text(raw.read_text().replace(":0:4", ":1:4"))
    paper.seal(probe, bound, stamp)
    out = probe / "paper-names.json"
    if fault != "ok":
        assert not out.exists()
        return
    snapshot = out.read_bytes()
    info = json.loads(snapshot)
    assert (
        info["raw_sha256"] == checked_digest(raw)
        and info["survey_sha256"] == stamp
        and "result" not in info
    )
    assert info["ok"] is info["write_authorized"] is info["btr_validity_verified"] is False
    assert not any(n in snapshot.decode() for n in PRIVATE)
    raw.write_text(raw.read_text().replace("F:0:0", "F:0:1"))
    paper.seal(probe, bound, stamp)
    assert out.read_bytes() == snapshot
