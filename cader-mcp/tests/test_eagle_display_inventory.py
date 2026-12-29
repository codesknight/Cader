"""Synthetic P399 display fragments. These are not registered edition evidence."""

import importlib
from decimal import Decimal as D
from pathlib import Path
from xml.etree import ElementTree as et

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_display_inventory")


def test_lock_precedes_parsing_and_redacts_detail(api, monkeypatch):
    locked = (b"test source", b"test board")
    monkeypatch.setattr(api.revision, "SOURCE_SHA256", api.sheet.sha(locked[0]))
    monkeypatch.setattr(api.revision, "BOARD_SHA256", api.sheet.sha(locked[1]))
    visits = []

    def reject(*args):
        visits.append(args)
        raise ValueError("private part name")

    monkeypatch.setattr(api.tree, "_inputs", reject)
    for source, board in (
        (locked[0] + b" ", locked[1]),
        (locked[0], locked[1] + b" "),
        (bytearray(locked[0]), locked[1]),
        (locked[0], memoryview(locked[1])),
        (b"", b""),
        locked,
    ):
        with pytest.raises(ValueError, match="^unverified source display inventory$"):
            api.inspect(source, board)
    assert visits == [locked]


def test_pin_layer_may_be_active_but_hidden(api):
    root = et.fromstring("<eagle><drawing><layers/></drawing></eagle>")
    layers = root.find("drawing/layers")
    for number in ("91", "94", "95", "96", "97"):
        et.SubElement(layers, "layer", number=number, active="yes", visible="yes")
    pins = et.SubElement(layers, "layer", number="93", name="Pins", active="yes", visible="no")
    assert api._pin_layer_visible(root) is False
    pins.set("active", "no")
    with pytest.raises(ValueError, match="layer"):
        api._pin_layer_visible(root)
    pins.set("active", "yes")
    pins.set("visible", "yes")
    with pytest.raises(ValueError, match="layer"):
        api._pin_layer_visible(root)


def test_resolve_per_placement_and_library_urn(api):
    sch = et.fromstring("""<schematic><libraries>
        <library name="kit"><symbols><symbol name="S"><pin function="invalid"/></symbol>
        </symbols></library>
        <library name="kit" urn="u"><symbols><symbol name="S">
        <pin name="P@1"/><pin name="P@2"/><pin name="C" visible="pad"/><pin name="D" visible="off"/>
        </symbol><symbol name="unused"><pin function="unknown"/></symbol></symbols>
        <devicesets><deviceset name="set"><gates><gate name="g" symbol="S"/></gates>
        </deviceset></devicesets>
        </library></libraries><parts>
        <part name="a" library="kit" library_urn="u" deviceset="set"/>
        <part name="b" library="kit" library_urn="u" deviceset="set"/>
        </parts></schematic>""")
    page = et.fromstring("""<sheet><instances><instance part="a" gate="g"/>
        <instance part="b" gate="g"/></instances></sheet>""")
    placed = list(api._placed(sch, page))
    assert len(placed) == 2 and placed[0][2] is placed[1][2]
    mapping = {(i, "g", k): ["1"] for i in ("a", "b") for k in ("P@1", "P@2", "C")}
    vis, groups, functions = api._pins(placed, mapping)
    assert vis == {"both": 4, "off": 2, "pad": 2} and functions == []
    assert sorted(groups.values()) == [2, 2]
    mapping["b", "g", "C"].append("2")
    with pytest.raises(ValueError, match="unmapped"):
        api._pins(placed, mapping)
    sch.find("parts/part").set("library_urn", "bad")
    with pytest.raises(ValueError, match="library"):
        list(api._placed(sch, page))


@pytest.fixture
def placement():
    inst = et.fromstring("""<instance part="U" gate="A" x="-3" y="5" smashed="yes">
        <attribute name="NAME" layer="95" x="1" y="2" size="1.2"/>
        <attribute name="VALUE" layer="96" x="-1" y="2" size="1.2" rot="MR90"/>
        <attribute name="MARK" layer="96" x="1" y="-2" size="2" display="name"/>
        </instance>""")
    part = et.fromstring(
        '<part deviceset="fallback"><attribute name="MARK" value="ignored"/></part>'
    )
    symbol = et.fromstring("""<symbol><text>&gt;Name</text><text>&gt;VALUE</text>
        <pin name="P" function="dot" length="middle" x="2.5" y="0"/></symbol>""")
    return inst, part, symbol


def test_overrides_are_explicit_and_independent_of_template_spelling(api, placement):
    assert list(api._overrides(*placement, {})) == [
        ("NAME", "95", False),
        ("VALUE", "96", True),
        ("custom", "96", False),
    ]
    inst, part, symbol = placement
    inst.remove(inst[1])
    assert len(list(api._overrides(inst, part, symbol, {}))) == 2
    et.SubElement(symbol, "text").text = ">NAME"
    with pytest.raises(ValueError, match="ambiguous"):
        list(api._overrides(*placement, {}))


@pytest.mark.parametrize(
    "index,key,value",
    [
        (0, "display", "off"),
        (2, "display", "value"),
        (2, "value", "hidden"),
        (2, "name", "missing"),
        (1, "rot", "R45"),
        (1, "size", "0"),
        (1, "x", "nan"),
        (1, "name", "NAME"),
    ],
)
def test_invalid_override(api, placement, index, key, value):
    placement[0][index].set(key, value)
    with pytest.raises(ValueError):
        list(api._overrides(*placement, {}))


def test_function_follows_one_remote_pad_and_not_a_target_owner(api, placement):
    key = ("U", "A", "P")
    mapping = {key: ["7"]}
    _, _, [(found, pos, symbol)] = api._pins([placement], mapping)
    assert found == key and pos == (D("-0.5"), 5) and symbol is placement[2]
    terminal = ("U", "7")
    refs = {terminal: pos, ("X", "2"): (2, 2), ("Y", "3"): (3, 3)}
    target = {("Q", "1"): (0, 0)}
    segments = [
        ("selected", [], target, set(), set()),
        ("remote", [1, 2], refs, {(2, 1)}, {(2, 2), (3, 3)}),
    ]

    def check(net):
        return api._function(key, pos, mapping, {terminal: net}, segments, 0)

    assert check("remote") == terminal
    with pytest.raises(ValueError):
        check("selected")
    target["U", "8"] = (8, 8)
    with pytest.raises(ValueError):
        check("remote")
    target.pop(("U", "8"))
    refs[terminal] = (1, 2)
    with pytest.raises(ValueError):
        check("remote")


@pytest.mark.parametrize(
    "key,value",
    [
        ("function", "clk"),
        ("direction", "in"),
        ("visible", "off"),
        ("length", "short"),
        ("rot", "R90"),
    ],
)
def test_no_inferred_function_or_orientation(api, placement, key, value):
    placement[2].find("pin").set(key, value)
    with pytest.raises(ValueError):
        api._pins([placement], {("U", "A", "P"): ["1"]})


def test_distances_use_finite_segments_and_all_owners(api):
    wires = [((2, 0), (0, 0)), ((2, 0), (2, 3))]
    assert api._nearest((D("-0.2"), 1), wires, [0]) == (D("-0.2"), 1, True)
    assert api._nearest((3, 2), wires, [1]) == (1, 0, False)
    assert api._nearest((2, 0), wires, [0, 1]) == (0, 0, True)
    for point, ids in [((2, 0), [0]), ((1, 1), [0, 1]), ((3, 2), [0])]:
        with pytest.raises(ValueError, match="anchor"):
            api._nearest(point, wires, ids)
    with pytest.raises(ValueError, match="axial"):
        api._nearest((1, 1), [((0, 0), (2, 2))], [0])


def test_direction_must_match_offset_even_with_equal_direction_counts(api):
    page = et.fromstring("<sheet><nets><net><segment/></net></nets></sheet>")
    segment = page.find("nets/net/segment")
    for rot, x, y, n in (
        ("R0", 1, 0, 46),
        ("R0", 2, 0, 15),
        ("R90", 1, 0, 4),
        ("R90", 0, 0, 1),
        ("R270", 0, 0, 1),
        ("R0", 0, 2.54, 2),
        ("R0", 1, 0.635, 1),
        ("R180", 1, -1.27, 1),
    ):
        for _ in range(n):
            et.SubElement(segment, "label", rot=rot, x=str(x), y=str(y), size="1.778", layer="95")
    args = (page, [((0, 0), (2, 0))], [("net", [0])])
    assert api._labels(*args) == dict(
        net_labels=71, rotated_labels=7, vertical_labels=6, offset_labels=4, endpoint_offsets=2
    )
    segment[-1].set("y", "1.27")
    with pytest.raises(ValueError, match="offset"):
        api._labels(*args)
    segment[-1].set("y", "-1.27")
    segment[-1].set("rot", "R0")
    segment[-2].set("rot", "R180")
    with pytest.raises(ValueError, match="direction"):
        api._labels(*args)


def test_widths_are_per_layer_and_per_instance(api):
    page = et.fromstring("<sheet><nets><net><segment/></net></nets><plain/></sheet>")

    def add(parent, layer, width, count):
        for _ in range(count):
            et.SubElement(parent, "wire", layer=layer, width=width)

    add(page.find("nets/net/segment"), "91", "0.1524", 325)
    add(page.find("plain"), "97", "0.6096", 8)
    repeat, single = et.Element("symbol"), et.Element("symbol")
    add(repeat, "94", "0.1524", 218)
    for width, n in (("0.254", 261), ("0.4064", 48), ("0.6096", 29), ("0.2032", 9), ("0.508", 2)):
        add(single, "94", width, n)
    placed = [(None, None, s) for s in (repeat, repeat, single)]
    assert api._widths(page, placed) == dict(
        wires=325, note_wires=8, symbol_wires=785, symbol_widths=6
    )
    repeat[0].set("width", "0.254")
    with pytest.raises(ValueError, match="width"):
        api._widths(page, placed)
    repeat[0].set("layer", "91")
    with pytest.raises(ValueError, match="layer"):
        api._widths(page, placed)
