"""Check projection and native edit binding with small offline drawings."""

import importlib
import math
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def projection(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_projection")


@pytest.mark.parametrize("rot", (0, 90, 180, 270))
@pytest.mark.parametrize("sign", (1, -1))
@pytest.mark.parametrize("local", (0, 90))
def test_text_axes_are_readable_in_insert(projection, rot, sign, local):
    doc = ezdxf.new()
    block = doc.blocks.new("TEST")
    t = block.add_text("PIN", dxfattribs={"height": 1, "rotation": local})
    ref = doc.modelspace().add_blockref(
        "TEST", (5, 6), dxfattribs={"rotation": rot, "xscale": sign}
    )
    projection.cad.upright_text(block, rot, sign)
    flags = t.dxf.text_generation_flag
    orientation = ref.matrix44()
    base = orientation.transform_direction((1, 0, 0) if local == 0 else (0, 1, 0))
    up = orientation.transform_direction((0, 1, 0) if local == 0 else (-1, 0, 0))
    if flags & 2:
        base = -base
    if flags & 4:
        up = -up
    assert base.x >= -1e-8 and base.y >= -1e-8 and math.isclose(base.cross(up).z, 1)
    assert t.dxf.text == "PIN"


def test_bind_uses_exact_native_endpoints_but_refuses_real_drift(projection):
    doc = ezdxf.new()
    wire = doc.modelspace().add_line(
        (1, 122.17399999999999), (1, 124), dxfattribs={"layer": "WIRE"}
    )
    plan = dict(
        handle=wire.dxf.handle,
        expected=[[1, 122.174, 0], [1, 124, 0]],
        endpoint=dict(start=[1, 121.92, 0]),
    )
    (bound,) = projection.bind_endpoints(doc, [plan])
    assert bound["expected"][0] == list(wire.dxf.start) != plan["expected"][0]
    assert bound["endpoint"] == plan["endpoint"]
    wire.dxf.start = (1, 122.175)
    with pytest.raises(ValueError, match="changed native endpoint"):
        projection.bind_endpoints(doc, [plan])


def test_first_pair_is_in_xml_order_on_first_eligible_net(projection):
    first = (8, ("x2", "1", "1.1"))
    same = (8, ("x1", "2", "1.9"))
    second = (3, ("y1", "7", "7.1"))
    later = (1, ("x2", "5", "5.1"))
    choices = {"Z": [first, later], "B": [first, same, second, later], "A": [first, same]}
    assert projection.first_same_net(choices) == dict([first, second])
    with pytest.raises(ValueError, match="no same-net pair"):
        projection.first_same_net({"A": [first, same], "B": [second]})


def test_projection_skips_rejected_sources_without_renumbering(projection):
    cases = list(projection.boards.P365)
    assert len(cases) == 6
    assert {k: v[0] for k, v in projection.P365_EXAMPLES.items()} == {
        f"p365-{i}": cases[i] for i in (1, 2, 3, 5)
    }


def test_pair_snapshot_cannot_be_substituted(projection, tmp_path, monkeypatch):
    key = "p365-1"
    data = importlib.import_module("test_schematic_joint").sheet().replace(b'="9"', b'="10"')
    devices = {k: {"Package": "K"} for k in "ABC"}
    pads = {(k, "1"): "N" for k in devices}
    monkeypatch.setattr(
        projection.boards,
        "inputs",
        lambda *args: iter([("substitution", data, devices, pads, [])]),
    )
    with pytest.raises(ValueError, match="different input snapshot"):
        projection.replay(tmp_path, key)


def sample():
    data = b"""<eagle><drawing><schematic>
    <libraries><library name="L"><symbols><symbol name="S">
      <pin name="P" x="0" y="0" length="short" visible="off"/>
      <text x="0" y="1" size="1">&gt;VALUE</text>
    </symbol></symbols><devicesets><deviceset name="D">
      <gates><gate name="G" symbol="S"/></gates>
      <devices><device name="" package="K"><connects>
        <connect gate="G" pin="P" pad="1"/>
      </connects></device></devices>
    </deviceset></devicesets></library></libraries>
    <parts>
      <part name="A" library="L" deviceset="D" device="" value="HIDDEN"/>
      <part name="B" library="L" deviceset="D" device="" value="VISIBLE"/>
    </parts><sheets><sheet><instances>
      <instance part="A" gate="G" x="0" y="10" smashed="yes"/>
      <instance part="B" gate="G" x="10" y="10" rot="MR0"/>
    </instances><nets><net name="N"><segment>
      <pinref part="A" gate="G" pin="P"/><pinref part="B" gate="G" pin="P"/>
      <wire x1="0" y1="10" x2="10" y2="10" layer="91"/>
    </segment></net></nets></sheet></sheets></schematic></drawing></eagle>"""
    devices = {
        k: {"Package": "K", "Value": v} for k, v in zip("AB", ("HIDDEN", "VISIBLE"), strict=True)
    }
    return data, devices, {(k, "1"): "N" for k in devices}


def test_point_pin_has_no_invented_lead_and_is_checked_as_a_point(projection, tmp_path):
    raw, devices, pads = sample()
    raw = raw.replace(b'length="short"', b'length="point"')
    target = tmp_path / "pins.dxf"
    handles = projection.cad.project(raw, devices, pads, target)
    doc = ezdxf.readfile(target)
    assert projection.verify_geometry(doc, raw, devices, pads, handles)["pins"] == 2
    block = doc.blocks["SYMBOL_1"]
    assert len(block.query("POINT")) == 1 and not block.query("LINE")
    block.query("POINT").first.dxf.location = (1, 0, 0)
    with pytest.raises(ValueError, match="symbol contour mismatch"):
        projection.verify_geometry(doc, raw, devices, pads, handles)


def test_distinct_natural_contact_snapshots_are_pinned(projection):
    cases = projection.P366_EXAMPLES
    assert len(cases) == len({v[2] for v in cases.values()}) == 3
    assert len({v[0] for v in cases.values()}) == 2
    for name, arms, digest in cases.values():
        assert len(arms) == len({i for i, _ in arms}) == 4
        assert name in projection.crosses.P366 and len(digest) == 64


@pytest.mark.parametrize(
    "change", ["location", "mirror", "pin", "extra", "wire", "ref", "junction"]
)
def test_check_every_device_and_conductor_on_reopen(projection, tmp_path, change):
    inputs = sample()
    src = tmp_path / "example.dxf"
    handles = projection.cad.project(*inputs, src)
    doc = ezdxf.readfile(src)
    assert projection.verify_geometry(doc, *inputs, handles)["pairs"] == 1
    ms = doc.modelspace()
    assert [x.dxf.text for x in ms.query("TEXT")] == ["VISIBLE"]
    ref = ms.query("INSERT").first
    if change == "location":
        ref.dxf.insert = (1, 10)
    if change == "mirror":
        ref.dxf.xscale = -1
    if change == "pin":
        doc.blocks[ref.dxf.name].query("LINE").first.dxf.start = (1, 1)
    if change == "extra":
        ms.add_line((1, 1), (2, 2), dxfattribs={"layer": "WIRE"})
    if change == "wire":
        doc.entitydb[handles[0]].dxf.end = (9, 10)
    if change == "ref":
        ref.get_attrib("REF").dxf.text = "X"
    if change == "junction":
        ms.add_circle((1, 10), 0.4, dxfattribs={"layer": "NET"})
    with pytest.raises(ValueError):
        projection.verify_geometry(doc, *inputs, handles)


@pytest.mark.parametrize(
    "rotation, left", [("R0", False), ("MR0", True), ("R180", True), ("MR180", False)]
)
def test_flag_extends_away_from_wire(projection, rotation, left):
    p = projection.sheet.ET.Element("label", x="12", y="6", size="1.27", rot=rotation, xref="yes")
    ms = ezdxf.new().modelspace()
    projection.cad.net_label(ms, p, "SDA")
    t = ms.query("TEXT").first
    assert (t.dxf.insert.x < 12) == left and t.dxf.insert.y == 6
    assert t.dxf.rotation == 0 and t.dxf.layer == "NET" and t.dxf.text == "SDA"


@pytest.mark.parametrize(
    "change", ["flat", "reverse", "open", "shift_pin", "copy", "hidden", "width", "circle", "fill"]
)
def test_contours_include_arc_sign_closing_edge_and_pin_tip(projection, change):
    symbol = projection.sheet.ET.fromstring("""<symbol>
        <polygon>
          <vertex x="0" y="0" curve="90"/>
          <vertex x="2" y="0"/><vertex x="2" y="2" curve="-30"/>
        </polygon>
        <pin x="5" y="0" length="short" name="A" visible="off" rot="R90"/>
        <circle x="0" y="7" radius="2"/>
        <rectangle x1="5" y1="4" x2="6" y2="5"/>
    </symbol>""")
    variant = projection.sheet.ET.fromstring("<device/>")
    doc = ezdxf.new()
    block = doc.blocks.new("TEST")
    projection.cad.symbol_geometry(block, symbol, variant, "G")
    verify = projection.verify_contours
    assert verify(block, symbol) == 4
    path = block.query("LWPOLYLINE").first
    assert math.isclose(path[0][4], math.sqrt(2) - 1) and math.isclose(
        path[-1][4], math.tan(math.radians(-7.5))
    )
    if change == "flat":
        path[-1] = (2, 2)
    elif change == "reverse":
        path[0] = (0, 0, 0, 0, -path[0][4])
    elif change == "open":
        path.closed = False
    elif change == "shift_pin":
        block.query("LINE").first.dxf.end = (5, 2.5)
    elif change == "copy":
        block.add_entity(path.copy())
    elif change == "hidden":
        path.dxf.invisible = 1
    elif change == "width":
        path.dxf.const_width = 2
    elif change == "circle":
        block.query("CIRCLE").first.dxf.radius = 1.99
    elif change == "fill":
        block.query("SOLID").first.dxf.vtx2 = (5, 6)
    with pytest.raises(ValueError):
        verify(block, symbol)
