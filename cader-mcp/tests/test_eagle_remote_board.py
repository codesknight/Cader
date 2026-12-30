"""Invented layer graphs only. No private files, reference coordinates or CAD."""

import importlib
from decimal import Decimal as D
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as et

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_remote_board")


def star():
    lines = [((-2, 0), (2, 0)), ((0, -1), (0, 30))]
    lines.extend([((-2, k), (2, k)) for k in range(2, 12, 2)])
    groups = [(chr(65 + i), [i], {}, set(), set()) for i in range(7)]
    return {}, lines, groups, set()


@pytest.mark.parametrize(
    "fault", ["disconnect", "extra", "alias", "wrong", "duplicate", "marker", None]
)
def test_target_finds_whole_peer_family_before_board(api, fault):
    snap = star()
    _, lines, groups, _ = snap
    if fault is None:
        assert api._family(snap, "A") == "B"
        return
    if fault == "disconnect":
        lines[3] = ((1, 5), (2, 5))
    elif fault == "extra":
        groups.append(("H", [6], {}, set(), set()))
    elif fault == "wrong":
        lines[5] = ((-3, -2), (-1, 2))
    elif fault == "alias":
        groups[4] = ("a", [4], {}, set(), set())
    elif fault == "marker":
        groups[3][-1].add((0, 4))
    else:
        groups[4][1].append(5)
    with pytest.raises(ValueError):
        api._family(snap, "A")


def wire(sig, a, b, layer="1"):
    return et.SubElement(
        sig,
        "wire",
        x1=str(a[0]),
        y1=str(a[1]),
        x2=str(b[0]),
        y2=str(b[1]),
        layer=layer,
        width="0.1",
    )


def via(sig, x, y):
    return et.SubElement(sig, "via", x=str(x), y=str(y), drill="0.2", extent="1-16")


def land(x, y, through=False):
    return (
        {(layer, (D(x), D(y))) for layer in (("1", "16") if through else ("1",))},
        (D("0.2"), D("0.2")),
    )


def graph():
    pcb = et.fromstring("<board><signals/></board>")
    nets = {k: et.SubElement(pcb[0], "signal", name=k) for k in "ABCDEFG"}
    pads = {}
    placed = {}
    for i, (sig, n, tracks) in enumerate(
        zip(nets, (6, 8, 2, 3, 3, 2, 2), (0, 18, 3, 3, 8, 5, 5), strict=True)
    ):
        y = i * 20
        for j in range(tracks):
            wire(nets[sig], (j * 2, y), (j * 2 + 2, y))
        points = [(0, y), (2 * tracks, y)] + [(2 * j, y) for j in range(1, n - 1)]
        if sig == "A":
            points = [(2 * j, y) for j in range(6)]
            for j in range(3):
                via(nets[sig], 2 * j, y + 3)
        elif sig == "D":
            via(nets[sig], 2, y)
            wire(nets[sig], (2, y), (2, y + 2), "16")
            wire(nets[sig], (2, y + 2), (2, y + 5), "16")
            points[-1] = (2, y + 5)
        for j, (x, v) in enumerate(points):
            pads[sig, j] = sig
            placed[sig, j] = land(x, v, through=(j == n - 1 and sig != "C"))
    return pcb, nets, placed, pads


def test_all_components_and_exact_pair_sets(api):
    pcb, nets, placed, pads = graph()
    explicit, empty, tracks = api._routes(pcb, nets, placed, pads, "A", "B")
    assert empty == 3 and tracks == {"1": 42, "16": 2, None: 4}
    declared = api.sheet.pairs(pads)
    assert declared - explicit == set(combinations([("A", j) for j in range(6)], 2))
    assert len(explicit) == 37 and sum(a[0] == "B" for a, b in explicit) == 28
    for s in nets.values():
        s[:] = reversed(list(s))
    assert api._routes(pcb, nets, placed, pads, "A", "B") == (explicit, empty, tracks)


def test_review_reports_only_counts_and_limits_after_identity_check(api, monkeypatch):
    # Inject a verified synthetic inventory at the XML binding boundary.
    # Keep the actual layer, route, contour and terminal comparisons.
    pcb, nets, placed, pads = graph()
    xml = et.fromstring("<eagle><drawing><layers/></drawing></eagle>")
    for number, name in (("1", "Top"), ("16", "Bottom"), ("19", "Unrouted")):
        et.SubElement(xml[0][0], "layer", number=number, name=name, active="yes")
    xml[0].append(pcb)
    text = et.SubElement(et.SubElement(pcb, "plain"), "text", layer="16")
    text.text = "unrelated"
    et.SubElement(et.SubElement(pcb, "designrules"), "param", name="layerSetup", value="(1*16)")
    for layer in ("1", "16"):
        poly = et.SubElement(nets["A"], "polygon", width="1", layer=layer, isolate="1")
        for x, y in ((0, 0), (2, 0), (2, 3), (0, 3)):
            et.SubElement(poly, "vertex", x=str(x), y=str(y))
    monkeypatch.setattr(api, "_claim", lambda _: ("A", "B", pads.copy()))
    evidence = {"connected_pins": 26, "connected_pads": 26, "multi_pad_pins": 0}
    monkeypatch.setattr(api.tree, "_inputs", lambda *_: (None, pcb, evidence, None, pads))
    monkeypatch.setattr(api, "_layout", lambda *_: placed)
    result = api.inspect(b"challenge", et.tostring(xml))
    assert (result["explicit_pairs"], result["unwitnessed_pairs"]) == (37, 15)
    assert (
        result["target_explicit_pairs"],
        result["peer_explicit_pairs"],
        result["other_explicit_pairs"],
    ) == (0, 28, 9)
    assert all(type(v) in (int, bool) for v in result.values())
    assert result["review_only"] is True
    for flag in (
        "pour_verified",
        "physical_continuity_verified",
        "engineering_verified",
        "write_authorized",
    ):
        assert result[flag] is False
    xml[0][0][1].set("active", "no")
    with pytest.raises(ValueError):
        api.inspect(b"challenge", et.tostring(xml))
    xml[0][0][1].set("active", "yes")
    wire(pcb.find("plain"), (3, 4), (7, 8))
    with pytest.raises(ValueError):
        api.inspect(b"challenge", et.tostring(xml))


def test_nonadjacent_bypass_near_a_land_is_ambiguous(api):
    pcb = et.fromstring('<board><signals><signal name="Z"/></signals></board>')
    sig = pcb[0][0]
    wire(sig, (0, 0), (4, 0))
    wire(sig, (4, 0), (4, 2))
    wire(sig, (4, 2), (0, 2))
    wire(sig, (0, 2), (0, "0.15"))
    wire(sig, (0, "0.15"), (-3, "0.15"))
    edges, _ = api.routes._routes(pcb)
    pads = {"first": "Z", "last": "Z"}
    placed = {"first": land(0, 0), "last": land(-3, "0.15")}
    with pytest.raises(ValueError, match="ambiguous route attachment"):
        api._components(edges, placed, pads, "A")


def test_opposite_layer_crossing_without_via_never_joins(api):
    pcb = et.fromstring('<board><signals><signal name="T"/><signal name="B"/></signals></board>')
    wire(pcb[0][0], (-4, 0), (4, 0))
    wire(pcb[0][1], (0, -3), (0, 3), "16")
    edges, _ = api.routes._routes(pcb)
    pads = {0: "T", 1: "T", 2: "B", 3: "B"}
    placed = {0: land(-4, 0), 1: land(4, 0), 2: land(0, -3, True), 3: land(0, 3, True)}
    pairs, empty, hits = api._components(edges, placed, pads, "A")
    assert pairs == {(0, 1), (2, 3)} and empty == 0 and len(hits) == 4
    via(pcb[0][1], 0, 0)
    with pytest.raises(ValueError):
        api._components(api.routes._routes(pcb)[0], placed, pads, "A")


@pytest.mark.parametrize(
    "fault",
    [
        "floating",
        "wrong_via_owner",
        "missing",
        "unrouted",
        "via_extent",
        "curve",
        "wrong_side",
        "extra",
        "foreign_member",
        "through_via",
        "duplicate",
        "interior",
        "colliding_pads",
        "overlapping_vias",
        "disconnected",
        "foreign_trace",
        "unknown",
        "short",
        "signal_swap",
        "double_hit",
        "unused_contact",
        "missing_via",
        "nested_via",
    ],
)
def test_route_rejects_ambiguity_and_geometric_changes(api, fault):
    pcb, nets, placed, pads = graph()
    a, b, c, d = nets["A"], nets["B"], nets["C"], nets["D"]
    if fault == "floating":
        a[0] = wire(et.Element("signal"), (110, 0), (120, 0))
    elif fault == "wrong_via_owner":
        b.append(a[0])
        a.remove(a[0])
    elif fault == "missing":
        b.remove(b[0])
    elif fault == "unrouted":
        wire(a, (0, 0), (2, 0), "19")
    elif fault == "via_extent":
        a[0].set("extent", "1-2")
    elif fault == "curve":
        b[0].set("curve", "90")
    elif fault == "wrong_side":
        c[0].set("layer", "16")
    elif fault == "extra":
        wire(c, (0, 40), (0, 41))
    elif fault == "foreign_member":
        pads["B", 0], pads["A", 0] = "A", "B"
    elif fault == "through_via":
        placed["A", 0] = land(0, 3, True)
    elif fault == "duplicate":
        b[1] = b[0]
    elif fault == "interior":
        placed["A", 0] = land(1, 40)
    elif fault == "colliding_pads":
        placed["A", 0] = land(0, 20)
    elif fault == "overlapping_vias":
        a[1].set("x", "0.1")
    elif fault == "disconnected":
        c[1].set("x2", "4.01")
    elif fault == "foreign_trace":
        placed["A", 0] = land(1, D("40.15"))
    elif fault == "unknown":
        et.SubElement(c, "unassigned")
    elif fault == "short":
        c[1].set("x2", c[1].get("x1"))
    elif fault == "signal_swap":
        b[0], c[0] = c[0], b[0]
    elif fault == "double_hit":
        placed["D", 2] = land(2, 60, True)
    elif fault == "unused_contact":
        placed["H", 0] = land(0, 20)
    elif fault == "missing_via":
        d.remove(d.find("via"))
    else:
        via(et.SubElement(pcb, "plain"), 0, 0)
    with pytest.raises(ValueError):
        api._routes(pcb, nets, placed, pads, "A", "B")


@pytest.mark.parametrize(
    "fault",
    ["interior", "diagonal", "collapsed", "width", "arc", "layer", "isolate", "extra", None],
)
def test_outline_controls_cannot_create_a_path(api, fault):
    pcb = et.fromstring("<board><signals><signal/></signals></board>")
    target = pcb[0][0]
    for layer in ("1", "16"):
        ring = et.SubElement(target, "polygon", width="1", isolate="0.1", layer=layer)
        for x, y in ((0, 0), (3, 0), (3, 4), (0, 4)):
            et.SubElement(ring, "vertex", x=str(x), y=str(y))
    if fault is None:
        assert api._outlines(pcb, target) == 2
        assert api.routes._routes(pcb) == ([], 0)
        return
    if fault == "interior":
        ring[1].set("x", "2")
        ring[2].set("x", "2")
    elif fault == "diagonal":
        ring[0].set("x", "0.1")
    elif fault == "collapsed":
        for poly in target:
            for j, v in enumerate(poly):
                v.set("x", "1")
                v.set("y", str(j))
    elif fault == "width":
        ring.set("width", "nan")
    elif fault == "arc":
        ring[0].set("curve", "90")
    elif fault == "layer":
        ring.set("layer", "1")
    elif fault == "isolate":
        ring.set("isolate", "0")
    else:
        et.SubElement(ring, "vertex", x="4", y="4")
    with pytest.raises(ValueError):
        api._outlines(pcb, target)


@pytest.mark.parametrize(
    "raw", [b"", b"broken", None, b"<!ENTITY danger>", "unsupported", b"x" * (2**21)]
)
def test_public_error_stays_anonymous(api, raw):
    with pytest.raises(ValueError, match="^unverified remote board$"):
        api.inspect(raw, b"missing")
