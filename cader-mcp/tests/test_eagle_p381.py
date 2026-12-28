"""Local crossing and repeated-branch counterexamples without an EAGLE corpus."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_p381")


def crossing(api, inline=False):
    wires, segments, points = [], [], set()

    def ports(xref=None, text=None):
        entries = api.sheet.NetEntries()
        if xref:
            entries.xrefs.add(xref)
            entries.add(xref)
        if text:
            entries.add(text)
        entries.label_count = len(entries)
        entries.verified = entries.chain_clear = True
        return entries

    for n, y in enumerate((-1, 1)):
        a, b = (-5, y), (5, -y)
        c, d = (10, 5 * y), (16, 5 * y)
        j = len(wires)
        wires.extend([(a, (-1, y)), ((-1, y), (1, -y)), ((1, -y), b), (c, d)])
        pins = {(n, 1): a}
        others = {(n, 3): c}
        if inline:
            others[n, 2] = d
        else:
            pins[n, 2] = b
        segments.append((n, [j, j + 1, j + 2], pins, ports(b if inline else None), set()))
        remote = ports(text=(12, 5 * y)) if inline else ports(d)
        segments.append((n, [j + 3], others, remote, set()))
        points.update(pins.values())
        points.update(others.values())
    return wires, segments, points


@pytest.mark.parametrize("inline", [False, True])
def test_two_distinct_diagonal_roles(api, inline):
    snapshot = crossing(api, inline)
    nets, ids = api._profile(snapshot)
    assert ids == [1, 5]
    assert [len(local) for local, remote in nets.values()] == ([1, 1] if inline else [2, 2])
    for i, wire in enumerate(snapshot[0]):
        snapshot[0][i] = wire[::-1]
    assert api._profile(snapshot) == (nets, ids)


@pytest.mark.parametrize("obstacle", ["pin", "marker", "third", "offset", "skew", "stub", "same"])
def test_midpoint_or_path_ambiguity_is_never_a_bridge(api, obstacle):
    wires, segments, points = crossing(api)
    if obstacle == "pin":
        points.add((0, 0))
    elif obstacle == "marker":
        segments[1][4].add((0, 0))
    elif obstacle == "third":
        wires.append(((0, -5), (0, 5)))
    elif obstacle == "offset":
        wires[5] = ((-1, 2), (1, 0))
    elif obstacle == "skew":
        wires[1] = ((-1, -1), (2, 1))
    elif obstacle == "stub":
        wires.append(((3, 1), (3, 4)))
    else:
        wires[5] = wires[1]
    with pytest.raises(ValueError):
        api._profile((wires, segments, points))


def test_displaced_inline_label_and_unpaired_xrefs_are_rejected(api):
    for point in [(10, -5), (12, -6)]:
        snapshot = crossing(api, True)
        port = snapshot[1][1][3]
        port.clear()
        port.add(point)
        with pytest.raises(ValueError, match="inline"):
            api._profile(snapshot)
    sample = crossing(api)
    sample[1][1][3].xrefs.clear()
    with pytest.raises(ValueError, match="remote xref"):
        api._profile(sample)


@pytest.mark.parametrize("attribute", ['xref="no"', 'rot="MR0"', 'unknown="1"'])
def test_no_unknown_label_mode(api, attribute):
    xml = f"""<schematic><sheets><sheet><nets><net name="N">
    <segment><label x="3" y="5" size="1.27" layer="95" {attribute}/></segment>
    </net></nets></sheet></sheets></schematic>"""
    with pytest.raises(ValueError, match="unsupported label"):
        api._annotations(api.sheet.ET.fromstring(xml), {"N"})


def board_graph():
    edges = []
    pads = {}
    nets = []
    for n in (0, 1):
        head, tail = ("1", (1, n)), ("16", (3, n))
        top, bottom = ("1", (2, n)), ("16", (2, n))
        edges.extend([(head, top), (bottom, tail)])
        pads[n, 0] = ({head}, None)
        pads[n, 1] = ({top, bottom}, None)
        pads[n, 2] = ({tail}, None)
        nets.append({(n, 0), (n, 1), (n, 2)})
    return edges, pads, nets, {(0, 1), (1, 1)}


def test_hole_masks_never_join_surfaces_by_name(api):
    edges, pads, nets, holes = board_graph()
    assert api._masks(edges, pads, nets, holes) == [0, 1, 1, 2]
    pads[1, 2][0].add(("1", (3, 1)))
    assert api._masks(edges, pads, nets, holes | {(1, 2)}) == [0, 1, 1, 2, 0, 1, 1, 2]
    with pytest.raises(ValueError, match="incomplete physical"):
        api._masks(edges, pads, nets, {(1, 1)})


def test_branch_cannot_use_extra_pad_or_moved_drill(api):
    edges, pads, nets, holes = board_graph()
    pads["foreign"] = ({edges[0][0]}, None)
    with pytest.raises(ValueError, match="foreign terminal"):
        api._masks(edges, pads, nets, holes)
    del pads["foreign"]
    pads[0, 1] = ({edges[0][1], ("16", (2.1, 0))}, None)
    with pytest.raises(ValueError, match="layer change"):
        api._masks(edges, pads, nets, holes)


def test_graph_cuts_are_about_edges_not_all_copper(api):
    wire = api.sheet.ET.Element("wire")
    via = api.sheet.ET.Element("via")
    path = [(1, 2, wire), (2, 3, via), (3, 4, wire), (4, 5, wire)]
    assert api._cuts(path, [], [1, 2, 4, 5]) == {"wire": [3, 3, 4], "via": [4]}
    with pytest.raises(ValueError, match="dangling"):
        api._cuts([*path, (4, 6, wire)], [], [1, 2, 4, 5])


def test_identity_preserves_only_translation_and_direction_of_traversal(api):
    wires = [((0, 0), (3, 0)), ((0, 0), (0, 1))]
    shifted = [((10, 6), (10, 5)), ((13, 5), (10, 5))]
    base = api._relative(wires, [0, 1], (0, 0))
    assert api._relative(shifted, [0, 1], (10, 5)) == base
    assert api._relative(shifted, [0, 0, 1], (10, 5)) != base
    shifted[1] = ((10, 8), (10, 5))
    assert api._relative(shifted, [0, 1], (10, 5)) != base


DOT = b'<junction x="0" y="0"/>'


def duplicate_branch():
    parts, instances, elements, pins, refs = [], [], [], [], []
    for name, (x, y), (u, v) in zip(
        "ABCD",
        [(10, 0), (-10, 0), (0, 10), (5, 4)],
        [(0, 0), (5, 0), (10, 5), (10, -5)],
        strict=True,
    ):
        parts.append(f'<part name="{name}" library="L" deviceset="K" device=""/>')
        instances.append(f'<instance part="{name}" gate="G" x="{x}" y="{y}"/>')
        elements.append(
            f'<element name="{name}" library="L" package="K" value="" x="{u}" y="{v}"/>'
        )
        pins.append(f'<pinref part="{name}" gate="G" pin="P"/>')
        refs.append(f'<contactref element="{name}" pad="P"/>')

    def wire(a, b, c, d, layer=91):
        return f'<wire x1="{a}" y1="{b}" x2="{c}" y2="{d}" width="0.1524" layer="{layer}"/>\n'

    library = """<library name="L"><packages><package name="K">
<smd name="P" x="0" y="0" dx="0.5" dy="0.5" layer="1"/></package></packages>"""
    damaged = f"""<eagle><drawing><schematic><libraries>{library}
<symbols><symbol name="K"><pin name="P" x="0" y="0"/></symbol></symbols>
<devicesets><deviceset name="K"><gates><gate name="G" symbol="K"/></gates>
<devices><device name="" package="K"><connects><connect gate="G" pin="P" pad="P"/>
</connects></device></devices></deviceset></devicesets></library></libraries>
<parts>{"".join(parts)}</parts><sheets><sheet><instances>{"".join(instances)}</instances>
<nets><net name="N"><segment>{"".join(pins)}
{wire(0.4, 0, 10, 0)}{wire(-0.4, 0, -10, 0)}{wire(0, 0.4, 0, 4)}{DOT.decode() * 2}
{wire(0, 4, 0, 10)}{wire(0, 4, 5, 4)}<junction x="0" y="4"/></segment></net>
</nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board><libraries>{library}</library></libraries>
<elements>{"".join(elements)}</elements><signals><signal name="N">{"".join(refs)}
{wire(0, 0, 5, 0, 1)}{wire(5, 0, 10, 0, 1)}{wire(10, 0, 10, 5, 1)}{wire(10, 0, 10, -5, 1)}
</signal></signals></board></drawing></eagle>"""
    return damaged.encode(), board.encode()


def test_verified_secondary_fork_does_not_authorize_marker_selection(api):
    result = api.review(*duplicate_branch())
    assert result["pairs_by_mask"] == [1, 1, 1, 2, 1, 3, 3, 6]
    assert result["single_complete_mask"] == 7 and result["inverse"]
    assert result["existing_solver_matches"] and result["status"] == "refused"
    assert not result["marker_identity_resolved"] and not result["write_authorized"]
    assert not result["projection_authorized"] and not result["electrical_verified"]
    assert not set(result) & {"edits", "plan", "candidate", "assignment"}


@pytest.mark.parametrize(
    "other",
    [
        b"",
        DOT * 2,
        b'<junction y="0" x="0"/>',
        b'<junction x="0" y="0" grouprefs="other"/>',
        b'<junction x="1" y="0"/>',
    ],
)
def test_raw_duplicate_tokens_must_be_identical(api, other):
    damaged, board = duplicate_branch()
    with pytest.raises(ValueError):
        api.review(damaged.replace(DOT, other, 1), board)


def test_overlapping_approaches_are_not_three_independent_arms(api):
    damaged, board = duplicate_branch()
    line = b'<wire x1="0.4" y1="0" x2="7" y2="0" width="0.1524" layer="91"/>\n'
    with pytest.raises(ValueError, match=api.OVERLAP):
        api.review(damaged.replace(DOT, line + DOT, 1), board)


def test_pcb_same_name_different_shape_or_unrouted_signal_is_unsupported(api):
    damaged, board = duplicate_branch()
    with pytest.raises(ValueError, match="package geometry"):
        api.review(damaged, board.replace(b'dx="0.5"', b'dx="0.8"'))
    with pytest.raises(ValueError, match="airwires"):
        api.review(damaged, board.replace(b'layer="1"/>\n<wire', b'layer="19"/>\n<wire', 1))
