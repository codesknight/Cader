"""Only literal, calibrated BLOCK_RECORD observations are eligible for sealing."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_entity_identity as identity
from cader_mcp import native_reference_blkrefs as probe
from cader_mcp import native_reference_selection as selection
from cader_mcp.native_failure_summary import checked_digest, record

MODE = "source.dwg:0:4"
EXPECTED = [("C", "0"), ("C", "1"), ("C", "1"), ("C", "1"), ("T", "1"), ("T", "0")]
PAIRS = {"1": (4, 5), "0": (5, 4)}
FULL = [
    MODE,
    "P:1:3:PASS:PASS",
    "B:0:3",
    "B:1:2",
    "C:1:0",
    "C:2:0",
    "C:3:1",
    "T:0:-",
    "T:1:1",
    "DONE",
    MODE,
    "END",
]


def test_separate_anchored_links_never_assert_validity():
    assert probe._parse(FULL, EXPECTED) == dict(
        status="done", control_count=3, block_records=2, links=5
    )
    missing = FULL.copy()
    missing[8] = "T:1:-"
    assert probe._parse(missing, EXPECTED) == probe._parse(FULL, EXPECTED)


@pytest.mark.parametrize(
    "status,head",
    [
        ("NO_GROUP", ["P:1:3:NONE:NONE"]),
        ("NO_GROUP", ["P:1:3:PASS:NONE"]),
        ("CONFLICT", ["P:1:3:MISS:PASS"]),
        ("BUDGET", ["P:1:3:PASS:PASS"]),
        ("NO_BTR", []),
        ("NO_CONTROL", []),
        ("LIMIT", []),
        ("UNBOUND", []),
        ("NO_TIMER", []),
        ("MALFORMED", []),
        ("ERROR", []),
    ],
)
def test_no_data_or_incomplete_scan_never_means_absence(status, head):
    assert probe._parse([MODE, *head, status, MODE, "END"], EXPECTED) == dict(status=status.lower())
    with pytest.raises(ValueError):
        probe._parse([MODE, *head, "T:0:-", status, MODE, "END"], EXPECTED)


@pytest.mark.parametrize(
    "idx,mutation",
    [
        (0, "source.dwg:1:4"),
        (10, "source.dwg:0:0"),
        (11, "trailing"),
        (1, "P:2:3:PASS:PASS"),
        (1, "P:1:2:PASS:PASS"),
        (1, "P:1:3:MISS:PASS"),
        (1, "P:1:3:PASS:NONE"),
        (1, "P:1:3:PASS:UNKNOWN"),
        (2, "B:1:3"),
        (2, "B:0:01"),
        (2, "B:0:1535"),
        (3, "B:1:1"),
        (4, "C:2:0"),
        (5, "C:2:1"),
        (5, "C:2:2"),
        (6, "C:3:0"),
        (6, "C:3:PRIVATE"),
        (7, "T:1:-"),
        (7, "T:0:2"),
        (8, "T:1:1:1"),
        (8, "T:1:01"),
        (8, "T:01:-"),
        (9, "NO_GROUP"),
        (9, "BUDGET"),
    ],
)
def test_corruption_fails_closed(idx, mutation):
    lines = FULL.copy()
    lines[idx] = mutation
    with pytest.raises(ValueError):
        probe._parse(lines, EXPECTED)


def test_missing_repeated_or_uncontrolled_rows_fail_closed():
    for i in range(len(FULL)):
        with pytest.raises(ValueError):
            probe._parse(FULL[:i] + FULL[i + 1 :], EXPECTED)
        with pytest.raises(ValueError):
            probe._parse(FULL[:i] + FULL[i : i + 1] + FULL[i:], EXPECTED)
    rows = FULL.copy()
    rows[7] = "T:0:2"
    rows.insert(4, "B:2:1")
    with pytest.raises(ValueError):
        probe._parse(rows, EXPECTED)
    with pytest.raises(ValueError):
        probe._parse([MODE, "NO_GROUP", MODE, "END"], EXPECTED)


def test_old_script_unchanged_standalone_flag_inert():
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
    )
    old = identity.commands(folder, **opts)
    new = identity.commands(folder, blkrefs=True, **opts)
    extra = probe.commands(folder)
    audit = old.index("_.AUDIT") - 3
    assert new == old[:audit] + extra + old[audit:]
    for key in opts:
        partial = {k: v for k, v in opts.items() if k != key}
        assert identity.commands(folder, blkrefs=True, **partial) == identity.commands(
            folder, **partial
        )
    text = "\n".join(extra).lower()
    assert all(
        line.isascii() and len(line) < 255 and line.count("(") == line.count(")") for line in extra
    )
    assert text.count("(open ") == 1 and "blkrefs.txt" in text and "(nr-bound)" in text
    assert "((and (= k 331) (equal xr-group 1))" in text
    assert '"{blkrefs"' in text and '"block_record"' in text
    assert text.index("(xr-pilot)") < text.index("(xr-scan n)")
    assert '(if (= (nx-id e) "unmatched")' in text
    assert not any(
        bad in text
        for bad in (
            "setvar",
            "entmod",
            "entmake",
            "entdel",
            "vlax",
            "(command",
            "(eval",
            "(load",
            "(read ",
            "handent",
            "(getenv",
        )
    )
    assert "(save" not in text
    for unsafe in ('a") (command "x', "line\nbreak", "x" * 256):
        with pytest.raises(ValueError):
            probe.commands(Path(unsafe))


def _evidence(folder, raw=FULL, inject=False):
    obs = [
        "source.dwg",
        "S:1:LINE",
        "S:2:INSERT",
        "S:3:INSERT",
        "S:4:INSERT",
        "U:S:4:ENTGET_NIL",
        "U:S:5:ENTGET_NIL",
        "E:1:LINE:",
    ]
    masks = [
        "0:C:00:01010",
        "1:C:11:10101",
        "2:C:10:10010",
        "3:C:11:10101",
        "4:T:1:10101",
        "5:T:0:10101",
    ]
    rows = [
        MODE,
        "S:6",
        *(f"F:{key}:{n}" for key, n in zip(selection.FILTERS, [5, 1, 4, 2, 4], strict=True)),
        *masks,
        "DONE",
        MODE,
        "END",
    ]
    for name, lines in (("observations.txt", obs), ("selection.txt", rows), ("blkrefs.txt", raw)):
        (folder / name).write_text("\n".join(lines) + "\n", "ascii")
    script = probe._script(folder, EXPECTED)
    (folder / "job.scr").write_bytes((b"(princ)\n" if inject else b"") + script)
    _, digest = record(folder / "entity-identity.json", dict(ok=False))
    verified = record(
        folder / "verification.json",
        dict(independent_identity_sha256=digest, matched_identifiers=2, source_sha256="a" * 64),
    )
    hashes = {k: checked_digest(folder / k) for k in ("observations.txt", "job.scr")}
    return selection.observe(folder, verified, hashes, PAIRS, len(EXPECTED))


@pytest.mark.parametrize(
    "status,lines",
    [("done", FULL), ("no_group", [MODE, "P:1:3:NONE:NONE", "NO_GROUP", MODE, "END"])],
)
def test_private_summary_bound_once_without_identifier_or_write_permission(tmp_path, status, lines):
    selected = _evidence(tmp_path, lines)
    probe.seal(tmp_path, selected, PAIRS, len(EXPECTED))
    path = tmp_path / "blkrefs.json"
    raw = path.read_bytes()
    report = json.loads(raw)
    assert report["result"]["status"] == status and report["review_only"]
    assert report["target_count"] == 2
    for field, file in (
        ("script", "job.scr"),
        ("raw", "blkrefs.txt"),
        ("selection", "selection.json"),
        ("observations", "observations.txt"),
        ("verification", "verification.json"),
    ):
        assert report[field + "_sha256"] == checked_digest(tmp_path / file)
    for field in (
        "btr_validity_verified",
        "write_authorized",
        "ok",
        "complete_database",
        "geometry_verified",
        "signoff_verified",
        "engineering_verified",
        "plot_verified",
        "retry",
    ):
        assert report[field] is False
    (tmp_path / "blkrefs.txt").write_text(MODE + "\nERROR\n" + MODE + "\nEND\n", "ascii")
    probe.seal(tmp_path, selected, PAIRS, len(EXPECTED))
    assert path.read_bytes() == raw


@pytest.mark.parametrize(
    "file",
    [
        "observations.txt",
        "job.scr",
        "verification.json",
        "selection.json",
        "entity-identity.json",
        "selection.txt",
        "blkrefs.txt",
        "oversize",
        "prefix",
        "missing",
    ],
)
def test_seal_rejects_changed_evidence_and_even_rehashed_injected_scripts(tmp_path, file):
    selected = _evidence(tmp_path, inject=file == "prefix")
    assert selected
    if file == "missing":
        (tmp_path / "blkrefs.txt").unlink()
    elif file == "oversize":
        (tmp_path / "blkrefs.txt").write_bytes(b"x" * (probe.MAX_BYTES + 1))
    elif file != "prefix":
        with (tmp_path / file).open("ab") as stream:
            stream.write(b" ")
    probe.seal(tmp_path, selected, PAIRS, len(EXPECTED))
    assert not (tmp_path / "blkrefs.json").exists()
    assert (tmp_path / "verification.json").exists()
