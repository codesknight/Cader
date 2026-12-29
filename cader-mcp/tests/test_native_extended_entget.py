"""A bounded extended read is neither a retry of import nor permission to edit."""

import json
import re
from pathlib import Path

import pytest

from cader_mcp import native_entity_identity as identity
from cader_mcp import native_extended_entget as probe
from cader_mcp import native_reference_blkrefs as reverse
from cader_mcp import native_reference_selection as selection
from cader_mcp.native_failure_summary import checked_digest, record

MODE = "source.dwg:0:4"
PILOT = "P:0:1:PASS:PASS"
HEAD = ["B:0:1", "B:1:1", "B:2:1", "C:0:0", "C:1:1"]
END = ["DONE", MODE, "END"]
EXPECTED = [("C", "1"), ("C", "1"), ("C", "0"), ("C", "0"), *(("T", str(i)) for i in range(5))]
PRIOR = [MODE, PILOT, *HEAD, *(f"T:{i}:-" for i in range(5)), *END]
OTHER = [MODE, *HEAD, "O:2:ACAD_TABLE:2:?:2", "O:3:HATCH:-:-:-", *END]
FULL = [MODE, PILOT, *(f"T:{i}:NIL" for i in range(5)), *END]


@pytest.mark.parametrize("state", probe.STATES)
def test_one_status_per_token_without_raw_values(state):
    rows = FULL.copy()
    rows[2] = f"T:0:{state}"
    result = probe._parse(rows, PRIOR, EXPECTED)
    assert result["controls_verified"] and result["attempted"] == 5
    assert sum(result["outcomes"].values()) == 5
    assert result["outcomes"]["nil"] == (5 if state == "NIL" else 4)
    assert result["outcomes"][state.lower()] > 0


@pytest.mark.parametrize("state", probe.FAILURES)
def test_no_control_or_partial_run_never_passes(state):
    assert probe._parse([MODE, state, MODE, "END"], PRIOR, EXPECTED) == dict(
        status=state.lower(), controls_verified=False
    )
    with pytest.raises(ValueError):
        probe._parse([MODE, PILOT, "T:0:NIL", state, MODE, "END"], PRIOR, EXPECTED)


@pytest.mark.parametrize(
    "index,replacement",
    [
        (0, "source.dwg:1:4"),
        (1, "P:1:0:PASS:PASS"),
        (1, "P:0:1:PASS:MISS"),
        (1, "P:0:0:PASS:PASS"),
        (2, "T:1:NIL"),
        (2, "T:00:NIL"),
        (2, "T:0:OTHER"),
        (2, "T:0:EMPTY:raw"),
        (3, "T:1:private"),
        (-4, "T:5:NIL"),
        (-3, "BUDGET"),
        (-2, "source.dwg:0:0"),
        (-1, "trailing"),
    ],
)
def test_malformed_or_substituted_rows_are_rejected(index, replacement):
    lines = FULL.copy()
    lines[index] = replacement
    with pytest.raises(ValueError):
        probe._parse(lines, PRIOR, EXPECTED)


def test_partials_duplicates_and_wrong_count_fail_closed():
    for i in range(len(FULL)):
        with pytest.raises(ValueError):
            probe._parse(FULL[:i] + FULL[i + 1 :], PRIOR, EXPECTED)
        with pytest.raises(ValueError):
            probe._parse(FULL[:i] + FULL[i : i + 1] + FULL[i:], PRIOR, EXPECTED)
    with pytest.raises(ValueError):
        probe._parse(FULL, PRIOR[:-4] + END, EXPECTED[:-1])
    changed = PRIOR.copy()
    changed[2] = "B:0:2"
    changed[-4] = "T:4:0"
    with pytest.raises(ValueError):
        probe._parse(FULL, changed, EXPECTED)


def test_only_in_current_bound_process_no_lookup_and_one_read_per_entry():
    folder = Path("private/identity-check")
    options = dict(
        crosscheck=True,
        controls=[0, 1],
        selection=True,
        names=True,
        model_names=True,
        bands=True,
        origin=True,
        paper_names=True,
        presence=True,
        blkrefs=True,
        other_types=True,
    )
    old = identity.commands(folder, **options)
    new = identity.commands(folder, extended=True, **options)
    extra = probe.commands(folder)
    audit = old.index("_.AUDIT") - 3
    assert new == old[:audit] + extra + old[audit:]
    for key in options:
        partial = {k: v for k, v in options.items() if k != key}
        assert identity.commands(folder, extended=True, **partial) == identity.commands(
            folder, **partial
        )
    assert all(
        line.isascii() and len(line) < 255 and line.count("(") == line.count(")") for line in extra
    )
    definitions = re.findall(r"\(defun ([^ ]+)", " ".join(new))
    assert len(definitions) == len(set(definitions))
    code = "\n".join(extra).lower()
    assert (
        code.count("(open ") == 2 and '(open xo-file "r")' in code and '(open xe-file "w")' in code
    )
    assert code.count("(xe-read e)") == 2 and code.count("'entget") == 1
    assert code.count('(list e \'("*"))') == 1 and code.count("(entget e)") == 1
    assert code.count("(xe-one p)") == 1 and "(foreach p (reverse ni-ids)" in code
    assert "(nr-bound)" in code and "(/= nx-i 5)" in code and "(xe-pair (cadr p))" in code
    assert '(member "s:" a)' in code and '(member "e:" a)' in code
    assert "(xr-at a 330)" in code and "acdbblockreference" in code and "(xr-at d -1)" in code
    assert not any(
        k in code
        for k in (
            "handent",
            "tblobjname",
            "entnext",
            "vlax",
            "entmod",
            "entmake",
            "entdel",
            "getenv",
            "setvar",
            "(eval",
            "(command",
            "(read ",
            "(load",
            "save",
            "1005",
        )
    )
    for path in ('bad"x', "a\nb", "%path%", "x" * 255):
        with pytest.raises(ValueError):
            probe.commands(Path(path))


def _fixture(folder, raw=FULL, *, extended=True, inject=False):
    observed = [
        "source.dwg",
        "S:1:INSERT",
        "S:2:INSERT",
        "S:3:OTHER",
        "S:4:OTHER",
        *(f"U:S:{i}:ENTGET_NIL" for i in range(4, 9)),
        "E:1:INSERT:",
        "E:2:INSERT:",
        "E:3:OTHER:",
        "E:4:OTHER:",
        *(f"U:E:{i}:ENTGET_NIL" for i in range(4, 9)),
        "END",
    ]
    pairs = {str(i): (i + 4, i + 4) for i in range(5)}
    selection_rows = [
        MODE,
        "S:9",
        *(f"F:{key}:{v}" for key, v in zip(selection.FILTERS, [7, 2, 7, 2, 6], strict=True)),
        "0:C:11:10101",
        "1:C:10:10010",
        "2:C:00:01010",
        "3:C:01:01100",
        *(f"{i + 4}:T:{i}:10101" for i in range(5)),
        *END,
    ]
    for file, rows in (
        ("observations", observed),
        ("blkrefs", PRIOR),
        ("selection", selection_rows),
        ("other-types", OTHER),
        ("extended", raw),
    ):
        if rows is not None:
            (folder / f"{file}.txt").write_text("\n".join(rows) + "\n", "ascii")
    script = reverse._script(folder, EXPECTED, other_types=True, extended=extended)
    (folder / "job.scr").write_bytes((b"(princ)\n" if inject else b"") + script)
    _, digest = record(folder / "entity-identity.json", dict(ok=False))
    verified = record(
        folder / "verification.json",
        dict(independent_identity_sha256=digest, matched_identifiers=5, source_sha256="a" * 64),
    )
    hashes = {k: checked_digest(folder / k) for k in ("observations.txt", "job.scr")}
    selected = selection.observe(folder, verified, hashes, pairs, len(EXPECTED))
    assert selected
    reverse.seal(folder, selected, pairs, len(EXPECTED), other_types=True, extended=extended)


def test_seal_binds_complete_chain_including_script_and_other(tmp_path):
    _fixture(tmp_path)
    parent = tmp_path / "other-types.json"
    report = json.loads((tmp_path / "extended.json").read_bytes())
    assert report == {
        **json.loads(parent.read_bytes()),
        "schema": "cader.native-extended-entget.v1",
        "scope": "existing_unreadable_identity_only",
        "other_types_sha256": checked_digest(parent),
        "raw_sha256": checked_digest(tmp_path / "extended.txt"),
        "result": probe._parse(FULL, PRIOR, EXPECTED),
    }
    assert report["review_only"] and not any(
        report[k]
        for k in (
            "write_authorized",
            "engineering_verified",
            "signoff_verified",
            "btr_validity_verified",
            "complete_database",
            "ok",
            "retry",
        )
    )
    assert report["result"]["outcomes"]["nil"] == 5


@pytest.mark.parametrize(
    "opts",
    [
        dict(raw=None),
        dict(raw=FULL[:-1]),
        dict(raw=["x" * 1024]),
        dict(raw=[MODE, "unverified", MODE, "END"]),
        dict(inject=True),
        dict(extended=False),
    ],
)
def test_missing_transcript_or_earlier_script_does_not_produce_new_evidence(tmp_path, opts):
    _fixture(tmp_path, **opts)
    assert (tmp_path / "verification.json").exists()
    assert not (tmp_path / "extended.json").exists()
    assert (tmp_path / "other-types.json").exists() != opts.get("inject", False)


@pytest.mark.parametrize(
    "file",
    [
        "other-types.json",
        "other-types.txt",
        "blkrefs.json",
        "blkrefs.txt",
        "job.scr",
        "selection.json",
        "observations.txt",
    ],
)
def test_optional_step_rejects_changed_bindings(tmp_path, monkeypatch, file):
    real = probe.seal

    def changed(folder, *args):
        with (folder / file).open("ab") as stream:
            stream.write(b" ")
        real(folder, *args)

    monkeypatch.setattr(probe, "seal", changed)
    _fixture(tmp_path)
    assert not (tmp_path / "extended.json").exists()
