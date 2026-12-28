"""All-layer membership must extend a consistent, bound default-layer scan."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_entity_identity as identity
from cader_mcp import native_model_names as model
from cader_mcp import native_reference_names as default
from cader_mcp import native_reference_selection as selection
from cader_mcp.native_failure_summary import checked_digest, record

MODE = "source.dwg:0:4"
PAIRS = {"0": (1, 3), "1": (7, 6)}
SLOTS = [
    "0:C:10:10010",
    "1:T:0:10101",
    "2:C:00:01010",
    "3:C:11:10101",
    "4:C:11:10101",
    "5:C:11:10101",
    "6:C:11:10101",
    "7:T:1:10101",
    "8:C:10:10010",
    "9:C:10:10010",
]
SELECTED = [
    MODE,
    "S:10",
    "F:insert:9",
    "F:not_insert:1",
    "F:default_layer:6",
    "F:other_layer:4",
    "F:intersection:6",
    *SLOTS,
    "DONE",
    MODE,
    "END",
]
BASE = ["0", "1", "1", "0"]
FULL = ["0", "1", "2", "2", "1", "0", "1"]


def transcript(groups, slots=SLOTS, targets=("010101", "010101")):
    n = len(set(groups) - {"-"})
    labels = iter(groups)
    samples = []
    filtered = (":10101",) if len(groups) == 4 else (":10101", ":10010")
    for line in slots:
        if not line.endswith(filtered):
            continue
        ordinal, kind, token, _ = line.split(":")
        if kind == "T":
            mask = targets[int(token)]
        else:
            token = next(labels)
            mask = "".join("10" if str(j) == token else "01" for j in range(n))
        samples.append((ordinal, kind, token, mask))
    counts = [sum(row[3][j] == "1" for row in samples) for j in range(2 * n)]
    return [
        MODE,
        f"N:{n}",
        *(f"F:{j}:{counts[j * 2]}:{counts[j * 2 + 1]}" for j in range(n)),
        *(":".join(row) for row in samples),
        "DONE",
        MODE,
        "END",
    ]


PRIOR = transcript(BASE, targets=("0101", "0101"))


def test_different_ordinals_are_bound_by_the_same_model_slots():
    raw = transcript(FULL, targets=("100101", "010101"))
    result = model._parse(raw, SELECTED, PRIOR)
    assert result == dict(
        status="observed",
        classes=3,
        controls=7,
        skipped_controls=0,
        calibrated_classes=3,
        single_match=1,
        no_match=1,
        unknown=0,
        default_classes=2,
        additional_classes=1,
    )
    assert model._parse(transcript(FULL), SELECTED, PRIOR)["no_match"] == 2


def test_missing_calibration_or_unsafe_names_cannot_supply_negatives():
    skipped = transcript([*FULL[:-1], "-"])
    result = model._parse(skipped, SELECTED, PRIOR)
    assert result["calibrated_classes"] == 3 and result["skipped_controls"] == 1
    assert not result["no_match"] and result["unknown"] == 2
    weak = transcript([*FULL[:-2], "1", "1"])
    result = model._parse(weak, SELECTED, PRIOR)
    assert result["calibrated_classes"] == 2 and result["unknown"] == 2
    assert not result["no_match"] and result["status"] == "unconfirmed"


@pytest.mark.parametrize(
    "changed",
    [
        ["0", "1", "1", "2", "1", "0", "2"],  # split a shared class
        ["0", "1", "1", "1", "1", "2", "2"],  # merge two previous classes
        ["0", "1", "-", "2", "1", "0", "2"],  # skip a previously supported slot
    ],
)
def test_all_default_control_equivalence_classes_must_be_preserved(changed):
    with pytest.raises(ValueError):
        model._parse(transcript(changed), SELECTED, PRIOR)


@pytest.mark.parametrize("first", ["011001", "010110", "010001", "011101"])
def test_a_changed_target_answer_on_shared_names_rejects_the_report(first):
    with pytest.raises(ValueError):
        model._parse(transcript(FULL, targets=(first, "010101")), SELECTED, PRIOR)


@pytest.mark.parametrize(
    "i,line",
    [
        (0, "other.dwg:0:4"),
        (-2, "source.dwg:1:4"),
        (-1, ""),
        (1, "N:17"),
        (1, "N:03"),
        (2, "F:0:0:9"),
        (2, "F:1:2:7"),
        (3, "F:1:3:11"),
        (5, "0:C:00:100101"),
        (6, "1:T:1:010101"),
        (7, "2:C:0:011001"),
        (7, "3:C:secret:011001"),
    ],
)
def test_out_of_scope_or_noncanonical_records_rejected(i, line):
    raw = transcript(FULL)
    raw[i] = line
    with pytest.raises(ValueError):
        model._parse(raw, SELECTED, PRIOR)


def test_timeout_never_treats_a_partial_scan_as_a_negative():
    assert model._parse([*transcript(FULL)[:-4], "BUDGET", MODE, "END"], SELECTED, PRIOR) == {
        "status": "budget"
    }
    with pytest.raises(ValueError):
        model._parse(transcript(FULL), SELECTED, [MODE, "BUDGET", MODE, "END"])


def test_maximum_class_item_and_transcript_sizes():
    extra = model.MAX_ITEMS - 6
    rows = SLOTS[1:8] + [f"{i + 8}:C:10:10010" for i in range(extra)]
    selected = [*SELECTED[:7], *rows, *SELECTED[-3:]]
    labels = BASE + [str(i % 16) for i in range(extra)]
    raw = transcript(labels, rows, targets=["01" * 16] * 2)
    assert len(("\r\n".join(raw) + "\r\n").encode("ascii")) < model.MAX_BYTES
    assert model._parse(raw, selected, PRIOR)["calibrated_classes"] == 16
    with pytest.raises(ValueError):
        model._parse(raw, [*selected[:-3], "4095:C:10:10010", *selected[-3:]], PRIOR)


def test_new_segment_preserves_exact_earlier_script_and_adds_no_interpreter():
    folder = Path("private/nm-path/identity-check")
    args = dict(crosscheck=True, controls=[1], selection=True, names=True)
    old = identity.commands(folder, **args)
    new = identity.commands(folder, **args, model_names=True)
    gen = model.commands(folder)
    index = new.index(gen[0])
    assert new == [*old[:index], *gen, *old[index:]]
    args["names"] = False
    assert identity.commands(folder, **args) == identity.commands(folder, **args, model_names=True)
    assert all(c.isascii() and len(c) < 255 and c.count("(") == c.count(")") for c in gen)
    legacy = "\n".join(old)
    assert "(defun ng-" not in legacy and '(8 . "0")' in legacy
    text = "\n".join(gen)
    assert '(8 . "0")' not in text and '(410 . "Model") (0 . "INSERT")' in text
    assert '(= (substr k 3 1) "1")' in text
    assert "(cons 2 name)" in text and "(vl-catch-all-apply 'ssget" in text
    assert "(ng-ready)" in text and "(ng-check)" in text and "(nr-mask (car p))" in text
    assert "private/nm-path/identity-check/model-names.txt" in text
    assert f"(+ ng-start {model.BUDGET_MS - 200})" in text
    assert not any(
        k in text.lower()
        for k in (
            "(defun nm-",
            "(eval ",
            "(read ",
            "(command",
            "vlax",
            "netload",
            "entdel",
            "entmod",
            "entmake",
            "saveas",
            "setvar",
            "(write-line name",
            "vl-load-com",
        )
    )


@pytest.mark.parametrize(
    "case",
    [
        "valid",
        "missing",
        "oversize",
        "changed_parent",
        "changed_default",
        "changed_selection",
        "changed_script",
        "duplicate",
        "contradiction",
    ],
)
def test_only_a_new_bound_receipt_can_extend_earlier_reports(tmp_path, case):
    probe = tmp_path
    (probe / "job.scr").write_text("\n".join(model.commands(probe)), encoding="utf8")
    (probe / "selection.txt").write_text("\n".join(SELECTED) + "\n")
    (probe / "names.txt").write_text("\n".join(PRIOR) + "\n")
    (probe / "observations.txt").write_text(
        "source.dwg\nS:A:INSERT\nU:S:1:ENTGET_NIL\nS:B:OTHER\nS:C:INSERT\nS:D:INSERT\n"
        "S:E:INSERT\nS:F:INSERT\nU:S:7:ENTGET_NIL\nS:10:INSERT\nS:11:INSERT\nE:A:INSERT:0,0,0\n"
    )
    evidence = {k: checked_digest(probe / k) for k in ("job.scr", "observations.txt")}
    _, sha = record(probe / "entity-identity.json", dict(evidence=evidence))
    proof = record(
        probe / "verification.json",
        dict(source_sha256="a" * 64, matched_identifiers=2, independent_identity_sha256=sha),
    )
    selection.observe(probe, proof, evidence, PAIRS, 10)
    bound = default.observe(probe, proof, evidence, PAIRS, 10)
    assert bound
    path = probe / "model-names.txt"
    if case != "missing":
        raw = (
            transcript(FULL, targets=("011001", "010101"))
            if case == "contradiction"
            else transcript(FULL)
        )
        path.write_text(
            "X" * (model.MAX_BYTES + 1) if case == "oversize" else "\n".join(raw) + "\n"
        )
    for mode, key in (
        ("changed_parent", "names.json"),
        ("changed_default", "names.txt"),
        ("changed_script", "job.scr"),
        ("changed_selection", "selection.txt"),
    ):
        if case == mode:
            (probe / key).write_bytes((probe / key).read_bytes() + b" ")
    out = probe / "model-names.json"
    if case == "duplicate":
        out.write_text("original")
    digest = checked_digest(probe / "names.json")
    model.observe(probe, bound)
    assert checked_digest(probe / "names.json") == digest
    assert checked_digest(probe / "verification.json") == proof[1]
    assert out.exists() is (case in ("valid", "duplicate"))
    if case == "duplicate":
        assert out.read_text() == "original"
    if case == "valid":
        result = json.loads(out.read_bytes())
        assert result["names_sha256"] == digest and result["raw_sha256"] == checked_digest(path)
        assert result["result"]["additional_classes"] == 1 and result["result"]["no_match"] == 2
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
