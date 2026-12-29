"""Synthetic pins, independent glyphs and optional block tests. No source downloads."""

import importlib
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_compact")


# Instance, logical pin, ordered contacts, net, relative terminal, direction
SHIELD = " ".join(f"SHLD{i}" for i in range(1, 9))
PINS = [
    ("USB", "SHIELD", SHIELD, "GND", -2.54, -7.62, "R90"),
    ("USB", "GND", "GND", "GND", -7.62, -2.54, "R0"),
    ("USB", "D+", "D+", "D_P", -7.62, 5.08, "R0"),
    ("USB", "D-", "D-", "D_N", -7.62, 2.54, "R0"),
    ("USB", "VBUS", "VBUS", "VBUS", -7.62, 0, "R0"),
    ("IC1", "GND", "8 TP", "GND", -33.02, -15.24, "R0"),
    ("RST", "P1", "1 2", "PB3", -5.08, 0, "R0"),
    ("RST", "S1", "3 4", "GND", 5.08, 0, "R180"),
    ("SW", "P1", "1 2", "SW", -5.08, 0, "R0"),
    ("SW", "S1", "3 4", "GND", 5.08, 0, "R180"),
]


def example():
    scheme = ET.Element("schematic")
    parts = ET.SubElement(scheme, "parts")
    library = ET.SubElement(ET.SubElement(scheme, "libraries"), "library", name="pins")
    models = ET.SubElement(library, "devicesets")
    symbols = ET.SubElement(library, "symbols")
    page = ET.SubElement(ET.SubElement(scheme, "sheets"), "sheet")
    instances = ET.SubElement(page, "instances")
    owners = {
        7: ("USB", 213.36, 109.22),
        22: ("IC1", 72.39, 121.92),
        34: ("RST", 137.16, 97.79),
        38: ("ISP", 213.36, 138.43),
        45: ("SW", 137.16, 80.01),
    }
    hidden = 0
    for i in range(1, 46):
        name, x, y = owners.get(i, (f"other{i}", i, 0))
        ET.SubElement(parts, "part", name=name, library="pins", deviceset=name, device="demo")
        ET.SubElement(instances, "instance", part=name, x=str(x), y=str(y), gate="G")
        symbol = ET.SubElement(symbols, "symbol", name=name)
        model = ET.SubElement(models, "deviceset", name=name)
        ET.SubElement(ET.SubElement(model, "gates"), "gate", name="G", symbol=name)
        device = ET.SubElement(ET.SubElement(model, "devices"), "device", name="demo")
        links = ET.SubElement(device, "connects")
        for owner, label, pads, _, a, b, angle in PINS:
            if name != owner:
                continue
            ET.SubElement(links, "connect", pin=label, pad=pads, gate="G")
            mode = "pad" if name in ("SW", "RST") or label == "SHIELD" else "both"
            ET.SubElement(
                symbol,
                "pin",
                name=label,
                visible=mode,
                x=str(a),
                y=str(b),
                length="middle" if owner == "IC1" else "short",
                rot=angle,
            )
        if name == "IC1":
            for j in range(13):
                ET.SubElement(
                    symbol, "pin", name=f"P{j}", x="33.02", y=str(j), length="middle", rot="R180"
                )
                ET.SubElement(links, "connect", pin=f"P{j}", pad=str(j + 20), gate="G")
        elif name == "ISP":
            for j in range(6):
                ET.SubElement(
                    symbol, "pin", name=f"I{j}", x="-7.62", y=str(j), visible="pin", length="short"
                )
        elif i not in owners and hidden < 16:
            ET.SubElement(symbol, "pin", name="P", x="0", y="0", length="short", visible="off")
            ET.SubElement(links, "connect", pin="P", gate="G", pad="1 2 3")
            hidden += 1
    return scheme


def board():
    return {(owner, p): net for owner, _, mapped, net, *_ in PINS for p in mapped.split()}


def test_exact_compaction_and_anchor_controls(api):
    _, rows, hidden = api._profile(example())
    assert len(hidden) == 16 and len(rows) == 10 and api._board(rows, board()) == 22
    assert Counter(item.word for item in rows.values()) == Counter(
        ["SHLD1*8", "D+", "D-", "GND", "VBUS", "1*2", "3*2", "1*2", "3*2", "8*2"]
    )
    assert rows["USB", "SHIELD"].world() == pytest.approx((210.47, 103.79))
    assert rows["USB", "D+"].world() == pytest.approx((207.93, 114.65))
    assert rows["IC1", "GND"].world() == pytest.approx((42.09, 107.03))
    assert rows["SW", "S1"].world() == pytest.approx((140.05, 80.36))
    assert not rows["SW", "S1"].right


@pytest.mark.parametrize(
    "attribute,value",
    [
        ("visible", "both"),
        ("visible", "off"),
        ("x", "-2.53"),
        ("rot", "R270"),
        ("length", "middle"),
        ("pad", SHIELD.replace("SHLD1 SHLD2", "SHLD2 SHLD1")),
        ("pad", SHIELD.replace("SHLD8", "SHLD1")),
        ("pad", SHIELD[:-6]),
    ],
)
def test_bad_xml(api, attribute, value):
    scheme = example()
    target = scheme.find(
        ".//connect[@pin='SHIELD']" if attribute == "pad" else ".//pin[@name='SHIELD']"
    )
    target.set(attribute, value)
    with pytest.raises(ValueError):
        api._profile(scheme)


@pytest.mark.parametrize(
    "contact", [("USB", "SHLD8"), ("IC1", "TP"), ("RST", "2"), ("SW", "4"), ("USB", "D+")]
)
@pytest.mark.parametrize("net", [None, "other"])
def test_missing_or_shifted_contact(api, contact, net):
    _, rows, _ = api._profile(example())
    pads = board()
    if net is None:
        del pads[contact]
    else:
        pads[contact] = net
    with pytest.raises(ValueError, match="board contacts"):
        api._board(rows, pads)


def test_unbound_input_stops_before_drawing_imports(api, tmp_path):
    root = tmp_path / "Robo-Badge"
    root.mkdir()
    for suffix in (".sch", ".brd", ".pdf"):
        (root / ("Robo-Badge_v10" + suffix)).write_bytes(b"other")
    with pytest.raises(ValueError, match="edition"):
        api.witness(tmp_path)


def glyphs():
    chars = []
    for word, x, y in [
        ("SHLD1*8", 210.479, 103.765),
        ("8*2", 42.094, 107.034),
        ("1*2", 134.254, 98.144),
        ("3*2", 140.064, 98.144),
        ("1*2", 134.254, 80.363),
        ("3*2", 140.064, 80.363),
        ("VBUS", 207.924, 109.574),
        ("D+", 207.933, 114.655),
        ("D-", 207.924, 112.114),
        ("GND", 207.926, 107.034),
    ]:
        for i, c in enumerate(word):
            if word == "SHLD1*8":
                u = y - len(word) + i
                metrics = {"matrix": (-1, 0, 0, -1, -u, x), "x0": -u - 1}
            else:
                u = x + i - (0 if word == "3*2" else len(word))
                metrics = {"matrix": (0, 1, -1, 0, -y, u), "y0": u, "y1": u + 1}
            chars.append(dict(metrics, text=c, non_stroking_color=(0.501960784,) * 3))
    return chars


def test_caption_glyphs_bound_by_location_and_side(api):
    _, rows, _ = api._profile(example())
    report = api._published(glyphs(), rows, (0, 0), 1)
    assert report["pad_glyphs"] == 33 and report["compact_labels"] == 6
    assert report["short_pads"] == 9 and report["max_short_error_mm"] < 0.03


@pytest.mark.parametrize(
    "case",
    [
        "asterisk",
        "extra",
        "angle",
        "shared",
        "baseline",
        "colour",
        "repeated",
        "middle",
        "shift",
        "unclaimed",
    ],
)
def test_unusable_published_glyphs(api, case):
    _, rows, _ = api._profile(example())
    chars = glyphs()
    if case == "asterisk":
        chars[5]["text"] = "x"
    elif case == "angle":
        chars[1]["matrix"] = (1, 0, 0, 1, -90, 210.479)
    elif case == "extra":
        chars.extend(chars[-3:])
    elif case == "shared":
        chars[14]["matrix"] = chars[11]["matrix"]
    elif case == "baseline":
        chars[10]["matrix"] = (0, 1, -1, 0, -98.2, 130)
    elif case == "colour":
        chars[8]["non_stroking_color"] = (1, 1, 1)
    elif case == "repeated":
        chars.extend(chars[:7])
    elif case == "middle":
        chars[9]["y1"] -= 0.5
    elif case == "shift":
        chars[6]["x0"] += 0.11
    else:
        chars.append(chars[8])
    with pytest.raises(ValueError):
        api._published(chars, rows, (0, 0), 1)


@pytest.fixture
def projection(api):
    ezdxf = pytest.importorskip("ezdxf")
    cad = importlib.import_module("walrus_cad")
    doc = ezdxf.new()
    for layer, colour, weight in (
        ("PINS", 7, 13),
        ("DEVICE", 7, 18),
        ("WIRE", 4, 25),
        ("NET", 3, 15),
    ):
        doc.layers.new(layer, dxfattribs={"color": colour, "lineweight": weight})
    scheme = example()
    library = scheme.find("libraries/library")
    for i, inst in enumerate(scheme.findall("sheets/sheet/instances/instance"), 1):
        name = inst.get("part")
        block = doc.blocks.new(f"SYMBOL_{i}")
        symbol = library.find(f"symbols/symbol[@name='{name}']")
        variant = library.find(f"devicesets/deviceset[@name='{name}']/devices/device")
        cad.symbol_geometry(block, symbol, variant, "G")
        ref = doc.modelspace().add_blockref(
            block.name, api.pair(inst), dxfattribs={"layer": "DEVICE"}
        )
        ref.add_attrib("REF", name, api.pair(inst), dxfattribs={"flags": 1})
    return doc, scheme


def shield(doc):
    return next(
        item for item in doc.blocks["SYMBOL_7"].query("TEXT") if item.dxf.text.startswith("SHLD")
    )


def test_replace_only_once_and_keep_matching_pin_names(api, projection):
    doc, scheme = projection
    block = doc.blocks["SYMBOL_7"]
    before = [t.dxf.handle for t in block]
    api.draw(doc.modelspace(), scheme)
    assert before == [t.dxf.handle for t in block]
    report = api.check(doc, scheme, native=False)
    assert report == {"pad_labels": 10, "compact_labels": 6, "right_aligned_pads": 8}
    text = shield(doc).dxf
    assert text.text == "SHLD1*8" and text.halign == 2 and text.rotation == 90
    assert tuple(text.align_point) == pytest.approx((-2.89, -5.43, 0))
    assert sum(t.dxf.text == "VBUS" for t in block.query("TEXT")) == 2
    with pytest.raises(ValueError):
        api.draw(doc.modelspace(), scheme)
    with pytest.raises(ValueError):
        api.check(doc, scheme, native=True)


def test_reject_before_any_mutation(api, projection):
    doc, scheme = projection
    doc.blocks["SYMBOL_45"].query("TEXT").first.dxf.text = "1 3"
    with pytest.raises(ValueError):
        api.draw(doc.modelspace(), scheme)
    assert shield(doc).dxf.text == SHIELD


@pytest.mark.parametrize(
    "attribute,value",
    [
        ("width", 0.82),
        ("height", 0.77),
        ("width", 1.60),
        ("rotation", 270),
        ("text_generation_flag", 2),
        ("style", "custom"),
        ("oblique", 0.5),
        ("invisible", 1),
        ("extrusion", (0, 0, -1)),
        ("text", "SHLD2*8"),
        ("text", "SHLD1*7"),
        ("text", SHIELD),
        ("text", "SHIELD"),
        ("text", "SHLD1x8"),
        ("halign", 1),
        ("valign", 2),
        ("lineweight", 25),
        ("layer", "DEVICE"),
        ("align_point", (-2.88, -5.43, 0)),
        ("insert", (-2.89, -5.44, 0)),
        ("insert", (-2.89, -5.43, 0.001)),
    ],
)
def test_false_shield_claims(api, projection, attribute, value):
    doc, scheme = projection
    api.draw(doc.modelspace(), scheme)
    setattr(shield(doc).dxf, attribute, value)
    with pytest.raises(ValueError):
        api.check(doc, scheme, native=False)


@pytest.mark.parametrize(
    "change",
    [
        "layer",
        "freeze",
        "plot",
        "font",
        "duplicate",
        "control",
        "swap",
        "other_pin",
        "hidden",
        "ref",
        "scale",
        "moved",
        "line",
        "lost",
        "angle",
    ],
)
def test_unrelated_pads_and_symbol_geometry_survive(api, projection, change):
    doc, scheme = projection
    api.draw(doc.modelspace(), scheme)
    block = doc.blocks["SYMBOL_7"]
    owner = next(t for t in doc.modelspace().query("INSERT") if t.dxf.name == "SYMBOL_7")
    if change == "layer":
        doc.layers.get("PINS").off()
    elif change == "freeze":
        doc.layers.get("PINS").freeze()
    elif change == "plot":
        doc.layers.get("PINS").dxf.plot = 0
    elif change == "font":
        doc.styles.get("Standard").dxf.font = "unverified"
    elif change == "duplicate":
        block.add_entity(shield(doc).copy())
    elif change == "control":
        doc.blocks["SYMBOL_38"].query("TEXT").first.dxf.text = "different"
    elif change == "swap":
        doc.blocks["SYMBOL_34"].query("TEXT").first.dxf.text = "3*2"
    elif change == "other_pin":
        doc.blocks["SYMBOL_22"].query("TEXT").first.dxf.invisible = 1
    elif change == "hidden":
        doc.blocks["SYMBOL_1"].add_text("1*3", dxfattribs={"layer": "PINS"})
    elif change == "ref":
        owner.get_attrib("REF").dxf.text = "other"
    elif change == "scale":
        owner.dxf.xscale = -1
    elif change == "moved":
        owner.dxf.insert += (0.01, 0, 0)
    elif change == "line":
        block.query("LINE").first.dxf.start += (0, 0.01, 0)
    elif change == "lost":
        block.delete_entity(shield(doc))
    else:
        owner.dxf.rotation = 180
    with pytest.raises(ValueError):
        api.check(doc, scheme, native=False)


@pytest.mark.parametrize(
    ("key", "word", "start", "anchor", "angle"),
    [
        (("USB", "SHIELD"), "SHLD1*8", (-2.89, -9.342138), (-2.89, -5.43), 90),
        (("USB", "D+"), "D+", (-6.45951, 5.43), (-5.43, 5.43), 0),
        (("USB", "D-"), "D-", (-6.45951, 2.89), (-5.43, 2.89), 0),
        (("USB", "VBUS"), "VBUS", (-7.900824, 0.35), (-5.43, 0.35), 0),
        (("USB", "GND"), "GND", (-7.077216, -2.19), (-5.43, -2.19), 0),
        (("IC1", "GND"), "8*2", (-31.947216, -14.89), (-30.3, -14.89), 0),
        (("RST", "P1"), "1*2", (-4.331314, 0.35), (-2.89, 0.35), 0),
        (("SW", "P1"), "1*2", (-4.331314, 0.35), (-2.89, 0.35), 0),
    ],
)
def test_actual_native_right_alignment(api, key, word, start, anchor, angle):
    # Real relative coordinates, independent of the width table under test.
    from types import SimpleNamespace

    class Attributes(SimpleNamespace):
        def hasattr(self, field):
            return hasattr(self, field)

    _, rows, _ = api._profile(example())
    row = rows[key]
    attrs = Attributes(
        text=word,
        halign=2,
        valign=0,
        rotation=angle,
        insert=SimpleNamespace(x=start[0], y=start[1], z=0),
        align_point=SimpleNamespace(x=anchor[0], y=anchor[1], z=0),
    )
    text = SimpleNamespace(dxf=attrs)
    api._placement(text, row, native=True, original=False)
    with pytest.raises(ValueError, match="origin"):
        api._placement(text, row, native=False, original=False)
    attrs.align_point.x += 0.001
    with pytest.raises(ValueError, match="anchor"):
        api._placement(text, row, native=True, original=False)
    attrs.align_point.x -= 0.001
    attrs.insert.y -= 0.001
    with pytest.raises(ValueError, match="origin"):
        api._placement(text, row, native=True, original=False)


def test_cross_mode_or_excess_advance_cannot_pass(api, projection, monkeypatch):
    doc, scheme = projection
    api.draw(doc.modelspace(), scheme)
    for index in (7, 22, 34, 45):
        for item in doc.blocks[f"SYMBOL_{index}"].query("TEXT"):
            d = item.dxf
            if d.halign == 2:
                offset = api.ADVANCE[d.text] * 0.102951
                d.insert = d.align_point - ((0, offset, 0) if d.rotation else (offset, 0, 0))
    assert api.check(doc, scheme, native=True)["right_aligned_pads"] == 8
    with pytest.raises(ValueError, match="origin"):
        api.check(doc, scheme, native=False)
    monkeypatch.setitem(api.ADVANCE, "SHLD1*8", 72)
    text = shield(doc).dxf
    text.insert = text.align_point - (0, 0.102951 * 72, 0)
    with pytest.raises(ValueError, match="overruns"):
        api.check(doc, scheme, native=True)
