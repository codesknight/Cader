"""Group 10 predicates expose only bounded evidence of selection membership."""

import json
from pathlib import Path

import pytest

from cader_mcp import native_entity_identity as identity
from cader_mcp import native_reference_bands as bands
from cader_mcp import native_reference_selection as selection
from cader_mcp.native_failure_summary import checked_digest, record

MODE = "source.dwg:0:4"
PAIRS = {"0": (2, 9), "1": (11, 0)}
HEALTHY = {
    0: (0, 3),
    1: (0, 3),
    4: (1, 2),
    5: (1, 2),
    6: (2, 1),
    7: (2, 1),
    9: (3, 0),
    10: (3, 0),
}
BINS = ("101010", "011010", "010110", "010101")
TARGETS = {2: "0", 11: "1"}


def baseline():
    flags = [
        MODE,
        "S:12",
        "F:insert:11",
        "F:not_insert:1",
        "F:default_layer:10",
        "F:other_layer:2",
        "F:intersection:10",
    ]
    first, second = [], []
    for i in range(12):
        if i in TARGETS:
            flags.append(f"{i}:T:{TARGETS[i]}:10101")
            first.append(f"U:S:{i}:ENTGET_NIL")
            second.append(f"U:E:{11 - i}:ENTGET_NIL")
            continue
        kind = "LINE" if i == 3 else "INSERT"
        flags.append(f"{i}:C:" + {3: "00:01010", 8: "10:10010"}.get(i, "11:10101"))
        first.append(f"S:{i + 1:X}:{kind}")
        x, y = HEALTHY.get(i, (10000, 10000))
        second.append(f"E:{i + 1:X}:{kind}:{x},{y},0")
    return [*flags, "DONE", MODE, "END"], ["source.dwg", *first, *reversed(second), "END"]


FLAGS, POINTS = baseline()


def transcript(*, x=BINS[0], y=BINS[3], reverse_controls=False, skipped=None):
    samples = []
    for i in range(12):
        if i in TARGETS:
            bits = x + y if i == 2 else BINS[2] + BINS[1]
            samples.append((f"{i}:T:{TARGETS[i]}:", bits))
        if i in HEALTHY:
            a, b = HEALTHY[i]
            samples.append((f"{i}:C:11:", BINS[3 - a if reverse_controls else a] + BINS[b]))
    sizes = [sum(bits[i] == "1" for _, bits in samples) for i in range(12)]
    if skipped:
        sizes[0] = skipped
        samples = [(row, "-" + mask[1:]) for row, mask in samples]
    return [
        MODE,
        *(f"F:{k}:{sizes[2 * i]}:{sizes[2 * i + 1]}" for i, k in enumerate(bands.KEYS)),
        *(tag + mask for tag, mask in samples),
        "DONE",
        MODE,
        "END",
    ]


def test_independent_masks_are_bound_to_e_points_with_reversed_order():
    result = bands._parse(transcript(), FLAGS, POINTS)
    assert result == dict(
        status="observed",
        controls=8,
        calibrated_pairs=6,
        x_known=2,
        y_known=2,
        xy_known=2,
        unknown=0,
    )


def test_quantiles_use_nearest_gap_tie_break_down_and_retain_multiplicity():
    assert bands._cuts(range(10)) == [1.5, 4.5, 6.5]
    assert bands._cuts([0, 0, 1, 1, 2, 2, 3, 3]) == [0.5, 1.5, 2.5]
    for x in ([0] * 10, range(7), [0, 0, 1, 1, 1.00001, 1.00001, 3, 3], [0, 0, 1, 2, 3, 3, 3, 3]):
        with pytest.raises(ValueError):
            bands._cuts(x)


@pytest.mark.parametrize("axis", ("x", "y"))
@pytest.mark.parametrize("bad", ["001010", "111010", "000000", "100110", "011001", "101000"])
def test_dead_band_overlap_or_nonmonotone_is_unknown_on_that_axis(axis, bad):
    result = bands._parse(transcript(**{axis: bad}), FLAGS, POINTS)
    assert result["status"] == "unconfirmed" and result["calibrated_pairs"] == 6
    assert result[f"{axis}_known"] == 1 and result["x_known"] + result["y_known"] == 3
    assert result["unknown"] == 1 and result["xy_known"] == 1


@pytest.mark.parametrize("error", ["NIL", "TYPE", "ERROR", "counts", "controls"])
def test_unsupported_wrong_count_or_wrong_control_invalidates_whole_axis(error):
    raw = transcript(
        skipped=error if error.isupper() else None, reverse_controls=error == "controls"
    )
    if error == "counts":
        raw[1] = "F:X1:9:1"
    result = bands._parse(raw, FLAGS, POINTS)
    assert result["x_known"] == result["xy_known"] == 0
    assert result["calibrated_pairs"] == (3 if error == "controls" else 5)
    assert result["unknown"] == result["y_known"] == 2


@pytest.mark.parametrize(
    "status", ["NO_TIMER", "BUDGET", "NO_CONTROL", "UNBOUND", "LIMIT", "ERROR"]
)
def test_partial_scan_never_becomes_a_membership_claim(status):
    assert bands._parse([*transcript()[:-4], status, MODE, "END"], FLAGS, POINTS) == {
        "status": status.lower()
    }


@pytest.mark.parametrize(
    "i,value",
    [
        (0, "source.dwg:1:4"),
        (1, "F:X2:3:7"),
        (1, "F:X1:03:7"),
        (1, "F:X1:11:7"),
        (7, "0:C:11:10101001010?"),
        (7, "0:C:11:10101001010"),
        (7, "0:C:10:101010010101"),
        (8, "0:C:11:101010010101"),
        (9, "2:T:1:101010010101"),
        (9, "2:T:0:10101001010-"),
        (-3, "OTHER"),
        (-2, "source.dwg:0:0"),
        (-1, ""),
    ],
)
def test_reject_unbound_or_noncanonical_transcript(i, value):
    raw = transcript()
    raw[i] = value
    with pytest.raises(ValueError):
        bands._parse(raw, FLAGS, POINTS)


@pytest.mark.parametrize(
    "i,value",
    [
        (1, "S:2:INSERT"),
        (3, "U:S:0:ENTGET_NIL"),
        (13, "U:E:00:ENTGET_NIL"),
        (13, "U:E:10:ENTGET_NIL"),
        (13, "U:E:missing:ENTGET_NIL"),
        (-2, "E:1:INSERT:" + "0" * 65 + ",3,0"),
        (-2, "E:1:INSERT:NaN,1,2"),
        (-2, "E:1:INSERT:100000000,1,2"),
        (-2, "E:1:INSERT:1,2"),
        (-2, "E:1:LINE:1,2,3"),
        (-2, "E:2:INSERT:1,2,3"),
        (-1, ""),
    ],
)
def test_reject_malformed_or_changed_healthy_walk(i, value):
    observations = POINTS.copy()
    observations[i] = value
    with pytest.raises(ValueError):
        bands._parse(transcript(), FLAGS, observations)


def test_excluded_control_must_still_match_the_bound_selection_mask():
    flags = FLAGS.copy()
    flags[10] = "3:C:00:01100"
    with pytest.raises(ValueError):
        bands._parse(transcript(), flags, POINTS)


def test_script_extends_existing_proof_and_never_echoes_coordinates():
    probe = Path("local/identity-check")
    args = dict(crosscheck=True, controls=[0, 1], selection=True, names=True, model_names=True)
    old = identity.commands(probe, **args)
    new = identity.commands(probe, **args, bands=True)
    segment = bands.commands(probe)
    at = new.index(segment[0])
    assert old == new[:at] + new[at + len(segment) :]
    assert new.index("_.AUDIT") > at and old == identity.commands(probe, **args, bands=False)
    args["model_names"] = False
    assert identity.commands(probe, **args, bands=True) == identity.commands(probe, **args)
    assert all(s.isascii() and len(s) < 255 and s.count("(") == s.count(")") for s in segment)
    script = "\n".join(segment).lower()
    for expected in (
        '(410 . "model") (0 . "insert") (8 . "0")',
        "(cons -4 tag) (cons 10 p)",
        'op ",*,*"',
        '"*," op ",*"',
        'axis "<" (- v 0.00001)',
        'axis ">=" (+ v 0.00001)',
        "(nm-target i e k) (nb-healthy i e (entget e))",
        "(nr-mask (car p))",
        "(nm-tail h)",
        f"(+ nb-start {bands.BUDGET_MS - 200})",
        '(nb-axis "x" x) (nb-axis "y" y)',
    ):
        assert expected in script
    for word in (
        "rtos",
        "cpoint",
        "vlax",
        "setvar",
        "command",
        "(read ",
        "(eval ",
        "netload",
        "entmod",
        "entdel",
        "entmake",
        "saveas",
        "(print ",
        "(princ v",
        "vl-load-com",
    ):
        assert word not in script


@pytest.mark.parametrize(
    "case",
    [
        "valid",
        "missing",
        "tamper",
        "oversize",
        "observations",
        "verification",
        "duplicate",
        "selection",
        "script",
    ],
)
def test_persist_independent_proof_only_on_same_bytes(tmp_path, case):
    def write(name, rows):
        (tmp_path / name).write_text("\n".join(rows) + "\n", encoding="ascii")

    write("job.scr", bands.commands(tmp_path))
    write("observations.txt", POINTS)
    write("selection.txt", FLAGS)
    evidence = {s: checked_digest(tmp_path / s) for s in ("job.scr", "observations.txt")}
    _, digest = record(tmp_path / "entity-identity.json", dict(evidence=evidence))
    proof = record(
        tmp_path / "verification.json",
        dict(source_sha256="a" * 64, matched_identifiers=2, independent_identity_sha256=digest),
    )
    bound = selection.observe(tmp_path, proof, evidence, PAIRS, 12)
    assert bound and bound[0][0]["result"]["status"] == "confirmed"
    if case != "missing":
        write("bands.txt", transcript() if case != "oversize" else ["Z" * bands.MAX_BYTES])
    for mode, name in (
        ("tamper", "selection.txt"),
        ("observations", "observations.txt"),
        ("verification", "verification.json"),
        ("selection", "selection.json"),
        ("script", "job.scr"),
    ):
        if mode == case:
            with (tmp_path / name).open("ab") as stream:
                stream.write(b" ")
    dst = tmp_path / "bands.json"
    if case == "duplicate":
        dst.write_bytes(b"old")
    old = {p: checked_digest(p) for p in tmp_path.iterdir()}
    bands.observe(tmp_path, bound)
    assert old == {p: checked_digest(p) for p in old}
    assert dst.exists() == (case in ("valid", "duplicate"))
    if case == "valid":
        report = json.loads(dst.read_bytes())
        assert report["selection_sha256"] == bound[0][1]
        assert report["observations_sha256"] == evidence["observations.txt"]
        assert report["result"]["xy_known"] == 2
        assert report["review_only"] and not any(
            report[k]
            for k in (
                "ok",
                "complete_database",
                "geometry_verified",
                "retry",
                "btr_validity_verified",
                "write_authorized",
                "signoff_verified",
                "engineering_verified",
                "plot_verified",
            )
        )
