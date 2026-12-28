"""Synthetic checks for ungrouped line and positioned text recovery."""

import importlib
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_offset_labels")


def sample(api):
    levels = [D("0"), D("2.54"), D("6.35")]
    wires = [((0, y), (D("6.35"), y)) for y in levels]
    labels = [api.Caption((D("7.62"), y - D("1.27")), False, "DATA") for y in levels]
    points = {(str(i), "G", "P"): (0, y) for i, y in enumerate(levels)}
    points["3", "G", "P"] = (0, levels[-1])
    physical = dict.fromkeys(points, ("1",))
    return labels, wires, points, physical


def test_three_way_signal_survives_wire_permutation_reversal_and_a_nearest_tie(api):
    labels, wires, points, physical = sample(api)
    answer = api.recover(labels, wires, points, physical)
    local, pads, stats = answer
    assert len(local) == 3 and pads == {(str(i), "1"): "DATA" for i in range(4)}
    assert stats == {
        "coincident_pins": 1,
        "label_pairs": 6,
        "nearest_ties": 1,
        "traced_wires": 3,
        "remote_pairs": 5,
    }
    assert api.recover(labels[::-1], [(b, a) for a, b in wires[::-1]], points, physical) == answer
    labels[1] = replace(labels[1], name="OTHER")
    after = api.recover(labels, wires, points, physical)
    assert after[0] == local and after[1] != pads and after[2]["remote_pairs"] == 2


@pytest.mark.parametrize(
    "problem",
    [
        "branch",
        "cross",
        "shared_tip",
        "duplicate",
        "near",
        "vertical",
        "zero",
        "missing",
        "loop",
        "no_pad",
        "no_pin",
        "intruding_pin",
        "wrong_side",
        "shift",
    ],
)
def test_fail_closed_on_ambiguous_or_missing_lead_evidence(api, problem):
    labels, wires, points, physical = sample(api)
    tip = wires[0][1]
    if problem == "branch":
        wires.append(((2, 0), (2, -4)))
    elif problem == "cross":
        wires.append(((0, -1), (0, 1)))
    elif problem == "shared_tip":
        wires.append((tip, (8, 0)))
    elif problem == "duplicate":
        labels.append(labels[0])
    elif problem == "near":
        wires.append(((6, -1), (8, -1)))
    elif problem == "vertical":
        wires[0] = ((D("6.35"), -2), tip)
    elif problem == "zero":
        wires.append((tip, tip))
    elif problem == "missing":
        wires.pop()
    elif problem == "loop":
        wires.extend(
            [((0, 0), (-1, 0)), ((-1, 0), (-1, -5)), ((-1, -5), (0, -5)), ((0, -5), (0, 0))]
        )
    elif problem == "no_pad":
        physical.clear()
    elif problem == "no_pin":
        del points["0", "G", "P"]
    elif problem == "intruding_pin":
        points["4", "G", "P"] = (4, 0)
    elif problem == "wrong_side":
        labels[0] = replace(labels[0], left=True)
    elif problem == "shift":
        labels[0] = replace(labels[0], position=(D("7.621"), D("-1.27")))
    with pytest.raises(ValueError):
        api.recover(labels, wires, points, physical)


def glyph(token, start, end, baseline):
    return {
        "text": token,
        "y0": start,
        "y1": end,
        "matrix": (0, 0.06, -0.06, 0, baseline, 0),
        "fontname": "TEST+ArialStandard",
    }


def test_read_each_label_in_its_own_direction_before_using_the_key(api):
    letters = [glyph("I", 17.2905, 19, 30), glyph("W", 10, 17, 30), glyph("0", 10, 14, 35)]
    assert api._read_word(letters, (10, -30), False, 5) == ("WI", {0, 1})
    assert api._read_word(letters, (19, -25), True, 5) == ("WI", {0, 1})
    assert api._read_word(letters, (10, -35), False, 5) == ("0", {2})
    for bad in [
        {"text": "X"},
        {"fontname": "other"},
        {"matrix": (0, -0.06, 0.06, 0, 30, 0)},
        {"y0": 11},
    ]:
        with pytest.raises(ValueError):
            api._read_word([letters[0], {**letters[1], **bad}], (10, -30), False, 5)
    with pytest.raises(ValueError):
        api._read_word(letters + [letters[1]], (10, -30), False, 5)


def test_published_endpoints_must_recover_the_grid(api):
    source = [[(0, 0), (D("6.35"), 0)], [(0, 10), (D("6.35"), 10)]]
    source = [[tuple(map(float, p)) for p in pair] for pair in source]
    target = [[(x * 3.04 + 10, y * 3.04 + 20) for x, y in pair] for pair in source]
    view = SimpleNamespace(chars=[glyph("0", 10, 14, -20)])
    with pytest.raises(ValueError, match="off-grid"):
        api._decode_printed((source, target), view, [((0, 0), False)])
    source[1] = [(0, 12.7), (6.35, 12.7)]
    target[1] = [(x * 3.04 + 10, y * 3.04 + 20) for x, y in source[1]]
    labels, geometry, count = api._decode_printed((source, target), view, [((0, 0), False)])
    assert labels == [api.Caption((0, 0), False, "0")] and count == 1
    assert geometry[1] == ((0, D("12.7")), (D("6.35"), D("12.7")))
    with pytest.raises(ValueError, match="shared signal"):
        api._decode_printed((source, target), view, [((0, 0), False)] * 2)


def sheet():
    return ET.fromstring("""<sheet><nets><net name="0">
      <segment><wire x1="0" y1="0" x2="6.35" y2="0"/>
      <label x="7.62" y="-1.27" layer="95" size="1.778"/></segment>
      <segment><wire x1="0" y1="12.7" x2="6.35" y2="12.7"/>
      <label x="-1.27" y="13.97" layer="95" size="1.778" rot="R180"/></segment>
    </net></nets></sheet>""")


@pytest.mark.parametrize(
    "change",
    [{"size": "1.27"}, {"rot": "R270"}, {"xref": "yes"}, {"layer": "91"}, {"style": "hidden"}],
)
def test_unknown_label_conventions_are_refused(api, change):
    page = sheet()
    page.find(".//label").attrib.update(change)
    with pytest.raises(ValueError):
        api._labels(page)


def test_offset_annotations_cannot_share_an_identity_or_move_sides(api):
    paths = importlib.import_module("eagle_print_paths")
    rows = list(api._labels(sheet()).values())
    notes = []
    for label in rows:
        x, y = label.center()
        x = (x - 131.5) * paths.SCALE + 595.5
        y = (y - 90) * paths.SCALE + 421
        left = x - 5 if label.left else x - 3
        notes.append((label.name, (left + 8, y - 7, left, y + 5)))
    api._check_notes(rows, notes)
    for other in [notes[:1], notes + notes[:1], [("1", notes[0][1]), notes[1]]]:
        with pytest.raises(ValueError):
            api._check_notes(rows, other)
    with pytest.raises(ValueError):
        api._check_notes(rows[:1] * 2, notes)


def test_projection_checks_live_placement_and_traces_layers(api, monkeypatch):
    ezdxf = pytest.importorskip("ezdxf")
    page = sheet()
    space = ezdxf.new().modelspace()
    api.draw(space, page)
    points = {("A", "G", "P"): (0, 0), ("B", "G", "P"): (D("6.35"), D("12.7"))}
    for seg, key in zip(page.findall(".//segment"), points, strict=True):
        ET.SubElement(seg, "pinref", part=key[0], gate=key[1], pin=key[2])
        w = seg.find("wire")
        space.add_line(api.sheet.xy(w, "1"), api.sheet.xy(w, "2"), dxfattribs={"layer": "WIRE"})
    monkeypatch.setattr(api.sheet, "ports", lambda *_: (points, dict.fromkeys(points, ("1",)), {}))
    pads = {("A", "1"): "0", ("B", "1"): "0"}
    api.check_display(space, None, page, {}, pads)
    with pytest.raises(ValueError, match="incomplete label coverage"):
        api.check_display(space, None, page, {}, {**pads, ("B", "1"): "1"})
    text = space.query("TEXT").first
    text.dxf.rotation = 180
    with pytest.raises(ValueError, match="style"):
        api.check_display(space, None, page, {}, pads)
    text.dxf.rotation = 0
    text.dxf.align_point = (0, 0)
    with pytest.raises(ValueError, match="position"):
        api.check_display(space, None, page, {}, pads)
