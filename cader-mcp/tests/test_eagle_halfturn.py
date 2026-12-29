"""Synthetic explicit rotations and plotted coordinates from the fixed v10 trial."""

import importlib
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_halfturn")


# Owner, text, right edge, top. These are explicit sheet coordinates.
SAMPLE = [
    ("D5", "D5", 199.136, 107.315),
    ("D5", "BAS3010", 199.136, 105.029),
    ("D6", "D6", 181.356, 64.135),
    ("D6", "BAS3010", 181.356, 61.849),
    ("P+1", "+5V", 205.105, 156.21),
    ("P+2", "+5V", 131.445, 151.13),
    ("P+3", "+5V", 172.085, 77.47),
    ("P+4", "+5V", 60.325, 90.17),
    ("P+5", "+5V", 100.965, 50.8),
    ("P+10", "+5V", 168.275, 143.51),
    ("P+11", "+5V", 36.195, 120.65),
    ("P+16", "+5V", 116.205, 102.87),
]


def example():
    scheme = ET.Element("schematic")
    parts = ET.SubElement(scheme, "parts")
    instances = ET.SubElement(ET.SubElement(ET.SubElement(scheme, "sheets"), "sheet"), "instances")
    placed = {}
    for owner, word, x, y in SAMPLE:
        if owner not in placed:
            if owner.startswith("D"):
                ET.SubElement(
                    parts,
                    "part",
                    name=owner,
                    value="BAS3010",
                    device="-SOD323",
                    deviceset="D_SCHOTTKY",
                    library="we-rcl",
                )
                placed[owner] = ET.SubElement(
                    instances,
                    "instance",
                    part=owner,
                    gate="D",
                    smashed="yes",
                    x=str(x - 3.556),
                    y=str(y + 1.905),
                    rot="R180",
                )
            else:
                ET.SubElement(
                    parts, "part", name=owner, device="", deviceset="+5V", library="supply1"
                )
                placed[owner] = ET.SubElement(
                    instances,
                    "instance",
                    part=owner,
                    gate="1",
                    smashed="yes",
                    x=str(x - 1.905),
                    y=str(y - 2.54),
                )
        is_name = owner == word
        ET.SubElement(
            placed[owner],
            "attribute",
            name="NAME" if is_name else "VALUE",
            x=str(x),
            y=str(y),
            rot="R180",
            layer="95" if is_name else "96",
            size="1.778",
        )
    # An instance rotation alone does not opt in its centered fields.
    resistor = ET.SubElement(instances, "instance", part="R6", rot="R180")
    ET.SubElement(resistor, "attribute", name="NAME", align="bottom-center")
    return scheme


def test_already_placed_half_turns_only(api):
    rows = api._fields(example())
    assert len(rows) == 12
    for owner, word, x, y in SAMPLE:
        (row,) = [r for r in rows if (r.owner, r.word) == (owner, word)]
        assert row.anchor == pytest.approx((x, y - 1.778))
        assert row.original == pytest.approx((x - len(word) * 0.73 * 1.45796, y))


@pytest.mark.parametrize(
    "key,value",
    [
        ("display", "off"),
        ("size", "1.779"),
        ("name", "VALUE"),
        ("rot", "R0"),
        ("rot", "MR180"),
        ("align", "right"),
        ("layer", "96"),
        ("x", "199.135"),
        ("y", "107.314"),
    ],
)
def test_different_label_or_style(api, key, value):
    scheme = example()
    scheme.find(".//instance[@part='D5']/attribute").set(key, value)
    with pytest.raises(ValueError):
        api._fields(scheme)


@pytest.mark.parametrize(
    "fault",
    [
        "owner",
        "gate",
        "value",
        "missing",
        "duplicate",
        "extra",
        "unsmashed",
        "swap",
        "rotated",
        "unrotated",
    ],
)
def test_modified_assignment(api, fault):
    scheme = example()
    diode = scheme.find(".//instance[@part='D5']")
    supply = scheme.find(".//instance[@part='P+4']")
    if fault == "owner":
        diode.set("part", "D6")
    elif fault == "gate":
        supply.set("gate", "2")
    elif fault == "value":
        scheme.find(".//part[@name='D5']").set("value", "incorrect")
    elif fault == "missing":
        supply.remove(supply.find("attribute"))
    elif fault == "duplicate":
        scheme.find(".//instances").append(diode)
    elif fault == "extra":
        scheme.find(".//instance[@part='R6']/attribute").set("rot", "R180")
    elif fault == "unsmashed":
        diode.set("smashed", "no")
    elif fault == "swap":
        a = supply.find("attribute")
        b = scheme.find(".//instance[@part='P+1']/attribute")
        a.attrib, b.attrib = b.attrib, a.attrib
    elif fault == "rotated":
        supply.set("rot", "R180")
    else:
        diode.set("rot", "R0")
    with pytest.raises(ValueError):
        api._fields(scheme)


@pytest.mark.parametrize("fault", ["missing", "duplicate", "supply", "library", "package", "value"])
def test_board_diode_evidence(api, fault):
    board = ET.Element("board")
    elements = ET.SubElement(board, "elements")
    for name in ("D5", "D6"):
        ET.SubElement(
            elements, "element", name=name, package="SOD323", library="we-rcl", value="BAS3010"
        )
    api._board(board)
    if fault == "missing":
        elements.remove(elements[0])
    elif fault == "duplicate":
        elements.append(elements[1])
    elif fault == "supply":
        ET.SubElement(elements, "element", name="P+2")
    else:
        elements[1].set(fault, "wrong")
    with pytest.raises(ValueError):
        api._board(board)


def glyphs():
    chars = []
    for _, word, x, y in SAMPLE:
        for i, c in enumerate(word):
            u = x - 1.5 * (len(word) - i)
            chars.append(
                {
                    "text": c,
                    "matrix": (0, 1, -1, 0, 1.778 - y, u),
                    "y1": u + 1.5,
                    "x1": 9,
                    "x0": 6.492,
                    "non_stroking_color": (0.501960784,) * 3,
                }
            )
    return chars


def test_same_word_different_locations(api):
    chars = glyphs()
    chars.extend(dict(c, matrix=(0, 1, -1, 0, -20, 55), y1=56.5) for c in glyphs()[:2])
    answer = api._publication(api._fields(example()), chars, (0, 0), 1)
    assert answer == {
        "attributes": 12,
        "diode_pairs": 2,
        "supply_values": 8,
        "distinct_glyphs": 42,
        "max_anchor_error_mm": 0.0,
    }


@pytest.mark.parametrize(
    "change",
    [
        "color",
        "spacing",
        "extra",
        "duplicate",
        "right",
        "height",
        "baseline",
        "flip",
        "name",
        "overlap",
        "split",
    ],
)
def test_different_published_text(api, change):
    chars = glyphs()
    if change == "color":
        chars[8]["non_stroking_color"] = (0, 0, 0)
    elif change == "spacing":
        chars[4]["y1"] += 0.04
    elif change == "extra":
        chars.append(dict(chars[0], text="ab"))
    elif change == "duplicate":
        chars.extend(chars[:2])
    elif change == "right":
        chars[1]["y1"] += 0.1
    elif change == "height":
        chars[-1]["x0"] -= 0.02
    elif change == "baseline":
        chars[1]["matrix"] = (0, 1, -1, 0, -105.5, 197.636)
    elif change == "flip":
        chars[4]["matrix"] = (0, -1, 1, 0, -103.251, 191)
    elif change == "name":
        chars[0]["text"] = "d"
    elif change == "overlap":
        chars[4]["matrix"] = chars[3]["matrix"]
    else:
        del chars[15]
    with pytest.raises(ValueError):
        api._publication(api._fields(example()), chars, (0, 0), 1)


def test_wrong_hash_fails_without_pdf_library(api, tmp_path):
    (tmp_path / "Robo-Badge").mkdir()
    for suffix in (".sch", ".brd", ".pdf"):
        (tmp_path / (api.robo.NAME + suffix)).write_bytes(b"wrong")
    with pytest.raises(ValueError, match="edition"):
        api.witness(tmp_path)


@pytest.fixture
def space():
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new()
    for name, color, weight in (
        ("DEVICE", 7, 18),
        ("REF", 2, 18),
        ("NET", 3, 15),
        ("WIRE", 4, 25),
        ("NOTES", 7, 13),
    ):
        doc.layers.new(name, dxfattribs={"color": color, "lineweight": weight})
    model = doc.modelspace()
    for _, word, x, y in SAMPLE:
        model.add_text(
            word,
            dxfattribs={
                "layer": "REF",
                "height": 1.45796,
                "width": 0.81,
                "insert": (x - len(word) * 1.45796 * 0.73, y),
            },
        )
    model.add_text(
        "+5V",
        dxfattribs={
            "layer": "REF",
            "height": 1.45796,
            "width": 0.81,
            "rotation": 90,
            "insert": (179.07, 107.9320676),
        },
    )
    model.add_text("D5", dxfattribs={"layer": "NOTES", "insert": (10, 20)})
    model.add_text("D6", dxfattribs={"layer": "NOTES", "insert": (10, 23)})
    return model


def native_copy(space):
    # Differences measured in the independent first native readback.
    offsets = {"D5": 1.968246, "D6": 1.968246, "BAS3010": 7.0856856, "+5V": 3.5428428}
    for item in space.query('TEXT[layer=="REF"]'):
        d = item.dxf
        if d.halign == 2:
            d.insert = d.align_point - (offsets[d.text], 0, 0)


def test_native_and_original_states_with_duplicate_values(api, space):
    scheme = example()
    before = [o.dxf.handle for o in space]
    api.update(space, scheme)
    assert before == [o.dxf.handle for o in space]
    checked = api.validate(space, scheme, native=False)
    assert len(checked) == len(set(checked)) == 12
    assert all(not item.dxf.halign for item in space.query('TEXT[layer=="NOTES"]'))
    with pytest.raises(ValueError):
        api.update(space, scheme)
    with pytest.raises(ValueError, match="insertion"):
        api.validate(space, scheme, native=True)
    native_copy(space)
    assert api.validate(space, scheme, native=True) == checked
    item = space.doc.entitydb[checked[0]]
    assert tuple(item.dxf.insert) == pytest.approx((197.167754, 105.537, 0))
    assert tuple(item.dxf.align_point) == pytest.approx((199.136, 105.537, 0))
    with pytest.raises(ValueError, match="insertion"):
        api.validate(space, scheme, native=False)


def test_no_partial_update(api, space):
    last = space.query('TEXT[layer=="REF"]')[-2]
    last.dxf.insert += (0, 0.01, 0)
    with pytest.raises(ValueError, match="anchor"):
        api.update(space, example())
    assert not any(t.dxf.halign for t in space)


@pytest.mark.parametrize(
    "attribute,value",
    [
        ("text", "D6"),
        ("insert", (197.167754, 105.537, 0.001)),
        ("insert", (197.167754, 105.538, 0)),
        ("insert", (199.136, 105.537, 0)),
        ("align_point", (199.136, 107.315, 0)),
        ("align_point", (199.136, 105.537, 0.01)),
        ("extrusion", (0, 0, -1)),
        ("rotation", 180),
        ("valign", 2),
        ("halign", 1),
        ("style", "other"),
        ("width", 0.815),
        ("height", 1.778),
        ("oblique", 5),
        ("invisible", 1),
        ("text_generation_flag", 2),
        ("lineweight", 13),
        ("color", 0),
        ("layer", "NOTES"),
    ],
)
def test_modified_native_entity(api, space, attribute, value):
    scheme = example()
    api.update(space, scheme)
    native_copy(space)
    item = space.query('TEXT[layer=="REF"]').first
    setattr(item.dxf, attribute, value)
    with pytest.raises(ValueError):
        api.validate(space, scheme, native=True)


@pytest.mark.parametrize(
    "kind",
    [
        "frozen",
        "hidden",
        "plot",
        "font",
        "wrong-control",
        "extra",
        "missing",
        "duplicate",
        "wrong-side",
        "same-anchor",
        "lost-alignment",
        "panned",
    ],
)
def test_modified_set_or_control(api, space, kind):
    scheme = example()
    api.update(space, scheme)
    native_copy(space)
    style = space.doc.layers.get("REF")
    entries = list(space.query('TEXT[layer=="REF"]'))
    if kind == "frozen":
        style.freeze()
    elif kind == "hidden":
        style.off()
    elif kind == "plot":
        style.dxf.plot = 0
    elif kind == "font":
        space.doc.styles.get("Standard").dxf.font = "other"
    elif kind == "wrong-control":
        entries[-1].dxf.rotation = 0
    elif kind == "extra":
        space.add_text("x", dxfattribs={"layer": "REF", "halign": 2})
    elif kind == "missing":
        space.delete_entity(entries[6])
    elif kind == "duplicate":
        space.add_entity(entries[5].copy())
    elif kind == "wrong-side":
        entries[6].dxf.insert = entries[6].dxf.align_point + (3.5428428, 0, 0)
    elif kind == "same-anchor":
        entries[3].dxf.align_point = entries[1].dxf.align_point
        entries[3].dxf.insert = entries[1].dxf.insert
    elif kind == "lost-alignment":
        entries[1].dxf.discard("align_point")
    else:
        entries[1].dxf.align_point += (0.001, 0, 0)
        entries[1].dxf.insert += (0.001, 0, 0)
    with pytest.raises(ValueError):
        api.validate(space, scheme, native=True)
