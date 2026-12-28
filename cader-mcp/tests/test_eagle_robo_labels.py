"""Synthetic mixed labels, independent publication glyphs and optional DXF copies."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_robo_labels")


def fixture_page(api):
    et = api.sheet.ET
    page = et.Element("sheet")
    nets = et.SubElement(page, "nets")
    plain = et.SubElement(page, "plain")

    def label(net, x1, x2, x, y, angle):
        group = et.SubElement(net, "segment")
        et.SubElement(group, "wire", x1=str(x1), x2=str(x2), y1=str(y), y2=str(y))
        tag = et.SubElement(group, "label", x=str(x), y=str(y), size="1.27", layer="95")
        if angle:
            tag.set("rot", angle)
            tag.set("xref", "yes")

    def note(text, x, y, rot="R0", size="1.27"):
        item = et.SubElement(plain, "text", x=str(x), y=str(y), layer="97", size=size, rot=rot)
        item.text = text

    for i in range(8):
        n = et.SubElement(nets, "net", name=f"PA{i}")
        y = 20 + i * 3
        label(n, 20, 35, 35, y, "R0")
        label(n, 80, 65, 65, y, "MR0")
        if i in (0, 3, 4, 5, 6):
            label(n, 150, 140, 140, y, "R180")
        note(f"D{i}", 22, y)
        note(f"D{i}", 74, y, "MR0")
    for i, name in enumerate(["D10", "D9", "D8", "D11/RST"]):
        n = et.SubElement(nets, "net", name=f"PB{i}")
        y = 100 + i * 3
        label(n, 80, 110, 100, y, None)
        if i == 3:
            label(n, 150, 140, 140, y, "R180")
        note(name, 85, y)
    note("Arduino", 74, 45, "MR0")
    note("First\nSecond", 78, 52, "R180", "1.778")
    for i in range(5):
        note("Ordinary\nCaption", 8, 60 + i * 5)
    return page


def test_joint_inventory_includes_shared_pb3_with_separate_inline_text(api):
    page = fixture_page(api)
    flags, inline, notes = api._profile(page)
    assert len(flags) == 22 and len(inline) == 4 and len(notes) == 33
    assert sum(f.name == "PB3" for f in flags) == 1
    assert sum(n == "PB3" for n, _ in inline) == 1
    assert api._outlines(flags).total() == 110


@pytest.mark.parametrize(
    "change",
    [
        "interior",
        "end",
        "extra",
        "unpaired",
        "wrong_side",
        "vertical",
        "unknown",
        "mark",
        "inline_turn",
        "crowded",
        "wrong_column",
        "other_owner",
        "dropped",
        "hidden",
    ],
)
def test_wrong_group_or_ambiguous_anchor_fails(api, change):
    page = fixture_page(api)
    et = api.sheet.ET
    owner = page.find("nets/net[@name='PA0']")
    group = owner.find("segment")
    flag = group.find("label")
    inline = page.find("nets/net[@name='PB3']/segment/label")
    if change == "interior":
        flag.set("x", "34")
    elif change == "end":
        inline.set("x", "80")
    elif change == "extra":
        et.SubElement(owner, "segment")
    elif change == "unpaired":
        owner.remove(owner.findall("segment")[2])
    elif change == "wrong_side":
        flag.set("rot", "MR0")
    elif change == "vertical":
        group.find("wire").set("y1", "10")
    elif change == "unknown":
        flag.set("xref", "no")
    elif change == "mark":
        et.SubElement(group, "junction", x="35", y="20")
    elif change == "inline_turn":
        inline.set("rot", "R180")
    elif change == "crowded":
        et.SubElement(group, "wire", x1="100", x2="100", y1="105", y2="111")
    elif change == "wrong_column":
        page.find("plain/text").text = "D7"
    elif change == "other_owner":
        flag.set("y", "23")
    elif change == "dropped":
        group.remove(flag)
    else:
        inline.set("display", "off")
    with pytest.raises(ValueError):
        api._profile(page)


@pytest.mark.parametrize(
    "rotation,alignment,lines,expected",
    [
        ("R0", "", "A\nB", [(100, 12.667), (100, 10)]),
        ("R0", "top-left", "A\n\nB", [(100, 8.222), (100, 2.888)]),
        ("R180", "", "A\nB", [(65.3, 8.222), (65.3, 5.555)]),
    ],
)
def test_baselines_use_full_group_including_empty_rows(api, rotation, alignment, lines, expected):
    obj = api.sheet.ET.Element("text", x="100", y="10", rot=rotation, size="1.778", layer="97")
    if alignment:
        obj.set("align", alignment)
    obj.text = lines
    assert [api._coord(row.position) for row in api._note_lines(obj)] == expected


def glyphs(api):
    return [
        {
            "text": char,
            "y0": index + 10,
            "y1": index + 11,
            "matrix": (0, 0.06, -0.06, 0, -20, 10 + index),
            "fontname": "Subset+TahomaStandard",
            "non_stroking_color": api.GREY,
        }
        for index, char in enumerate("PB0")
    ]


def test_read_complete_word_in_readable_order_from_either_side(api):
    letters = glyphs(api)[::-1]
    assert api._line(letters, (13, 20), True, set()) == ("PB0", 3)
    used = set()
    assert api._line(letters, (10, 20), False, used) == ("PB0", 3)
    with pytest.raises(ValueError, match="reused"):
        api._line(letters, (13, 20), True, used)


@pytest.mark.parametrize(
    "defect", ["gap", "overlap", "ambiguous", "direction", "font", "colour", "origin"]
)
def test_unsupported_published_glyph_or_registration_is_rejected(api, defect):
    chars = glyphs(api)
    if defect == "gap":
        chars[1]["y0"] += 0.2
    elif defect == "overlap":
        chars[1]["y0"] -= 0.2
    elif defect == "ambiguous":
        chars.append(chars[0])
    elif defect == "direction":
        chars[0]["matrix"] = (0, -0.06, 0.06, 0, -20, 10)
    elif defect == "font":
        chars[0]["fontname"] = "Other"
    elif defect == "colour":
        chars[0]["non_stroking_color"] = (1, 1, 1)
    else:
        chars[0]["matrix"] = (0, 0.06, -0.06, 0, -20.2, 10)
    with pytest.raises(ValueError):
        api._line(chars, (10, 20), False, set())


def instance(api, rotation):
    root = api.sheet.ET
    inst = root.Element("instance", part="R1", x="0", y="0", rot=rotation, smashed="yes")
    vertical = rotation in {"R90", "R270"}
    for name, dy, side in [("NAME", "1.27", "bottom"), ("VALUE", "-1.27", "top")]:
        root.SubElement(
            inst,
            "attribute",
            name=name,
            x=str(-float(dy)) if vertical else "0",
            y="0" if vertical else dy,
            size="1.778",
            layer="95" if name == "NAME" else "96",
            align=side + "-center",
            rot="R90" if vertical else "R0",
        )
    return inst


@pytest.mark.parametrize("rotation", ["R0", "R90", "R180", "R270"])
def test_half_turn_instance_does_not_reverse_explicit_name_or_value(api, rotation):
    inst = instance(api, rotation)
    name, value = api._caption_pair(inst, "1k5")
    assert name.vertical == value.vertical == (rotation in {"R90", "R270"})
    assert api._coord((value.x, value.y)) == ((3.048, 0) if name.vertical else (0, -3.048))
    assert (name.x, name.y) == ((-1.27, 0) if name.vertical else (0, 1.27))


@pytest.mark.parametrize(
    "field,value",
    [
        ("rot", "R180"),
        ("display", "off"),
        ("align", "bottom-center"),
        ("size", "1.27"),
        ("x", "1"),
        ("layer", "95"),
    ],
)
def test_changed_explicit_value_anchor_or_visibility(api, field, value):
    obj = instance(api, "R180")
    obj.find("attribute[@name='VALUE']").set(field, value)
    with pytest.raises(ValueError):
        api._caption_pair(obj, "1k5")


def test_unfrozen_publication_rejected_before_optional_import(api, tmp_path):
    root = tmp_path / api.robo.NAME
    root.parent.mkdir()
    root.with_suffix(".sch").write_bytes(b"source")
    root.with_suffix(".pdf").write_bytes(b"%PDF")
    with pytest.raises(ValueError, match="publication"):
        api.witness(tmp_path)


@pytest.fixture
def projected(api):
    ezdxf = pytest.importorskip("ezdxf")
    cad = importlib.import_module("walrus_cad")
    page = fixture_page(api)
    doc = ezdxf.new("R2018")
    for name, color in (("DEVICE", 7), ("NET", 3), ("WIRE", 4), ("REF", 2), ("NOTES", 7)):
        doc.layers.new(name, dxfattribs={"color": color})
    ms = doc.modelspace()
    for q in page.findall("plain/text"):
        cad.text(ms, q.text, cad.point(q), float(q.get("size")), cad.angle(q))
    api.draw(ms, page)
    assert api.check_display(doc, page)["outline_lines"] == 110
    return doc, page


@pytest.mark.parametrize(
    "defect",
    [
        "off",
        "frozen",
        "plot",
        "mirror",
        "baseline",
        "hidden",
        "lift",
        "anchor",
        "wrong_inline",
        "missing_edge",
        "duplicate_side",
        "hidden_edge",
        "repeated_callback",
    ],
)
def test_effective_alignment_visibility_and_edge_multiplicity(api, projected, defect):
    doc, page = projected
    ms = doc.modelspace()
    text = next(t for t in ms.query('TEXT[layer=="NOTES"]') if t.dxf.halign == 2)
    lines = ms.query('LINE[layer=="NET"]')
    if defect == "off":
        doc.layers.get("NOTES").off()
    elif defect == "frozen":
        doc.layers.get("NET").freeze()
    elif defect == "plot":
        doc.layers.get("NOTES").dxf.plot = 0
    elif defect == "mirror":
        text.dxf.text_generation_flag = 2
    elif defect == "baseline":
        next(t for t in ms.query("TEXT") if t.dxf.text == "First").dxf.rotation = 180
    elif defect == "hidden":
        text.dxf.invisible = 1
    elif defect == "lift":
        text.dxf.extrusion = (0, 1, 0)
    elif defect == "anchor":
        text.dxf.align_point = (999, 999, 0)
    elif defect == "wrong_inline":
        next(t for t in ms.query("TEXT") if t.dxf.text == "PB0").dxf.insert = (0, 0, 0)
    elif defect == "missing_edge":
        ms.delete_entity(lines[0])
    elif defect == "duplicate_side":
        ms.add_entity(lines[1].copy())
    elif defect == "hidden_edge":
        lines[2].dxf.invisible = 1
    else:
        with pytest.raises(ValueError, match="reused"):
            api.draw(ms, page)
        return
    with pytest.raises(ValueError):
        api.check_display(doc, page)


@pytest.mark.parametrize("defect", ["align", "insert", "reused", "wrong_value", "disabled"])
def test_repeated_values_are_bound_to_individual_centers(api, projected, defect):
    doc, _ = projected
    cad = importlib.import_module("walrus_cad")
    ms = doc.modelspace()
    et = api.sheet.ET
    scheme = et.Element("schematic")
    parts = et.SubElement(scheme, "parts")
    instances = et.SubElement(et.SubElement(et.SubElement(scheme, "sheets"), "sheet"), "instances")
    for i in range(12):
        inst = instance(api, "R270" if i < 7 else "R180")
        name = f"R{i + 1}"
        inst.set("part", name)
        inst.set("x", str(20 * i))
        instances.append(inst)
        et.SubElement(parts, "part", name=name, value="100")
        for obj in inst.findall("attribute"):
            obj.set("x", str(float(obj.get("x")) + 20 * i))
            text = name if obj.get("name") == "NAME" else "100"
            cad.text(ms, text, cad.point(obj), 1.778, cad.angle(obj), obj.get("align"), "REF")
    api._move_pairs(ms, api.captions(scheme))
    assert api.check_pairs(doc, scheme) == 24
    first, second, *_ = [t for t in ms.query('TEXT[layer=="REF"]') if t.dxf.text == "100"]
    if defect == "align":
        first.dxf.align_point = (8, 9, 0)
    elif defect == "insert":
        first.dxf.insert = (8, 9, 0)
    elif defect == "reused":
        first.dxf.insert = first.dxf.align_point = second.dxf.align_point
    elif defect == "wrong_value":
        first.dxf.text = "10"
    else:
        doc.layers.get("REF").off()
    with pytest.raises(ValueError):
        api.check_pairs(doc, scheme)
