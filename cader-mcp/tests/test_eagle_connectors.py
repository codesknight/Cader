"""No project files are needed for these connector name/value controls."""

import importlib
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_connectors")


@pytest.fixture
def schematic():
    root = ET.fromstring(
        "<schematic><libraries/><parts/><sheets><sheet><instances/></sheet></sheets></schematic>"
    )
    for name, library, device, package, y, dx, dy in (
        ("USB", "we-con", "-MICROB-2", "USB-MICROB-10118194", "119.38", "12.7", "-8.89"),
        ("ISP", "we-board", "-SMD", "ISP-2X3_SMD", "151.13", "0", "-22.86"),
    ):
        ET.SubElement(
            root.find("parts"), "part", name=name, library=library, deviceset=name, device=device
        )
        ET.SubElement(root.find(".//instances"), "instance", part=name, gate="J", x="208.28", y=y)
        extra = 'rot="R90" align="bottom-center"' if name == "USB" else ""
        word = "VALUE" if name == "USB" else "Value"
        root.find("libraries").append(
            ET.fromstring(f"""
            <library name="{library}">
              <devicesets><deviceset name="{name}">
                <gates><gate name="J" symbol="symbol"/></gates>
                <devices><device name="{device}" package="{package}"/></devices>
              </deviceset></devicesets>
              <symbols><symbol name="symbol">
                <text x="0" y="0" size="1.778" layer="95" align="top-left">&gt;NAME</text>
                <text x="{dx}" y="{dy}" size="1.778" layer="95" {extra}>&gt;{word}</text>
              </symbol></symbols>
            </library>""")
        )
    return root


@pytest.mark.parametrize("i", [0, 1])
@pytest.mark.parametrize(
    "edit", ["value", "gate", "angle", "variant", "override", "anchor", "case", "twice"]
)
def test_pinned_variants_only(api, schematic, i, edit):
    assert [v[0] for v in api.fields(schematic)] == ["USB-MICROB-2", "ISP-SMD"]
    part = schematic.findall("parts/part")[i]
    inst = schematic.findall(".//instance")[i]
    lib = schematic.findall("libraries/library")[i]
    symbol = lib.find(".//symbol")
    value = symbol.findall("text")[1]
    match edit:
        case "value":
            part.set("value", part.get("name"))
        case "gate":
            inst.set("gate", "X")
        case "angle":
            value.set("rot", "R270")
        case "variant":
            lib.find(".//device").set("package", "OTHER")
        case "override":
            ET.SubElement(inst, "attribute", name="VALUE")
        case "anchor":
            value.set("y", "0.01")
        case "case":
            value.text = ">value"
        case "twice":
            ET.SubElement(symbol, "text").text = ">VALUE"
    with pytest.raises((ValueError, KeyError)):
        api.fields(schematic)


@pytest.mark.parametrize("i", [0, 1])
@pytest.mark.parametrize("key", ["value", "library", "package"])
def test_board_must_agree(api, schematic, i, key):
    inputs = api.fields(schematic)
    items = {
        name: ET.Element("element", value=value, library=lib, package=package)
        for name, (value, lib, package, _, _) in zip(("USB", "ISP"), inputs, strict=True)
    }
    api._board(inputs, items)
    items[("USB", "ISP")[i]].set(key, "different")
    with pytest.raises(ValueError, match="placement"):
        api._board(inputs, items)


def published(api, monkeypatch):
    monkeypatch.setattr(api.paper, "_lines", lambda *args: ())
    monkeypatch.setattr(api.paper, "_fit", lambda: (lambda pt: pt, 1, None))
    chars = []
    for word, x, y, vertical in (
        ("USB", 208.28, 117.602, False),
        ("ISP", 208.28, 149.352, False),
        ("USB-MICROB-2", 220.98, 110.49, True),
        ("ISP-SMD", 208.28, 128.27, False),
    ):
        for i, c in enumerate(word):
            off = i - len(word) / 2
            matrix = (
                (-0.06, 0, 0, -0.06, -y - off, x) if vertical else (0, 0.06, -0.06, 0, -y, x + i)
            )
            chars.append(
                dict(
                    text=c,
                    matrix=matrix,
                    non_stroking_color=api.labels.GREY,
                    fontname="QMAAAA+TahomaStandard",
                    y0=x + i,
                    y1=x + i + 1,
                    x0=0,
                    x1=1,
                )
            )
    return SimpleNamespace(chars=chars[::-1])


@pytest.mark.parametrize("index", range(25))
def test_each_glyph_has_a_distinct_role(api, monkeypatch, schematic, index):
    view = published(api, monkeypatch)
    inputs = api.fields(schematic)
    assert api._read(inputs, None, view) == 25
    view.chars[index]["text"] = "?"
    with pytest.raises(ValueError):
        api._read(inputs, None, view)


@pytest.fixture
def corrected(api, schematic):
    ezdxf = pytest.importorskip("ezdxf")
    space = ezdxf.new().modelspace()
    inputs = api.fields(schematic)
    for name, x, y, angle in (
        ("USB", 208.28, 119.38 - api.HEIGHT, 0),
        ("ISP", 208.28, 151.13 - api.HEIGHT, 0),
        ("USB", 220.98, 110.49, 90),
    ):
        space.add_text(
            name,
            dxfattribs=dict(
                layer="REF", height=api.HEIGHT, width=0.81, rotation=angle, insert=(x, y)
            ),
        )
    api.update(space, inputs)
    key = api.validate(space, inputs, native=False)
    assert len(space) == 4
    with pytest.raises(ValueError):
        api.update(space, inputs)
    return space, inputs, space.doc.entitydb[key]


@pytest.mark.parametrize(
    "edit",
    [
        dict(text="USB"),
        dict(width=1),
        dict(rotation=270),
        dict(halign=0),
        dict(insert=(220.98, 110.49)),
        dict(align_point=(220.98, 110.5)),
        dict(invisible=1),
        dict(thickness=1),
        dict(oblique=1),
        dict(style="other"),
        dict(layer="PINS"),
        dict(text_generation_flag=2),
    ],
)
def test_center_survives_native_advance(api, corrected, edit):
    space, inputs, item = corrected
    with pytest.raises(ValueError):
        api.validate(space, inputs, native=True)
    item.dxf.insert = (220.98, 103.7979636)
    assert api.validate(space, inputs, native=True) == item.dxf.handle
    item.update_dxf_attribs(edit)
    with pytest.raises(ValueError):
        api.validate(space, inputs, native=True)


def test_duplicate_or_missing_isp(api, corrected):
    space, inputs, _ = corrected
    (original,) = [t for t in space if t.dxf.text == "ISP-SMD"]
    space.add_entity(original.copy())
    with pytest.raises(ValueError):
        api.validate(space, inputs, native=False)
    space.delete_entity(original)
    api.validate(space, inputs, native=False)
    for text in list(space):
        if text.dxf.text == "ISP-SMD":
            space.delete_entity(text)
    with pytest.raises(ValueError):
        api.validate(space, inputs, native=False)
