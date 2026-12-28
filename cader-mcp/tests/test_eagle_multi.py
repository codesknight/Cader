"""Synthetic P3.67 schematic and projection checks without CAD or external files."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_multi")


NAME = '<attribute name="NAME" x="10" y="12" size="1" layer="95" font="vector" rot="R270"/>'


def sample():
    points = {"A": (-10, 0), "B": (0, -10), "C": (10, 10), "D": (20, -10), "E": (30, 0)}
    parts = "".join(f'<part name="{k}" library="L" deviceset="D" device=""/>' for k in points)
    placements = "".join(
        f'<instance part="{k}" gate="G" x="{x}" y="{y}" smashed="yes">'
        f"{NAME * 2 if k == 'A' else ''}</instance>"
        for k, (x, y) in points.items()
    )
    pinrefs = "".join(f'<pinref part="{k}" gate="G" pin="P"/>' for k in points)
    source = f"""<eagle><drawing><schematic>
<libraries><library name="L"><symbols><symbol name="S">
<pin name="P" x="0" y="0" length="short" visible="off"/>
<text x="0" y="1" size="1">&gt;NAME</text></symbol></symbols>
<devicesets><deviceset name="D"><gates><gate name="G" symbol="S"/></gates>
<devices><device name="" package="K"><connects>
<connect gate="G" pin="P" pad="1"/></connects></device></devices></deviceset></devicesets>
</library></libraries><parts>{parts}</parts>
<sheets><sheet><instances>{placements}</instances><nets><net name="N"><segment>
{pinrefs}<junction x="0" y="0"/><junction x="10" y="0"/><junction x="20" y="0"/>
<wire x1="-10" y1="0" x2="0" y2="0" layer="91"/>
<wire x1="0" y1="-10" x2="0" y2="0" layer="91"/>
<wire x1="0" y1="0" x2="10" y2="0" layer="91"/>
<wire x1="10" y1="10" x2="10" y2="0" layer="91"/>
<wire x1="10" y1="0" x2="20" y2="0" layer="91"/>
<wire x1="20" y1="-10" x2="20" y2="0" layer="91"/>
<wire x1="30" y1="0" x2="20" y2="0" layer="91"/>
</segment></net></nets></sheet></sheets></schematic></drawing></eagle>""".encode()
    elements = "".join(f'<element name="{k}" library="L" package="K" value=""/>' for k in points)
    pads = "".join(f'<contactref element="{k}" pad="1"/>' for k in points)
    board = f"""<eagle><drawing><board>
<libraries><library name="L"><packages><package name="K"><pad name="1"/></package>
</packages></library></libraries><elements>{elements}</elements>
<signals><signal name="N">{pads}</signal></signals></board></drawing></eagle>""".encode()
    return source, board


def register(api, root):
    source, board = sample()
    folder = root / "public"
    folder.mkdir()
    (folder / "pair.sch").write_bytes(source)
    (folder / "pair.brd").write_bytes(board)
    return {"pair": (api.sheet.sha(source), api.sheet.sha(board))}


def test_pair_and_single_trials_retain_both_marks_and_all_six_edits(api, tmp_path, monkeypatch):
    cases = register(api, tmp_path)
    source, board = sample()
    output = tmp_path / "results"
    original = api.boards._inventory

    def observed(*args):
        assert "pair" in json.loads((output / "predictions.json").read_bytes())["predicted"]
        return original(*args)

    monkeypatch.setattr(api.boards, "_inventory", observed)
    rows, results = api.measure(tmp_path / "public", cases, output)
    assert rows["pair"]["status"] == "checked"
    trials = results["pair"]["trials"]
    assert [len(t["edit"]) for t in trials] == [3, 3, 3, 6]
    assert all(t["status"] == "recovered" for t in trials)
    dual = trials[-1]
    assert dual["missing"] == dual["expected"] == 10
    assert set(dual["edit"]) == {0, 1, 2, 4, 5, 6}
    monkeypatch.setattr(api, "P367", cases)
    monkeypatch.setattr(api, "P367_EXAMPLES", {"p367-1": ("pair", dual["digest"])})
    bad, fixed, _, _, edits, before, after = api.replay(tmp_path / "public", "p367-1")
    assert fixed == source and len(edits) == 6 and api.sheet.sha(bad) == dual["digest"]
    assert before["faults"][0]["detached_marks"] == 2 and not after["faults"]
    with pytest.raises(FileExistsError):
        api.measure(tmp_path / "public", cases, output)
    monkeypatch.setitem(api.P367_EXAMPLES, "p367-1", ("pair", "0" * 64))
    with pytest.raises(ValueError, match="different double-tee snapshot"):
        api.replay(tmp_path / "public", "p367-1")
    (tmp_path / "public/pair.brd").write_bytes(board + b" ")
    with pytest.raises(ValueError, match="unfrozen input"):
        api.measure(tmp_path / "public", cases, tmp_path / "bad")


def test_wrong_solution_is_a_fatal_error_and_refusal_is_counted(api, monkeypatch):
    source, _ = sample()
    devices, pads = api.boards.predict(source)
    contacts = list(api.fixtures(api.sheet.inspect_sheet(source, devices, pads)))
    dual = list(api.groups(contacts))[-1]
    options = api._shortfalls(source, devices, pads)

    def run():
        return api.probe(source, devices, pads, dual, options)

    assert api.probe(source, devices, pads, dual, {})["status"] == "unsupported"
    with pytest.raises(ValueError, match="repeated incident wire"):
        api.probe(source, devices, pads, contacts[:2], options)

    def refusal(*args):
        raise ValueError("test refusal")

    monkeypatch.setattr(api.sheet, "repair", refusal)
    assert run()["reason"] == "test refusal"
    monkeypatch.setattr(api.sheet, "repair", lambda *args: (source, {}, None, None))
    with pytest.raises(AssertionError, match="incorrect recovery"):
        run()


def test_eligibility_order_cap_and_full_input_hashes(api):
    assert len(api.P367) == 11
    assert len({h for pair in api.P367.values() for h in pair}) == 22
    assert [v[0] for v in api.P367_EXAMPLES.values()] == [list(api.P367)[k] for k in (0, 3)]
    contacts = [{"segment": 0, "arms": [(i, 0)]} for i in range(5)]
    contacts.append({"segment": 1, "arms": [(7, 0)]})
    assert list(api.groups(contacts))[6:] == [[contacts[0], other] for other in contacts[1:5]]


@pytest.mark.parametrize(
    "change",
    [
        "location",
        "font",
        "layer",
        "display",
        "value",
        "rot",
        "child",
        "nested_text",
        "tail",
        "third",
        "other",
        "hidden",
        "unsmashed",
        "no_placeholder",
        "ambiguous_placeholder",
        "nonfinite",
    ],
)
def test_display_only_exception_rejects_uncertain_duplicates(api, change):
    pytest.importorskip("ezdxf")
    cad = importlib.import_module("walrus_cad")
    inst = api.sheet.ET.fromstring(f'<instance smashed="yes">{NAME * 2}</instance>')
    symbol = api.sheet.ET.fromstring("<symbol><text>&gt;NAME</text></symbol>")
    a, b = inst.findall("attribute")
    if change == "child":
        api.sheet.ET.SubElement(b, "extra")
    elif change == "nested_text":
        b.text = "A"
    elif change == "tail":
        b.tail = "ambiguous text"
    elif change == "third":
        inst.append(api.sheet.ET.fromstring(NAME))
    elif change in {"other", "hidden", "nonfinite"}:
        k, v = {
            "other": ("name", "VALUE"),
            "hidden": ("display", "off"),
            "nonfinite": ("x", "nan"),
        }[change]
        for item in (a, b):
            item.set(k, v)
    elif change == "unsmashed":
        inst.set("smashed", "no")
    elif change == "no_placeholder":
        symbol.clear()
    elif change == "ambiguous_placeholder":
        symbol.append(api.sheet.ET.fromstring("<text>&gt;NAME</text>"))
    else:
        b.set("x" if change == "location" else change, "altered")
    with pytest.raises(ValueError):
        cad.display_overrides(inst, symbol)


def test_bound_dxf_requires_one_name_and_six_distinct_handles(api, tmp_path, monkeypatch):
    ezdxf = pytest.importorskip("ezdxf")
    pytest.importorskip("pdfplumber")
    pytest.importorskip("pypdfium2")
    acceptance = importlib.import_module("eagle_acceptance")
    projection = acceptance.eagle_projection
    root = tmp_path / "campaign" / "holdout"
    root.mkdir(parents=True)
    folder = root / "new" / "1"
    cases = register(api, root)
    _, results = api.measure(root / "public", cases, root / "audit")
    digest = results["pair"]["trials"][-1]["digest"]
    monkeypatch.setattr(api, "P367", cases)
    monkeypatch.setattr(api, "P367_EXAMPLES", {"p367-1": ("pair", digest)})
    projection.run(root / "public", "p367-1", folder)
    clean, bad, devices, pads, handles, plans = acceptance._reference(root, folder, p367=True)
    assert clean == sample()[0] and len({p["handle"] for p in plans}) == 6
    assert acceptance._runs(folder, p367=True) == tmp_path
    with pytest.raises(ValueError, match="case not in pinned"):
        acceptance.assess(root, 3, p367=True)
    doc = ezdxf.readfile(folder / "before.dxf")
    ms = doc.modelspace()
    (name,) = ms.query('TEXT[layer=="REF"]')
    assert name.dxf.text == "A"
    name.dxf.insert = (0, 0)
    with pytest.raises(ValueError, match="repeated instance name mismatch"):
        projection.verify_geometry(doc, bad, devices, pads, handles)
    ms.add_entity(name.copy())
    with pytest.raises(ValueError, match="expected one visible instance name"):
        projection.verify_geometry(doc, bad, devices, pads, handles)
    monkeypatch.setattr(projection.cad, "plans_for", lambda *_: [plans[0]] * 6)
    with pytest.raises(ValueError, match="six independent leads"):
        acceptance._reference(root, folder, p367=True)
    for file in ("summary.json", "wire-order.json"):
        (folder / file).unlink()
    with pytest.raises(ValueError, match="incomplete projection metadata"):
        acceptance._reference(root, folder, p367=True)


@pytest.mark.parametrize(
    "change",
    [
        "off",
        "frozen",
        "nonprinting",
        "right_aligned",
        "vertical_alignment",
        "extrusion",
        "oblique",
        "height",
        "mirror",
        "hidden",
        "transparent",
        "style_font",
        "style_mirror",
        "style_slant",
        "style_width",
    ],
)
def test_repeated_name_must_remain_visible_and_left_aligned(api, tmp_path, change):
    ezdxf = pytest.importorskip("ezdxf")
    projection = importlib.import_module("eagle_projection")
    source, _ = sample()
    devices, pads = api.boards.predict(source)
    path = tmp_path / "name.dxf"
    handles = projection.cad.project(source, devices, pads, path)
    doc = ezdxf.readfile(path)
    projection.verify_geometry(doc, source, devices, pads, handles)
    layer = doc.layers.get("REF")
    (label,) = doc.modelspace().query('TEXT[layer=="REF"]')
    text = label.dxf
    style = doc.styles.get(text.style).dxf
    if change == "off":
        layer.off()
    elif change == "frozen":
        layer.freeze()
    elif change == "nonprinting":
        layer.dxf.plot = 0
    elif change in ("right_aligned", "vertical_alignment"):
        if change == "right_aligned":
            text.halign = 2
        else:
            text.valign = 3
        text.align_point = (999, 999, 0)
    elif change == "extrusion":
        text.extrusion = (0, 0, -1)
    elif change == "oblique":
        text.oblique = 12
    elif change == "height":
        text.height *= 2
    elif change == "mirror":
        text.text_generation_flag = 2
    elif change == "hidden":
        text.invisible = 1
    elif change == "transparent":
        label.transparency = 1
    elif change == "style_font":
        style.font = "changed.shx"
    elif change == "style_mirror":
        style.generation_flags = 4
    elif change == "style_slant":
        style.oblique = 18
    elif change == "style_width":
        style.width = 2
    with pytest.raises(ValueError, match="instance name"):
        projection.verify_geometry(doc, source, devices, pads, handles)
