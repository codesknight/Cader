"""Six-layer diagnostics with a synthetic secondary fork and no corpus or PDF."""

import importlib
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_p382")


def polygon(points=((0, 0), (6, 0), (6, 6), (0, 6))):
    vertices = "".join(f'<vertex x="{x}" y="{y}"/>' for x, y in points)
    return f'<polygon layer="4" width="0.2" thermals="no">{vertices}</polygon>'


def outline(api, text):
    return api._polygon(api.sheet.ET.fromstring(f"<signal>{text}</signal>"))


def test_strict_concave_contour_and_reversed_winding(api):
    points = [(0, 0), (6, 0), (6, 6), (3, 3), (0, 6)]
    for order in (points, points[::-1]):
        sides = outline(api, polygon(order))
        assert api._inside((1, 3), sides)
        assert not api._inside((3, 5), sides)
        assert not api._inside((-1, 3), sides)
        for point in [(4, 4), (3, 3), (0, 2)]:
            with pytest.raises(ValueError, match="perimeter"):
                api._inside(point, sides)


@pytest.mark.parametrize(
    "shape",
    [
        polygon() * 2,
        polygon().replace('layer="4"', 'layer="3"'),
        polygon().replace('thermals="no"', 'thermals="yes"'),
        polygon().replace("vertex ", 'vertex curve="45" ', 1),
        polygon([(0, 0), (5, 5), (5, 0), (0, 5)]),
        polygon([(0, 0), (5, 0), (4, 0), (0, 5)]),
        polygon([(0, 0), (5, 0), (0, 0), (0, 5)]),
    ],
)
def test_unknown_or_non_simple_contours_fail_closed(api, shape):
    with pytest.raises(ValueError):
        outline(api, shape)


SETUP = '<designrules><param name="layerSetup" value="(1+2*3+4*15+16)"/></designrules>'
DRILL = '<via x="1" y="1" extent="1-16" drill=".3"/>'
LINE = '<wire x1="1" y1="1" x2="3" y2="1" width="0.2" layer="4"/>'


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("1+2*3+4*15+16", "1*16"),
        ('layer="4"', 'layer="5"'),
        ('layer="4"', 'layer="19"'),
        ('layer="4"', 'layer="4" curve="90"'),
        ('x2="3"', 'x2="1"'),
        ("1-16", "1-4"),
        (DRILL, DRILL * 2),
        (LINE, "<unknown/>"),
    ],
)
def test_reject_ambiguous_layer_or_hole_evidence(api, before, after):
    text = f"<board>{SETUP}<signals><signal>{LINE}{DRILL}</signal></signals></board>"
    tracks, _, vias, _ = api._tracks(api.sheet.ET.fromstring(text))
    assert len(tracks) == 1 and vias == {(1, 1)}
    with pytest.raises(ValueError):
        api._tracks(api.sheet.ET.fromstring(text.replace(before, after)))


def test_interior_membership_is_never_used_as_a_positive_witness(api):
    pads = {i: ({("1", (i, 1))}, None) for i in [1, 3, 5]}
    inputs = pads, {(1, 1), (3, 1), (5, 1)}, set(), outline(api, polygon()), {1, 3}
    known, evidence = api._contrast([], *inputs)
    assert not known and evidence["components"] == 2
    assert evidence["unsafe_solid_counterexample"] == {"pairs": 1, "foreign_pads": 1}
    assert not evidence["fill_verified"] and not evidence["drc"]
    wire = (("4", (1, 1)), ("4", (3, 1)))
    known, evidence = api._contrast([wire], *inputs)
    assert known == {(1, 3)}
    assert evidence["pairs_without_vias"] == 0
    assert evidence["pairs_without_through_pads"] == 1
    with pytest.raises(ValueError, match="foreign"):
        api._contrast([wire, (wire[1], ("4", (5, 1)))], *inputs)


def test_six_layers_need_explicit_hole_or_barrel(api):
    point = (1, 1)
    bore = api._bore(point)
    assert len(bore) == 5
    graph = api.routes._graph(bore)
    assert api.routes.component(graph, ("1", point)) == {(i, point) for i in api.LAYERS}
    top = ("1", point)
    pads = {1: ({top, ("16", point)}, None), 2: ({("16", (3, 1))}, None)}
    wires = [(("16", point), ("16", (3, 1)))]
    known, proof = api._contrast(wires, pads, set(), {point}, outline(api, polygon()), {1, 2})
    assert known == {(1, 2)} and proof["pairs_without_through_pads"] == 0
    assert proof["pairs_without_vias"] == 1


def test_unwitnessed_pairs_stay_unknown(api):
    roles = ["xref", "pin", "pin", "secondary"]
    tables = [set(combinations((j for j in range(4) if (1 << j) & mask), 2)) for mask in range(16)]
    known = {(1, 2)}
    report = api._filter(tables, known, roles)
    assert report["compatible_masks"] == [6, 7, 14, 15]
    assert report["unresolved_arms"] == ["xref", "secondary"]
    assert report["single_additional_pair_witnesses"] == 1
    assert api._filter(tables, known | {(1, 3)}, roles)["compatible_masks"] == [14, 15]
    assert api._filter(tables, known | {(0, 3)}, roles)["compatible_masks"] == [15]
    for bad in [set(), {(1, 4)}]:
        with pytest.raises(ValueError, match="inconsistent"):
            api._filter(tables, bad, roles)


def test_identical_mark_tokens_keep_multiplicity_and_position(api):
    assert api._match([(1, 1)] * 2, [(1.01, 1)] * 2, 0.12) == 0.01
    for altered in [[(1, 1)], [(1, 1), (1.05, 1)], [(1.13, 1)] * 2]:
        with pytest.raises(ValueError):
            api._match([(1, 1)] * 2, altered, 0.12)


def test_drill_view_is_asymmetric_and_checks_independent_openings(api):
    vias = {(0, 0), (3, 1), (2, 3)}
    bores = {(0, 3)}

    def circle(p, color):
        x, y = (14.17 * a + 10 for a in p)
        return {
            "non_stroking_color": color,
            "path": list("mcccch"),
            "fill": True,
            "stroke": True,
            "width": 2,
            "height": 2,
            "x0": x - 1,
            "x1": x + 1,
            "y0": y - 1,
            "y1": y + 1,
        }

    view = SimpleNamespace(curves=[circle(q, api.GREEN) for q in vias])
    view.curves += [circle(q, api.WHITE) for q in vias | bores]
    assert api._hole_view(view, vias, bores, False)["max_opening_error_pt"] == 0
    with pytest.raises(ValueError):
        api._hole_view(view, vias, bores, True)
    with pytest.raises(ValueError):
        api._hole_view(view, vias, {(0, 2)}, False)
    view.curves.pop()
    with pytest.raises(ValueError, match="drill inventory"):
        api._hole_view(view, vias, bores, False)


def test_foreign_first_audit_stops_before_corpus_load(api, tmp_path):
    (tmp_path / "first").mkdir()
    (tmp_path / "first/audit.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="first audit"):
        api.measure(tmp_path)


DOT = '<junction x="0" y="0"/>'


def example():
    """One remote through pad and four local lands in two separate graph components."""
    parts, instances, elements, pins, contacts = [], [], [], [], []
    for j, (x, y) in enumerate([(10, 0), (0, -10), (5, 4), (5, 8), (20, 0)]):
        package = "T" if j == 4 else "S"
        parts.append(f'<part name="A{j}" library="L" deviceset="K" device="{package}"/>')
        instances.append(f'<instance part="A{j}" gate="G" x="{x}" y="{y}"/>')
        elements.append(
            f'<element name="A{j}" library="L" package="{package}" value="" x="{j}" y="0"/>'
        )
        pins.append(f'<pinref part="A{j}" gate="G" pin="P"/>')
        contacts.append(f'<contactref element="A{j}" pad="P"/>')

    def wire(x, y, u, v, layer=91):
        return f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" width="0.15" layer="{layer}"/>\n'

    library = """<library name="L"><packages><package name="S">
<smd name="P" x="0" y="0" dx="0.5" dy="0.5" layer="1"/></package>
<package name="T"><pad name="P" x="0" y="0" drill="0.4"/></package></packages>"""
    devices = "".join(
        f'<device name="{s}" package="{s}"><connects><connect gate="G" pin="P" pad="P"/>'
        "</connects></device>"
        for s in "ST"
    )
    damaged = f"""<eagle><drawing><schematic><libraries>{library}
<symbols><symbol name="K"><pin name="P" x="0" y="0"/></symbol></symbols>
<devicesets><deviceset name="K"><gates><gate name="G" symbol="K"/></gates>
<devices>{devices}</devices></deviceset></devicesets></library></libraries>
<parts>{"".join(parts)}</parts><sheets><sheet><instances>{"".join(instances)}</instances>
<nets><net name="VCC_IO"><segment>{"".join(pins[:4])}
{wire(-0.4, 0, -10, 0)}{wire(0.4, 0, 10, 0)}{DOT}
{wire(0, -0.4, 0, -10)}{wire(0, 0.4, 0, 4)}{DOT}
{wire(0, 4, 5, 4)}{wire(0, 4, 0, 8)}{wire(0, 8, 5, 8)}<junction x="0" y="4"/>
<label x="-10" y="0" size="1.27" layer="95" xref="yes"/></segment>
<segment>{pins[4]}
{wire(20, 0, 25, 0)}
<label x="25" y="0" size="1.27" layer="95" xref="yes"/></segment></net>
</nets></sheet></sheets></schematic></drawing></eagle>"""
    contour = polygon(((-1, -1), (6, -1), (6, 3), (-1, 3)))
    board = f"""<eagle><drawing><board><libraries>{library}</library></libraries>
{SETUP}<elements>{"".join(elements)}</elements>
<signals><signal name="VCC_IO">{"".join(contacts)}{contour}
{wire(0, 0, 1, 0, 1)}{wire(1, 0, 2, 0, 1)}{wire(2, 0, 3, 0, 1)}
{wire(1, 0, 1, 1, 1)}{DRILL}</signal></signals></board></drawing></eagle>"""
    return damaged.encode(), board.encode()


def test_full_four_arm_hypothesis_keeps_real_gap_in_pcb_evidence(api):
    evidence = api.review(*example())
    assert evidence["board"]["component_sizes"] == [1, 4]
    assert evidence["board"]["explicit_pairs"] == 6
    assert evidence["mask_order"] == ["xref", "pin", "pin", "secondary"]
    for field in ("explicit_only", "including_xrefs"):
        assert evidence[field]["compatible_masks"] == [14, 15]
        assert evidence[field]["unresolved_arms"] == ["xref"]
    assert evidence["explicit_only"]["single_additional_pair_witnesses"] == 0
    assert evidence["including_xrefs"]["single_additional_pair_witnesses"] == 4
    assert evidence["all_declared_pairs_masks"] == [15] and evidence["inverse"]
    assert evidence["status"] == "refused" and evidence["marker_tokens_preserved"] == 2
    assert not evidence["marker_identity_resolved"] and not evidence["write_authorized"]
    assert not evidence["projection_authorized"] and not evidence["electrical_verified"]
    assert not set(evidence) & {"edits", "plan", "candidate", "assignment"}


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (DOT, ""),
        (DOT, '<junction y="0" x="0"/>'),
        (DOT, '<junction x="1" y="0"/>'),
        ('x1="0.4"', 'x1="0.3"'),
        ('xref="yes"', 'xref="no"'),
        ('xref="yes"', 'xref="yes" rot="MR0"'),
        ('<label x="25"', '<label x="24"'),
        ('<junction x="0" y="4"/>', ""),
        ('x2="5" y2="4"', 'x2="0" y2="6"'),
    ],
)
def test_missing_or_ambiguous_arms_labels_and_marks_are_rejected(api, before, after):
    broken, board = example()
    assert before.encode() in broken
    with pytest.raises(ValueError):
        api.review(broken.replace(before.encode(), after.encode(), 1), board)
