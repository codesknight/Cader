"""Offline, corpus-free checks of CAM name placement and printed evidence."""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_centered")


def scheme(api, explicit):
    root = api.sheet.ET.fromstring("""
    <schematic><libraries><library name="L">
    <devicesets><deviceset name="M"><gates><gate name="G" symbol="S"/></gates>
    </deviceset></devicesets>
    <symbols><symbol name="S"><text x="0" y="2" layer="95" size="1.778"
      align="bottom-center">&gt;NAME</text></symbol></symbols></library></libraries>
    <parts/><sheets><sheet><instances/></sheet></sheets></schematic>""")
    add = api.sheet.ET.SubElement
    for i in range(12):
        key = f"K{i}"
        add(root.find("parts"), "part", name=key, library="L", deviceset="M")
        angle = "R90" if i % 2 else "R0"
        inst = add(
            root.find("sheets/sheet/instances"),
            "instance",
            part=key,
            gate="G",
            x=str(i * 10),
            y="4",
            rot=angle,
        )
        if explicit:
            inst.set("smashed", "yes")
            add(
                inst,
                "attribute",
                name="NAME",
                rot=angle,
                size="1.778",
                layer="95",
                align="bottom-center",
                x=str(i * 10 - 2 * (i % 2)),
                y="4" if i % 2 else "6",
            )
    return root


def test_local_and_explicit_positions(api):
    r = api.captions(scheme(api, False), False)
    assert r == api.captions(scheme(api, True), True)
    assert r[:2] == [api.Caption("K0", 0, 6, False), api.Caption("K1", 8, 4, True)]
    for version in (True, False):
        with pytest.raises(ValueError):
            api.captions(scheme(api, version), not version)


@pytest.mark.parametrize(
    ("attr", "value"),
    [
        ("x", "0.01"),
        ("y", "5.9"),
        ("rot", "R90"),
        ("display", "off"),
        ("layer", "96"),
        ("align", "bottom-right"),
        ("size", "1.77"),
        ("name", "VALUE"),
    ],
)
def test_moved_overrides_are_not_new_anchors(api, attr, value):
    root = scheme(api, True)
    root.find(".//attribute").set(attr, value)
    with pytest.raises(ValueError):
        api.captions(root, True)


@pytest.mark.parametrize("landscape", [True, False])
@pytest.mark.parametrize("vertical", [True, False])
def test_published_word_in_two_page_orientations(api, landscape, vertical):
    row = api.Caption("R5", 0, 0, vertical)

    def glyph(x, c):
        k = 0.0234375 if landscape else 0.06
        a, b, d, e = (0, k, -k, 0) if vertical else (k, 0, 0, k)
        tx, ty = (0, x) if vertical else (x, 0)
        if not landscape:
            a, b, d, e, tx, ty = -b, a, -e, d, -ty, tx
        return {
            "matrix": (a, b, d, e, tx, ty),
            "text": c,
            "x0": tx,
            "y0": ty,
            "x1": tx + 3,
            "y1": ty + 3,
            "fontname": "CIDFont+F1" if landscape else "QMAAAA+TahomaStandard",
        }

    chars = [glyph(-3, "R"), glyph(0, "5")]
    used = set()
    api.read_word(row, chars, (0, 0), 3, landscape, used)
    assert used == {0, 1}
    with pytest.raises(ValueError):
        api.read_word(row, chars, (0, 0), 3, landscape, used)
    for bad in [
        chars[:1],
        chars + chars,
        [chars[0], glyph(0.18, "5")],
        [chars[0], glyph(0, "6")],
        [glyph(-2.5, "R"), glyph(0.5, "5")],
        [chars[0], chars[1] | {"fontname": "Arial"}],
    ]:
        with pytest.raises(ValueError):
            api.read_word(row, bad, (0, 0), 3, landscape, set())


@pytest.mark.parametrize("rotation", [0, 90])
@pytest.mark.parametrize("native", [True, False])
def test_justification_and_actual_insertion_are_both_bound(api, rotation, native):
    cad = pytest.importorskip("ezdxf")
    space = cad.new().modelspace()
    name = api.Caption("R1", 30, 40, rotation == 90)
    t = space.add_text(
        "R1",
        dxfattribs={"layer": "REF", "height": 1.778 * 0.82, "width": 0.81, "rotation": rotation},
    )
    t.set_placement((30, 40), align=cad.enums.TextEntityAlignment.CENTER)
    expected = (30, 40, 0)
    if native:
        expected = (30, 40 - 0.7872984, 0) if rotation else (30 - 0.7872984, 40, 0)
    t.dxf.insert = expected
    api.validate(space, [name], native=native)
    for attr, value in [
        ("halign", 0),
        ("valign", 1),
        ("align_point", (30.1, 40, 0)),
        ("insert", (30, 40, 0.01)),
        ("width", 1),
        ("height", 1),
        ("color", 7),
        ("text_generation_flag", 2),
        ("rotation", 180),
        ("text", "R2"),
        ("invisible", 1),
        ("layer", "OTHER"),
        ("oblique", 2),
    ]:
        old = getattr(t.dxf, attr)
        setattr(t.dxf, attr, value)
        with pytest.raises(ValueError):
            api.validate(space, [name], native=native)
        setattr(t.dxf, attr, old)
    space.add_text("R1")
    with pytest.raises(ValueError):
        api.validate(space, [name], native=native)


@pytest.mark.parametrize(
    ("q", "result"),
    [
        (((1, -1), (1, 1)), "cross"),
        (((2, -1), (2, 1)), "touch"),
        (((0, 0), (1, 0)), "touch"),
        (((1, 0), (1, 2)), "touch"),
        (((3, 0), (4, 0)), None),
        (((1, 1), (1, 2)), None),
        (((-1, -1), (1, 2)), None),
        (((0, 0.001), (1, 0.001)), None),
    ],
)
def test_segment_relations_are_symmetric(api, q, result):
    p = ((0, 0), (2, 0))
    assert (
        api._interaction(*p, *q)
        == api._interaction(*q, *p)
        == api._interaction(*p[::-1], *q)
        == result
    )


def test_hidden_or_distorted_strokes_rejected_even_with_correct_annotation(api):
    view = SimpleNamespace(height=842, width=1191)
    label = api.Caption("V", 131.5, 90, False)
    notes = [("V", (590, 418, 601, 430))]
    path = [("m", (593.1, 415)), ("l", (595.5, 421)), ("l", (597.9, 415))]
    line = {
        "linewidth": 0.48,
        "stroke": True,
        "fill": False,
        "dash": None,
        "stroking_color": (0, 0, 0),
        "object_type": "curve",
        "x0": 593.1,
        "x1": 597.9,
        "y0": 421,
        "y1": 427,
        "path": path,
    }

    def check(lines, annotations=notes):
        return api._inspect_print(label, view, lines, annotations, set())

    first = check([line])
    assert first[3] == ()
    other = check([line | {"path": [path[0], ("l", (596, 421)), path[2]]}])
    assert api._stroke_digest({"V": first}) != api._stroke_digest({"V": other})
    for bad in [
        [],
        [line, line],
        [line | {"stroke": False}],
        [line | {"linewidth": 0.25}],
        [line | {"path": path[:-1]}],
        [line | {"dash": [1, 2]}],
    ]:
        with pytest.raises(ValueError):
            check(bad)
    for bad in [[], notes * 2, [("C", notes[0][1])], [("V", (590, 414, 601, 426))]]:
        with pytest.raises(ValueError):
            check([line], bad)


def test_new_cases_bind_previous_inputs_with_separate_titles(api):
    flags = api.flags
    for case in (28, 29):
        key = flags.key_for(case)
        older = flags.key_for(case - 2)
        assert flags.EXAMPLES[key] == flags.EXAMPLES[older] == flags.CENTERED[flags.TITLES[key]]
        assert flags.TITLES[older] not in flags.CENTERED
    assert flags.key_for("028") is None
