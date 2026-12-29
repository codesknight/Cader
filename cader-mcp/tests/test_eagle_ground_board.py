"""Synthetic component tests for board evidence. No registered drawing required."""

import importlib
from collections import Counter
from decimal import Decimal as D
from itertools import combinations, pairwise
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_ground_board")


@pytest.mark.parametrize("bad", [None, b"", bytearray(b"<eagle/>"), b"<eagle/>", b"<x/>" * (2**19)])
def test_schematic_first(api, monkeypatch, bad):
    def forbidden(*args):
        raise AssertionError("board accessed before a candidate was locked")

    monkeypatch.setattr(api.tree, "_inputs", forbidden)
    with pytest.raises(ValueError, match="^unverified supply board$"):
        api.inspect(bad, b"board")


def test_secondary_pair_must_match_by_identity(api):
    local = {"A": 0, "B": 0, "C": 1, "D": 2}
    roles = dict.fromkeys(local, "local") | {"E": "leaf", "F": "direct", "G": "other"}
    missing = [p for p in combinations(roles, 2) if p[0] in local and p != ("A", "B")]
    pairs, existing = api._pairs(local, roles, missing)
    assert existing == 1 and Counter(pairs.values()) == {
        "local": 5,
        "leaf": 4,
        "direct": 4,
        "other": 4,
    }
    for wrong in [("A", "B"), ("E", "F"), ("F", "G"), missing[1]]:
        with pytest.raises(ValueError):
            api._pairs(local, roles, [wrong, *missing[1:]])


def test_mixed_roles_cannot_be_bound_by_owner_only(api):
    roles = {
        ("X", "1"): "leaf",
        ("X", "2"): "other",
        ("X", "3"): "other",
        ("Y", "1"): "direct",
        ("Y", "2"): "direct",
        ("Z", "2"): "local",
    }
    assert api._permutations(roles) == {
        "repeated_owners": 2,
        "owner_only_permutations": 12,
        "owner_only_role_assignments": 3,
    }


def _lands(api):
    lib = """<libraries><library name="L"><packages><package name="P">
    <smd name="A" x="0" y="0" dx="1" dy="2" layer="1"/>
    <smd name="B" x="3" y="0" dx="1" dy="1" layer="1" stop="no" cream="no"/>
    <pad name="C" x="0" y="4" drill="0.4" diameter="1"/>
    </package></packages></library></libraries>"""
    sch = ET.fromstring(f'<schematic>{lib}<parts><part name="X" library="L"/></parts></schematic>')
    pcb = ET.fromstring(
        f'<board>{lib}<elements><element name="X" library="L" package="P" '
        'rot="R90" x="10" y="6"/></elements></board>'
    )
    roles = {("X", "A"): "local", ("X", "B"): "other", ("X", "C"): "direct"}
    return sch, pcb, {"X": {"Package": "P"}}, roles, api.routes._pads(pcb)


def test_paired_shapes_and_mask_setting(api):
    sch, pcb, devices, roles, placed = _lands(api)
    styles, count = api._lands(sch, pcb, devices, roles, placed)
    assert count == 1 and Counter(styles.values()) == {"round": 1, "rectangle": 2}
    assert placed["X", "C"][0] == {("1", (6, 6)), ("16", (6, 6))}


@pytest.mark.parametrize(
    "kind",
    [
        "mask",
        "pad",
        "layer",
        "drill",
        "coordinate",
        "rot",
        "package",
        "alias",
        "foreign",
        "owner",
        "role",
        "rotated owner",
        "disabled mask",
        "unsupported",
        "zero diameter",
    ],
)
def test_footprint_identity_and_placement(api, kind):
    sch, pcb, devices, roles, placed = _lands(api)
    pkg = pcb.find(".//package")
    a, b, c = list(pkg)
    if kind == "mask":
        b.set("stop", "yes")
    elif kind == "pad":
        a.set("name", "missing")
    elif kind == "layer":
        a.set("layer", "16")
    elif kind == "drill":
        c.set("drill", "0.5")
    elif kind == "coordinate":
        c.set("x", "0.001")
    elif kind == "rot":
        c.set("rot", "R90")
    elif kind == "package":
        pkg.set("urn", "unverified")
    elif kind == "alias":
        ET.SubElement(pkg, "smd", name="a")
    elif kind == "foreign":
        placed["Y", "Z"] = placed["X", "A"]
    elif kind == "owner":
        pcb.find(".//element").set("name", "Y")
    elif kind == "role":
        roles["X", "B"] = "leaf"
    elif kind == "rotated owner":
        pcb.find(".//element").set("rot", "R180")
    elif kind == "disabled mask":
        for doc in (sch, pcb):
            doc.find(".//smd[@name='B']").set("cream", "yes")
    elif kind == "unsupported":
        for doc in (sch, pcb):
            doc.find(".//pad").set("shape", "elongated")
    elif kind == "zero diameter":
        for doc in (sch, pcb):
            doc.find(".//pad").set("diameter", "0.4")
    with pytest.raises((ValueError, KeyError)):
        api._lands(sch, pcb, devices, roles, placed)


@pytest.mark.parametrize("distance", ["0.9", "1", "1.1", "1.2"])
def test_foreign_trace_vs_round_diameter(api, distance):
    x = D(distance)
    placed = {"p": ({("1", (0, 0))}, (1, 1))}
    edge = (("1", (x, 0)), ("1", (x, 3)), ET.Element("wire"), object(), D(".1"))
    args = ([edge], object(), {"p": "leaf"}, {"p": "round"}, placed)
    if x <= D("1.1"):
        with pytest.raises(ValueError):
            api._foreign(*args)
    else:
        assert api._foreign(*args) == 0


def test_square_corner_is_only_a_warning_for_circle(api):
    placed = {"p": ({("1", (0, 0))}, (1, 1))}
    edge = (("1", (D(".9"), D(".9"))), ("1", (2, 2)), ET.Element("wire"), object(), D(".1"))
    assert api._foreign([edge], None, {"p": "leaf"}, {"p": "round"}, placed) == 1
    with pytest.raises(ValueError):
        api._foreign([edge], None, {"p": "leaf"}, {"p": "square"}, placed)


def _route(api):
    nodes = [("16", (-1, 0)), ("16", (0, 0)), *(("1", (i, 0)) for i in range(6))]
    roles = dict.fromkeys("ABC", "local") | {"L": "leaf", "P": "other", "Q": "other"}
    placed = {
        k: ({nodes[i]}, (D(".5"), D(".5")))
        for k, i in zip("ABCLPQ", (3, 4, 5, 0, 6, 7), strict=True)
    }
    edges = list(pairwise(nodes))
    edges.extend([(nodes[6], ("1", (4, D(".1")))), (("1", (4, D("-.1"))), ("1", (4, D("-.2"))))])
    missing = {(a, b): roles[b] for a, b in combinations(roles, 2) if a in "ABC"}
    claim = api._Claim("wire", roles, missing, 0, 2, frozenset("P"))
    signal = ET.fromstring('<signal><wire layer="19" x1="4" y1="0" x2="4" y2="-.1"/></signal>')
    return claim, signal, edges, placed, dict.fromkeys(roles, "rectangle")


def test_via_paths_preserve_one_separate_spur(api):
    claim, signal, edges, placed, styles = _route(api)
    centers = {k: next(iter(v[0])) for k, v in placed.items()}
    graph = api.routes._graph(edges)
    used, through, vias = api._paths(graph, centers, claim.missing)
    assert (len(used), through, vias) == (7, 8, 3)
    assert api._routed(claim, signal, edges, placed, styles) == (6, 12, 8, 3, 7, 1)


@pytest.mark.parametrize(
    "case",
    [
        "cut",
        "duplicated",
        "cycle",
        "bridge",
        "air",
        "face",
        "shift",
        "rectangle",
        "extra",
        "inline",
        "unused",
        "swap",
    ],
)
def test_unverified_route_variants(api, case):
    claim, signal, edges, placed, styles = _route(api)
    if case == "cut":
        edges.pop(2)
    elif case == "duplicated":
        edges.append(edges[0])
    elif case == "cycle":
        edges.append((edges[0][0], edges[3][1]))
    elif case == "bridge":
        edges[-1] = (edges[-1][0], edges[0][1])
    elif case == "air":
        signal[0].set("x1", "4.01")
    elif case == "face":
        placed["L"] = ({("1", (-1, 0))}, (1, 1))
    elif case == "shift":
        edges[-2] = (edges[-2][0], ("1", (4, D(".5"))))
    elif case == "rectangle":
        styles["P"] = "round"
    elif case == "extra":
        edges.append((edges[-2][0], ("1", (4, 2))))
    elif case == "inline":
        claim = api._Claim("wire", claim.roles, claim.missing, 0, 2, frozenset("Q"))
    elif case == "unused":
        edges[-2] = (edges[-2][0], ("16", (4, D(".1"))))
    elif case == "swap":
        placed["P"], placed["Q"] = placed["Q"], placed["P"]
    with pytest.raises((ValueError, KeyError)):
        api._routed(claim, signal, edges, placed, styles)


@pytest.mark.parametrize("fault", ["none", "via", "wrong layer", "bad vertex", "corner"])
def test_polygon_records_never_supply_an_edge(api, fault):
    s = ET.Element("signal")
    for layer in ("1", "16"):
        poly = ET.SubElement(s, "polygon", layer=layer, width=".2")
        for x, y in ((0, 0), (0, 5), (5, 5)):
            ET.SubElement(poly, "vertex", x=str(x), y=str(y))
    placed = {"A": ({("1", (3, 4))}, (D(".2"), D(".2")))}
    edges = [(("1", (1, 2)), ("16", (1, 2)), ET.Element("via"), s, D(".1"))]
    if fault == "none":
        assert api._polygons(s, edges, placed, placed.keys()) == (0,) * 6
        return
    if fault == "via":
        edges *= 2
    elif fault == "wrong layer":
        s[1].set("layer", "1")
    elif fault == "bad vertex":
        s[0][1].set("curve", "90")
    elif fault == "corner":
        placed["A"] = ({("1", (1, 2))}, (D(".1"), D(".1")))
    with pytest.raises(ValueError):
        api._polygons(s, edges, placed, placed.keys())
