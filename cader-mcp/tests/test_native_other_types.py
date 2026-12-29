"""A constrained, supplemental read of model entities classified as OTHER."""

import json
import re
from pathlib import Path

import pytest

from cader_mcp import native_entity_identity as identity
from cader_mcp import native_other_types as other
from cader_mcp import native_reference_blkrefs as reverse
from cader_mcp import native_reference_selection as selection
from cader_mcp.native_failure_summary import checked_digest, record

MODE = "source.dwg:0:4"
OBS = [
    "S:1:OTHER",
    "S:2:INSERT",
    "S:3:INSERT",
    "S:4:INSERT",
    "U:S:4:ENTGET_NIL",
    "U:S:5:ENTGET_NIL",
    "S:7:OTHER",
]
PAIRS = {"1": (4, 5), "0": (5, 4)}
EXPECTED = [("C", "0"), ("C", "1"), ("C", "1"), ("C", "1"), ("T", "1"), ("T", "0"), ("C", "0")]
HEAD = ["B:0:2", "B:1:1", "B:2:1", "C:1:0", "C:2:0", "C:3:1"]
PRIOR = [MODE, "P:1:3:PASS:PASS", *HEAD, "T:0:-", "T:1:-", "DONE", MODE, "END"]
FULL = [MODE, *HEAD, "O:0:ACAD_TABLE:2:2:2", "O:6:HATCH:-:-:-", "DONE", MODE, "END"]


def test_whitelist_matches_and_negative_controls():
    assert other._parse(FULL, OBS, PRIOR) == dict(
        status="done",
        observed=2,
        types={"ACAD_TABLE": 1, "HATCH": 1},
        linked_types={"ACAD_TABLE": 1},
        linked=1,
        unlinked=1,
        pointer_matches=1,
        group2_matches=1,
        pointer_unresolved=0,
        group2_unresolved=0,
    )


@pytest.mark.parametrize(
    "raw,counts",
    [
        ("ACAD_TABLE:2:-:-", (0, 0, 0, 0)),
        ("ACAD_TABLE:2:?:?", (0, 0, 1, 1)),
        ("ACAD_TABLE:2:2:?", (1, 0, 0, 1)),
        ("TABLE:2:?:2", (0, 1, 1, 0)),
        ("DIMENSION:2:-:2", (0, 1, 0, 0)),
        ("UNLISTED:2:?:-", (0, 0, 1, 0)),
    ],
)
def test_type_is_independent_of_pointer_or_group2(raw, counts):
    lines = FULL.copy()
    lines[7] = "O:0:" + raw
    result = other._parse(lines, OBS, PRIOR)
    assert result["linked_types"] == {raw.split(":")[0]: 1}
    assert (
        tuple(
            result[k]
            for k in (
                "pointer_matches",
                "group2_matches",
                "pointer_unresolved",
                "group2_unresolved",
            )
        )
        == counts
    )


def test_missing_polarity_does_not_claim_calibration():
    lines = FULL.copy()
    lines[7] = "O:0:TABLE:-:-:-"
    assert other._parse(lines, OBS, PRIOR)["status"] == "insufficient_controls"
    assert other._parse(FULL[:8] + FULL[9:], OBS[:-1], PRIOR)["status"] == "insufficient_controls"


@pytest.mark.parametrize(
    "idx,replacement",
    [
        (0, "source.dwg:1:4"),
        (-2, "source.dwg:0:0"),
        (-1, "trailing"),
        (-3, "ERROR"),
        (1, "B:1:2"),
        (2, "B:1:2"),
        (4, "C:1:1"),
        (5, "C:5:0"),
        (7, "O:0:INSERT:2:2:2"),
        (7, "O:0:private:2:2:2"),
        (7, "O:0:ACAD_TABLE:02:02:02"),
        (7, "O:0:ACAD_TABLE:0:0:0"),
        (7, "O:0:ACAD_TABLE:2:1:2"),
        (7, "O:0:ACAD_TABLE:2:2:1"),
        (7, "O:0:ACAD_TABLE:2:2:2:3"),
        (7, "O:0:ACAD_TABLE:9:9:9"),
        (7, "O:0:ACAD_TABLE:-:1:-"),
        (7, "O:0:UNLISTED:2:2:2"),
        (7, "O:0:HATCH:2:-:2"),
        (7, "O:0:DIMENSION:2:2:2"),
        (7, "O:0:ACAD_TABLE:?:?:?"),
        (7, "O:4:ACAD_TABLE:2:2:2"),
        (7, "O:1:ACAD_TABLE:2:2:2"),
        (8, "O:6:SOLID:2:-:-"),
        (8, "O:0:HATCH:-:-:-"),
        (8, "O:06:HATCH:-:-:-"),
    ],
)
def test_reject_substitution_ordinal_conflicts_and_exhausted_links(idx, replacement):
    lines = FULL.copy()
    lines[idx] = replacement
    with pytest.raises(ValueError):
        other._parse(lines, OBS, PRIOR)


def test_no_reordered_missing_or_inserted_slots():
    for i in range(len(FULL)):
        with pytest.raises(ValueError):
            other._parse(FULL[:i] + FULL[i + 1 :], OBS, PRIOR)
        with pytest.raises(ValueError):
            other._parse(FULL[:i] + FULL[i : i + 1] + FULL[i:], OBS, PRIOR)
    for i, v in [
        (0, "S:1:LINE"),
        (6, "S:1:OTHER"),
        (0, "E:1:OTHER"),
        (1, "S:3:XYZ"),
        (4, "U:S:3:ENTGET_NIL"),
    ]:
        with pytest.raises(ValueError):
            other._parse(FULL, OBS[:i] + [v] + OBS[i + 1 :], PRIOR)
    with pytest.raises(ValueError):
        other._parse(FULL, OBS + [f"S:{i + 20:X}:OTHER" for i in range(other.MAX_ITEMS)], PRIOR)
    for i, v in [(1, "P:1:3:PASS:MISS"), (2, "B:0:3"), (-4, "T:1:0"), (-3, "UNBOUND")]:
        with pytest.raises(ValueError):
            other._parse(FULL, OBS, PRIOR[:i] + [v] + PRIOR[i + 1 :])


@pytest.mark.parametrize(
    "state",
    [
        "NO_TIMER",
        "UNBOUND",
        "BUDGET",
        "LIMIT",
        "ERROR",
        "NO_BTR",
        "CONFLICT",
        "MALFORMED",
        "NO_MODEL",
    ],
)
def test_failed_probe_does_not_assert_absence(state):
    assert other._parse([MODE, state, MODE, "END"], OBS, PRIOR) == {"status": state.lower()}


def test_new_script_appended_only_after_original_probes():
    folder = Path("private/identity-check")
    opts = dict(
        crosscheck=True,
        controls=[1, 2],
        selection=True,
        names=True,
        model_names=True,
        bands=True,
        origin=True,
        paper_names=True,
        presence=True,
        blkrefs=True,
    )
    old = identity.commands(folder, **opts)
    new = identity.commands(folder, other_types=True, **opts)
    extra = other.commands(folder)
    where = old.index("_.AUDIT") - 3
    assert new == old[:where] + extra + old[where:]
    for key in opts:
        flags = {k: v for k, v in opts.items() if k != key}
        assert identity.commands(folder, other_types=True, **flags) == identity.commands(
            folder, **flags
        )
    assert (
        reverse._script(folder, EXPECTED, other_types=True).splitlines()
        != reverse._script(folder, EXPECTED).splitlines()
    )
    assert all(
        line.isascii() and len(line) < 255 and line.count("(") == line.count(")") for line in extra
    )
    definitions = re.findall(r"\(defun ([^ ]+)", " ".join(new))
    assert len(set(definitions)) == len(definitions)
    code = "\n".join(extra).lower()
    assert (
        code.count("(open ") == 2 and '(open xr-file "r")' in code and '(open xo-file "w")' in code
    )
    assert '(if (= (nx-id e) "unmatched")' in code and "(nr-bound)" in code
    assert "(xr-check p)" in code and "(xr-store s)" in code and "(xo-gate)" in code
    assert "block_record" in code and "acdbblockreference" in code and "acdbtable" in code
    assert "(equal xo-model-id v)" in code and "*model_space" in code
    assert "(not xo-sub) (= k 330)" in code and "(xo-grouped nil)" in code
    assert not any(
        x in code
        for x in (
            "entmod",
            "entmake",
            "entdel",
            "save",
            "setvar",
            "vlax",
            "(command",
            "(eval",
            "(read ",
            "(load",
            "handent",
            "tblobjname",
            "getenv",
        )
    )
    for unsafe in ('x") (command "x', "x\nx", "a%path%", "x" * 255):
        with pytest.raises(ValueError):
            other.commands(Path(unsafe))


def _exercise(folder, *, raw=FULL, old=False, inject=False):
    obs = [
        "source.dwg",
        *OBS,
        "E:1:OTHER:",
        "E:2:INSERT:",
        "E:3:INSERT:",
        "E:4:INSERT:",
        "U:E:4:ENTGET_NIL",
        "U:E:5:ENTGET_NIL",
        "E:7:OTHER:",
        "END",
    ]
    masks = [
        "0:C:00:01010",
        "1:C:11:10101",
        "2:C:10:10010",
        "3:C:11:10101",
        "4:T:1:10101",
        "5:T:0:10101",
        "6:C:00:01010",
    ]
    rows = [
        MODE,
        "S:7",
        *(f"F:{key}:{v}" for key, v in zip(selection.FILTERS, [5, 2, 4, 3, 4], strict=True)),
        *masks,
        "DONE",
        MODE,
        "END",
    ]
    for file, lines in (
        ("observations.txt", obs),
        ("selection.txt", rows),
        ("blkrefs.txt", PRIOR),
        ("other-types.txt", raw),
    ):
        if lines is not None:
            (folder / file).write_text("\n".join(lines) + "\n", "ascii")
    script = reverse._script(folder, EXPECTED, other_types=not old)
    (folder / "job.scr").write_bytes((b"(princ)\n" if inject else b"") + script)
    _, digest = record(folder / "entity-identity.json", dict(ok=False))
    verified = record(
        folder / "verification.json",
        dict(independent_identity_sha256=digest, matched_identifiers=2, source_sha256="a" * 64),
    )
    evidence = {k: checked_digest(folder / k) for k in ("observations.txt", "job.scr")}
    selected = selection.observe(folder, verified, evidence, PAIRS, len(EXPECTED))
    assert selected
    reverse.seal(folder, selected, PAIRS, len(EXPECTED), other_types=not old)


def test_v7_binding_no_raw_entities_or_authority(tmp_path):
    _exercise(tmp_path)
    path = tmp_path / "other-types.json"
    report = json.loads(path.read_bytes())
    prior = json.loads((tmp_path / "blkrefs.json").read_bytes())
    assert report == {
        **prior,
        "schema": "cader.native-other-types.v1",
        "scope": "readable_model_other_only",
        "blkrefs_sha256": checked_digest(tmp_path / "blkrefs.json"),
        "raw_sha256": checked_digest(tmp_path / "other-types.txt"),
        "result": other._parse(FULL, OBS, PRIOR),
    }
    assert report["review_only"] and not any(
        report[k]
        for k in (
            "write_authorized",
            "ok",
            "retry",
            "complete_database",
            "engineering_verified",
            "btr_validity_verified",
            "plot_verified",
            "signoff_verified",
        )
    )
    assert "S:1:" not in path.read_text() and "O:0:" not in path.read_text()


@pytest.mark.parametrize(
    "opts",
    [
        dict(old=True),
        dict(raw=None),
        dict(raw=FULL[:-1]),
        dict(raw=["x" * other.MAX_BYTES]),
        dict(raw=[MODE, "private", MODE, "END"]),
        dict(inject=True),
    ],
)
def test_absent_or_invalid_extension_never_invalidates_old_identity(tmp_path, opts):
    _exercise(tmp_path, **opts)
    assert (tmp_path / "verification.json").exists()
    assert (tmp_path / "blkrefs.json").exists() != opts.get("inject", False)
    assert not (tmp_path / "other-types.json").exists()


@pytest.mark.parametrize(
    "key", ["blkrefs.json", "blkrefs.txt", "job.scr", "observations.txt", "selection.json"]
)
def test_reject_tampered_chain_after_parent_sealed(tmp_path, monkeypatch, key):
    real = other.seal

    def tamper(folder, *args):
        with (folder / key).open("ab") as stream:
            stream.write(b" ")
        real(folder, *args)

    monkeypatch.setattr(other, "seal", tamper)
    _exercise(tmp_path)
    assert not (tmp_path / "other-types.json").exists()
