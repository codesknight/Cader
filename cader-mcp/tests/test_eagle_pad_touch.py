"""Synthetic, independent checks for orthogonal top-side pad contact."""

import importlib
from copy import deepcopy
from decimal import localcontext
from fractions import Fraction as Q
from itertools import product
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_pad_touch")


def _pair():
    # Independent small footprint. The signal endpoints constrain rotation
    # even when there is no trace or pin assigned to the fourth rectangle.
    pads = """<packages><package name="Quad">
    <smd name="R" x="0" y="0" dx="2" dy="1" layer="1" rot="R90"/>
    <smd name="A" x="-2" y="1" dx="1" dy="1" layer="1" rot="R90"/>
    <smd name="B" x="2" y="0" dx="1" dy="1" layer="1" rot="R90"/>
    <smd name="X" x="0" y="3" dx="4" dy="2" layer="1" rot="R90"/>
    </package></packages>"""
    sch = ET.fromstring(f"""<eagle><drawing><schematic>
    <libraries><library name="Test">{pads}
    <symbols><symbol name="Chip">
    <pin name="Return" x="1" y="0"/><pin name="Send" x="2" y="0"/>
    <pin name="Data" x="3" y="0"/></symbol></symbols>
    <devicesets><deviceset name="C"><gates><gate name="J" symbol="Chip"/></gates>
    <devices><device name="" package="Quad"><connects>
    <connect gate="J" pin="Return" pad="R"/><connect gate="J" pin="Send" pad="A"/>
    <connect gate="J" pin="Data" pad="B"/></connects></device></devices></deviceset></devicesets>
    </library></libraries>
    <parts><part name="I" library="Test" deviceset="C" device=""/></parts>
    <sheets><sheet><instances><instance part="I" gate="J" x="0" y="0"/></instances>
    <nets><net name="GND"><segment><pinref part="I" gate="J" pin="Return"/></segment></net>
    <net name="N1"><segment><pinref part="I" gate="J" pin="Send"/></segment></net>
    <net name="N2"><segment><pinref part="I" gate="J" pin="Data"/></segment></net>
    </nets></sheet></sheets>
    </schematic></drawing></eagle>""")
    pcb = ET.fromstring(f"""<eagle><drawing><layers>
    <layer name="Top" number="1" active="yes"/></layers>
    <board><libraries><library name="Test">{pads}</library></libraries>
    <designrules><param name="mdSmdSmd" value="5mil"/></designrules>
    <elements>
    <element name="I" library="Test" package="Quad" value="" x="20" y="10" rot="R270"/>
    </elements>
    <signals><signal name="GND"><contactref element="I" pad="R"/>
    <wire layer="1" width="0.2" x1="20" y1="10" x2="17" y2="10"/></signal>
    <signal name="N1"><contactref element="I" pad="A"/>
    <wire layer="1" width="0.2" x1="21" y1="12" x2="21" y2="16"/></signal>
    <signal name="N2"><contactref element="I" pad="B"/>
    <wire layer="1" width="0.2" x1="20" y1="8" x2="19" y2="6"/></signal>
    </signals></board></drawing></eagle>""")
    return sch, pcb


def _pin(api, monkeypatch, sch, pcb):
    a, b = ET.tostring(sch), ET.tostring(pcb)
    monkeypatch.setattr(api, "SOURCE_SHA256", api.sheet.sha(a))
    monkeypatch.setattr(api, "BOARD_SHA256", api.sheet.sha(b))
    return a, b


def _expected():
    return {
        "status": "edge_contact_only",
        "rectangular_pads": 4,
        "assigned_pads": 3,
        "unassigned_pads": 1,
        "pairs": 6,
        "shared_edges": 1,
        "corner_touches": 0,
        "area_overlaps": 0,
        "near_gaps": 0,
        "other_pairs": 5,
        "comparison_um": 127,
        "next_gap_um": 500,
        "edge_length_um": 1000,
        "vertical_edge": True,
        "footprint_pads": 4,
        "mapped_pins": 3,
        "distinct_signals": 3,
        "ground_pads": 1,
        "review_only": True,
        "write_authorized": False,
        "physical_continuity_verified": False,
        "drc_verified": False,
        "engineering_verified": False,
    }


@pytest.mark.parametrize("reverse", [True, False])
def test_positive_without_CAD_or_modifying_either_input(api, monkeypatch, reverse):
    sch, pcb = _pair()
    if reverse:
        for doc in sch, pcb:
            package = doc.find(".//package")
            package[:] = reversed(package)
        signals = pcb.find(".//signals")
        signals[:] = reversed(signals)
        for line in pcb.iter("wire"):
            for k in "xy":
                a, b = k + "1", k + "2"
                line.attrib[a], line.attrib[b] = line.attrib[b], line.attrib[a]
    a, b = _pin(api, monkeypatch, sch, pcb)

    def prohibited(*args, **kwargs):
        raise AssertionError("unexpected dependency")

    monkeypatch.setattr(Path, "read_bytes", prohibited)
    monkeypatch.setattr(api.sheet, "repair", prohibited)
    monkeypatch.setattr(api.sheet, "patch", prohibited)
    with localcontext() as ctx:
        ctx.prec = 2
        assert api.inspect(a, b) == _expected()


@pytest.mark.parametrize(
    "turn,center",
    [
        ("R0", (2, 3)),
        ("R90", (-3, 2)),
        ("R180", (-2, -3)),
        ("R270", (3, -2)),
    ],
)
@pytest.mark.parametrize("pad", ["R0", "R90", "R180", "R270"])
def test_rotate_pad_and_instance_independently(api, turn, center, pad):
    element = ET.Element("element", x="5", y="7", rot=turn)
    rect = ET.Element("smd", name="K", layer="1", x="2", y="3", dx="4", dy="2", rot=pad)
    swapped = (pad in ("R90", "R270")) != (turn in ("R90", "R270"))
    a, b = (1, 2) if swapped else (2, 1)
    x, y = 5 + center[0], 7 + center[1]
    assert api._box(rect, element) == (x - a, y - b, x + a, y + b)


@pytest.mark.parametrize(
    "x,y,expected,length",
    [
        ("2", "1", "shared_edges", 1),
        ("0", "2", "shared_edges", 2),
        ("2", "2", "corner_touches", 0),
        ("1", "1", "area_overlaps", 0),
        ("0", "0", "area_overlaps", 0),
        ("1.999999999", "1", "area_overlaps", 0),
        ("2.000000001", "0", "near_gaps", 0),
        ("2.127", "0", "near_gaps", 0),
        ("2.127000001", "0", "other_pairs", 0),
        ("2.0762", "2.1016", "near_gaps", 0),
        ("2.076200001", "2.1016", "other_pairs", 0),
        ("2.12", "2.12", "other_pairs", 0),
    ],
)
def test_classify_exact_distance_including_diagonal(api, x, y, expected, length):
    a = (0, 0, 2, 2)
    b = (Q(x), Q(y), Q(x) + 2, Q(y) + 2)
    squared = sum(max(t - 2, 0) ** 2 for t in b[:2])
    assert api._relation(a, b) == api._relation(b, a) == (expected, length, squared)


@pytest.mark.parametrize("x,y", list(product(["0", "-1"], ["1", "2"])))
def test_malformed_box_is_not_a_point(api, x, y):
    with pytest.raises(ValueError):
        api._relation((0, 0, 1, 1), (0, 0, Q(x), Q(y)))


def test_no_rounding_a_fractional_micrometre_into_a_valid_gap(api):
    with pytest.raises(ValueError):
        api._um(Q("0.300000001") ** 2)


def test_pose_search_rejects_multiple_or_no_translations(api):
    local = {"first": (0, 0), "second": (1, 0), "third": (0, 2)}
    ends = {k: {(u + 5, v + 1)} for k, (u, v) in local.items()}
    assert api._pose(local, ends) == ("R0", (5, 1))
    for key in ends:
        ends[key].add(local[key])
    with pytest.raises(ValueError):
        api._pose(local, ends)
    ends["second"] = {(0, 5)}
    with pytest.raises(ValueError):
        api._pose(local, ends)


_ERROR = "^unverified rectangular pad contact$"


def test_versions_rejected_before_xml_work(api, monkeypatch):
    a, b = _pin(api, monkeypatch, *_pair())

    def reached(*args):
        raise AssertionError("unexpected parsing")

    monkeypatch.setattr(api, "_measure", reached)
    for pair in (
        (a + b" ", b),
        (a, b + b" "),
        (b, a),
        (b"", b),
        (bytearray(a), b),
        (a, None),
        (a, b"x" * 2**21),
    ):
        with pytest.raises(ValueError, match=_ERROR):
            api.inspect(*pair)


@pytest.mark.parametrize("data", [b"<eagle>", b"<!ENTITY x 'y'><eagle/>", b"\x00", b"\xff"])
def test_malformed_documents_fail_closed(api, monkeypatch, data):
    a, b = _pin(api, monkeypatch, *_pair())
    with monkeypatch.context() as m:
        m.setattr(api, "SOURCE_SHA256", api.sheet.sha(data))
        with pytest.raises(ValueError, match=_ERROR):
            api.inspect(data, b)
    monkeypatch.setattr(api, "BOARD_SHA256", api.sheet.sha(data))
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(a, data)


@pytest.mark.parametrize("side", ["schematic", "board", "both"])
@pytest.mark.parametrize(
    "key,value",
    [
        ("layer", "16"),
        ("rot", "MR90"),
        ("rot", "R89"),
        ("rot", "R270"),
        ("roundness", "0"),
        ("dx", "0"),
        ("dy", "-1"),
        ("x", "NaN"),
        ("dx", "4e0"),
        ("x", "0.000000001"),
        ("x", "1.5"),
        ("y", "3.000000001"),
        ("y", "2.999999999"),
        ("y", "3.127"),
        ("y", "-3"),
        ("dy", None),
    ],
)
def test_repin_does_not_bypass_footprint_or_relation_checks(api, monkeypatch, side, key, value):
    sch, pcb = _pair()
    for selected, doc in (("schematic", sch), ("board", pcb)):
        if side in (selected, "both"):
            node = doc.find(".//smd[@name='X']")
            if value is None:
                del node.attrib[key]
            else:
                node.set(key, value)
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(*_pin(api, monkeypatch, sch, pcb))


@pytest.mark.parametrize(
    "tag,key,value",
    [
        ("layer", "active", "no"),
        ("layer", "name", "bottom"),
        ("param", "value", "4mil"),
        ("element", "rot", "R0"),
        ("element", "rot", "MR270"),
        ("element", "rot", "R90"),
        ("element", "x", "20.000000001"),
        ("element", "y", "10.000000001"),
        ("element", "name", "Z"),
        ("element", "library", "Unknown"),
        ("part", "device", "B"),
        ("pin", "name", "Spare"),
        ("gate", "name", "Q"),
        ("instance", "gate", "Q"),
        ("pinref", "pin", "Send"),
        ("pinref", "gate", "Q"),
        ("pinref", "hidden", "yes"),
        ("connect", "pad", "X"),
        ("connect", "pad", "R X"),
        ("connect", "pad", "B"),
        ("contactref", "pad", "X"),
        ("contactref", "element", "Z"),
        ("contactref", "route", "all"),
        ("signal", "name", "N3"),
        ("net", "name", "POWER"),
        ("wire", "layer", "16"),
        ("wire", "curve", "90"),
        ("wire", "width", "0"),
        ("wire", "x1", "20.000000001"),
        ("wire", "x2", "20"),
        ("wire", "x2", "23"),
    ],
)
def test_repin_does_not_bypass_links_pose_or_signal_checks(api, monkeypatch, tag, key, value):
    sch, pcb = _pair()
    (node,) = [x for doc in (sch, pcb) if (x := doc.find(".//" + tag)) is not None]
    node.set(key, value)
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(*_pin(api, monkeypatch, sch, pcb))


@pytest.mark.parametrize(
    "tag",
    [
        "gate",
        "instance",
        "pinref",
        "contactref",
        "connect",
        "layer",
        "param",
        "smd",
        "signal",
        "wire",
        "element",
        "pin",
    ],
)
def test_duplicate_inventory_refused(api, monkeypatch, tag):
    sch, pcb = _pair()
    parent = next(n for doc in (sch, pcb) for n in doc.iter() if n.find(tag) is not None)
    parent.append(deepcopy(parent.find(tag)))
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(*_pin(api, monkeypatch, sch, pcb))


@pytest.mark.parametrize("x", ["20", "23"])
@pytest.mark.parametrize("kind", ["via", "wire"])
def test_another_signal_at_a_mapped_or_spare_center(api, monkeypatch, kind, x):
    sch, pcb = _pair()
    other = ET.SubElement(pcb.find(".//signals"), "signal", name="Other")
    if kind == "wire":
        ET.SubElement(other, "wire", x1=x, y1="10", x2="27", y2="9", layer="1", width="0.4")
    else:
        ET.SubElement(other, "via", x=x, y="10", drill="0.3", extent="1-16")
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(*_pin(api, monkeypatch, sch, pcb))


def test_ground_must_be_the_mapped_neighbor_even_if_both_files_agree(api, monkeypatch):
    sch, pcb = _pair()
    sch.find(".//net").set("name", "Other")
    pcb.find(".//signal").set("name", "Other")
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(*_pin(api, monkeypatch, sch, pcb))


@pytest.mark.parametrize("distance", ["0", "-0.000001", "0.127"])
def test_additional_close_rectangle_refuses_review(api, distance):
    gap = Q(distance)
    with pytest.raises(ValueError):
        api._survey(
            {1: (0, 0, 1, 1), 2: (1, 0, 2, 1), 3: (5, 0, 6, 1), 4: (6 + gap, 0, 7 + gap, 1)}
        )
