"""Edition 35: two translations during generation, no write to the inspected copy."""

import importlib
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def layout(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_switch_layout")


def test_preserve_wiring_trial_with_distinct_copy_identity(layout):
    assert (layout.KEY, layout.TITLE) == ("p396-35", "P3.96")
    assert (layout.switch.KEY, layout.switch.TITLE) == ("p395-34", "P3.95")
    for attr in ("NAME", "INPUTS", "DAMAGE", "replay", "check_plans"):
        assert getattr(layout, attr) is getattr(layout.switch, attr)
    with pytest.raises(ValueError, match="source"):
        layout.check(None, b"<eagle/>", {}, {}, [])


def _source():
    scheme = ET.fromstring("""
    <schematic>
      <libraries><library name="L">
        <devicesets>
          <deviceset name="SW"><gates><gate name="G$1" symbol="S"/></gates>
            <devices><device name="" package="PK">
              <connects><connect gate="G$1" pin="GND" pad="GND"/></connects>
            </device></devices>
          </deviceset>
          <deviceset name="J"><gates><gate name="G$1" symbol="HEADER"/></gates>
            <devices><device name="" package="H"/></devices>
          </deviceset>
        </devicesets>
        <symbols>
          <symbol name="S"><pin name="GND" x="-12.7" y="-2.54"/></symbol>
          <symbol name="HEADER">
            <text x="-5.08" y="13.462" layer="95" size="1.778">&gt;NAME</text>
          </symbol>
        </symbols>
      </library></libraries>
      <parts>
        <part name="S1" deviceset="SW" library="L" device=""/>
        <part name="JP1" deviceset="J" library="L" device=""/>
      </parts>
      <sheets><sheet><instances>
        <instance part="S1" x="86.36" y="99.06" gate="G$1"/>
        <instance part="JP1" x="170.18" y="101.6" gate="G$1" rot="R180"/>
      </instances></sheet></sheets>
    </schematic>
    """)
    return (
        scheme,
        scheme.find("sheets/sheet"),
        {"S1": {"Package": "PK"}, "JP1": {"Package": "H"}},
        {("S1", "GND"): "GND"},
    )


@pytest.mark.parametrize(
    "change", ["wrong_name", "pad", "extra_pad", "pin", "net", "layer", "size", "anchor", "missing"]
)
def test_ground_pad_and_name_must_match_the_xml_and_board(layout, change):
    scheme, page, devices, pads = _source()
    layout._source(scheme, page, devices, pads)
    attr = scheme.find(".//symbol/text")
    if change == "wrong_name":
        attr.text = ">VALUE"
    elif change == "pad":
        scheme.find(".//connect").set("pad", "2")
    elif change == "extra_pad":
        scheme.find(".//connect").set("pad", "GND 2")
    elif change == "pin":
        scheme.find(".//pin").set("y", "-2.53")
    elif change == "net":
        pads["S1", "GND"] = "VCC"
    elif change == "layer":
        attr.set("layer", "96")
    elif change == "size":
        attr.set("size", "1.777")
    elif change == "anchor":
        attr.set("y", "13.426")
    else:
        pads.clear()
    with pytest.raises(ValueError):
        layout._source(scheme, page, devices, pads)


def test_do_not_mutate_a_shared_dxf_namespace(layout, monkeypatch):
    fields = [SimpleNamespace(dxf=SimpleNamespace(handle=n)) for n in range(3)]
    doc = SimpleNamespace(entitydb=dict(enumerate(fields)))
    for fn in (
        lambda d: d,
        lambda d: SimpleNamespace(
            entitydb={k: SimpleNamespace(dxf=t.dxf) for k, t in d.entitydb.items()}
        ),
    ):
        monkeypatch.setattr(layout, "deepcopy", fn)
        with pytest.raises(ValueError, match="shared"):
            layout._legacy(doc, fields)
        assert not any(hasattr(t.dxf, "insert") or hasattr(t.dxf, "text") for t in fields)


def _letter(space, text, pos, height, layer="REF"):
    return space.add_text(
        text, dxfattribs={"height": height, "width": 0.81, "layer": layer, "insert": pos}
    )


@pytest.fixture
def sample():
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new("R2018")
    space = doc.modelspace()
    page = ET.fromstring("<sheet><instances/><nets/></sheet>")
    for i in range(1, 10):
        if i == 3:
            part, x, y, angle = "S1", 86.36, 99.06, 0
        elif i == 9:
            part, x, y, angle = "JP1", 170.18, 101.6, 180
        else:
            part, x, y, angle = f"Z{i}", 0, 0, 0
        ET.SubElement(
            page.find("instances"),
            "instance",
            part=part,
            gate="G$1",
            x=str(x),
            y=str(y),
            rot=f"R{angle}",
        )
        block = doc.blocks.new(f"SYMBOL_{i}")
        ref = space.add_blockref(
            block.name, (x, y), dxfattribs={"layer": "DEVICE", "rotation": angle}
        )
        ref.add_attrib("REF", part, (x, y), dxfattribs={"layer": "REF", "height": 1, "flags": 1})
    for i, word in enumerate(["UP", "DOWN", "LEFT", "RIGHT", "CENTER"]):
        net = ET.SubElement(page.find("nets"), "net", name=word)
        for j in range(2):
            segment = ET.SubElement(net, "segment")
            right = not j and i > 1
            x, y = j * 24, i * 4
            ET.SubElement(segment, "wire", x1=str(x), x2=str(x + 12), y1=str(y), y2=str(y))
            ET.SubElement(
                segment,
                "label",
                size="1.778",
                layer="95",
                rot="MR0" if right else "R0",
                x=str(x + 12 if right else x),
                y=str(y),
            )
    for word in ["GND", "VCC"]:
        ET.SubElement(page.find("nets"), "net", name=word)
    owner = doc.blocks["SYMBOL_3"]
    owner.add_line((-10.16, -5.08), (-10.16, 5.08))
    owner.add_line((-12.7, -2.54), (-10.16, -2.54))
    doc.blocks["SYMBOL_9"].add_line((1.27, 12.7), (-5.08, 12.7))
    name = _letter(space, "JP1", (172.0670676, 88.138), 1.45796)
    title = _letter(space, "P3.96", (162.814, 17.78), 2.249424)
    control = _letter(owner, "GND", (-9.46, -2.54), 0.943, "PINS")
    pad = _letter(owner, "GND", (-11.43, -2.19), 0.7626, "PINS")
    return SimpleNamespace(
        doc=doc, page=page, space=space, pad=pad, control=control, name=name, title=title
    )


def test_draw_at_most_once_and_undo_only_in_a_detached_view(layout, sample):
    case = sample
    layout.draw(case.space, case.page)
    items = layout._targets(case.space, case.page, moved=True)
    assert items == (case.pad, case.name, case.title)
    assert tuple(case.pad.dxf.insert) == (-12.192, -2.063, 0)
    assert tuple(case.name.dxf.insert) == (172.0670676, 86.995, 0)
    assert tuple(case.control.dxf.insert) == (-9.46, -2.54, 0)
    assert len(case.space.query('TEXT[layer=="NET"]')) == 10
    expected = {"ground_pad_clearance_um": 230, "connector_name_clearance_um": 267}
    assert layout._clearance(case.space, case.pad, case.name) == expected
    with pytest.raises(ValueError):
        layout.draw(case.space, case.page)
    with pytest.raises(ValueError):
        layout._targets(case.space, case.page, moved=False)
    from ezdxf.lldxf.tagwriter import TagCollector

    def snapshot():
        return {
            e.dxf.handle: tuple(TagCollector.dxftags(e)) for block in case.doc.blocks for e in block
        }

    original = snapshot()
    view = layout._legacy(case.doc, items)
    assert tuple(view.entitydb[case.pad.dxf.handle].dxf.insert) == (-11.43, -2.19, 0)
    assert tuple(view.entitydb[case.name.dxf.handle].dxf.insert) == (172.0670676, 88.138, 0)
    assert view.entitydb[case.title.dxf.handle].dxf.text == "P3.95"
    assert snapshot() == original
    assert case.title.dxf.text == "P3.96"


@pytest.mark.parametrize(
    "change",
    [
        "foreign",
        "moved",
        "nested",
        "duplicate",
        "paper",
        "rotation",
        "xml",
        "ground_gate",
        "drawn",
        "repeat_pad",
        "extra_title",
    ],
)
def test_wrong_template_or_ambiguous_owner_never_draws_new_labels(layout, sample, change):
    s = sample
    if change == "foreign":
        s.title.dxf.text = "P3.95"
    elif change == "moved":
        s.pad.dxf.insert = (-12.192, -2.063)
    elif change == "nested":
        s.doc.blocks["SYMBOL_9"].add_blockref("SYMBOL_3", (0, 0))
    elif change == "duplicate":
        s.space.add_blockref("SYMBOL_3", (0, 0))
    elif change == "paper":
        s.doc.layout().add_blockref("symbol_3", (0, 0))
    elif change == "rotation":
        s.space.query("INSERT")[-1].dxf.rotation = 0
    elif change == "xml":
        s.page.find("instances/instance[@part='JP1']").set("rot", "MR180")
    elif change == "ground_gate":
        s.page.find("instances/instance[@part='S1']").set("gate", "G$2")
    elif change == "drawn":
        s.space.add_line((1, 1), (2, 2), dxfattribs={"layer": "WIRE"})
    elif change == "repeat_pad":
        _letter(s.doc.blocks["SYMBOL_3"], "GND", (-11.43, -2.19), 0.7626, "PINS")
    elif change == "extra_title":
        _letter(s.space, "P3.96", (36, 7), 2.249424)
    with pytest.raises(ValueError):
        layout.draw(s.space, s.page)
    assert not s.space.query('TEXT[layer=="NET"]')


@pytest.mark.parametrize(
    "which,key,value",
    [
        ("title", "text", "P3.95"),
        ("title", "insert", (162.8, 17.78)),
        ("control", "insert", (-10.222, -2.413)),
        ("pad", "insert", (-12.192, -2.19)),
        ("pad", "insert", (-12.192, -1.936)),
        ("pad", "insert", (-12.192, -2.063, 0.01)),
        ("pad", "text", "GND@2"),
        ("pad", "color", 3),
        ("pad", "layer", "REF"),
        ("pad", "width", 0.82),
        ("pad", "height", 0.761),
        ("pad", "halign", 2),
        ("pad", "text_generation_flag", 2),
        ("pad", "invisible", 1),
        ("name", "insert", (172.0670676, 89.281)),
        ("name", "insert", (172.0670676, 88.138)),
        ("name", "insert", (172.0170676, 86.995)),
        ("name", "extrusion", (0, 0, -1)),
        ("name", "align_point", (172.0670676, 86.995)),
        ("name", "rotation", 180),
        ("name", "oblique", 2),
    ],
)
def test_reject_alternative_placements_even_without_crossings(layout, sample, which, key, value):
    layout.draw(sample.space, sample.page)
    getattr(sample, which).dxf.set(key, value)
    with pytest.raises(ValueError):
        layout._targets(sample.space, sample.page, moved=True)


@pytest.mark.parametrize("change", ["old_x", "old_y", "JP1", "wire", "symbol", "type"])
def test_cap_box_gap_includes_visible_pen_width_and_neighbours(layout, sample, change):
    s = sample
    layout.draw(s.space, s.page)
    if change == "old_x":
        s.pad.dxf.insert = (-11.43, -2.063)
    elif change == "old_y":
        s.pad.dxf.insert = (-12.192, -2.19)
    elif change == "JP1":
        s.name.dxf.insert = (172.0670676, 87.122)
    elif change == "wire":
        s.space.add_line((74, 97.9), (75, 97.9), dxfattribs={"layer": "WIRE"})
    elif change == "symbol":
        s.doc.blocks["SYMBOL_3"].add_line((-11, -2.1), (-11, 0))
    else:
        _letter(s.space, "obstacle", (173, 87), 1.2)
    with pytest.raises(ValueError, match="clearance"):
        layout._clearance(s.space, s.pad, s.name)
