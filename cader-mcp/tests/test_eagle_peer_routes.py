"""Synthetic explicit-route controls. No CAD, files or third-party readers needed."""

import importlib
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as et

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_peer_routes")


def wire(signal, a, b, layer="1"):
    return et.SubElement(
        signal,
        "wire",
        x1=str(a[0]),
        y1=str(a[1]),
        x2=str(b[0]),
        y2=str(b[1]),
        layer=layer,
        width="0.2",
    )


def pcb():
    board = et.Element("board")
    container = et.SubElement(board, "signals")
    flag = et.SubElement(container, "signal", name="unused")
    for x, y in ((0, 1), (1, 1), (1, 2)):
        wire(flag, (x, 20), (y, 20))
    return board, flag, et.SubElement(container, "signal", name="power")


def pad(placed, signal, i, x, *, through=False, y=1):
    k = f"P{i}", "1"
    et.SubElement(signal, "contactref", element=k[0], pad=k[1])
    layers = ["1", "16"] if through else ["1"]
    placed[k] = (
        {(layer, (Decimal(x), Decimal(y))) for layer in layers},
        (Decimal(".1"), Decimal(".1")),
    )
    return k


def via(signal, x):
    return et.SubElement(signal, "via", x=str(x), y="1", extent="1-16", drill="0.1")


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "absent",
        "multiple",
        "bent",
        "end",
        "fold",
        "width",
        "layer",
        "via",
        "third",
        "through",
        "foreign",
        "protected",
        "curve",
        "extension",
    ],
)
def test_zero_length_foreign_trace_is_audited_but_never_used_to_connect(api, fault):
    doc, flag, signal = pcb()
    left, dot, right = flag
    protected = [signal]
    match fault:
        case "absent":
            flag.remove(dot)
        case "multiple":
            wire(flag, (2, 20), (2, 20))
        case "bent":
            right.set("y2", "21")
        case "end":
            flag.remove(left)
        case "fold":
            right.set("x2", "0")
        case "width":
            dot.set("width", "0.4")
        case "layer":
            right.set("layer", "16")
        case "via":
            via(flag, 1).set("y", "20")
        case "third":
            wire(flag, (1, 20), (2, 21))
        case "through":
            wire(signal, (1, 19), (1, 21))
        case "foreign":
            flag.remove(left)
            signal.append(left)
        case "protected":
            protected.append(flag)
        case "curve":
            left.set("curve", "90")
        case "extension":
            et.SubElement(dot, "extra")
    raw = et.tostring(doc)
    if fault == "ok":
        assert len(api._edges(doc, protected)) == 2
        with pytest.raises(ValueError, match="zero-length"):
            api.routes._routes(doc)
    else:
        with pytest.raises(ValueError):
            api._edges(doc, protected)
    assert et.tostring(doc) == raw


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "missing",
        "via",
        "wrong_layer",
        "spur",
        "island",
        "bridge",
        "foreign",
        "cycle",
        "pad",
        "swap",
        "polygon",
        "other_terminal",
        "same_center",
    ],
)
def test_mixed_surface_and_through_sites_require_a_single_explicit_tree(api, fault):
    doc, flag, signal = pcb()
    placed = {}
    keys = {pad(placed, signal, i, i, through=i in (1, 4)) for i in range(6)}
    for x in (0, 1, 3, 4):
        wire(signal, (x, 1), (x + 1, 1))
    transition = via(signal, 2)
    via(signal, 3)
    underside = wire(signal, (2, 1), (3, 1), "16")
    match fault:
        case "missing":
            signal.remove(underside)
        case "via":
            signal.remove(transition)
        case "wrong_layer":
            underside.set("layer", "1")
        case "spur":
            wire(signal, (2, 1), (2, 4))
        case "island":
            wire(signal, (12, 1), (13, 1))
        case "bridge":
            wire(signal, (1, 1), (1, 4))
            wire(signal, (1, 4), (4, 1))
        case "foreign":
            wire(flag, (0, 1), (0, 2))
        case "cycle":
            wire(signal, (2, 1), (3, 1))
        case "pad":
            pad(placed, flag, 20, 1)
        case "swap":
            signal.find("contactref").set("pad", "2")
        case "polygon":
            et.SubElement(signal, "polygon", layer="1")
        case "other_terminal":
            wire(flag, (1, 1), (1, 4), "16")
        case "same_center":
            placed["P2", "1"] = placed["P0", "1"]
    edges = api._edges(doc, [signal])
    if fault != "ok":
        with pytest.raises(ValueError):
            api._supply(edges, placed, signal, keys)
    else:
        assert api._supply(edges, placed, signal, keys) == {
            "supply_endpoints": 6,
            "supply_tracks": 5,
            "supply_vias": 2,
            "supply_cut_refusals": 7,
        }


@pytest.mark.parametrize(
    "fault", ["ok", "through", "single", "skipped", "extra_via", "name_only", "unrouted_smd"]
)
def test_shared_network_is_a_forest_without_inferred_pour_edges(api, fault):
    doc, _, signal = pcb()
    placed = {}
    keys = {pad(placed, signal, i, x, through=x == 20) for i, x in enumerate([0, 1, 10, 20])}
    for x in (0, 1, 10):
        wire(signal, (x, 1), (x + 1, 1))
    via(signal, 2)
    post = via(signal, 11)
    match fault:
        case "through":
            wire(signal, (11, 1), (20, 1), "16")
        case "single":
            placed["P2", "1"] = ({("1", (12, 1))}, (0.1, 0.1))
        case "skipped":
            signal.remove(post)
        case "extra_via":
            via(signal, 10)
        case "name_only":
            wire(signal, (2, 1), (10, 1))
        case "unrouted_smd":
            placed["P3", "1"] = ({("1", (20, 1))}, (0.1, 0.1))
    edges = api._edges(doc, [signal])
    if fault != "ok":
        with pytest.raises(ValueError):
            api._shared(edges, placed, signal, keys)
    else:
        got = api._shared(edges, placed, signal, keys)
        assert got == {
            "shared_tracks": 3,
            "shared_vias": 2,
            "shared_endpoints": 3,
            "shared_no_endpoint": 1,
            "single_pad_trees": 1,
            "two_pad_trees": 1,
        }


@pytest.mark.parametrize(
    "fault", ["ok", "layer", "vertex", "arc", "duplicate", "concave", "reverse", "empty"]
)
def test_chord_projection_is_strict_and_never_counts_the_boundary(api, fault):
    contour = et.Element("polygon", layer="16")
    points = [
        (0, 1),
        (0, 4),
        (0, 7),
        (1, 8),
        (4, 8),
        (7, 8),
        (8, 7),
        (8, 4),
        (8, 1),
        (7, 0),
        (4, 0),
        (1, 0),
    ]
    for i, (x, y) in enumerate(points):
        item = et.SubElement(contour, "vertex", x=str(x), y=str(y))
        if i % 3 == 2:
            item.set("curve", "-90")
    match fault:
        case "layer":
            contour.set("layer", "1")
        case "vertex":
            contour[0].tag = "point"
        case "arc":
            contour[2].set("curve", "90")
        case "duplicate":
            contour[1].set("y", "7")
        case "concave":
            contour[1].set("x", "2")
        case "reverse":
            contour[:] = list(reversed(contour))
        case "empty":
            contour.clear()
    if fault == "ok":
        assert api._outline(contour, [(4, 4), (0, 4), (0, 0), (12, 16), (1, 1)]) == 2
    else:
        with pytest.raises(ValueError):
            api._outline(contour, [(4, 4)])


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "gap",
        "overlap",
        "corner",
        "other",
        "mapped",
        "declared",
        "shape",
        "layer",
        "different",
    ],
)
def test_unassigned_touch_needs_one_same_device_rectangular_edge(api, fault):
    source = et.fromstring("""<schematic><parts>
    <part name="X" library="lib" deviceset="part" device="D"/></parts>
    <libraries><library name="lib">
    <packages><package name="pkg">
    <smd name="1" layer="1"/><smd name="2" layer="1"/></package></packages>
    <devicesets><deviceset name="part"><devices><device name="D" package="pkg">
    <connects><connect pad="1"/></connects></device></devices>
    </deviceset></devicesets></library></libraries></schematic>""")
    board = et.fromstring("""<board><elements>
    <element name="X" library="lib" package="pkg"/></elements>
    <libraries><library name="lib"><packages><package name="pkg">
    <smd name="1" layer="1"/><smd name="2" layer="1"/></package></packages>
    </library></libraries></board>""")
    assigned = ("X", "1")
    vacant = ("Y" if fault == "other" else "X", "2")
    placed = {
        assigned: ({("1", (0, 0))}, (1, 1)),
        vacant: (
            {
                (
                    "16" if fault == "layer" else "1",
                    ({"gap": 3, "overlap": 1}.get(fault, 2), 2 if fault == "corner" else 0),
                )
            },
            (1, 1),
        ),
    }
    pads = {assigned: "g"}
    if fault == "mapped":
        pads[vacant] = "g"
    if fault == "declared":
        source.find(".//connect").set("pad", "1 2")
    if fault == "shape":
        for root in (source, board):
            root.find(".//smd").set("roundness", "70")
    if fault == "different":
        board.find(".//smd").set("layer", "16")
    if fault == "none":
        assert api._unassigned(source, board, placed, pads, {assigned}) == 1
    else:
        with pytest.raises(ValueError):
            api._unassigned(source, board, placed, pads, {assigned})
