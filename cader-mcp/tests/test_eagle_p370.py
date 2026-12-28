"""Synthetic supply reviews. No EAGLE corpus, AutoCAD or external services."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_p370")


@pytest.fixture
def projection(api):
    pytest.importorskip("ezdxf")
    return importlib.import_module("eagle_projection")


def sample():
    points = {
        "A": (5, 0),
        "B": (0, -5),
        "C": (-5, 0),
        "S": (0, 5),
        "W": (20, 0),
        "T": (20, 5),
        "D": (-3, 2),
        "E": (3, 2),
        "F": (-3, 3),
        "G": (3, 3),
    }
    pins = {k: "PWR" if k in "ST" else "P" for k in points}
    parts = "".join(
        f'<part name="{k}" library="L" deviceset="{pin}" device=""/>' for k, pin in pins.items()
    )
    instances = "".join(
        f'<instance part="{k}" gate="G" x="{x}" y="{y}"/>' for k, (x, y) in points.items()
    )

    def segment(keys):
        refs = "".join(f'<pinref part="{k}" gate="G" pin="{pins[k]}"/>' for k in keys)
        if len(keys) == 4:
            refs += '<junction x="0" y="0"/>'
            edges = [(points[k], (0, 0)) for k in keys]
        else:
            edges = [(points[keys[0]], points[keys[1]])]
        wires = "".join(
            f'\n<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" layer="91"/>' for (x, y), (u, v) in edges
        )
        return f"<segment>{refs}{wires}\n</segment>"

    packages = '<packages><package name="K"><pad name="1"/></package></packages>'
    source = f"""<eagle><drawing><schematic>
<libraries><library name="L">{packages}<symbols>
<symbol name="P"><pin name="P" x="0" y="0" length="short" visible="off"/>
<rectangle x1="1" y1="2" x2="7" y2="4" layer="94" rot="R90"/></symbol>
<symbol name="V"><pin name="PWR" x="0" y="0" length="point" direction="sup"/></symbol>
</symbols><devicesets>
<deviceset name="P"><gates><gate name="G" symbol="P"/></gates>
<devices><device name="" package="K"><connects>
<connect gate="G" pin="P" pad="1"/></connects></device></devices></deviceset>
<deviceset name="PWR"><gates><gate name="G" symbol="V"/></gates>
<devices><device name=""/></devices></deviceset></devicesets></library></libraries>
<parts>{parts}</parts><sheets><sheet><instances>{instances}</instances>
<nets><net name="PWR">{segment("ABCS")}{segment("WT")}</net>
<net name="X">{segment("DE")}</net><net name="Y">{segment("FG")}</net>
</nets></sheet></sheets></schematic></drawing></eagle>""".encode()
    elements = "".join(
        f'<element name="{k}" package="K" library="L" value=""/>' for k in "ABCDEFGW"
    )
    signals = ""
    for net, devices in (("PWR", "ABCW"), ("X", "DE"), ("Y", "FG")):
        refs = "".join(f'<contactref element="{k}" pad="1"/>' for k in devices)
        signals += f'<signal name="{net}">{refs}</signal>'
    board = f"""<eagle><drawing><board><libraries><library name="L">{packages}</library>
</libraries><elements>{elements}</elements><signals>{signals}</signals></board></drawing></eagle>"""
    return source, board.encode()


@pytest.fixture
def registered(api, tmp_path, monkeypatch):
    source, board = sample()
    folder = tmp_path / "campaign/holdout/public"
    folder.mkdir(parents=True)
    (folder / "test.sch").write_bytes(source)
    (folder / "test.brd").write_bytes(board)
    sha = api.sheet.sha
    monkeypatch.setitem(api.P369, "test", (sha(source), sha(board)))
    inverse = {
        i: (field, tip, "0")
        for i, (field, tip) in enumerate(
            [("x2", "0.4"), ("y2", "-0.4"), ("x2", "-0.4"), ("y2", "0.4")]
        )
    }
    bad = api.sheet.patch(source, {i: (k, b, a) for i, (k, a, b) in inverse.items()})
    monkeypatch.setitem(api.P370_EXAMPLES, "p370-11", ("test", sha(bad), inverse))
    return folder


def test_frozen_family_and_edit_identity(api):
    assert set(api.P370_EXAMPLES) == {"p370-11", "p370-12"}
    for case, first in (("p370-11", 77), ("p370-12", 79)):
        name, digest, changes = api.P370_EXAMPLES[case]
        assert name in api.P369 and name.startswith("SilentStepStick/")
        assert len(bytes.fromhex(digest)) == 32
        assert list(changes) == list(range(first, first + 4))
        assert [k for k, _, _ in changes.values()] == ["y2", "x1", "x1", "y1"]


def test_simulation_remains_separate_from_the_default_solver(api, registered, monkeypatch):
    key = "p370-11"
    bad, fixed, dev, pads, edits, before, after = api.replay(registered, key)
    assert fixed == sample()[0] and len(edits) == 4
    assert len(before["missing"]) == 6 and not after["missing"]
    with pytest.raises(ValueError, match="unverified four-arm contact"):
        api.sheet.repair(bad, dev, pads, api.review.LIMIT)
    with monkeypatch.context() as patch:
        patch.setattr(api.review, "simulate", lambda *_: (fixed, {}, {"contacts": 2}))
        with pytest.raises(ValueError, match="supply recovery"):
            api.replay(registered, key)
    with monkeypatch.context() as patch:
        patch.setitem(api.P370_EXAMPLES, key, ("test", "0" * 64, edits))
        with pytest.raises(ValueError, match="supply damage"):
            api.replay(registered, key)
    board = registered / "test.brd"
    board.write_bytes(board.read_bytes() + b" ")
    with pytest.raises(ValueError, match="unfrozen input"):
        api.replay(registered, key)


def test_bound_projection_requires_the_same_handles_axis_and_inverse(api, projection, registered):
    pytest.importorskip("pdfplumber")
    pytest.importorskip("numpy")
    acceptance = importlib.import_module("eagle_acceptance")
    root = registered.parent
    folder = root / "new/11"
    projection.run(registered, "p370-11", folder)
    assert acceptance._runs(folder) == root.parents[1]
    *_, handles, plans = acceptance._reference(root, folder)
    assert len(handles) == 7 and len(plans) == 4
    with pytest.raises(ValueError, match="supply lead"):
        api.check_plans("p370-11", handles, plans[::-1])
    with pytest.raises(ValueError, match="four supply leads"):
        api.check_plans("p370-11", handles, plans[:3] + [plans[0]])
    plans[0]["endpoint"]["end"][1] = 1
    with pytest.raises(ValueError, match="different target"):
        api.check_plans("p370-11", handles, plans)
    (folder / "summary.json").write_text(json.dumps({}))
    with pytest.raises(ValueError, match="projection metadata"):
        acceptance._reference(root, folder)
    with pytest.raises(ValueError, match="supply metadata"):
        projection.run(registered, "p370-11", folder, bind=root)


def displayed(projection, tmp_path):
    data, devices, pads = importlib.import_module("test_eagle_projection").sample()
    rectangle = b'<rectangle x1="1" y1="2" x2="7" y2="4" layer="94" rot="R90"/>'
    label = b'<label x="10" y="10" size="1" rot="R90" xref="yes"/>'
    data = data.replace(b"</symbol>", rectangle + b"</symbol>")
    data = data.replace(b"</segment>", label + b"</segment>")
    path = tmp_path / "control.dxf"
    handles = projection.cad.project(data, devices, pads, path, supply_review=True)
    doc = projection.ezdxf.readfile(path)
    return doc, data, devices, pads, handles


def test_own_center_quarter_turn_and_vertical_flag_are_opt_in(projection, tmp_path):
    args = displayed(projection, tmp_path)
    doc, *_ = args
    assert projection.verify_geometry(*args, supply_review=True)["contours"] == 4
    fill = doc.blocks["SYMBOL_1"].query("SOLID").first.dxf
    assert (fill.vtx0, fill.vtx1, fill.vtx2, fill.vtx3) == (
        (5, 0, 0),
        (5, 6, 0),
        (3, 0, 0),
        (3, 6, 0),
    )
    label = doc.modelspace().query('TEXT[layer=="NET"]').first.dxf
    assert label.rotation == 90 and label.insert == (10, 10.5, 0)
    with pytest.raises(ValueError, match="unsupported rotated fill"):
        projection.verify_geometry(*args)


@pytest.mark.parametrize(
    "change",
    [
        "perimeter",
        "vertex",
        "orientation",
        "location",
        "content",
        "height",
        "mirror",
        "align",
        "label_hidden",
        "fill_hidden",
        "layer_hidden",
        "layer_frozen",
        "no_plot",
        "device_hidden",
        "extrusion",
        "transparency",
        "fill_layer",
        "base",
        "style",
    ],
)
def test_rotation_and_visibility_are_checked_independently(projection, tmp_path, change):
    args = displayed(projection, tmp_path)
    doc = args[0]
    block = doc.blocks["SYMBOL_1"]
    fill = block.query("SOLID").first.dxf
    label = doc.modelspace().query('TEXT[layer=="NET"]').first.dxf
    if change == "perimeter":
        fill.vtx2, fill.vtx3 = fill.vtx3, fill.vtx2
    elif change == "vertex":
        fill.vtx1 = (5, 5, 0)
    elif change == "orientation":
        label.rotation = 0
    elif change == "location":
        label.insert = (10.5, 10, 0)
    elif change == "content":
        label.text = "Y"
    elif change == "height":
        label.height *= 2
    elif change == "mirror":
        label.text_generation_flag = 2
    elif change == "align":
        label.halign, label.align_point = 2, (99, 99, 0)
    elif change == "label_hidden":
        label.invisible = 1
    elif change == "fill_hidden":
        fill.invisible = 1
    elif change == "layer_hidden":
        doc.layers.get("NET").off()
    elif change == "layer_frozen":
        doc.layers.get("0").freeze()
    elif change == "no_plot":
        doc.layers.get("DEVICE").dxf.plot = 0
    elif change == "device_hidden":
        doc.modelspace().query("INSERT").first.dxf.invisible = 1
    elif change == "extrusion":
        label.extrusion = (0, 0, -1)
    elif change == "transparency":
        doc.layers.get("NET").transparency = 0.5
    elif change == "fill_layer":
        fill.layer = "DEFPOINTS"
    elif change == "base":
        block.block.dxf.base_point = (1, 1, 0)
    elif change == "style":
        doc.styles.get("Standard").dxf.oblique = 15
    with pytest.raises(ValueError):
        projection.verify_geometry(*args, supply_review=True)
