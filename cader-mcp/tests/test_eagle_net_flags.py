"""Pinned-output-free tests for paired network labels and monochrome paths."""

import importlib
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def flags(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_net_flags")


def drawing():
    return ET.fromstring("""<sheet><nets><net name="EN">
        <segment><wire x1="10" y1="20" x2="15" y2="20"/>
        <label x="10" y="20" layer="95" xref="yes" size="1.27" rot="MR0"/></segment>
        <segment><wire x1="50" y1="41" x2="50" y2="33"/>
        <label x="50" y="33" layer="95" xref="yes" size="1.27" rot="R270"/></segment>
    </net></nets></sheet>""")


def test_flag_pair_orientation(flags):
    left, down = flags.flags(drawing())
    assert left.at(1.27) == pytest.approx((8.73, 20))
    assert down.at(1.27) == pytest.approx((50, 31.73))


@pytest.mark.parametrize(
    "change",
    [
        {"x": "10.001"},
        {"rot": "R90"},
        {"rot": "R0"},
        {"rot": "MR180"},
        {"xref": "no"},
        {"size": "1.3"},
        {"layer": "96"},
        {"hidden": "yes"},
    ],
)
def test_refuse_foreign_or_unsupported_labels(flags, change):
    page = drawing()
    page.find(".//label").attrib.update(change)
    with pytest.raises(ValueError):
        flags.flags(page)


@pytest.mark.parametrize("event", ["junction", "wire", "label", "lost", "wrong_owner"])
def test_flag_must_belong_to_one_end_in_its_own_segment(flags, event):
    page = drawing()
    first, second = page.findall(".//segment")
    if event == "lost":
        second.remove(second.find("label"))
    elif event == "wrong_owner":
        a, b = first.find("label"), second.find("label")
        first.remove(a)
        second.remove(b)
        first.append(b)
        second.append(a)
    elif event == "junction":
        ET.SubElement(first, "junction", x="10", y="20")
    else:
        first.append(first.find(event))
    with pytest.raises(ValueError):
        flags.flags(page)


def test_flag_paths_require_a_closed_tip_distinct_cap_and_unique_assignment(flags):
    _, flag = flags.flags(drawing())
    lines = flag.edges(4)
    used = set()
    assert flags._arrow(flag, lines, lambda x: x, 1, used) == 4
    assert used == {0, 2, 4}
    for bad in (lines[1:], lines[:1] + lines[2:], lines + [lines[2]], lines + [lines[0]]):
        with pytest.raises(ValueError):
            flags._arrow(flag, bad, lambda x: x, 1, set())
    with pytest.raises(ValueError):
        flags._arrow(flag, lines, lambda x: x, 1, used)


def test_glyph_order_and_negative_rotation_are_distinct(flags):
    _, flag = flags.flags(drawing())
    chars = [
        dict(
            x0=x, x1=x + 2, y0=-2, y1=2, matrix=(-0.059997, 0, 0, -0.060002, -x - 2, 1.905), text=c
        )
        for x, c in [(3.81, "N"), (5.81, "E")]
    ]
    used = set()
    assert flags._glyphs(flag, chars, (0, 0), 3, 10, used) == "EN"
    with pytest.raises(ValueError):
        flags._glyphs(flag, chars, (0, 0), 3, 10, used)
    for replacement in (
        dict(matrix=(0.06, 0, 0, 0.06, -5.81, 1.905)),
        dict(x0=3.4),
        dict(text="NE"),
        dict(x1=5.60),
    ):
        with pytest.raises(ValueError):
            flags._glyphs(flag, [{**chars[0], **replacement}, chars[1]], (0, 0), 3, 10, set())


@pytest.mark.parametrize(
    "change", ["drop", "double", "flag", "flip", "angle", "side", "slide", "stroke"]
)
def test_reopened_outlines_and_text_placement(flags, change):
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new()
    space = doc.modelspace()
    page = drawing()
    flags.draw(space, page)
    flags.check_flags(space, page)
    tag = space.query("TEXT")[-1]
    edge = space.query("LINE")[0]
    if change == "drop":
        space.delete_entity(edge)
    elif change == "double":
        space.add_entity(edge.copy())
    elif change == "flag":
        tag.dxf.text = "NE"
    elif change == "flip":
        tag.dxf.text_generation_flag = 2
    elif change == "angle":
        tag.dxf.rotation = 270
    elif change == "side":
        tag.dxf.halign = 0
    elif change == "slide":
        tag.dxf.align_point += (0, 0.001, 0)
    else:
        edge.dxf.end += (0, 0, 0.01)
    with pytest.raises(ValueError):
        flags.check_flags(space, page)


def test_two_identical_words_must_match_two_distinct_printed_flags(flags):
    rows = flags.flags(drawing())
    scale = 842 / 204

    def pos(x, y):
        return ((x - 131.5) * scale + 1191 / 2, (y - 90) * scale + 842 / 2)

    x, y = pos(8.73, 20)
    a, b = pos(50, 31.73)
    notes = [("EN", (x - 10, y - 4, x + 3, y + 4)), ("EN", (a - 4, b - 10, a + 4, b + 3))]
    flags._check_annotations(rows, notes, (1191, 842))
    for bad in (
        notes[:1],
        notes + [notes[1]],
        notes[:1] + [("XX", notes[1][1])],
        notes[:1] + [("EN", (a - 4, b - 3, a + 4, b + 10))],
    ):
        with pytest.raises(ValueError):
            flags._check_annotations(rows, bad, (1191, 842))


@pytest.fixture
def paths(flags):
    return importlib.import_module("eagle_print_paths")


def test_preserve_contiguous_wire_paths(paths):
    line = dict(
        linewidth=0.72,
        stroke=True,
        fill=False,
        dash=None,
        stroking_color=(0, 0, 0),
        path=[("m", (0, 842)), ("l", (4, 842)), ("l", (4, 840))],
    )
    page = SimpleNamespace(lines=[], curves=[line], rects=[], width=1191, height=842)
    assert paths.strokes(page) == [((0, 0), (4, 0), (4, 2))]
    for change in (
        dict(stroke=False),
        dict(fill=True),
        dict(dash=([2, 2], 1)),
        dict(stroking_color=(1, 0, 0)),
        dict(path=[("m", (0, 0)), ("c", (1, 2))]),
    ):
        page.curves = [{**line, **change}]
        with pytest.raises(ValueError):
            paths.strokes(page)


def trial(paths, fixed=False):
    ref = {i: ((i * 6.0, i * 4.0), (i * 6.0 + 4, i * 4.0)) for i in range(12)}
    for i in range(4):
        a, b = ref[i]
        if not fixed:
            ref[i] = (a, (b[0] - 0.3, b[1]))
        ref[4 + i] = (b, (b[0], i * 4.0 + 4))
    ref[11] = ((75, 75), (78, 75))
    printed = [tuple(paths._approx(p) for p in pair) for pair in ref.values()]
    if fixed:
        printed[0] = printed[0] + printed[4][1:]
        printed.pop(4)
    return ref, printed


def test_fit_excludes_edited_lines_and_refuses_extra_or_ambiguous_strokes(paths):
    ref, ink = trial(paths)
    edits = set(range(4))
    assert len(paths.register(ref, ink, edits)[0]) == 12
    for bad in (ink[:-1], ink + ink[:1], ink[1:] + ink[1:2]):
        with pytest.raises(ValueError):
            paths.register(ref, bad, edits)
    (x, y), q = ink[0]
    ink[0] = ((x + 0.119, y), q)
    paths.register(ref, ink, edits)
    ink[0] = ((x + 0.121, y), q)
    with pytest.raises(ValueError):
        paths.register(ref, ink, edits)


def test_repair_may_change_path_groups_but_only_planned_endpoints(paths):
    before = paths.register(*trial(paths), set(range(4)))
    fixed = paths.register(*trial(paths, True), set(range(4)))
    states = {"before": before, "fixed": fixed, "clean": fixed, "undo": before}
    plans = [{"handle": i, "endpoint": {"end": [0, 0]}} for i in range(4)]
    assert paths.compare(states, plans) == dict(
        printed_wires=12,
        changed_endpoints=4,
        before_strokes=12,
        fixed_strokes=11,
        stroke_grouping_changed=True,
        review_only=True,
    )
    for change in ({"clean": before}, {"undo": fixed}, {"fixed": before}):
        with pytest.raises(ValueError):
            paths.compare({**states, **change}, plans)
    for edit in ({"handle": 9}, {"endpoint": {"start": [0, 0]}}, {"handle": 1}):
        with pytest.raises(ValueError):
            paths.compare(states, [{**plans[0], **edit}, *plans[1:]])
