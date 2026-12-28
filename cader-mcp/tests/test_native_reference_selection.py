"""Selection evidence must be complete, calibrated, private, and non-authorizing."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_entity_identity as identity
from cader_mcp import native_reference_selection as selection
from cader_mcp.native_failure_summary import checked_digest, record

MODE = "source.dwg:0:4"
EXPECTED = [("C", "1"), ("T", "0"), ("C", "0"), ("C", "0"), ("T", "1"), ("C", "1")]
PAIRS = {"0": (1, 3), "1": (4, 6)}
CONTROLS = [
    ("C", "11", "10101"),
    ("T", "0", "10101"),
    ("C", "01", "01100"),
    ("C", "00", "01010"),
    ("T", "1", "10010"),
    ("C", "10", "10010"),
]


def _rows(samples=CONTROLS, failures=None):
    failures = failures or {}
    counts = [sum(mask[j] == "1" for _, _, mask in samples) for j in range(5)]
    return [
        MODE,
        f"S:{len(samples)}",
        *(f"F:{key}:{failures.get(j, counts[j])}" for j, key in enumerate(selection.FILTERS)),
        *(
            f"{i}:{phase}:{v}:"
            + "".join("-" if j in failures else bit for j, bit in enumerate(mask))
            for i, (phase, v, mask) in enumerate(samples)
        ),
        "DONE",
        MODE,
        "END",
    ]


def test_exact_masks_bind_target_ordinal_and_control_polarity():
    report = selection._parse(_rows(), EXPECTED)
    assert report["status"] == "confirmed" and report["controls"] == 4
    assert list(report["positive_controls"].values()) == [2, 2, 2, 2, 1]
    assert list(report["selections"].values()) == [4, 2, 3, 3, 2]
    assert report["target_matches"] == dict(insert=2, default_layer=1, intersection=1)
    assert set(report["checks"].values()) == {"calibrated"}


@pytest.mark.parametrize("state", ["NIL", "ERROR", "TYPE"])
def test_a_missing_set_is_not_a_negative_answer(state):
    rows = _rows(failures={3: state})
    report = selection._parse(rows, EXPECTED)
    assert report["status"] == "partial"
    assert report["checks"]["other_layer"] == "no_pickset"
    assert report["target_matches"] == {"insert": 2}
    rows[7] = rows[7].replace("-", "0")
    with pytest.raises(ValueError):
        selection._parse(rows, EXPECTED)
    report = selection._parse(_rows(failures=dict.fromkeys(range(5), state)), EXPECTED)
    assert report["status"] == "unconfirmed" and report["target_matches"] == {}


def test_all_controls_on_default_layer_prove_nothing_about_layer_membership():
    data = list(CONTROLS)
    data[3] = data[2]
    data[5] = data[0]
    result = selection._parse(_rows(data), EXPECTED)
    assert result["checks"]["other_layer"] == result["checks"]["default_layer"] == "missing_control"
    assert result["target_matches"] == {"insert": 2}


def test_disagreement_on_a_single_slot_is_not_hidden_by_matching_totals():
    data = list(CONTROLS)
    data[0] = ("C", "11", "01101")
    data[2] = ("C", "01", "10100")
    result = selection._parse(_rows(data), EXPECTED)
    assert result["checks"]["insert"] == result["checks"]["not_insert"] == "control_mismatch"
    assert result["target_matches"] == {"default_layer": 1}


@pytest.mark.parametrize("mask", ["00101", "11101"])
def test_target_cannot_match_both_or_neither_of_a_complement_pair(mask):
    data = list(CONTROLS)
    data[1] = ("T", "0", mask)
    result = selection._parse(_rows(data), EXPECTED)
    assert result["checks"]["insert"] == "target_conflict"
    assert result["target_matches"] == {"default_layer": 1}


def test_inconsistent_intersection_or_set_size_cannot_pass():
    data = list(CONTROLS)
    data[1] = ("T", "0", "10100")
    result = selection._parse(_rows(data), EXPECTED)
    assert result["checks"]["intersection"] == "target_conflict"
    assert result["status"] == "unconfirmed" and not result["target_matches"]
    rows = _rows()
    rows[2] = "F:insert:3"
    result = selection._parse(rows, EXPECTED)
    assert result["checks"]["insert"] == "count_mismatch"
    assert result["target_matches"] == {"default_layer": 1}


@pytest.mark.parametrize("status", ["NO_TIMER", "UNBOUND", "LIMIT", "BUDGET", "ERROR"])
def test_failed_or_interrupted_scan_infers_no_properties(status):
    assert selection._parse([MODE, status, MODE, "END"], EXPECTED) == {"status": status.lower()}
    assert selection._parse(_rows()[:9] + [status, MODE, "END"], EXPECTED) == {
        "status": status.lower()
    }


@pytest.mark.parametrize(
    "i,value",
    [
        (0, "other.dwg:0:4"),
        (-2, "source.dwg:1:4"),
        (-2, "source.dwg:0:1"),
        (1, "S:5"),
        (2, "F:insert:7"),
        (3, "F:insert:2"),
        (4, "F:default_layer:0"),
        (7, "1:C:11:10101"),
        (7, "0:C:01:10101"),
        (7, "0:C:11:1010-"),
        (7, "0:C:11:1010?"),
        (8, "1:T:1:10101"),
        (8, "1:T:0:10101:extra"),
        (8, "1:C:11:10101"),
        (-1, ""),
    ],
)
def test_bad_or_unbound_observation_rejected(i, value):
    rows = _rows()
    rows[i] = value
    with pytest.raises(ValueError):
        selection._parse(rows, EXPECTED)
    with pytest.raises(ValueError):
        selection._parse(_rows()[:-1], EXPECTED)


def test_generated_program_is_bounded_and_uses_no_write_commands():
    script = selection.commands(Path("private/identity-check"))
    assert all(c.isascii() and len(c) < 255 and c.count("(") == c.count(")") for c in script)
    text = "\n".join(script)
    assert text.count('(410 . "Model")') == 5
    assert text.count('(-4 . "<NOT")') == text.count('(-4 . "NOT>")') == 2
    assert "(vl-catch-all-apply 'ssget" in text and '(list "_X" f)' in text
    assert "(ssmemb e s)" in text and "(equal e v)" in text
    assert "(eq (type p) 'PICKSET)" in text
    assert "(nr-control e)" in text and "(entget e)" in text
    assert "(assoc 0 d)" in text and "(assoc 8 d)" in text
    assert "(vl-catch-all-apply 'nr-run nil)" in text and "(nr-bound)" in text
    assert f"(> (sslength sel) {selection.LIMIT})" in text
    assert f"(+ nr-start {selection.BUDGET_MS})" in text
    assert not any(
        k in text.lower()
        for k in (
            "(command",
            "saveas",
            "entdel",
            "entmod",
            "entmake",
            "vlax",
            "vl-load-com",
            "netload",
            "setvar",
            "(getpropertyvalue",
            "dumpallproperties",
            "dxfout",
            "audit",
            "(read-line",
        )
    )
    rows = _rows(CONTROLS * 682 + CONTROLS[:4])
    assert len(("\r\n".join(rows) + "\r\n").encode()) < selection.MAX_BYTES


def test_the_original_two_scans_and_the_property_only_program_are_replayable():
    folder = Path("private/identity-check")
    for options in ({}, {"crosscheck": True}, {"crosscheck": True, "controls": [1]}):
        assert not any("nr-" in c for c in identity.commands(folder, **options))
    for options in ({"controls": [1]}, {"crosscheck": True, "controls": []}):
        assert not any("nr-" in c for c in identity.commands(folder, selection=True, **options))
    old = identity.commands(folder, crosscheck=True, controls=[1])
    new = identity.commands(folder, crosscheck=True, controls=[1], selection=True)
    extra = selection.commands(folder)
    where = new.index(extra[0])
    assert new == old[:where] + extra + old[where:]
    text = "\n".join(new)
    assert text.index("(close nx-out)") < text.index("'np-open") < text.index("'nr-open")
    assert text.index("'nr-open") < text.index("_.AUDIT") and new.count("_.AUDIT") == 1
    assert new[new.index("_.AUDIT") + 1] == "_No"


@pytest.mark.parametrize(
    "count,pairs",
    [
        (6, {"0": (1, 3), "1": (1, 6)}),
        (6, {"0": (1, 3), "1": (2, 6)}),
        (6, {"0": (1, 3), "1": (6, 6)}),
        (5, PAIRS),
        (7, PAIRS),
        (selection.LIMIT + 1, PAIRS),
        (12, {str(i): (i, i) for i in range(selection.TARGET_LIMIT + 1)}),
    ],
)
def test_selection_must_account_for_each_original_readable_and_unreadable_slot(
    tmp_path, count, pairs
):
    path = tmp_path / "observations.txt"
    path.write_text(
        "source.dwg\nS:A:INSERT\nU:S:1:ENTGET_NIL\nS:B:OTHER\nS:C:TEXT\n"
        "U:S:4:ENTGET_NIL\nS:D:INSERT\nE:A:INSERT:1,2,3\n"
    )
    evidence = {path.name: checked_digest(path)}
    assert selection._expected(tmp_path, evidence, PAIRS, 6) == EXPECTED
    with pytest.raises(ValueError):
        selection._expected(tmp_path, evidence, pairs, count)


@pytest.mark.parametrize("case", ["ok", "missing", "oversized", "wrong_order", "changed", "short"])
def test_report_only_follows_complete_same_run_evidence(tmp_path, case):
    probe = tmp_path
    path = probe / "selection.txt"
    rows = _rows()
    if case == "wrong_order":
        rows[8], rows[11] = rows[11], rows[8]
    if case != "missing":
        payload = ("\n".join(rows) + "\n").encode("ascii")
        path.write_bytes(
            {"oversized": b"x" * (selection.MAX_BYTES + 1), "short": payload[:-1]}.get(
                case, payload
            )
        )
    (probe / "job.scr").write_text("\n".join(selection.commands(probe)))
    (probe / "observations.txt").write_text(
        "source.dwg\nS:A:INSERT\nU:S:1:ENTGET_NIL\nS:B:OTHER\nS:C:TEXT\n"
        "U:S:4:ENTGET_NIL\nS:D:INSERT\nE:A:INSERT:1,2,3\n"
    )
    evidence = {k: checked_digest(probe / k) for k in ("job.scr", "observations.txt")}
    _, identity_sha = record(probe / "entity-identity.json", dict(evidence=evidence))
    proof = record(
        probe / "verification.json",
        dict(
            matched_identifiers=2, source_sha256="a" * 64, independent_identity_sha256=identity_sha
        ),
    )
    if case == "changed":
        (probe / "observations.txt").write_text("changed")
    selection.observe(probe, proof, evidence, PAIRS, len(EXPECTED))
    assert checked_digest(probe / "verification.json") == proof[1]
    report = probe / "selection.json"
    assert report.exists() is (case == "ok")
    if case == "ok":
        result = json.loads(report.read_bytes())
        assert (
            result["raw_sha256"] == checked_digest(path)
            and result["verification_sha256"] == proof[1]
        )
        assert result["result"]["status"] == "confirmed" and result["review_only"]
        assert not any(
            result[key]
            for key in (
                "ok",
                "retry",
                "write_authorized",
                "engineering_verified",
                "complete_database",
                "signoff_verified",
                "plot_verified",
                "geometry_verified",
                "btr_validity_verified",
            )
        )
