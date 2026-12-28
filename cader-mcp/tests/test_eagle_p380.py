"""Synthetic publication diagnostics. No corpus, CAD or PDF package required."""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_p380")


GREEN = (0.0, 0.5, 0.0)
TEAL = (0.05, 0.67, 0.46)
FRAME = [((0, 0), (10, 0)), ((0, 0), (0, 10)), ((0, 10), (10, 10))]
TURN = [((2, 4), (2, 6)), ((2, 6), (7, 6))]
DIAGONAL = ((2, 4), (7, 6))


def vector(wire):
    return tuple((50 + 3.04 * x, -150 + 3.04 * y) for x, y in wire[::-1])


def plot(wires):
    return list(map(vector, wires[::-1]))


def test_all_colour_groups_including_ambiguous_permutations(api):
    groups = {GREEN: plot(FRAME)[1:], TEAL: plot(FRAME)}
    review = api._scan(FRAME, groups)
    assert review["unique_rgb"] == list(TEAL) and review["matching_groups"] == 1
    assert len(review["groups"]) == 2
    groups[GREEN] = plot(FRAME)[::-1]
    review = api._scan(FRAME, groups)
    assert review["matching_groups"] == 2 and review["unique_rgb"] is None
    split = api._scan(FRAME, {GREEN: plot(FRAME)[:1], TEAL: plot(FRAME)[1:]})
    assert split["matching_groups"] == 0


def test_grouping_does_not_round_or_add_an_invisible_stroke(api):
    view = SimpleNamespace(
        width=595,
        height=842,
        rotation=0,
        lines=[
            {"stroke": True, "stroking_color": c, "pts": [(0, 0), (1, 1)]}
            for c in (GREEN, (0.0, 0.5001, 0.0))
        ],
    )
    assert len(api._groups(view)) == 2
    view.lines[1]["stroke"] = False
    with pytest.raises(ValueError, match="unsupported"):
        api._groups(view)


def test_equal_line_counts_are_insufficient(api):
    observed = plot(FRAME)
    observed[0] = observed[1]
    assert api._scan(FRAME, {GREEN: observed})["matching_groups"] == 0
    with pytest.raises(ValueError, match="ambiguous"):
        api._hits(plot(FRAME), observed)
    with pytest.raises(ValueError, match="ambiguous"):
        api._hits(observed, plot(FRAME))


def test_alternate_turn_remains_a_rejection(api):
    wires = FRAME + TURN
    observed = plot([*FRAME, DIAGONAL])
    assert api._scan(wires, {GREEN: observed})["matching_groups"] == 0
    conv, miss, extra, delta = api._controls(wires, observed)
    assert miss == [3, 4] and extra == [vector(DIAGONAL)] and delta == 0
    line = api._corner(wires, miss, set(DIAGONAL), set(DIAGONAL))
    assert api.previous._error(api._project(conv, [line])[0], extra[0]) < 1e-8


@pytest.mark.parametrize(
    "other,marks",
    [
        ([], {(2, 6)}),
        ([], {(4.5, 5)}),
        ([], {(2, 5)}),
        ([((4, 3), (4, 5))], set()),
        ([((2, 6), (3, 7))], set()),
        ([((7, 6), (4, 6))], set()),
        ([((0, 5), (4, 5))], set()),
    ],
)
def test_turn_cannot_hide_junction_pin_overlap_or_crossing(api, other, marks):
    with pytest.raises(ValueError):
        api._corner(TURN + other, [0, 1], set(DIAGONAL) | marks, set(DIAGONAL))


def test_new_colour_inventory_and_spurious_extras_do_not_fit(api):
    with pytest.raises(ValueError, match="residual"):
        api._controls(FRAME + TURN, plot(FRAME))
    wrong = plot(FRAME + [DIAGONAL])
    wrong[1] = ((80.4, -119.6), (50.5, -119.6))
    with pytest.raises(ValueError):
        api._controls(FRAME + TURN, wrong)


def test_junction_multiplicity_is_independent_of_unique_coordinates(api, monkeypatch):
    xml = (
        "<sheet><nets><net><segment>"
        + '<junction x="1" y="-3"/>' * 2
        + "</segment></net></nets></sheet>"
    )
    page = api.sheet.ET.fromstring(xml)
    circle = {"stroking_color": GREEN, "center": (3, 1)}
    view = SimpleNamespace(curves=[circle, circle])
    monkeypatch.setattr(api.previous, "_circle", lambda obj: obj["center"])
    result = api._dots(page, view, GREEN, tuple)
    assert result["paths"] == 2 and result["distinct_centers"] == 1
    view.curves.pop()
    with pytest.raises(ValueError, match="junction"):
        api._dots(page, view, GREEN, tuple)


def test_rejects_other_page_match_even_for_same_ink(api, monkeypatch):
    pages = [FRAME, FRAME + TURN, FRAME + [DIAGONAL]]
    views = pages + [[]]
    monkeypatch.setattr(api, "_groups", lambda view: {TEAL: plot(view)})
    monkeypatch.setattr(api.published, "_lines", lambda page, view: (page, []))
    monkeypatch.setattr(api, "_dots", lambda *args: {})
    rows = api._multipage(pages, views)
    assert rows[1]["matches_by_page"] == [0, 1, 0]
    with pytest.raises(ValueError, match="ambiguous sheet"):
        api._multipage(pages, [views[0], views[2], views[1], views[3]])


def leads(a, c):
    return [((0, 1), a), (c, (15, 1)), ((1, 4), (8, 4))]


def test_rigid_translation_requires_both_corresponding_terminal_anchors(api):
    old_pins = {"A": (4, 1), "C": (7, 1)}
    current = {"A": (6, 1), "C": (9, 1)}
    old = leads(*old_pins.values())
    new = leads(*current.values())
    assert api._shift(new, old, [0, 1], current, old_pins) == (2, 0)
    for shifted in [
        leads((6, 1), (10, 1)),
        [new[0], old[1], new[2]],
        [((1, 1), (6, 1)), new[1], new[2]],
        [*new[:2], ((2, 4), (8, 4))],
    ]:
        with pytest.raises(ValueError):
            api._shift(shifted, old, [0, 1], current, old_pins)
    skew = {"A": (6, 1), "C": (10, 1)}
    with pytest.raises(ValueError, match="inconsistent"):
        api._shift(leads(*skew.values()), old, [0, 1], skew, old_pins)


def test_unchanged_wire_endpoints_cannot_substitute_for_body_and_name(api, monkeypatch):
    body = [((x, 2), (x, 0)) for x in range(9)]
    pins = {"A": (-1, 0), "C": (1, 0)}
    monkeypatch.setattr(api, "_symbol", lambda design, owner: ((0, 0), body, pins, (0, 5)))
    lines = body + [(q, (0, 0)) for q in pins.values()]
    chars = [
        {"matrix": (0, 1, -1, 0, -5, i * 4), "text": ch, "y0": i * 4, "y1": (i + 1) * 4}
        for i, ch in enumerate("D2")
    ]

    def read():
        return api._symbol_evidence(None, "D2", tuple, lines, chars)

    assert read()["body_strokes"] == 9 and read()["name_at_anchor"]
    lines.pop(1)
    assert read()["body_strokes"] == 8 and read()["pin_strokes"] == 2
    chars[1]["text"] = "3"
    assert not read()["name_at_anchor"]


def test_cut_counts_distinguish_xrefs_and_upstream_wires(api):
    wires = [((0, 0), (2, 0)), ((2, 0), (2, 2)), ((2, 0), (4, 0)), ((10, 0), (11, 0))]

    def entry(point):
        ports = api.sheet.NetEntries()
        ports.add(point)
        ports.xrefs.add(point)
        ports.label_count = 1
        ports.chain_clear = ports.verified = True
        return ports

    segments = [
        ("S", [0, 1, 2], {"A": (0, 0), "B": (2, 2)}, entry((4, 0)), {(2, 0)}),
        ("S", [3], {"C": (11, 0)}, entry((10, 0)), set()),
    ]
    result = api._cut(wires, segments, "S", {0})
    assert result == {
        "declared_pairs": 3,
        "pairs_without_disputed_lines": 1,
        "terminals": 3,
        "branches": 1,
        "entries": 2,
    }
    segments[0][4].clear()
    with pytest.raises(ValueError, match="branch"):
        api._cut(wires, segments, "S", {0})


def test_tampered_survey_is_not_recomputed(api, tmp_path):
    file = tmp_path / "survey.json"
    file.write_bytes(b"{}")
    with pytest.raises(ValueError, match="survey"):
        api._baseline(file)
    assert file.read_bytes() == b"{}"


def test_partial_endpoint_graph_cannot_inherit_unconnected_lands(api):
    data = """<board><libraries><library name="L"><packages><package name="P">
    <smd name="1" layer="1" dx="0.4" dy="0.4" x="0" y="0"/>
    </package></packages></library></libraries>
    <elements>
    <element name="A" library="L" package="P" x="0" y="0"/>
    <element name="B" library="L" package="P" x="3" y="0"/>
    <element name="C" library="L" package="P" x="6" y="0"/>
    </elements><signals><signal name="N">
    <contactref element="A" pad="1"/><contactref element="B" pad="1"/>
    <contactref element="C" pad="1"/>
    <wire x1="0" y1="0" x2="3" y2="0" layer="1" width="0.2"/>
    <wire x1="3" y1="0" x2="6" y2="0" layer="16" width="0.2"/>
    </signal></signals></board>"""
    board = api.sheet.ET.fromstring(data)
    result, members = api._pcb(board, "N", ("A", "1"))
    assert result["declared_lands"] == 3 and result["component_edges"] == 1
    assert members == {("A", "1"), ("B", "1")}
    board.findall("signals/signal/wire")[1].set("layer", "1")
    assert api._pcb(board, "N", ("A", "1"))[0]["endpoint_lands"] == 3
    api.sheet.ET.SubElement(board.find("signals"), "signal", name="M").append(
        api.sheet.ET.fromstring('<wire x1="4" y1="-1" x2="4" y2="1" layer="1" width="0.2"/>')
    )
    result, _ = api._pcb(board, "N", ("A", "1"))
    assert result["screen_refusal"] == "foreign route contact"


def test_no_bypass_through_undeclared_internal_contact(api):
    wires = [((0, 0), (5, 0)), ((5, 0), (5, 5)), ((5, 5), (3, 5)), ((3, 5), (3, -1))]
    entries = api.sheet.NetEntries()
    entries.chain_clear = entries.verified = True
    segments = [("N", list(range(4)), {"A": (0, 0), "B": (3, -1)}, entries, set())]
    with pytest.raises(ValueError, match="interior contact"):
        api._cut(wires, segments, "N", {1})


def test_residual_summary_never_promotes_a_bad_group(api):
    observed = plot(FRAME + TURN)
    a, b = observed[0]
    observed[0] = ((a[0] + 0.121, a[1]), b)
    assert api._scan(FRAME + TURN, {TEAL: observed})["matching_groups"] == 0
    observed[0] = ((a[0] + 0.119, a[1]), b)
    assert api._scan(FRAME + TURN, {TEAL: observed})["matching_groups"] == 1
