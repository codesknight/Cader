"""Source and DXF controls for the ten switch labels. No original drawing needed."""

import importlib
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

WORDS = ("UP", "DOWN", "LEFT", "RIGHT", "CENTER")


@pytest.fixture
def labels(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_switch_labels")


@pytest.fixture
def page():
    sheet = ET.Element("sheet")
    nets = ET.SubElement(sheet, "nets")
    for i, word in enumerate(WORDS):
        net = ET.SubElement(nets, "net", name=word)
        for j in range(2):
            seg = ET.SubElement(net, "segment")
            mirror = j == 0 and i >= 2
            x, y = 100 * j, 4 * i
            ET.SubElement(seg, "wire", x1=str(x), y1=str(y), x2=str(x + 16), y2=str(y), layer="91")
            text = ET.SubElement(
                seg, "label", x=str(x + 16 if mirror else x), y=str(y), size="1.778", layer="95"
            )
            if mirror:
                text.set("rot", "MR0")
    for name in ("VCC", "GND"):
        ET.SubElement(nets, "net", name=name)
    return sheet


def test_xml_pairs_use_wire_side_not_endpoint_order(labels, page):
    rows = labels._rows(page)
    assert Counter(r.name for r in rows) == dict.fromkeys(WORDS, 2)
    assert [(r.tip, r.anchor) for r in rows if r.right] == [
        ((16, 8), (16, 8.508)),
        ((16, 12), (16, 12.508)),
        ((16, 16), (16, 16.508)),
    ]
    for wire in page.findall(".//wire"):
        x1, x2 = wire.get("x1"), wire.get("x2")
        wire.set("x1", x2)
        wire.set("x2", x1)
    assert labels._rows(page) == rows


@pytest.mark.parametrize(
    "fault",
    [
        "xref",
        "rot",
        "wrong_side",
        "stroke",
        "tilt",
        "midpoint",
        "duplicate",
        "missing",
        "other_net",
        "hidden",
        "extra",
        "swap",
        "size",
        "supply",
    ],
)
def test_no_orientation_or_contact_fallback(labels, page, fault):
    segment = page.find("nets/net[@name='LEFT']/segment")
    text = segment.find("label")
    if fault == "xref":
        text.set("xref", "yes")
    elif fault == "rot":
        text.set("rot", "R180")
    elif fault == "wrong_side":
        text.set("rot", "R0")
    elif fault == "stroke":
        ET.SubElement(segment, "wire", x1="16", y1="7", x2="16", y2="9")
    elif fault == "tilt":
        segment.find("wire").set("y1", "9")
    elif fault == "midpoint":
        text.set("x", "15.99")
    elif fault == "duplicate":
        segment.append(text)
    elif fault == "missing":
        segment.remove(text)
    elif fault == "other_net":
        ET.SubElement(page.find("nets/net/segment"), "wire", x1="15", y1="8", x2="17", y2="8")
    elif fault == "hidden":
        text.set("layer", "96")
    elif fault == "extra":
        ET.SubElement(text, "text")
    elif fault == "swap":
        other = page.find("nets/net[@name='RIGHT']/segment/label")
        text.attrib, other.attrib = other.attrib, text.attrib
    elif fault == "size":
        text.set("size", "1.779")
    else:
        ET.SubElement(page.find("nets/net[@name='VCC']"), "segment").append(text)
    with pytest.raises(ValueError):
        labels._rows(page)


def test_unsupported_source_rejected_before_dxf(labels):
    with pytest.raises(ValueError, match="unrecognized"):
        labels.check(None, b"<eagle/>", {}, {}, [])


@pytest.fixture
def space(labels, page):
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new("R2018", units=4)
    for key, color, weight in (
        ("WIRE", 4, 25),
        ("DEVICE", 7, 18),
        ("PINS", 7, 13),
        ("REF", 2, 18),
        ("NOTES", 7, 13),
        ("NET", 3, 15),
    ):
        doc.layers.new(key, dxfattribs={"color": color, "lineweight": weight})
    ms = doc.modelspace()
    labels.draw(ms, page)
    for line in page.findall(".//wire"):
        ms.add_line(
            (float(line.get("x1")), float(line.get("y1"))),
            (float(line.get("x2")), float(line.get("y2"))),
            dxfattribs={"layer": "WIRE"},
        )
    return ms


def test_endpoint_lift_and_short_connector_fields(labels, page, space):
    labels._layers(space.doc)
    labels._net_labels(space, labels._rows(page), False)
    refs = {e.dxf.text: tuple(e.dxf.insert) for e in space.query('TEXT[layer=="REF"]')}
    assert refs == {"S1": (76.2, 104.902, 0), "5-WAY-TACTILE-SWITCH": (76.2, 91.44, 0)}
    assert labels._clearance(space)["net_clearance_um"] == 308
    with pytest.raises(ValueError):
        labels.draw(space, page)


@pytest.mark.parametrize(
    "field,value",
    [
        ("align_point", (16, 8, 0)),
        ("insert", (14, 8.508, 0)),
        ("width", 0.8),
        ("height", 1.46),
        ("text_generation_flag", 2),
        ("rotation", 180),
        ("halign", 0),
        ("valign", 1),
        ("text", "RIGHT"),
        ("style", "Other"),
        ("true_color", 0),
        ("color", 0),
        ("invisible", 1),
        ("oblique", 5),
        ("extrusion", (0, 0, -1)),
        ("thickness", 1),
        ("transparency", 0x02000000),
        ("lineweight", 30),
    ],
)
def test_mirrored_word_tampering(labels, page, space, field, value):
    item = next(t for t in space.query("TEXT") if t.dxf.text == "LEFT" and t.dxf.halign)
    item.dxf.set(field, value)
    with pytest.raises(ValueError):
        labels._net_labels(space, labels._rows(page), False)


def test_native_offsets_are_not_plain_dxf(labels, page, space):
    rows = labels._rows(page)
    with pytest.raises(ValueError):
        labels._net_labels(space, rows, True)
    for t in space.query("TEXT"):
        if t.dxf.halign:
            n = {"LEFT": 22, "RIGHT": 26, "CENTER": 34}[t.dxf.text]
            t.dxf.insert = t.dxf.align_point - (n * 1.45796 * 0.81 / 6, 0, 0)
    labels._net_labels(space, rows, True)
    with pytest.raises(ValueError):
        labels._net_labels(space, rows, False)
    next(t for t in space.query("TEXT") if t.dxf.halign).dxf.insert += (0.0001, 0, 0)
    with pytest.raises(ValueError):
        labels._net_labels(space, rows, True)


@pytest.mark.parametrize("layer", ["NOTES", "REF", "PINS", "DEVICE", "WIRE", "NET"])
def test_every_layer_must_be_printable(labels, space, layer):
    item = space.doc.layers.get(layer)
    for k, v in (("plot", 0), ("lineweight", 80)):
        old = item.dxf.get(k, 1)
        item.dxf.set(k, v)
        with pytest.raises(ValueError):
            labels._layers(space.doc)
        item.dxf.set(k, old)
    item.off()
    with pytest.raises(ValueError):
        labels._layers(space.doc)


@pytest.mark.parametrize(
    "fault", ["line", "near", "block", "circle", "other_text", "remove_lift", "s1"]
)
def test_touch_or_insufficient_clearance(labels, space, fault):
    if fault == "line":
        space.add_line((11, 7), (11, 11), dxfattribs={"layer": "WIRE"})
    elif fault == "near":
        space.add_line((11, 8.14), (14, 8.14), dxfattribs={"layer": "WIRE"})
    elif fault == "circle":
        space.add_circle((14, 9), 0.4, dxfattribs={"layer": "NET"})
    elif fault == "other_text":
        space.add_text("other", dxfattribs={"layer": "REF", "insert": (15, 9), "width": 0.81})
    elif fault == "block":
        space.doc.blocks.new("A").add_line((0, 0), (1, 0))
        space.add_blockref("A", (14, 9), dxfattribs={"rotation": 90, "layer": "DEVICE"})
    elif fault == "s1":
        space.add_line((77, 104.8), (79, 104.8), dxfattribs={"layer": "WIRE"})
    else:
        space.query("TEXT")[0].dxf.insert = (0, 0, 0)
    with pytest.raises(ValueError, match="clearance"):
        labels._clearance(space)


def _text(space, word, pos, *, layer="REF", size=1.778):
    return space.add_text(
        word, dxfattribs={"layer": layer, "insert": pos, "height": size * 0.82, "width": 0.81}
    )


def _frame():
    # A tiny library independent of both the projection writer and the original drawing.
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new("R2018")
    scheme = ET.fromstring("""
    <schematic><libraries><library name="L">
        <devicesets><deviceset name="M">
            <gates><gate name="A" symbol="S"/></gates>
            <devices><device name=""/></devices>
        </deviceset></devicesets>
        <symbols><symbol name="S"/></symbols>
    </library></libraries>
    <parts><part name="S1" library="L" deviceset="M" device="" value="Switch"/></parts>
    <sheets><sheet><instances><instance part="S1" gate="A" x="13" y="8"/></instances>
    <plain/></sheet></sheets></schematic>
    """)
    page = scheme.find("sheets/sheet")
    symbol = scheme.find(".//symbol")
    block = doc.blocks.new("SYMBOL_1")
    fields = {}
    for i in range(29):
        line = ET.SubElement(symbol, "text", x="0", y=str(i), size="1.778")
        line.text = f"caption {i}"
        fields["caption"] = _text(block, line.text, (0, i), layer="NOTES")
    for i in range(2):
        line = ET.SubElement(page.find("plain"), "text", x="1", y=str(i), size="1.778")
        line.text = f"note {i}"
        fields["note"] = _text(doc.modelspace(), line.text, (1, i), layer="NOTES")
    for i, tag in enumerate(["Name", "Value", "DRAWING_NAME"] + ["NAME"] * 18):
        ET.SubElement(symbol, "text", x="0", y=str(i), size="1.778").text = ">" + tag
        word = {"Name": "S1", "Value": "Switch", "DRAWING_NAME": "P3.95", "NAME": "S1"}[tag]
        fields[tag] = _text(doc.modelspace(), word, (13, 8 + i))
    return doc, scheme, page, fields


@pytest.mark.parametrize("field", ["Name", "Value", "DRAWING_NAME", "caption", "note"])
def test_mixed_case_device_fields_and_title_cannot_be_dropped(labels, field):
    doc, scheme, page, fields = _frame()
    labels._captions(doc, scheme, page, "P3.95", False)
    fields[field].dxf.text = "P3.91"
    with pytest.raises(ValueError, match="caption|lettering"):
        labels._captions(doc, scheme, page, "P3.95", False)


@pytest.mark.parametrize("digit,offset", [("1", 0.102951), ("3", 0.205902)])
def test_reopened_centered_connector_origin(labels, space, digit, offset):
    from ezdxf.enums import TextEntityAlignment

    item = _text(space, digit, (3, 4), layer="PINS", size=0.93)
    item.dxf.text_generation_flag = 6
    item.set_placement((3, 4), align=TextEntityAlignment.MIDDLE_CENTER)
    initial = labels._observed(item, centered=True, native=False)
    item.dxf.insert = (3 + offset, 4.3813, 0)
    assert labels._observed(item, centered=True, native=True) == initial
    item.dxf.insert = (3 - offset, 4.3813, 0)
    with pytest.raises(ValueError, match="connector"):
        labels._observed(item, centered=True, native=True)


@pytest.mark.parametrize(
    "field,value",
    [
        ("flags", 0),
        ("flags", 3),
        ("insert", (10, 12.01, 0)),
        ("align_point", (127, 102, 0)),
        ("text", "S2"),
        ("layer", "NET"),
    ],
)
def test_hidden_ref_must_stay_hidden_at_device_origin(labels, space, field, value):
    page = ET.fromstring(
        '<sheet><instances><instance part="S1" x="10" y="12"/></instances></sheet>'
    )
    space.doc.blocks.new("SYMBOL_1")
    ref = space.add_blockref("SYMBOL_1", (10, 12), dxfattribs={"layer": "DEVICE"})
    tag = ref.add_attrib(
        "REF", "S1", (10, 12), dxfattribs={"height": 1, "flags": 1, "layer": "REF"}
    )
    labels._hidden_refs(space, page)
    tag.dxf.set(field, value)
    with pytest.raises(ValueError, match="metadata"):
        labels._hidden_refs(space, page)
