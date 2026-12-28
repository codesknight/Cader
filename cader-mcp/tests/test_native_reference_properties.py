"""Offline controls, failure isolation and binding for the optional property scan."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_dwg as dwg
from cader_mcp import native_entity_identity as identity
from cader_mcp import native_entity_slots as slots
from cader_mcp import native_identity_check as check
from cader_mcp import native_reference_properties as props
from cader_mcp.native_failure_summary import checked_digest, record

MODE = "source.dwg:0:4"


def _rows(controls=2, n=2):
    return [
        MODE,
        "READY",
        *(f"C:{i}:{k}:MATCH" for k in props.KEYS for i in range(controls)),
        *(f"T:{i}:{k}:VALUE" for i in range(n) for k in props.KEYS),
        MODE,
        "END",
    ]


def test_probe_uses_bounded_controls_after_matching_and_before_audit():
    probe = Path(".cader/runs") / ("engineering-" + "e" * 36) / "dwg-read" / "identity-check"
    script = identity.commands(probe, crosscheck=True, controls=[499998, 499999])
    assert all(c.isascii() and len(c) < 255 and c.count("(") == c.count(")") for c in script)
    content = "\n".join(script)
    assert content.index("(close nx-out)") < content.index("'np-open") < content.index("_.AUDIT")
    assert content.index("(foreach k np-fields (np-test k))") < content.index("(reverse ni-ids)")
    assert "(member k np-keys)" in content and "(np-bound)" in content
    assert content.count("'getpropertyvalue") == 1
    assert "(vl-catch-all-apply 'getpropertyvalue (list e k))" in content
    assert "((null (type getpropertyvalue)) (np-direct))" in content
    assert '(np-call (car a) "Position" (cadr a))' in content
    assert '(member np-status \'("READY" "DIRECT_MATCH"))' in content
    assert f"(> nx-i {props.LIMIT})" in content and f"(+ np-start {props.BUDGET_MS})" in content
    assert "(vl-catch-all-apply 'np-open nil)" in content and content.count("(np-time)") == 2
    assert "np-indices '(499998 499999)" in content
    assert all(
        forbidden not in content.lower()
        for forbidden in (
            "vlax",
            "load-com",
            "entmod",
            "entdel",
            "entmake",
            "dumpallproperties",
            "setpropertyvalue",
            "setvar",
            "(command",
            "_.save",
            "_yes",
            "netload",
        )
    )
    assert "np-run" not in "\n".join(identity.commands(probe, controls=[1]))
    original = "\n".join(identity.commands(probe, crosscheck=True))
    assert "np-run" not in original and "nx-seen" not in original
    assert '(strcat (itoa nx-i) ":" (nx-lookup nx-h))' in original
    assert identity.commands(probe, crosscheck=True, controls=[]) == identity.commands(
        probe, crosscheck=True
    )
    assert len(("\r\n".join(_rows(2, props.LIMIT)) + "\r\n").encode()) < props.MAX_BYTES


@pytest.mark.parametrize("bad", [[], [1, 1], [2, 1], [1, 2, 3], [500000], [-1], [True], ['1")']])
def test_no_unbound_control_interpolation(tmp_path, bad):
    assert props.commands(tmp_path, bad) == []


@pytest.mark.parametrize(
    "status",
    [
        "HOST_MISSING",
        "UNSUPPORTED",
        "NO_CONTROL",
        "NO_TIMER",
        "LIMIT",
        "DIRECT_ERROR",
        "DIRECT_NIL",
        "DIRECT_TYPE",
        "DIRECT_BUDGET",
        "DIRECT_MISMATCH",
    ],
)
def test_host_or_limit_never_means_fields_were_attempted(status):
    n = props.LIMIT + 1 if status == "LIMIT" else 5
    result = props._parse([MODE, status, MODE, "END"], n, 1)
    assert result == dict(status=status.lower(), attempted=0, not_attempted=n * len(props.KEYS))
    with pytest.raises(ValueError):
        props._parse([MODE, status, "C:0:Position:MATCH", MODE, "END"], n, 1)


def test_a_missing_symbol_must_pass_the_direct_control_before_any_other_test():
    rows = _rows()
    rows[1] = "DIRECT_MATCH"
    assert props._parse(rows, 2, 2)["direct_control_match"]
    rows[2] = "C:0:Position:NIL"
    rows = [r.replace("Position:VALUE", "Position:SKIP") for r in rows]
    with pytest.raises(ValueError):
        props._parse(rows, 2, 2)
    rows[1] = "DIRECT_NIL"
    with pytest.raises(ValueError):
        props._parse(rows, 2, 2)


def test_every_control_must_match_before_querying_a_key():
    rows = _rows()
    rows[3] = "C:1:Position:MISMATCH"
    with pytest.raises(ValueError):
        props._parse(rows, 2, 2)
    rows = [line.replace("Position:VALUE", "Position:SKIP") for line in rows]
    rows[rows.index("T:0:Rotation:VALUE")] = "T:0:Rotation:ERROR"
    rows[rows.index("T:0:Normal:VALUE")] = "T:0:Normal:NIL"
    rows[rows.index("T:1:Normal:VALUE")] = "T:1:Normal:TYPE"
    result = props._parse(rows, 2, 2)
    assert result["status"] == "observed"
    assert result["calibrated_keys"] == sorted(set(props.KEYS) - {"Position"})
    assert result["target_states"]["Position"] == {"SKIP": 2}
    assert result["target_states"]["Normal"] == {"NIL": 1, "TYPE": 1}
    assert result["target_states"]["Rotation"] == {"ERROR": 1, "VALUE": 1}
    assert result["completed"] == 10 and result["not_attempted"] == 2
    all_failed = [s.replace(":MATCH", ":ERROR").replace(":VALUE", ":SKIP") for s in _rows()]
    result = props._parse(all_failed, 2, 2)
    assert result["status"] == "no_matching_controls" and result["completed"] == 0


def test_after_a_timeout_all_later_calls_must_stop():
    rows = _rows()
    i = rows.index("T:0:Normal:VALUE")
    rows[i] = "T:0:Normal:BUDGET"
    with pytest.raises(ValueError):
        props._parse(rows, 2, 2)
    result = props._parse(rows[:i] + [r.replace(":VALUE", ":BUDGET") for r in rows[i:]], 2, 2)
    assert result["status"] == "budget_exceeded" and result["budget_unconfirmed"] == 9
    assert result["completed"] == 3


@pytest.mark.parametrize(
    "bad",
    [
        _rows()[1:],
        _rows()[:-1],
        [*_rows(), "END"],
        ["other.dwg:0:4", *_rows()[1:]],
        [*_rows()[:-2], "source.dwg:1:4", "END"],
        [*_rows()[:-2], "source.dwg:0:0", "END"],
        [MODE, "LIMIT", MODE, "END"],
        [MODE, "UNBOUND", MODE, "END"],
        [MODE, "READY", "C:1:Position:MATCH", *_rows()[3:]],
        [MODE, "READY", "C:0:Secret:MATCH", *_rows()[3:]],
        [*_rows()[:-3], "T:1:BlockTableRecord:VALUE:other", MODE, "END"],
        [*_rows()[:-3], "T:1:BlockTableRecord:SKIP", MODE, "END"],
        [*_rows()[:-3], "T:0:BlockTableRecord:VALUE", MODE, "END"],
    ],
)
def test_cannot_substitute_result_rows(bad):
    with pytest.raises(ValueError):
        props._parse(bad, 2, 2)


def _write_scan(folder, script):
    (folder / "job.scr").write_text("\n".join([*script, "_.QUIT", "_Y", ""]), encoding="ascii")
    (folder / "observations.txt").write_text(
        "source.dwg\nU:S:0:ENTGET_NIL\nS:A:INSERT\nU:S:2:ENTGET_NIL\n"
        "E:A:INSERT:1,2,3\nU:E:1:ENTGET_NIL\nU:E:2:ENTGET_NIL\nEND\n"
    )
    (folder / "slots.txt").write_text(
        "source.dwg\nS:BEGIN:3\nS:0:ENTGET_NIL\nS:1:OK\nS:2:ENTGET_NIL\nS:END:3\n"
        "E:BEGIN\nE:0:OK\nE:1:ENTGET_NIL\nE:2:ENTGET_NIL\nE:END:3\nEND\n"
    )
    (folder / "identity.txt").write_text(
        "source.dwg\nBOUND\nS:0:0:0\nS:2:1:1\nE:1:1:1\nE:2:0:0\nEND\n"
    )
    (folder / "identity-audit.txt").write_text(f"{MODE}\n{MODE}\nEND\n")
    (folder / "console.log").write_text(
        "_.AUDIT\n_No\nAcDbBlockReference(D3)\n BTR Id invalid\n"
        "AcDbBlockReference(FF)\n BTR Id invalid\n"
        "共发现 2 个错误，已修复 0 个\n已删除 0 个对象\n_.QUIT",
        encoding="utf-16le",
    )


@pytest.mark.parametrize(
    "case", ["valid", "old", "short", "no_newline", "large", "broken", "unmatched"]
)
def test_optional_scan_follows_an_independent_verified_mapping(tmp_path_factory, monkeypatch, case):
    monkeypatch.chdir(tmp_path_factory.mktemp("np"))
    work = Path(".cader/runs/example/dwg-read").resolve()
    first, second = work / "model-only", work / "identity-check"
    first.mkdir(parents=True)
    source = work.parent / "fresh.dwg"
    for file in [source, work / "source.dwg", first / "source.dwg"]:
        file.write_bytes(b"AC1021" + b" " * 100)
    sha = checked_digest(source)
    (work / "native.txt").write_text("source.dwg\nA:INSERT\nEND\n")
    (work / "database.dxf").write_bytes(b"incomplete")
    survey = {"A": "INSERT"}
    capture = dict(insert="D3", prefix=[("A", "INSERT")])
    cut = record(
        work / "truncation.json",
        dict(
            location=dict(
                section="ENTITIES",
                owner_kind="model_space",
                entity="INSERT",
                interrupted_in_survey=False,
            ),
            survey_sha256=checked_digest(work / "native.txt"),
            incomplete_dxf_sha256=checked_digest(work / "database.dxf"),
        ),
    )
    script = identity.prepare(first, capture)
    _write_scan(first, script)
    base, _ = slots.inspect(first, script, None, survey, sha, cut[1])
    _, slot_sha = record(first / "entity-slots.json", base)
    bound = record(first / "entity-identity.json", identity.inspect(first, capture, base, slot_sha))
    calls = []

    def simulate(console, folder, staged, program):
        assert folder == second and checked_digest(staged) == sha
        calls.append(folder)
        assert "np-indices '(1)" in "\n".join(program)
        _write_scan(folder, program)
        matching = "1:0" if case != "unmatched" else "1:1"
        (folder / "matches.txt").write_text(f"source.dwg\n0:1\n{matching}\nEND\n")
        if case != "old":
            data = ("\n".join(_rows(1)) + "\n").encode("ascii")
            (folder / "properties.txt").write_bytes(
                {
                    "short": data[:-5],
                    "no_newline": data[:-1],
                    "large": data * 64,
                    "broken": b"\xff",
                }.get(case, data)
            )

    monkeypatch.setattr(dwg, "_command", simulate)
    if case == "unmatched":
        with pytest.raises(ValueError):
            check.verify(source, work, None, (*cut, capture), bound, survey)
    else:
        check.verify(source, work, None, (*cut, capture), bound, survey)
    assert calls == [second] and checked_digest(source) == sha
    assert (second / "verification.json").exists() is (case != "unmatched")
    assert not (work / "receipt.json").exists() and not (second / "index.json").exists()
    path = second / "properties.json"
    assert path.exists() is (case == "valid")
    if case == "valid":
        summary = json.loads(path.read_bytes())
        assert summary["raw_sha256"] == checked_digest(second / "properties.txt")
        assert summary["verification_sha256"] == checked_digest(second / "verification.json")
        assert summary["script_sha256"] == checked_digest(second / "job.scr")
        assert summary["control_count"] == 1 and summary["target_count"] == 2
        assert summary["review_only"] and not summary["btr_validity_verified"]
        assert not summary["source_field_loss_verified"] and not summary["complete_database"]
        assert not summary["ok"] and not summary["retry"] and not summary["write_authorized"]
        assert not summary["signoff_verified"] and not summary["engineering_verified"]


@pytest.mark.parametrize("file", ["job.scr", "verification.json", "properties.txt"])
def test_changed_sidecar_evidence_cannot_produce_a_report(tmp_path, monkeypatch, file):
    proof = record(
        tmp_path / "verification.json", dict(source_sha256="a" * 64, matched_identifiers=2)
    )
    (tmp_path / "job.scr").write_bytes(b"script")
    script_sha = checked_digest(tmp_path / "job.scr")
    path = tmp_path / "properties.txt"
    path.write_text("\n".join(_rows(1)) + "\n", encoding="ascii")
    prior = checked_digest(path)
    if file == "properties.txt":
        path.write_text(f"{MODE}\nHOST_MISSING\n{MODE}\nEND\n", encoding="ascii")
        monkeypatch.setattr(
            props,
            "checked_digest",
            lambda p, *args: prior if p == path else checked_digest(p, *args),
        )
    else:
        (tmp_path / file).write_bytes(b"changed")
    props.observe(tmp_path, proof, script_sha, [0])
    assert not (tmp_path / "properties.json").exists()
