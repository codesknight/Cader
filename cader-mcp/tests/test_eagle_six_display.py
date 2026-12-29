"""Synthetic XML display tests. Only the private replay checks the registered bytes."""

import importlib
from io import StringIO
from pathlib import Path
from xml.etree import ElementTree as et

import pytest


@pytest.fixture
def api(monkeypatch):
    pytest.importorskip("ezdxf")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_six_display")


def _label(parent, tag, x, y, **attrs):
    return et.SubElement(parent, tag, x=str(x), y=str(y), size="1.778", **attrs)


def _synthetic():
    # Two definitions and a deliberately sparse placement pattern. The counts
    # exercise the memory display contract without modelling a physical board.
    root = et.fromstring("""<eagle><drawing><schematic>
        <libraries><library name="demo"><symbols/><devicesets/></library></libraries>
        <parts/><sheets><sheet><instances/><plain/><nets><net name="demo">
        <segment/></net></nets></sheet></sheets></schematic></drawing></eagle>""")
    for name in ("base", "special"):
        symbol = et.SubElement(root.find(".//symbols"), "symbol", name=name)
        device = et.SubElement(root.find(".//devicesets"), "deviceset", name=name)
        et.SubElement(et.SubElement(device, "gates"), "gate", name="g", symbol=name)
        variant = et.SubElement(et.SubElement(device, "devices"), "device", name="")
        for key in ("NAME", "VALUE"):
            _label(symbol, "text", 0, 0).text = ">" + (key if name == "base" else key.title())
    variant.set("package", "test")
    links = et.SubElement(variant, "connects")
    for n in range(100):
        pin = et.SubElement(
            symbol,
            "pin",
            name=f"P{n}",
            length="short",
            x=str(n),
            y="0",
            rot="R90" if n < 10 else "R180",
        )
        et.SubElement(links, "connect", gate="g", pin=pin.get("name"), pad=str(n))
    pin.set("visible", "pad")
    for n in range(9):
        note = _label(symbol, "text", n, 1)
        note.text = f"caption {n}"
        if n < 2:
            note.set("align", "bottom-center")
        if n == 8:
            note.set("rot", "R90")
    parts = root.find(".//parts")
    instances = root.find(".//instances")
    for n in range(176):
        name = f"T{n}"
        part = et.SubElement(
            parts,
            "part",
            name=name,
            library="demo",
            device="",
            deviceset="special" if not n else "base",
        )
        instance = et.SubElement(
            instances, "instance", part=name, gate="g", x=str(n), y="0", smashed="yes"
        )
        if n < 103:
            _label(
                instance, "attribute", n, 2, name="NAME", layer="95", rot="R90" if n < 91 else "R0"
            )
        if n < 160:
            _label(instance, "attribute", n, 3, name="VALUE", layer="96")
        if not n:
            et.SubElement(part, "attribute", name="demo_key", value="not_displayed")
            _label(instance, "attribute", n, 4, name="demo_key", layer="96", display="name")
    plain = root.find(".//plain")
    segment = root.find(".//segment")
    for container, count, layer in ((plain, 8, "97"), (segment, 325, "91")):
        for n in range(count):
            et.SubElement(container, "wire", x1=str(n), x2=str(n + 1), y1="0", y2="0", layer=layer)
    for n in range(5):
        _label(plain, "text", n, -1, layer="97").text = f"note {n}"
    for n in range(71):
        _label(segment, "label", n, 0, rot="R270" if n < 6 else "R0", layer="95")
    for n in range(85):
        et.SubElement(segment, "junction", x=str(max(n, 1)), y="0")
    return et.tostring(root)


def test_preflight_rejects_before_construction(api, monkeypatch):
    raw = _synthetic()
    devices, pads = api.boards.predict(raw)

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected drawing construction")

    monkeypatch.setattr(api.cad, "_build_drawing", forbidden)
    with pytest.raises(ValueError, match="state"):
        api.create(raw, devices, pads)
    monkeypatch.setattr(api.edition, "DAMAGE", (None, None, api.sheet.sha(raw)))
    with pytest.raises(ValueError, match="inventory"):
        api.create(raw, devices, {("T0", "1"): "demo"})
    with pytest.raises(ValueError, match="inventory"):
        api.create(raw, {"T0": {"Package": "test", "Value": "changed"}}, pads)
    with pytest.raises(ValueError, match="state"):
        api.create(bytearray(raw), devices, pads)


def test_synthetic_roundtrip_and_same_count_mutations(api, monkeypatch):
    raw = _synthetic()
    monkeypatch.setattr(api.edition, "SOURCE_SHA256", api.sheet.sha(raw))
    data = (raw, *api.boards.predict(raw))
    original, handles = api.create(*data)
    memory = StringIO()
    original.write(memory)
    memory.seek(0)
    doc = api.cad.ezdxf.read(memory)

    def check():
        return api.validate(*data, doc, handles)

    result = check()
    assert result == dict(
        model_items=934,
        model_visible=340,
        refs=264,
        names=103,
        values=160,
        custom_names=1,
        net_labels=71,
        model_notes=5,
        model_horizontal=243,
        model_vertical=97,
        hidden_refs=176,
        block_visible=208,
        pin_labels=199,
        block_notes=9,
        block_horizontal=187,
        block_vertical=21,
        centered_captions=2,
        display_layers=6,
        duplicate_marks=2,
        review_only=True,
        dot_geometry_verified=False,
        stroke_widths_verified=False,
        engineering_verified=False,
        write_authorized=False,
    )
    space = doc.modelspace()
    added = next(t for t in space.query("TEXT") if t.dxf.text == "demo_key")
    pin = doc.blocks["SYMBOL_1"].query('TEXT[layer=="PINS"]')[0]
    net = space.query('TEXT[layer=="NET"]')[0]
    for e, key, bad in (
        (added, "text", "not_displayed"),
        (added, "invisible", 1),
        (added, "color_name", "unexpected"),
        (pin, "insert", (20, 0, 0)),
        (pin, "text_generation_flag", 2),
        (net, "align_point", (99, 19, 0)),
        (net, "rotation", 0),
        (space.query("INSERT")[0].attribs[0], "flags", 0),
        (doc.layers.get("PINS"), "plot", 0),
        (space.query("CIRCLE")[0], "center", (8, 0, 0)),
        (space.query("CIRCLE")[0], "handle", space.query("CIRCLE")[1].dxf.handle),
        (space.query('LINE[layer=="NOTES"]')[0], "end", (88, 0, 0)),
    ):
        previous = getattr(e.dxf, key)
        setattr(e.dxf, key, bad)
        with pytest.raises(ValueError):
            check()
        if previous is None:
            e.dxf.discard(key)
        else:
            setattr(e.dxf, key, previous)
    for key in ("$PDMODE", "$QTEXTMODE"):
        doc.header[key] = 1
        with pytest.raises(ValueError, match="display"):
            check()
        doc.header[key] = 0
    with pytest.raises(ValueError, match="handle"):
        api.validate(*data, doc, handles[::-1])
    assert check() == result


@pytest.mark.parametrize(
    "rot,align,angle",
    [
        ("R0", "LEFT", 0),
        ("MR0", "RIGHT", 0),
        ("R90", "LEFT", 90),
        ("MR90", "LEFT", 90),
        ("R180", "RIGHT", 0),
        ("R270", "RIGHT", 90),
    ],
)
def test_explicit_anchor_and_angle(api, rot, align, angle):
    node = et.Element("label", x="0.5", y="2", size="1", rot=rot)
    doc = api.cad.ezdxf.new()
    entity = doc.modelspace().add_text("demo", dxfattribs={"layer": "NET"})
    api._place(entity, node)
    expected = ("demo", (0.5, 2), 0.82, angle, align, "NET", 0)
    assert api.labels._observed(entity) == api.labels._model_row("demo", node, "NET") == expected


@pytest.mark.parametrize(
    "rot,flags",
    [
        ("R0", 0),
        ("R180", 6),
        ("MR0", 2),
        ("MR90", 4),
    ],
)
def test_expected_mirrored_baseline_from_xml(monkeypatch, rot, flags):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    labels = importlib.import_module("eagle_six_text")
    inst = et.Element("instance", x="3", y="5", rot=rot)
    result = labels._local(inst, "X", (2, 1), 1, False, "PINS")
    assert result[-1] == flags
    assert result[4] == ("MIDDLE_CENTER" if flags else "LEFT")
    assert result[1] == ((2.2993, 1.41) if flags else (2, 1))
