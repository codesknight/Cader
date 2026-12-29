"""Synthetic board-only drawings, independent of the registered XML files."""

import importlib
from copy import deepcopy
from decimal import localcontext
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_board_legend")


def _pair():
    # The device has one mapped terminal and one unconnected physical land.
    lib = """<library name="Assembly"><packages><package name="Small">
    <smd name="A" x="1" y="2" dx="1" dy="1.5" layer="1"/>
    <pad name="B" x="3" y="2" drill="0.3"/>
    </package></packages>"""
    sch = ET.fromstring(f"""<eagle><drawing><schematic><libraries>{lib}
    <symbols><symbol name="Jack"><pin name="J" x="1" y="2"/></symbol></symbols>
    <devicesets><deviceset name="Plug"><gates><gate name="G" symbol="Jack"/></gates>
    <devices><device name="" package="Small">
    <connects><connect gate="G" pin="J" pad="A"/></connects>
    </device></devices></deviceset></devicesets></library></libraries>
    <parts><part name="Plug1" library="Assembly" deviceset="Plug" device="" value="Part"/></parts>
    <sheets><sheet><instances><instance part="Plug1" gate="G" x="0" y="0"/></instances>
    <nets><net name="N"><segment><pinref part="Plug1" gate="G" pin="J"/></segment>
    </net></nets></sheet></sheets></schematic></drawing></eagle>""")
    board = ET.fromstring(f"""<eagle><drawing>
    <layers><layer number="21" name="tPlace" active="yes"/>
    <layer number="47" name="Measures" active="yes"/>
    <layer number="48" name="Document" active="yes"/>
    <layer number="49" name="Reference" active="yes"/></layers>
    <board><libraries>{lib}</library>
    <library name="Stamp"><packages><package name="Ink">
    <description>Silk</description><polygon layer="21" width="0.05"/>
    </package></packages></library>
    <library name="Paper"><packages><package name="Notes"/></packages></library>
    </libraries>
    <elements><element name="Plug1" value="Part" library="Assembly" package="Small" x="1" y="2"/>
    <element name="Art" value="" library="Stamp" package="Ink" x="0" y="0" smashed="yes"/>
    <element name="Doc" value="" library="Paper" package="Notes" x="3" y="9" smashed="yes"/>
    </elements><signals><signal name="N"><contactref element="Plug1" pad="A"/></signal></signals>
    </board></drawing></eagle>""")
    poly = board.find(".//polygon")
    for i in range(33):
        v = ET.SubElement(poly, "vertex", x=str(i), y=str(i * i))
        if i < 10:
            v.set("curve", "0.1")
    drawing = board.find(".//package[@name='Notes']")
    for i in range(86):
        line = ET.SubElement(
            drawing, "wire", layer="49", width="0.1", x1=str(i), y1="1", x2=str(i), y2="5"
        )
        if i >= 47:
            line.set("style", "shortdash")
        if i >= 78:
            line.set("curve", "90" if i % 2 else "-90")
    for i in range(38):
        ET.SubElement(drawing, "circle", layer="49", x=str(i), y="1", radius="1", width="0.2")
    for i in range(8):
        ET.SubElement(
            drawing,
            "dimension",
            layer="47",
            x1="0",
            y1="0",
            x2="1" if i % 2 else "0",
            y2="0" if i % 2 else "1",
            x3="1",
            y3=str(i + 2),
            extlength="1",
            extoffset="1",
            textsize="1",
        )
    for i, layer in enumerate(["48", "49", "49"]):
        t = ET.SubElement(drawing, "text", layer=layer, x=str(i), y="2", size="1")
        t.text = f"Label {i}"
        if i == 2:
            t.set("rot", "MR0")
    return sch, board


def _expected():
    return {
        "status": "board_legends_only",
        "board_elements": 3,
        "predicted_devices": 1,
        "board_only": 2,
        "legacy_omitted": 1,
        "legacy_device_delta": 1,
        "placed_pads": 2,
        "connected_pads": 1,
        "connected_pins": 1,
        "signals": 1,
        "polygons": 1,
        "vertices": 33,
        "wires": 86,
        "circles": 38,
        "dimensions": 8,
        "texts": 3,
        "legend_contacts": 0,
        "review_only": True,
        "write_authorized": False,
        "engineering_verified": False,
        "electrical_verified": False,
    }


@pytest.mark.parametrize("reorder", [False, True])
def test_legacy_disagreement_survives_an_independent_check(api, reorder, monkeypatch):
    sch, board = _pair()
    if reorder:
        for tag in ["libraries", "elements", "package[@name='Notes']", "layers"]:
            node = board.find(".//" + tag)
            node[:] = reversed(node)
    pair = ET.tostring(sch), ET.tostring(board)
    legacy = api.boards._inventory(*pair)
    assert set(legacy[0]) == {"Plug1", "Doc"} and legacy[2] == ["Art"]

    def forbidden(*args, **kwargs):
        raise AssertionError("must only inspect supplied bytes")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(api.sheet, "repair", forbidden)
    monkeypatch.setattr(api.sheet, "patch", forbidden)
    with localcontext() as ctx:
        ctx.prec = 2
        assert api.inspect(*pair) == _expected()
    assert api.boards._inventory(*pair) == legacy


def _refused(api, sch, board):
    with pytest.raises(ValueError, match="^unverified board legends$"):
        api.inspect(ET.tostring(sch), ET.tostring(board))


@pytest.mark.parametrize(
    "path",
    [
        "package[@name='Ink']",
        "package[@name='Notes']",
        "wire",
        "vertex",
        "polygon",
        "element[@name='Art']",
        "element[@name='Doc']",
        "library[@name='Paper']",
    ],
)
@pytest.mark.parametrize("tag", ["pad", "smd", "hole", "via", "unknown"])
def test_never_drop_nested_or_same_layer_objects(api, path, tag):
    sch, board = _pair()
    ET.SubElement(board.find(".//" + path), tag, name="Hidden", x="1", y="1", layer="49")
    _refused(api, sch, board)


@pytest.mark.parametrize("ref", ["doc", " INK ", "Stamp", "ART", "Paper", "notes"])
@pytest.mark.parametrize("side", ["board", "schematic"])
def test_dedicated_names_not_reused_in_foreign_attributes(api, ref, side):
    sch, board = _pair()
    node = (board if side == "board" else sch).find(".//" + side)
    ET.SubElement(node, "note", owner=ref)
    _refused(api, sch, board)


@pytest.mark.parametrize(
    "path,key,value",
    [
        ("layer", "number", "021"),
        ("layer", "name", "Reference"),
        ("layer", "active", "no"),
        ("layer", "type", "copper"),
        ("polygon", "layer", "1"),
        ("polygon", "width", "0"),
        ("polygon", "pour", "cutout"),
        ("vertex", "curve", "-360"),
        ("vertex", "x", "nan"),
        ("wire", "layer", "16"),
        ("wire", "x1", "1E-3"),
        ("wire", "y2", "1"),
        ("wire", "style", "shortdash"),
        ("wire", "width", "-1"),
        ("wire", "curve", "90"),
        ("wire[@curve='90']", "curve", "0"),
        ("circle", "radius", "0"),
        ("circle", "width", "inf"),
        ("circle", "layer", "48"),
        ("dimension", "layer", "49"),
        ("dimension", "x3", "0"),
        ("dimension", "extlength", "-1"),
        ("dimension", "textsize", "0"),
        ("text", "rot", "R0"),
        ("text", "layer", "49"),
        ("text", "size", "-1"),
        ("element[@name='Doc']", "library", "Stamp"),
        ("element[@name='Doc']", "name", "plug1"),
        ("element[@name='Doc']", "package", "Small"),
        ("element[@name='Doc']", "library_urn", "other"),
        ("element[@name='Doc']", "value", "electrical"),
        ("element[@name='Doc']", "smashed", "no"),
        ("element[@name='Art']", "rot", "R90"),
        ("element[@name='Art']", "x", "NaN"),
        ("library[@name='Paper']", "name", "assembly"),
        ("library[@name='Paper']", "unknown", "1"),
        ("package[@name='Ink']", "unknown", "1"),
        ("element[@name='Plug1']", "package", "Ink"),
        ("element[@name='Plug1']", "value", "other"),
        ("element[@name='Plug1']", "rot", "R45"),
        ("signal", "name", "n"),
        ("contactref", "pad", "B"),
        ("contactref", "element", "Doc"),
        ("contactref", "route", "any"),
        ("smd", "layer", "16"),
        ("pad", "drill", "0.35"),
        ("pad", "name", "a"),
    ],
)
def test_identity_layer_geometry_and_spare_pad_changes(api, path, key, value):
    sch, board = _pair()
    node = board.find(".//" + path)
    assert node.get(key) != value
    node.set(key, value)
    _refused(api, sch, board)


@pytest.mark.parametrize(
    "path",
    [
        "library",
        "layers",
        "layer",
        "contactref",
        "signal",
        "wire",
        "vertex",
        "description",
        "circle",
        "text",
        "dimension",
        "polygon",
        "package",
        "element",
        "pad",
        "smd",
    ],
)
def test_missing_or_repeated_record_refused(api, path):
    sch, board = _pair()
    node = board.find(".//" + path)
    parent = next(p for p in board.iter() if node in p)
    parent.append(deepcopy(node))
    _refused(api, sch, board)
    del parent[-1]
    parent.remove(node)
    if path != "description":
        _refused(api, sch, board)


@pytest.mark.parametrize(
    "change",
    [
        "board_only",
        "label",
        "tail",
        "shape",
        "layers",
        "pin",
        "declaration",
        "unused",
        "coincident",
        "shorted",
        "supply",
        "foreign_ref",
        "alias",
    ],
)
def test_count_preserving_and_extra_references(api, change):
    sch, board = _pair()
    match change:
        case "board_only":
            el = deepcopy(board.find(".//element[@name='Doc']"))
            el.set("name", "Other")
            board.find(".//elements").append(el)
        case "label":
            board.find(".//text").text = ">NAME"
        case "tail":
            board.find(".//circle").tail = "unexpected"
        case "shape":
            for v in board.iter("vertex"):
                v.set("y", "0")
        case "layers":
            ET.SubElement(board.find(".//layers"), "layer", number="20", name="reference")
        case "pin":
            sch.find(".//pinref").set("part", "Doc")
        case "declaration":
            sch.find(".//part").set("value", "different")
        case "unused":
            board.find(".//pad").set("x", "4")
        case "coincident":
            for root in [sch, board]:
                root.find(".//pad").set("x", "1")
        case "shorted":
            sch.find(".//connect").set("pad", "A B")
            ET.SubElement(board.find(".//signal"), "contactref", element="Plug1", pad="B")
        case "supply":
            ET.SubElement(board.find(".//signals"), "signal", name="Extra")
        case "foreign_ref":
            ET.SubElement(board.find(".//board"), "unusual", element="Art")
        case "alias":
            el = deepcopy(board.find(".//library[@name='Stamp']"))
            el.set("name", "stamp")
            board.find(".//libraries").append(el)
    _refused(api, sch, board)


@pytest.mark.parametrize(
    "bad", [None, "<xml/>", b"", b"\xff", b"<eagle>", b"<!ENTITY bogus>", b" " * 2**21]
)
def test_invalid_xml_remains_a_fixed_refusal(api, bad):
    sch, board = map(ET.tostring, _pair())
    for pair in [(bad, board), (sch, bad)]:
        with pytest.raises(ValueError, match="^unverified board legends$"):
            api.inspect(*pair)
