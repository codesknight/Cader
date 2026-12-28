"""A near-origin predicate can only refine a compatible quantile response."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_entity_identity as identity
from cader_mcp import native_reference_bands as bands
from cader_mcp import native_reference_origin as origin
from cader_mcp import native_reference_selection as selection
from cader_mcp.native_failure_summary import checked_digest, record

MODE = "source.dwg:0:4"
PAIRS = {"0": (1, 9), "1": (8, 2)}
IDS = {s: k for k, (s, e) in PAIRS.items()}
CONTROLS = {0: 0, 2: 0, 3: 1, 4: 1, 5: 2, 6: 2, 7: 3, 9: 3}
COARSE = ("101010", "011010", "010110", "010101")
FINE = ("1010", "0110", "0101", "0101")


def survey(values=(-2, 0, 1, 3)):
    selected = [
        MODE,
        "S:11",
        "F:insert:10",
        "F:not_insert:1",
        "F:default_layer:10",
        "F:other_layer:1",
        "F:intersection:10",
    ]
    s, e = [], []
    for i in range(11):
        if i in IDS:
            selected.append(f"{i}:T:{IDS[i]}:10101")
            s.append(f"U:S:{i}:ENTGET_NIL")
            e.append(f"U:E:{10 - i}:ENTGET_NIL")
        elif i in CONTROLS:
            selected.append(f"{i}:C:11:10101")
            s.append(f"S:{i + 1:X}:INSERT")
            v = values[CONTROLS[i]]
            e.append(f"E:{i + 1:X}:INSERT:{v:.12f},{v:.12f},0")
        else:
            selected.append(f"{i}:C:00:01010")
            s.append(f"S:{i + 1:X}:LINE")
            e.append(f"E:{i + 1:X}:LINE:")
    return [*selected, "DONE", MODE, "END"], ["source.dwg", *s, *reversed(e), "END"]


def transcript(*, old=False, first=None, last=None, invalid=False, skipped=None):
    groups = COARSE if old else FINE
    keys = bands.KEYS if old else origin.KEYS
    rows = []
    for i in range(10):
        if i in IDS:
            bits = (first or groups[1] * 2) if i == 1 else (last or groups[3] + groups[0])
            rows.append((f"{i}:T:{IDS[i]}:", bits))
        else:
            code = groups[CONTROLS[i]]
            rows.append((f"{i}:C:11:", ("0101" if invalid and i == 0 else code) + code))
    counts = [sum(bits[j] == "1" for _, bits in rows) for j in range(2 * len(keys))]
    if skipped:
        counts[0] = skipped
        rows = [(lead, "-" + bits[1:]) for lead, bits in rows]
    return [
        MODE,
        *(f"F:{k}:{counts[i * 2]}:{counts[i * 2 + 1]}" for i, k in enumerate(keys)),
        *(lead + bits for lead, bits in rows),
        "DONE",
        MODE,
        "END",
    ]


FLAGS, POINTS = survey()
PRIOR = transcript(old=True)


def parse(raw, points=POINTS, prior=PRIOR):
    return origin._parse(raw, FLAGS, points, prior)


def test_compatible_half_planes_do_not_identify_a_point():
    result = parse(transcript())
    assert result == dict(
        status="observed",
        controls=8,
        calibrated_pairs=4,
        x_known=2,
        y_known=2,
        xy_known=2,
        near_origin=1,
        outside=1,
        unknown=0,
    )
    # The same broad cell may intersect both other regions too.
    assert parse(transcript(first="10100101"))["outside"] == 2


@pytest.mark.parametrize("invalid", ["0000", "0010", "1101", "1001", "1011", "0100"])
@pytest.mark.parametrize("axis", (0, 1))
def test_dead_band_nonsensical_overlap_or_nonmonotone_stays_unknown(invalid, axis):
    values = ["0110", "0110"]
    values[axis] = invalid
    result = parse(transcript(first="".join(values)))
    assert result["calibrated_pairs"] == 4 and result["status"] == "unconfirmed"
    assert [result["x_known"], result["y_known"]][axis] == 1
    assert result["x_known"] + result["y_known"] == 3
    assert result["near_origin"] == 0 and result["outside"] == result["unknown"] == 1


@pytest.mark.parametrize(
    "incompatible", ["10101010", "01101010", "01010110", "01010101", "01100110"]
)
def test_legal_mask_for_wrong_coarse_region_does_not_bind(incompatible):
    # This target is in the previous high-X, low-Y region, not the first
    # target's compatible central region. Never compare totals alone.
    result = parse(transcript(last=incompatible))
    assert result["unknown"] == 1 and result["near_origin"] == 1
    assert result["xy_known"] == 1 and result["outside"] == 0


def test_empty_or_numerically_unresolved_window_is_unknown():
    assert not origin._compatible("101010", [-0.0001, 1.0, 2.0], "0110")
    assert not origin._compatible("101010", [-0.00007999, 1.0, 2.0], "0110")
    assert origin._compatible("101010", [0.0, 1.0, 2.0], "0110")


@pytest.mark.parametrize("value", [-0.00011, -0.00010, -0.00009, 0.00009, 0.00010, 0.00011, 0.1])
def test_control_on_margin_or_no_central_control_forces_unknown(value):
    _, points = survey((-2, value, 1, 3))
    assert parse(transcript(), points) == dict(status="no_control")


@pytest.mark.parametrize("fault", ["TYPE", "ERROR", "NIL", "mismatch", "wrong_count"])
def test_no_real_pickset_or_wrong_control_cannot_confirm_a_negative(fault):
    raw = transcript(invalid=fault == "mismatch", skipped=fault if fault.isupper() else None)
    if fault == "wrong_count":
        raw[1] = "F:X1:8:2"
    result = parse(raw)
    assert result["status"] == "unconfirmed" and result["x_known"] == 0
    assert result["y_known"] == result["unknown"] == 2
    assert result["xy_known"] == result["near_origin"] == result["outside"] == 0


@pytest.mark.parametrize("state", ["ERROR", "BUDGET", "NO_TIMER", "UNBOUND", "LIMIT", "NO_CONTROL"])
def test_aborted_origin_cannot_infer_any_location(state):
    assert parse([*transcript()[:7], state, MODE, "END"]) == dict(status=state.lower())


@pytest.mark.parametrize(
    "i,v",
    [
        (0, "source.dwg:1:4"),
        (1, "F:X2:3:7"),
        (1, "F:X1:03:7"),
        (5, "0:C:00:10101010"),
        (6, "1:T:1:01100110"),
        (6, "1:T:0:0110011-"),
        (6, "1:T:0:011001100"),
        (6, "8:T:1:01011010"),
        (-2, "other:0:4"),
        (-1, ""),
    ],
)
def test_wrong_slot_identity_length_or_header_is_rejected(i, v):
    raw = transcript()
    raw[i] = v
    with pytest.raises(ValueError):
        parse(raw)


def test_a_previous_unknown_or_wrong_slot_cannot_be_overridden():
    with pytest.raises(ValueError):
        parse(transcript(), prior=transcript(old=True, skipped="ERROR"))
    broken = PRIOR.copy()
    broken[8] = "1:T:1:" + COARSE[1] * 2
    with pytest.raises(ValueError):
        parse(transcript(), prior=broken)
    with pytest.raises(ValueError):
        parse(transcript(), prior=[MODE, "BUDGET", MODE, "END"])


def test_only_a_bounded_ordinal_scan_is_added_to_the_old_script():
    probe = Path("private/identity-check")
    args = dict(
        crosscheck=True, controls=[1], selection=True, names=True, model_names=True, bands=True
    )
    old = identity.commands(probe, **args)
    actual = identity.commands(probe, **args, origin=True)
    segment = origin.commands(probe)
    start = actual.index(segment[0])
    assert actual == [*old[:start], *segment, *old[start:]]
    assert actual.index("_.AUDIT") > start and "(defun nz-" not in "\n".join(old)
    args["bands"] = False
    assert identity.commands(probe, **args, origin=True) == identity.commands(probe, **args)
    assert all(s.count("(") == s.count(")") and 0 < len(s) < 255 and s.isascii() for s in segment)
    full = "\n".join(segment)
    for phrase in (
        '(open nb-file "r")',
        "'ng-complete",
        "(nb-check)",
        "(nb-time)",
        "(nb-predicates cuts cuts)",
        "'(-0.00010 0.00010)",
        "(nz-support nb-xs)",
        "(nz-support nb-ys)",
        "(= n (+ a b c))",
        "(nr-bound)",
        "private/identity-check/origin.txt",
    ):
        assert phrase in full
    assert not any(
        word in full.lower()
        for word in (
            "entget",
            "rtos",
            "cpoint",
            "(eval",
            "(read ",
            "command",
            "netload",
            "vlax",
            "setvar",
            "entmod",
            "entdel",
            "entmake",
            "saveas",
            "vl-load-com",
        )
    )


@pytest.mark.parametrize(
    "case",
    [
        "valid",
        "missing",
        "oversize",
        "bands.json",
        "bands.txt",
        "selection.json",
        "selection.txt",
        "observations.txt",
        "job.scr",
        "verification.json",
        "entity-identity.json",
        "duplicate",
    ],
)
def test_only_current_evidence_can_be_extended(tmp_path, case):
    def put(file, rows):
        (tmp_path / file).write_text("\n".join(rows) + "\n", encoding="ascii")

    put("job.scr", [*bands.commands(tmp_path), *origin.commands(tmp_path)])
    put("observations.txt", POINTS)
    put("selection.txt", FLAGS)
    put("bands.txt", PRIOR)
    evidence = {n: checked_digest(tmp_path / n) for n in ("job.scr", "observations.txt")}
    _, digest = record(tmp_path / "entity-identity.json", dict(evidence=evidence))
    proof = record(
        tmp_path / "verification.json",
        dict(source_sha256="0" * 64, matched_identifiers=2, independent_identity_sha256=digest),
    )
    selected = selection.observe(tmp_path, proof, evidence, PAIRS, 11)
    parent = bands.observe(tmp_path, selected)
    assert parent and parent[0][0]["result"]["status"] == "observed"
    if case != "missing":
        put("origin.txt", ["Z" * origin.MAX_BYTES] if case == "oversize" else transcript())
    dst = tmp_path / "origin.json"
    if case == "duplicate":
        dst.write_bytes(b"old")
    if "." in case:
        with (tmp_path / case).open("ab") as f:
            f.write(b" ")
    old = {p: checked_digest(p) for p in tmp_path.iterdir()}
    origin.observe(tmp_path, parent)
    assert old == {p: checked_digest(p) for p in old}
    assert dst.exists() == (case in ("valid", "duplicate"))
    if case == "valid":
        report = json.loads(dst.read_bytes())
        assert (
            report["bands_sha256"] == parent[0][1] and report["selection_sha256"] == selected[0][1]
        )
        assert report["result"]["near_origin"] == 1
        assert report["review_only"] and not any(
            report[k]
            for k in (
                "geometry_verified",
                "btr_validity_verified",
                "complete_database",
                "ok",
                "retry",
                "signoff_verified",
                "plot_verified",
                "write_authorized",
                "engineering_verified",
            )
        )
