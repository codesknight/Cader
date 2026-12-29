"""Damaged supply inputs and independent byte-level controls only."""

import importlib
import re
import xml.etree.ElementTree as ET
from decimal import Decimal, localcontext
from pathlib import Path

import pytest
from test_eagle_ground_probe import _forbidden, _sheet


@pytest.fixture
def scope(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_ground_scope")


def _translate(raw):
    doc = ET.fromstring(raw)
    offsets = {"x": Decimal("3.351"), "y": Decimal("-14.42")}
    for node in doc.find("drawing/schematic/sheets/sheet").iter():
        for key in ("x", "y", "x1", "x2", "y1", "y2"):
            if key in node.attrib:
                value = Decimal(node.get(key)) + offsets[key[0]]
                node.set(key, format(value.normalize(), "f"))
    return ET.tostring(doc).replace(b" />", b"/>")


def _swap(raw, plan, undo=False):
    """Independent token substitution. Preserve separators and all other nodes."""
    chunks = re.split(rb'(<wire [^<>]*layer="91"/>)', raw)
    for i, (key, a, b) in plan.items():
        pos = 2 * i + 1
        old, new = (b, a) if undo else (a, b)
        key = key.encode()
        needle = key + b'="' + old.encode() + b'"'
        assert chunks[pos].count(needle) == 1
        chunks[pos] = chunks[pos].replace(needle, key + b'="' + new.encode() + b'"')
    return b"".join(chunks)


@pytest.mark.parametrize("tee", [False, True])
@pytest.mark.parametrize("reverse", range(16))
def test_exact_four_token_footprint_and_inverse(scope, monkeypatch, tee, reverse):
    raw = _translate(_sheet(tee=tee, records=1 if tee else 2, direct=tee, reverse=reverse))
    raw = raw.replace(b"<net ", b"\r\n<net ").replace(b"<wire ", b"\r\n<wire ")
    for name in ("plan", "patch", "repair", "shortfalls", "segment_edits", "candidates"):
        monkeypatch.setattr(scope.sheet, name, _forbidden)
    monkeypatch.setattr(scope.probe.supply, "_center", _forbidden)
    monkeypatch.setattr(scope.probe.supply.tree, "_inputs", _forbidden)
    with localcontext() as ctx:
        ctx.prec = 2
        trial, edits, report = scope._scope(raw)
        assert scope.inspect(raw) == report
    assert len(edits) == 4
    assert sorted((k[0], new) for k, _, new in edits.values()) == [
        ("x", "3.351"),
        ("x", "3.351"),
        ("y", "-14.42"),
        ("y", "-14.42"),
    ]
    assert _swap(raw, edits) == trial and _swap(trial, edits, True) == raw
    assert report["center_records"] == (1 if tee else 2)
    assert report["marker_identity_unique"] is tee
    assert report["schematic_pairs_after"] == (15 if tee else 6)
    assert report["untouched_endpoints"] == (10 if tee else 6)
    assert report["changed_endpoints"] == 4 and report["changed_markers"] == 0
    assert report["candidate_only"] and report["review_only"] and report["inverse_byte_match"]
    assert not any(
        report[k]
        for k in (
            "original_bytes_verified",
            "board_verified",
            "write_authorized",
            "repair_authorized",
            "engineering_verified",
            "physical_continuity_verified",
        )
    )
    assert all(type(v) in (int, bool) for v in report.values())


@pytest.mark.parametrize(
    "old,new",
    [
        (b'x2="-1.3"', b'x2="-1.30"'),
        (b'x2="-1.3"', b'x2="-01.3"'),
        (b'x2="-1.3"', b'x2="&#45;1.3"'),
        (b'x2="-1.3"', b'x2="-13e-1"'),
        (b'x1="0.71"', b'x1="+0.71"'),
        (b'y1="0" x2="-1.3"', b'y1="-0" x2="-1.3"'),
        (b'y1="0" x2="-1.3"', b'y1="0.00" x2="-1.3"'),
        (b'layer="91"', b'layer="9&#49;"'),
        (b'layer="91"', b"layer='91'"),
        (b'<junction x="0" y="0"/>', b""),
        (b"<wire ", b'<wire ignored="PRIVATE" '),
        (b"<wire ", b'<!--<wire layer="91"/>--><wire '),
    ],
)
def test_unbound_raw_coordinates_and_unsupported_records_are_rejected(scope, old, new):
    damaged = _sheet()
    assert old in damaged
    with pytest.raises(ValueError, match="^unverified supply scope$"):
        scope.inspect(damaged.replace(old, new, 1))


@pytest.mark.parametrize(
    "change",
    [
        "remove",
        "append",
        "other-side",
        "stale",
        "same-number",
        "target",
        "shift",
        "list",
        "boolean-index",
        "new-line",
    ],
)
def test_plausible_trial_does_not_authenticate_a_different_plan(scope, change):
    damaged = _sheet()
    trial, edits, _ = scope._scope(damaged)
    field, old, new = edits[0]
    if change == "remove":
        del edits[0]
    elif change == "append":
        edits[4] = edits[0]
    elif change == "other-side":
        edits[0] = "x1", old, new
    elif change == "stale":
        edits[0] = field, "0.1", new
    elif change == "same-number":
        edits[0] = field, old + "0", new
    elif change == "target":
        edits[0] = field, old, "0.0"
    elif change == "shift":
        edits[0], edits[1] = edits[1], edits[0]
    elif change == "list":
        edits[0] = list(edits[0])
    elif change == "boolean-index":
        edits[False] = edits.pop(0)
    elif change == "new-line":
        edits[0] = field, old, '0"/>\n<junction x="0" y="0'
    with pytest.raises(ValueError):
        scope._confirm(damaged, trial, edits)


def test_neither_center_record_metadata_nor_unrelated_wire_may_change(scope):
    damaged = _sheet(records=2)
    trial, edits, report = scope._scope(damaged)
    dot = b'<junction x="0" y="0"/>'
    assert trial.count(dot) == 2 and not report["marker_identity_unique"]
    for before, after in [
        (dot, b""),
        (dot, dot * 2),
        (dot, b'<junction y="0" x="0"/>'),
        (dot, b'<junction x="-0" y="0"/>'),
        (dot, dot + b" "),
        (b'<junction x="-8"', b'<junction x="-8.0"'),
        (b'x2="25"', b'x2="25.0"'),
        (b'x1="-8"', b'x1="-8.0"'),
        (b"<schematic>", b"<schematic>\n"),
        (b'width="0.1"', b'width="0.10"'),
    ]:
        assert before in trial
        changed = trial.replace(before, after, 1)
        with pytest.raises(ValueError):
            scope._confirm(damaged, changed, edits)


def test_same_graph_cannot_recover_a_lost_original_spelling(scope):
    damaged = _sheet(records=2)
    trial, edits, report = scope._scope(damaged)
    altered = dict(edits)
    key, old, _ = altered[0]
    altered[0] = key, old, "0.000"
    other = _swap(damaged, altered)
    devices, pads = scope.probe.boards.predict(damaged)
    assert trial != other and _swap(other, altered, True) == damaged
    assert scope.sheet.inspect_sheet(trial, devices, pads) == scope.sheet.inspect_sheet(
        other, devices, pads
    )
    assert not report["original_bytes_verified"]
    with pytest.raises(ValueError):
        scope._confirm(damaged, other, altered)


def test_prior_marker_deletion_needs_an_external_byte_binding(scope):
    trials = [scope._scope(_sheet(records=n)) for n in (1, 2)]
    assert trials[0][1] == trials[1][1]
    assert [t[2]["center_records"] for t in trials] == [1, 2]
    assert trials[0][2]["schematic_pairs_after"] == trials[1][2]["schematic_pairs_after"]
    assert all(not t[2]["original_bytes_verified"] for t in trials)
    with pytest.raises(ValueError):
        scope._confirm(_sheet(records=2), *trials[0][:2])


@pytest.mark.parametrize(
    "change",
    [
        ("width", "0.1", "0.11"),
        ("x2", "-1.30", "0"),
        ("x2", "-1.31", "0"),
        ("x2", "-1.3", "0.0"),
        ("x2", "-1.3", '0"/><junction x="0" y="0'),
    ],
)
def test_low_level_splice_cannot_rewrite_noncoordinates_or_inject_markup(scope, change):
    damaged = _sheet()
    _, edits, _ = scope._scope(damaged)
    edits[0] = change
    with pytest.raises(ValueError):
        scope._apply(damaged, edits, 7)


@pytest.mark.parametrize(
    "bad",
    [None, bytearray(_sheet()), b"<eagle>", b"x" * (2**21), _sheet(leaf=False), _sheet(records=3)],
)
def test_unsupported_inputs_do_not_disclose_xml(scope, bad):
    with pytest.raises(ValueError, match="^unverified supply scope$"):
        scope.inspect(bad)
