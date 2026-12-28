"""Offline tests for anonymous, calibrated block-name membership predicates."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_entity_identity as identity
from cader_mcp import native_reference_names as names
from cader_mcp import native_reference_selection as selection
from cader_mcp.native_failure_summary import checked_digest, record

MODE = "source.dwg:0:4"
GROUPS = ["0", "1", "1", "0"]
TARGETS = ["1001", "0101"]


def _selection(n):
    size = n + 2
    return [
        MODE,
        f"S:{size + 2}",
        f"F:insert:{size + 1}",
        "F:not_insert:1",
        f"F:default_layer:{size}",
        "F:other_layer:2",
        f"F:intersection:{size}",
        "0:C:10:10010",
        "1:T:0:10101",
        "2:C:00:01010",
        *(f"{i + 3}:C:11:10101" for i in range(n)),
        f"{n + 3}:T:1:10101",
        "DONE",
        MODE,
        "END",
    ]


def _rows(groups=GROUPS, targets=TARGETS, bad=None):
    size = len(set(groups) - {"-"})
    masks = ["".join("10" if s == str(k) else "01" for k in range(size)) for s in groups]
    if bad:
        masks[bad[0]] = bad[1]
    cols = [sum(mask[i] == "1" for mask in [*masks, *targets]) for i in range(size * 2)]
    return [
        MODE,
        f"N:{size}",
        *(f"F:{i}:{cols[2 * i]}:{cols[2 * i + 1]}" for i in range(size)),
        f"1:T:0:{targets[0]}",
        *(f"{i + 3}:C:{s}:{mask}" for i, (s, mask) in enumerate(zip(groups, masks, strict=True))),
        f"{len(groups) + 3}:T:1:{targets[1]}",
        "DONE",
        MODE,
        "END",
    ]


def test_candidates_are_not_source_btr_proofs():
    result = names._parse(_rows(), _selection(4))
    assert result == dict(
        status="observed",
        classes=2,
        controls=4,
        skipped_controls=0,
        calibrated_classes=2,
        single_match=1,
        no_match=1,
        unknown=0,
    )


@pytest.mark.parametrize("first", ["1010", "1101", "0001"])
def test_multiple_or_conflicting_predicates_do_not_resolve_targets(first):
    result = names._parse(_rows(targets=[first, "1001"]), _selection(4))
    assert result["unknown"] == 1 and result["single_match"] == 1
    assert not result["no_match"] and result["status"] == "unconfirmed"


def test_skipped_names_never_supply_controls_or_turn_absence_into_a_negative():
    result = names._parse(_rows([*GROUPS, "-"]), _selection(5))
    assert result["skipped_controls"] == 1 and result["calibrated_classes"] == 2
    assert result["single_match"] == 1 and result["unknown"] == 1 and not result["no_match"]
    insufficient = names._parse(_rows(["0", "1", "0", "-"]), _selection(4))
    assert insufficient["calibrated_classes"] == 0 and insufficient["unknown"] == 2
    ambiguous = names._parse(_rows([*GROUPS, "-"], bad=(4, "1001")), _selection(5))
    assert ambiguous["calibrated_classes"] == 1 and ambiguous["unknown"] == 2


@pytest.mark.parametrize("state", ["NIL", "ERROR", "TYPE"])
def test_missing_selection_is_not_a_nonmatch(state):
    rows = _rows()
    rows[2] = "F:0:" + state + ":3"
    for i in range(4, len(rows) - 3):
        prefix, mask = rows[i].rsplit(":", 1)
        rows[i] = prefix + ":-" + mask[1:]
    result = names._parse(rows, _selection(4))
    assert result["calibrated_classes"] == 1 and result["unknown"] == 2
    rows[4] = "1:T:0:0001"
    with pytest.raises(ValueError):
        names._parse(rows, _selection(4))


def test_no_unconfirmed_class_can_be_silently_filtered_out():
    rows = _rows()
    rows[2] = "F:0:2:4"
    result = names._parse(rows, _selection(4))
    assert result["calibrated_classes"] == 1 and result["unknown"] == 2
    rows = _rows(bad=(1, "1001"))
    result = names._parse(rows, _selection(4))
    assert result["calibrated_classes"] == 0 and result["unknown"] == 2


@pytest.mark.parametrize(
    "index,wrong",
    [
        (0, "other.dwg:0:4"),
        (-2, "source.dwg:1:4"),
        (-2, "source.dwg:0:0"),
        (-1, ""),
        (1, "N:10"),
        (1, "N:1"),
        (1, "N:02"),
        (2, "F:0:0:3"),
        (2, "F:1:3:3"),
        (3, "F:1:8:2"),
        (4, "1:T:1:1001"),
        (5, "3:C:1:1001"),
        (6, "3:C:1:0110"),
        (6, "4:C:label:0110"),
        (6, "4:C:1:011"),
        (6, "4:C:1:--10"),
        (6, "4:C:1:0110:extra"),
        (6, "2:C:1:0110"),
        (6, "4:T:1:0110"),
    ],
)
def test_malformed_streams_are_rejected(index, wrong):
    rows = _rows()
    rows[index] = wrong
    with pytest.raises(ValueError):
        names._parse(rows, _selection(4))


@pytest.mark.parametrize("why", ["NO_TIMER", "UNBOUND", "LIMIT", "BUDGET", "ERROR", "NO_CONTROL"])
def test_failures_return_only_status_even_if_an_intermediate_mask_looks_positive(why):
    assert names._parse([*_rows()[:-3], why, MODE, "END"], _selection(4)) == {"status": why.lower()}


def test_bounds_and_prior_programs_are_preserved(tmp_path):
    assert identity.prepare(tmp_path, {"insert": "BF"}) == identity.setup_commands()
    folder = Path("private/identity-check")
    args = dict(crosscheck=True, selection=True, controls=[1])
    old = identity.commands(folder, **args)
    new = identity.commands(folder, names=True, **args)
    extra = names.commands(folder)
    at = new.index(extra[0])
    assert new == [*old[:at], *extra, *old[at:]]
    assert at > next(i for i, line in enumerate(new) if "'close (list nr-out)" in line)
    assert new.index("_.AUDIT") > at + len(extra)
    assert all(
        line.isascii() and len(line) < 255 and line.count("(") == line.count(")") for line in new
    )
    assert not any("nm-" in s for s in identity.commands(folder, names=True))
    text = "\n".join(extra)
    assert "(cons 2 name)" in text and "(nr-mask (car p))" in text
    assert "(nm-check) (if (nm-time) (nm-predicates))" in text
    assert "(vl-catch-all-apply 'nm-safe" in text and "(equal (chr n) c)" in text
    assert "(read-line nm-in)" in text and "(nr-bound)" in text
    assert f"(>= i {names.MAX_CLASSES})" in text and f"(> nm-size-n {names.MAX_ITEMS})" in text
    assert not any(
        part in text.lower()
        for part in (
            "(eval ",
            "(read ",
            "vlax",
            "netload",
            "entmod",
            "entdel",
            "entmake",
            "saveas",
            "setvar",
            "(command",
            "vl-load-com",
            "(write-line name",
            "(write-line s ",
            "(write-line k ",
        )
    )
    groups = [str(i % 9) for i in range(names.MAX_ITEMS - 2)]
    rows = _rows(groups, ["01" * 9] * 2)
    assert len(("\r\n".join(rows) + "\r\n").encode()) < names.MAX_BYTES
    assert names._parse(rows, _selection(len(groups)))["calibrated_classes"] == 9
    with pytest.raises(ValueError):
        names._parse(_rows(groups + ["0"], ["01" * 9] * 2), _selection(len(groups) + 1))


@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "missing",
        "unbound",
        "oversize",
        "changed",
        "different",
        "partial",
        "duplicate_key",
        "stray_space",
        "nested",
    ],
)
def test_optional_report_requires_verified_identity_and_confirmed_selection(tmp_path, case):
    report = tmp_path / "names.json"
    path = tmp_path / "names.txt"
    pairs = {"0": (1, 2), "1": (7, 4)}
    (tmp_path / "job.scr").write_text("\n".join(names.commands(tmp_path)), encoding="utf8")
    (tmp_path / "observations.txt").write_text(
        "source.dwg\nS:A:INSERT\nU:S:1:ENTGET_NIL\nS:B:OTHER\n"
        "S:C:INSERT\nS:D:INSERT\nS:E:INSERT\nS:F:INSERT\nU:S:7:ENTGET_NIL\nE:B:OTHER:\n"
    )
    evidence = {k: checked_digest(tmp_path / k) for k in ("observations.txt", "job.scr")}
    _, sha = record(tmp_path / "entity-identity.json", dict(evidence=evidence))
    proof = record(
        tmp_path / "verification.json",
        dict(source_sha256="a" * 64, matched_identifiers=2, independent_identity_sha256=sha),
    )
    prior = tmp_path / "selection.txt"
    rows = _selection(4)
    if case == "partial":
        rows[2] = "F:insert:6"
    prior.write_text("\n".join(rows) + "\n")
    selection.observe(tmp_path, proof, evidence, pairs, 8)
    previous = tmp_path / "selection.json"
    if case == "changed":
        prior.write_text("changed\n")
    if case == "unbound":
        previous.write_text("{}")
    if case == "duplicate_key":
        original = previous.read_bytes()
        changed = original.replace(b"{", b'{"write_authorized":true,', 1)
        assert json.loads(original) == json.loads(changed)
        previous.write_bytes(changed)
    if case == "stray_space":
        previous.write_bytes(previous.read_bytes() + b" ")
    if case == "nested":
        previous.write_bytes(b"[" * 3000 + b"]" * 3000)
    if case == "different":
        (tmp_path / "job.scr").write_text("changed\n")
    if case != "missing":
        path.write_text(
            "X" * (names.MAX_BYTES + 1) if case == "oversize" else "\n".join(_rows()) + "\n"
        )
    before = checked_digest(previous)
    names.observe(tmp_path, proof, evidence, pairs, 8)
    assert (
        checked_digest(previous) == before
        and checked_digest(tmp_path / "verification.json") == proof[1]
    )
    assert report.exists() is (case == "ok")
    if report.exists():
        result = json.loads(report.read_bytes())
        assert result["selection_sha256"] == before and result["raw_sha256"] == checked_digest(path)
        assert result["result"]["single_match"] == 1
        assert result["review_only"] and not any(
            result[k]
            for k in (
                "ok",
                "retry",
                "write_authorized",
                "geometry_verified",
                "btr_validity_verified",
                "engineering_verified",
                "complete_database",
                "signoff_verified",
                "plot_verified",
            )
        )
