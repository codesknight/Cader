"""Private, fixed group-2 wildcards distinguish observations only."""

import importlib.util
import json
from pathlib import Path

import pytest

from cader_mcp import native_entity_identity as identity
from cader_mcp import native_reference_presence as presence
from cader_mcp.native_failure_summary import checked_digest, record

SPEC = importlib.util.spec_from_file_location(
    "native_reverse_refs_presence",
    Path(__file__).resolve().parents[2] / "benchmark/native_reverse_refs.py",
)
study = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(study)

MODE = "source.dwg:0:4"
SLOTS = ["A", "L", "0", "B", "A", "B", "1", "L"]
LABELS = {"1": "Alpha", "4": "_control", "5": "alpha", "6": "测试"}
LINES = {"2", "8"}
TOKENS = {"0": "AA", "1": "BB"}
OBSERVED = [
    f"U:S:{i}:ENTGET_NIL" if key in TOKENS else f"S:{i + 1}:" + ("LINE" if key == "L" else "INSERT")
    for i, key in enumerate(SLOTS)
]
FLAGS = (
    [""] * 7
    + [
        f"{i}:T:{key}:10101"
        if key in TOKENS
        else f"{i}:C:" + ("00:01010" if key == "L" else "11:10101")
        for i, key in enumerate(SLOTS)
    ]
    + [""] * 3
)


def raw(first="010100", second="101010", *, missing=False, control="010100"):
    masks = {"A": "101010", "B": "101001", "L": control, "0": first, "1": second}
    rows = []
    for i, key in enumerate(SLOTS):
        v = masks[key]
        if missing:
            v = v[0] + "-" + v[2] + "-" + v[4:]
        rows.append(f"{i}:{'T' if key in TOKENS else 'C'}:{key}:{v}")
    counts = [
        "NIL" if missing and j in (1, 3) else sum(r[-6 + j] == "1" for r in rows) for j in range(6)
    ]
    return [
        MODE,
        *(f"F:{k}:{v}" for k, v in zip(presence.FILTERS, counts, strict=True)),
        *rows,
        "DONE",
        MODE,
        "END",
    ]


def inspect(rows, labels=LABELS):
    return study._presence(rows, FLAGS, OBSERVED, labels, LINES, TOKENS)


def test_missing_group_sentinel_does_not_establish_a_missing_stored_field():
    obs, report = inspect(raw())
    assert all(report["calibrated"].values())
    assert report["healthy_insert_controls"] == 4 and report["missing_group_line_controls"] == 2
    assert report["no_positive_response"] == report["exclusive_prefix_matches"] == 1
    assert not report["stored_group_verified"] and not report["target_block_verified"]
    assert report["any_only"] == 0
    other, changed = inspect(raw(first="100100"))
    assert changed["any_only"] == 1 and changed["no_positive_response"] == 0
    assert study._common_presence(obs, other)["same_responses"] == 1


def test_unsupported_not_does_not_disable_independent_positive_tests():
    for data in (raw(missing=True), raw(control="000000")):
        obs, report = inspect(data)
        assert report["calibrated"]["nonempty"] and report["calibrated"]["any"]
        assert not report["calibrated"]["not_nonempty"]
        assert study._common_presence(obs, obs)["shared_calibrated_predicates"] == 4


@pytest.mark.parametrize("mask", ["001010", "010101", "101011", "101000", "111101"])
def test_conflicting_predicates_never_produce_a_joint_verdict(mask):
    obs, report = inspect(raw(first=mask))
    assert report["conflicting_responses"] == 1 and "AA" not in obs[1]
    assert report["no_positive_response"] == report["any_only"] == 0


@pytest.mark.parametrize(
    "index,value",
    [
        (0, "other:0:4"),
        (1, "F:any:1"),
        (2, "F:not_any:03"),
        (3, "F:any:1"),
        (5, "F:alpha:NIL"),
        (6, "F:other:ERROR"),
        (7, "0:C:B:101010"),
        (8, "0:C:L:010100"),
        (9, "2:T:1:010100"),
        (9, "2:T:0:01010-"),
        (9, "2:T:0:0101000"),
        (-3, "BUDGET"),
        (-2, "source.dwg:1:4"),
        (-1, ""),
    ],
)
def test_reject_malformed_truncated_or_reordered(index, value):
    rows = raw()
    rows[index] = value
    with pytest.raises(ValueError):
        inspect(rows)


def test_reverse_links_are_required_to_confirm_classes():
    with pytest.raises(ValueError):
        inspect(raw(), dict(LABELS, **{"1": "_swapped"}))


def test_exact_previous_segment_and_fixed_wildcards_before_no_fix_audit():
    folder = Path("private/identity-check")
    args = dict(
        crosscheck=True,
        controls=[1],
        selection=True,
        names=True,
        model_names=True,
        bands=True,
        origin=True,
        paper_names=True,
    )
    old = identity.commands(folder, **args)
    new = identity.commands(folder, **args, presence=True)
    segment = presence.commands(folder)
    index = new.index(segment[0])
    assert new == [*old[:index], *segment, *old[index:]]
    assert index < new.index("_.AUDIT")
    assert all(len(v) < 255 and v.isascii() and v.count("(") == v.count(")") for v in segment)
    script = "\n".join(segment)
    for word in (
        '(0 . "INSERT,LINE")',
        '(2 . "*")',
        '(2 . "?*")',
        '(2 . "[A-Za-z]*")',
        '(2 . "[~A-Za-z]*")',
        "(nx-id e)",
        "(nr-mask e)",
        "(nr-bound)",
        "(nu-time)",
    ):
        assert word in script
    for word in (
        "command",
        "(eval",
        "(read ",
        "entmod",
        "entmake",
        "saveas",
        "setvar",
        "vlax",
        "netload",
    ):
        assert word not in script.lower()
    args["paper_names"] = False
    assert identity.commands(folder, **args, presence=True) == identity.commands(folder, **args)


@pytest.mark.parametrize("case", ["valid", "short", "overflow", "changed", "duplicate"])
def test_seal_raw_observations_only_with_bound_digests(tmp_path, case):
    parent = record(
        tmp_path / "selection.json",
        dict(
            source_sha256="a" * 64,
            verification_sha256="b" * 64,
            script_sha256="c" * 64,
            target_count=2,
            result=dict(status="confirmed"),
        ),
    )
    path = tmp_path / "observations.txt"
    path.write_bytes(b"observations")
    evidence = {"observations.txt": checked_digest(path)}
    rows = raw()
    if case == "short":
        rows[-3] = "UNBOUND"
    if case == "overflow":
        rows[1] = "Z" * presence.MAX_BYTES
    if case == "changed":
        path.write_bytes(b"changed")
    out = tmp_path / "presence.json"
    if case == "duplicate":
        out.write_text("old")
    raw_path = tmp_path / "presence.txt"
    raw_path.write_text("\n".join(rows) + "\n")
    presence.seal(tmp_path, (parent, evidence))
    assert out.exists() == (case in ("valid", "duplicate"))
    if case == "duplicate":
        assert out.read_text() == "old"
    if case == "valid":
        result = json.loads(out.read_bytes())
        assert "result" not in result and result["raw_sha256"] == checked_digest(raw_path)
        assert result["review_only"] and not any(
            result[k]
            for k in (
                "ok",
                "retry",
                "complete_database",
                "btr_validity_verified",
                "geometry_verified",
                "write_authorized",
                "engineering_verified",
            )
        )
