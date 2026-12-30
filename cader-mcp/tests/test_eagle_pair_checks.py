"""Anonymous topology, endpoint-path and denial controls."""

import importlib
from decimal import Decimal as D
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

KEYS = (("a", "1"), ("b", "2"), ("c", "3"), ("d", "4"))


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return tuple(
        importlib.import_module("eagle_pair_" + suffix) for suffix in ("study", "samples", "tracks")
    )


def matrix():
    all_pairs = frozenset(combinations(KEYS, 2))
    return tuple(
        all_pairs - frozenset(combinations([k for i, k in enumerate(KEYS) if mask & 1 << i], 2))
        for mask in range(16)
    )


def chain(length=3):
    root = ET.Element("board")
    net = ET.SubElement(ET.SubElement(root, "signals"), "signal", name="s")
    placed = {}
    for (part, pad), i in zip(KEYS, (0, 1, 2, length), strict=True):
        ET.SubElement(net, "contactref", element=part, pad=pad)
        placed[part, pad] = ({("16", (D(i), D(0)))}, (D(".1"), D(".1")))
    for i in range(length):
        ET.SubElement(
            net,
            "wire",
            x1=str(i),
            x2=str(i + 1),
            y1="0",
            y2="0",
            layer="16",
            width=".1",
        )
    return root, net, placed


@pytest.mark.parametrize(
    "fault",
    ["none", "wrong_pairs", "extra", "wrong_segment", "wrong_count", "wrong_source"],
)
def test_all_masks_compare_pair_identities(modules, monkeypatch, fault):
    _, samples, _ = modules
    states = matrix()
    edits = {i: None for i in range(4)}
    assert len(states[3]) == len(states[5]) and states[3] != states[5]

    def render(_, changes):
        return sum(1 << i for i in changes)

    def graph(mask, *_):
        missing = list(states[mask])
        if mask == 3 and fault == "wrong_pairs":
            missing = list(states[5])
        if mask == 7 and fault == "extra":
            missing.append(missing[0])
        return (
            {
                "missing": missing,
                "unexpected": [],
                "faults": [] if mask == 15 else [{"segment": int(fault == "wrong_segment")}],
                "matched_pairs": 833 - len(missing) + int(fault == "wrong_count"),
                "expected_pairs": 833,
            },
        )

    monkeypatch.setattr(samples.sheet, "patch", render)
    monkeypatch.setattr(samples.sheet, "inspect_sheet", graph)
    args = (0, edits, KEYS, 14 if fault == "wrong_source" else 15, (), 0)
    if fault == "none":
        assert samples._subsets(*args) == states
    else:
        with pytest.raises(ValueError):
            samples._subsets(*args)


def test_reject_false_negative_and_unrelated_error(modules, monkeypatch):
    _, samples, _ = modules
    monkeypatch.setattr(samples.candidate, "_assess", lambda raw: None)
    with pytest.raises(ValueError):
        samples._refusal(b"control")

    def unrelated(_):
        raise ValueError("unexpected")

    monkeypatch.setattr(samples.candidate, "_assess", unrelated)
    with pytest.raises(ValueError):
        samples._refusal(b"control")


def test_reject_blended_cases(modules, monkeypatch):
    _, samples, _ = modules
    monkeypatch.setattr(samples.sheet, "patch", lambda *_: pytest.fail("composition"))
    case = (KEYS, "n", matrix())
    for keys, net in (
        (KEYS, "p"),
        (KEYS, "N"),
        (tuple((k + "1", p) for k, p in KEYS), "p"),
    ):
        with pytest.raises(ValueError):
            samples._separate(b"", (), (case, (keys, net, matrix())), dict.fromkeys(range(8)))


@pytest.mark.parametrize(
    "fault",
    [
        "via",
        "polygon",
        "arc",
        "layer",
        "overlap",
        "length",
        "missing",
        "foreign",
        "duplicate",
        "contact",
        "curve",
        "touch",
    ],
)
def test_reject_unsupported_trace(modules, fault):
    _, _, tracks = modules
    _, net, placed = chain()
    wires = net.findall("wire")
    if fault in ("via", "polygon"):
        ET.SubElement(net, fault)
    elif fault == "arc":
        wires[1].set("curve", "90")
    elif fault == "layer":
        wires[2].set("layer", "1")
    elif fault == "overlap":
        wires[0].set("x2", "1.5")
    elif fault == "length":
        wires[0].set("width", "0")
    elif fault == "missing":
        net.remove(wires[0])
    elif fault == "foreign":
        placed["f", "2"] = ({("16", (D(".5"), D(".1")))}, (D(".1"), D(".1")))
    elif fault == "duplicate":
        placed[KEYS[1]] = placed[KEYS[0]]
    elif fault == "contact":
        net.find("contactref").set("pad", "x")
    elif fault == "curve":
        wires[0].set("curve", "0")
    elif fault == "touch":
        placed[KEYS[0]] = (placed[KEYS[0]][0], (D(1), D(1)))
    with pytest.raises(ValueError):
        tracks._trace(net, placed, KEYS, 3)


def test_via_must_reject_with_original_reason(modules):
    _, _, tracks = modules
    pcb, net, _ = chain()
    via = ET.SubElement(net, "via", x="1", y="2", extent="1-16", drill=".2")
    with pytest.raises(ValueError):
        tracks._route_limit(pcb)
    via.set("shape", "octagon")
    with pytest.raises(ValueError, match="^unsupported via extent or attribute$"):
        tracks.routes._routes(pcb)
    # An identical refusal string on a different board is insufficient.
    with pytest.raises(ValueError):
        tracks._route_limit(pcb)


def test_capacity_and_denial(modules, monkeypatch):
    study, samples, tracks = modules

    def view(n):
        _, net, placed = chain(n)
        paths = tracks._trace(net, placed, KEYS, n)
        assert paths[KEYS[0], KEYS[3]] == tuple(range(n))
        return tracks.capacity.inspect(matrix(), paths)

    views = (view(14), view(8))
    limits = {
        "strict_routes_rejected": True,
        "unsupported_vias": 15,
        "airwires": 1,
        "polygons": 2,
    }
    monkeypatch.setattr(samples, "reconstruct", lambda *_: ("SECRET", "SECRET"))
    monkeypatch.setattr(tracks, "observe", lambda *_: (limits, views))
    out = study._inspect({}, b"", b"", b"")
    assert "SECRET" not in str(out)
    assert not ({"status", "next", "review_tasks", "candidate"} & out.keys())
    assert (
        out["write_authorized"] is out["engineering_verified"] is out["repair_authorized"] is False
    )
    assert out["first"]["minimum_full"] == 2 and out["second"]["minimum_single_query_loss"] == 4
    assert out["first"]["single_edge_loss_tolerated"] is False
    for patch in (
        {"min_full": 2.0},
        {"classes": 1},
        {"physical_continuity_verified": 0},
        {"write_authorized": True},
        {"debug": "SECRET"},
        {"relevant_edges": 8},
    ):
        with pytest.raises(ValueError):
            study._profile(views[0] | patch, 14)
    limits["strict_routes_rejected"] = False
    with pytest.raises(ValueError):
        study._inspect({}, b"", b"", b"")


@pytest.mark.parametrize("fault", [KeyError, TypeError, ValueError, ZeroDivisionError])
def test_inner_failure_is_never_a_control_observation(modules, monkeypatch, fault):
    _, samples, _ = modules

    def broken(_):
        raise fault("no opposed rays")

    monkeypatch.setattr(samples.candidate, "_assess", broken)
    with pytest.raises(fault):
        samples._refusal(b"negative control")


def test_empty_board_elements_do_not_establish_route_limits(modules, monkeypatch):
    _, _, tracks = modules
    board = ET.Element("board")
    signal = ET.SubElement(ET.SubElement(board, "signals"), "signal")
    for i in range(15):
        ET.SubElement(signal, "via", x=str(i), y="2", extent="1-16", drill=".2", shape="octagon")
    for _ in range(116):
        ET.SubElement(signal, "contactref")
    for layer, n in (("16", 202), ("1", 38), ("19", 1)):
        for _ in range(n):
            ET.SubElement(signal, "wire", layer=layer)
    for _ in range(2):
        ET.SubElement(signal, "polygon")

    def unsupported(_):
        raise ValueError("unsupported via extent or attribute")

    monkeypatch.setattr(tracks.routes, "_routes", unsupported)
    with pytest.raises(ValueError):
        tracks._route_limit(board)

    line = signal.find("wire[@layer='19']")
    line.attrib.update(x1="1", x2="2", y1="0", y2="0", extent="1-1", width="0")
    for layer, polygon in zip(("1", "16"), signal.findall("polygon"), strict=True):
        polygon.attrib.update(layer=layer, isolate=".25", width=".1")
        for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
            ET.SubElement(polygon, "vertex", x=str(x), y=str(y))
    assert tracks._route_limit(board)["unsupported_vias"] == 15
    first = signal.find("via")
    for x in ("NaN", "Infinity", "1"):
        first.set("x", x)
        with pytest.raises(ValueError):
            tracks._route_limit(board)


@pytest.mark.parametrize("combined", [True, False])
def test_negative_control_requires_its_specific_veto(modules, monkeypatch, combined):
    _, samples, _ = modules
    none = samples.candidate.probe._NoOpposedRays
    multiple = samples.candidate.probe._CompetingIntersections

    def expected(_):
        raise (multiple if combined else none)("diagnostic")

    monkeypatch.setattr(samples.candidate, "_assess", expected)
    assert samples._refusal(b"control", combined=combined)["status"] == "refused"
    with pytest.raises(ValueError, match="diagnostic"):
        samples._refusal(b"control", combined=not combined)


@pytest.mark.parametrize(
    "field,value", [("x2", "NaN"), ("x2", "1"), ("width", "1"), ("extent", "2-9")]
)
def test_airwire_needs_two_real_endpoints(modules, field, value):
    _, _, tracks = modules
    line = ET.Element("wire", x1="1", x2="2", y1="0", y2="0", layer="19", extent="1-1", width="0")
    tracks._check_airwire(line)
    line.set(field, value)
    with pytest.raises(ValueError):
        tracks._check_airwire(line)


@pytest.mark.parametrize(
    "change", ["missing", "crossed", "flat", "arc", "infinite", "duplicate", "tail"]
)
def test_outline_needs_a_valid_registered_quadrilateral(modules, change):
    _, _, tracks = modules
    outline = ET.Element("polygon", layer="1", isolate=".25", width=".1")
    for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
        ET.SubElement(outline, "vertex", x=str(x), y=str(y))
    outline.text = "\n"
    for v in outline:
        v.tail = "\n"
    tracks._check_outline(outline)
    if change == "missing":
        del outline[1]
    elif change == "crossed":
        outline[1], outline[2] = outline[2], outline[1]
    elif change == "flat":
        outline[2].set("x", "2")
        outline[2].set("y", "0")
    elif change == "arc":
        outline[0].set("curve", "90")
    elif change == "tail":
        outline[1].tail = "extra"
    elif change == "infinite":
        outline[0].set("x", "Infinity")
    else:
        outline[2].set("x", "0")
    with pytest.raises(ValueError):
        tracks._check_outline(outline)
