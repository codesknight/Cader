"""Synthetic directed line and device controls. No archive, drawing or CAD."""

import importlib
from dataclasses import replace
from itertools import permutations
from math import inf, nextafter
from pathlib import Path
from xml.etree import ElementTree as et

import pytest


@pytest.fixture
def api(monkeypatch):
    # The registered Export and re-opened sheet checks depend on the corpus reader.
    pytest.importorskip("ezdxf")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    module = importlib.import_module("eagle_ground_projection")
    # Bind the first corner of this miniature synthetic symbol only.
    monkeypatch.setattr(module, "_CORNER", 1)
    return module


CENTER = (0.0, 0.0)
JOINT = (20.0, 9.0)
OBSERVED = (nextafter(20.0, -inf), 9.0)
BAD = (
    ((-6.0, 0.0), (-1.0, 0.0)),
    ((0.25, 0.0), (6.0, 0.0)),
    ((0.0, -5.0), (0.0, -0.5)),
    ((0.0, 0.75), (0.0, 8.0)),
)
HEADS = ((0, 1), (1, 0), (2, 1), (3, 0))
CLEAN = tuple((CENTER, line[1]) if i % 2 else (line[0], CENTER) for i, line in enumerate(BAD))
ENDS = (CLEAN[0][0], JOINT, JOINT, CLEAN[1][1], CLEAN[2][0], CLEAN[3][1])
NATIVE = (ENDS[0], OBSERVED, OBSERVED, *ENDS[3:])
DOTS = (CENTER, (10.0, 2.0), (10.0, 2.0))
ORIGINAL = CLEAN, ENDS, DOTS
DAMAGED = BAD, ENDS, DOTS


def _observe(api, lines, ends=NATIVE, dots=DOTS):
    raw = lines, ends, dots
    return raw, api.arms._evaluate(*raw)


def _reads(api):
    return [_observe(api, lines) for lines in (BAD, BAD, CLEAN, CLEAN, BAD, CLEAN)]


def test_repeated_dwgs_need_their_own_registered_readbacks(api, monkeypatch):
    # Stand-ins for already verified host objects, no simulated CAD launch.
    exports = tuple(
        api.cycle.Export(key.encode(), key, bytes([i]), str(i), b"same", {}, {})
        for i, key in enumerate("aabbcd")
    )
    headers = [e.dwg_sha256 for e in exports]
    expected = _reads(api)
    monkeypatch.setattr(api.cycle, "_export", lambda _: None)

    def versions(saved):
        if [e.dwg_sha256 for e in saved] != list("adbc"):
            raise ValueError

    monkeypatch.setattr(api.cycle, "_versions", versions)
    monkeypatch.setattr(api, "_version", lambda item: headers[item.native[0]])
    monkeypatch.setattr(
        api.contacts, "extract", lambda data, *, native_sha256: expected[data[0]][0]
    )
    assert api._readbacks(exports) == expected
    for order in permutations(exports):
        # The host supplies provenance within both identical-DWG pairs.
        if [e.dwg_sha256 for e in order] != list("aabbcd"):
            with pytest.raises(ValueError):
                api._readbacks(order)
        else:
            assert api._readbacks(order) == expected
    for key, value in (("survey", b"other"), ("native_sha256", "0")):
        with pytest.raises(ValueError):
            api._readbacks((*exports[:1], replace(exports[1], **{key: value}), *exports[2:]))
    headers[1] = "other"
    with pytest.raises(ValueError):
        api._readbacks(exports)


def test_anonymous_tip_direction_and_two_records(api):
    obs = _observe(api, BAD, ENDS, (CENTER, CENTER))[1]
    assert api._match(BAD, CLEAN, obs, 2) == {
        0: ("x2", -1.0, 0.0),
        1: ("x1", 0.25, 0.0),
        2: ("y2", -0.5, 0.0),
        3: ("y1", 0.75, 0.0),
    }
    api._native(_reads(api), ORIGINAL, DAMAGED)


@pytest.mark.parametrize(
    "heads",
    [
        HEADS[::-1],
        (HEADS[1], HEADS[0], *HEADS[2:]),
        ((0, 0), *HEADS[1:]),
        (*HEADS[1:], HEADS[1]),
        HEADS[:3],
    ],
)
def test_heads_must_retain_every_axis_side_and_position(api, heads):
    report, (site,) = _observe(api, BAD)[1]
    with pytest.raises(ValueError):
        api._match(BAD, CLEAN, (report, (replace(site, heads=heads),)), 1)


@pytest.mark.parametrize(
    "after",
    [
        (BAD[0], *CLEAN[1:]),
        (((-6.01, 0.0), CENTER), *CLEAN[1:]),
        ((CLEAN[0][0], (nextafter(0.0, inf), 0.0)), *CLEAN[1:]),
        (*CLEAN, CLEAN[0]),
    ],
)
def test_full_ordered_delta_must_agree(api, after):
    with pytest.raises(ValueError):
        api._match(BAD, after, _observe(api, BAD)[1], 1)


@pytest.mark.parametrize("stage", range(6))
@pytest.mark.parametrize("kind", ["device", "stage", "wire", "dot", "state"])
def test_each_read_bound_even_when_candidate_unchanged(api, stage, kind):
    reads = _reads(api)
    (wires, ends, dots), observation = reads[stage]
    if kind == "device":
        ends = (*ends[:-1], (0.0, 8.001))
    elif kind == "stage":
        wires = CLEAN if wires == BAD else BAD
    elif kind == "wire":
        wires = (wires[0][::-1], *wires[1:])
    elif kind == "dot":
        dots = (CENTER, dots[1], (10.0, 2.01))
    else:
        observation = ({"status": "ambiguous"}, ())
    reads[stage] = (wires, ends, dots), observation
    with pytest.raises(ValueError):
        api._native(reads, ORIGINAL, DAMAGED)


@pytest.mark.parametrize(
    "tips",
    [
        ENDS,
        NATIVE[:-1],
        (NATIVE[0], JOINT, *NATIVE[2:]),
        (NATIVE[0], (nextafter(20.0, inf), 9.0), (nextafter(20.0, inf), 9.0), *NATIVE[3:]),
        (NATIVE[0], (20.0, nextafter(9.0, -inf)), (20.0, nextafter(9.0, -inf)), *NATIVE[3:]),
        (NATIVE[0], OBSERVED, OBSERVED, *NATIVE[3:-1], OBSERVED),
    ],
)
def test_no_general_ulp_tolerance_on_device_tips(api, tips):
    with pytest.raises(ValueError):
        api._devices(ENDS, tips)


def test_same_drift_at_different_contiguous_joint_rejected(api):
    prefix = ((-14.0, 0.0), (-11.0, 0.0))
    with pytest.raises(ValueError):
        api._devices((*prefix, *ENDS), (*prefix, *NATIVE))


def test_corner_requires_same_insert_orientation_and_local_shift(api):
    node = et.fromstring('<instance x="0" y="0"/>')
    lines = (ENDS[:2], ENDS[2:4])
    api._corner(node, lines)
    with pytest.raises(ValueError):
        api._corner(node, (ENDS[:2], ENDS[3:5]))
    node.set("rot", "MR0")
    with pytest.raises(ValueError):
        api._corner(node, lines)
    node.set("rot", "R0")
    node.set("x", "5000")
    with pytest.raises(ValueError):
        api._corner(node, lines)


def test_project_only_straight_symbol_lines_and_nonpoint_pins(api):
    symbol = et.fromstring(
        '<symbol><wire x1="1" y1="2" x2="2" y2="2"/>'
        '<wire curve="30"/><pin length="point"/>'
        '<pin x="4" y="5" rot="R270" length="short"/>'
        '<circle/><pin x="1" y="0" length="middle"/></symbol>'
    )
    assert list(api._lines(symbol)) == [
        ((1, 2), (2, 2)),
        ((4, 5), (4, 5 - 2.54)),
        ((1, 0), (1 + 5.08, 0)),
    ]


def test_xml_projection_binds_instance_transform_and_coincident_records(api, monkeypatch):
    wire = '<wire x1="1" y1="2" x2="3" y2="4"/>'
    marks = "".join(f'<junction x="{i}" y="1"/>' for i in range(84))
    outside = (
        "<eagle><drawing><schematic><sheets><sheet><nets><net><segment>"
        + wire * 325
        + marks
        + '<junction x="1" y="1"/>'
        + "</segment></net></nets></sheet></sheets></schematic></drawing></eagle>"
    )
    join = et.fromstring("<symbol>" + wire + '<wire x1="3" y1="4" x2="7" y2="0"/></symbol>')
    rotated = et.fromstring("<symbol>" + wire * 1131 + "</symbol>")
    placements = [
        (et.fromstring('<instance x="0" y="0"/>'), None, join),
        (et.fromstring('<instance x="5" y="9" rot="MR90"/>'), None, rotated),
    ]
    monkeypatch.setattr(api.inventory, "_placed", lambda *_: placements)
    wires, tips, circles = api._project(outside.encode())
    assert len(wires) == 325 and wires[0] == ((1, 2), (3, 4))
    assert len(tips) == 2266 and tips[1] == tips[2] == (3, 4)
    assert tips[4] == pytest.approx((7, 10)) and tips[5] == pytest.approx((9, 12))
    assert circles.count((1, 1)) == 2
    with pytest.raises(ValueError):
        api._project(outside.replace('<junction x="1"', '<junction x="123"', 1).encode())


@pytest.mark.parametrize("fault", ["side", "old", "target", "identity", "scope", "count", None])
def test_synthetic_projection_needs_independent_damaged_sheet_match(api, monkeypatch, fault):
    edits = {
        0: ("x2", "-1", "0"),
        1: ("x1", "0.25", "0"),
        2: ("y2", "-0.5", "0"),
        3: ("y1", "0.75", "0"),
    }
    if fault in ("side", "old", "target"):
        edits[0] = {
            "side": ("x1", "-1", "0"),
            "old": ("x2", "-0.1", "0"),
            "target": ("x2", "-1", "0.9"),
        }[fault]
    view = {"center_records": 1}
    case = {"damaged_only": {} if fault == "scope" else view}
    after = b"other" if fault == "identity" else b"source"
    monkeypatch.setattr(api, "_project", lambda _: DAMAGED)
    monkeypatch.setattr(api.trial.scope, "_scope", lambda _: (after, edits, view))
    args = b"source", ORIGINAL, b"raw", case, 2 if fault == "count" else 1
    if fault is None:
        api._synthetic(*args)
    else:
        with pytest.raises(ValueError):
            api._synthetic(*args)


@pytest.mark.parametrize("exports", [(), [None] * 6, (None,) * 6, ((),) * 7])
def test_public_failure_does_not_disclose_payload(api, exports):
    with pytest.raises(ValueError, match="^unverified supply projection$"):
        api.inspect(b"source", b"board", exports)
