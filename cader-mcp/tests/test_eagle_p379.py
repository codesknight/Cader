"""Synthetic Wattuino controls. No release corpus or PDF reader needed."""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_p379")


DOT = b'<junction x="0" y="0"/>'


def sample():
    loc = [(10, 0), (-10, 0), (0, 10), (0, -10), (-5, -5), (5, 5)]
    land = [(0, 0), (5, 0), (10, 5), (10, -5), (40, 0), (45, 0)]
    names = "ABCDEF"
    parts, instances, elements, pins, refs = [], [], [], [], []
    for name, (x, y), (u, v) in zip(names, loc, land, strict=True):
        parts.append(f'<part name="{name}" library="L" deviceset="K" device=""/>')
        instances.append(f'<instance part="{name}" gate="G" x="{x}" y="{y}"/>')
        elements.append(
            f'<element name="{name}" library="L" package="K" value="" x="{u}" y="{v}"/>'
        )
        pins.append(f'<pinref part="{name}" gate="G" pin="P"/>')
        refs.append(f'<contactref element="{name}" pad="P"/>')

    def wire(a, b, c, d, layer=91):
        width = "0.1524" if layer == 91 else "0.2032"
        return f'<wire x1="{a}" y1="{b}" x2="{c}" y2="{d}" width="{width}" layer="{layer}"/>\n'

    library = """<library name="L"><packages><package name="K">
<smd name="P" x="0" y="0" dx="0.5" dy="0.5" layer="1"/></package></packages>"""
    dot = DOT.decode()
    damaged = f"""<eagle><drawing><schematic><libraries>{library}
<symbols><symbol name="K"><pin name="P" x="0" y="0"/></symbol></symbols>
<devicesets><deviceset name="K"><gates><gate name="G" symbol="K"/></gates>
<devices><device name="" package="K"><connects><connect gate="G" pin="P" pad="P"/>
</connects></device></devices></deviceset></devicesets></library></libraries>
<parts>{"".join(parts)}</parts><sheets><sheet><instances>{"".join(instances)}</instances>
<nets><net name="N"><segment>{"".join(pins[:3])}
{wire(0.4, 0, 10, 0)}{wire(-0.4, 0, -10, 0)}{wire(0, 0.4, 0, 10)}
{dot}{pins[3]}
{wire(0, -0.4, 0, -10)}{dot}</segment></net>
<net name="F"><segment>{"".join(pins[4:])}
{wire(-5, -5, -5, 5)}{wire(-5, 5, 5, 5)}</segment></net>
</nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board><libraries>{library}</library></libraries>
<elements>{"".join(elements)}</elements><signals><signal name="N">{"".join(refs[:4])}
{wire(0, 0, 5, 0, 1)}{wire(5, 0, 10, 0, 1)}{wire(10, 0, 10, 5, 1)}{wire(10, 0, 10, -5, 1)}
</signal><signal name="F">{"".join(refs[4:])}</signal></signals></board></drawing></eagle>"""
    return damaged.encode(), board.encode()


def test_all_arms_only_is_not_a_marker_assignment(api):
    report = api.review(*sample())
    assert report["status"] == "refused" and report["preserved_markers"] == 2
    assert report["subsets"]["complete"] == [15]
    assert report["matched_before"] == 1 and report["conditional_pairs"] == 7
    assert report["board"]["pairs_after_single_graph_cut"] == [2, 3, 3, 3]
    assert report["preserved_crossings"] == 2 and report["inverse"]
    assert not any(
        report[k]
        for k in (
            "marker_identity_resolved",
            "write_authorized",
            "projection_authorized",
            "engineering_verified",
        )
    )
    assert not set(report) & {"edits", "plan", "candidate", "assignment"}


@pytest.mark.parametrize(
    "replacement",
    [
        b"",
        DOT + DOT,
        b'<junction x="0" y="1"/>',
        b'<junction x="0" y="0" grouprefs="Q"/>',
        b'<junction y="0" x="0"/>',
    ],
)
def test_no_erased_displaced_extra_or_changed_marker(api, replacement):
    damaged, board = sample()
    with pytest.raises(ValueError):
        api.review(damaged.replace(DOT, replacement, 1), board)


@pytest.mark.parametrize(
    "before,after",
    [
        (b'layer="1"/>\n<wire', b'layer="16"/>\n<wire'),
        (b'x2="5" y2="0"', b'x2="5.01" y2="0"'),
        (b'<signal name="F">', b'<signal name="F"><via x="5" y="0" extent="1-16" drill="0.3"/>'),
        (b'<signal name="N">', b'<signal name="N"><polygon layer="1"/>'),
        (b'width="0.2032"', b'width="0.2032" curve="-90"'),
    ],
)
def test_no_name_or_pour_based_shortcut(api, before, after):
    damaged, board = sample()
    assert before in board
    with pytest.raises(ValueError):
        api.review(damaged, board.replace(before, after, 1))


def test_order_free_vector_registration_does_not_hide_drift(api):
    lines = [((0, 0), (0, 1)), ((0, 1), (1, 1))]
    observed = [((5, 7), (2, 7)), ((2, 7), (2, 4))]
    project, result = api._fit(lines, observed, 3)
    assert result["matched"] == 2 and project((0.5, 0.5)) == (3.5, 5.5)
    assert api._compare(lines, [lines[0], ((0, 1), (1.55, 1))])["matched"] == 1
    with pytest.raises(ValueError, match="ambiguous"):
        api._compare(lines, lines + [lines[0]])
    with pytest.raises(ValueError, match="ambiguous"):
        api._compare(lines + [lines[0]], lines)
    with pytest.raises(ValueError, match="missing controls"):
        api._fit(lines, observed[1:], 3)


def test_unlocked_publication_never_reaches_parser(api):
    with pytest.raises(ValueError, match="publication"):
        api._publication(*sample(), b"other", api.sha(b"other"))


def test_land_geometry_requires_both_libraries(api):
    damaged, board = sample()
    with pytest.raises(ValueError, match="terminal geometry"):
        api.review(damaged, board.replace(b'dx="0.5"', b'dx="0.51"'))


def test_dots_alone_cannot_prove_centerline_continuity(api):
    green = (0.0, 0.501960784, 0.0)
    r = 1.56
    h = r * 0.55228475

    def p(x, y):
        return 200 + x, 400 + y

    path = [
        ("m", p(r, 0)),
        ("c", p(r, h), p(h, r), p(0, r)),
        ("c", p(-h, r), p(-r, h), p(-r, 0)),
        ("c", p(-r, -h), p(-h, -r), p(0, -r)),
        ("c", p(h, -r), p(r, -h), p(r, 0)),
        ("h",),
    ]
    circle = {
        "stroke": True,
        "fill": True,
        "linewidth": 0,
        "stroking_color": green,
        "non_stroking_color": green,
        "path": path,
    }
    wires = [
        ((0.4, 0), (10, 0)),
        ((-0.4, 0), (-10, 0)),
        ((0, 0.4), (0, 10)),
        ((0, -0.4), (0, -10)),
        ((-5, -5), (-5, 5)),
        ((-5, 5), (5, 5)),
    ]

    def line(a, b):
        return {
            "stroking_color": green,
            "linewidth": 0.48,
            "stroke": True,
            "pts": [p(-3.04 * y, -3.04 * x) for x, y in (a, b)],
        }

    page = SimpleNamespace(
        curves=[circle, circle],
        lines=[line((0, 0) if i < 4 else a, b) for i, (a, b) in enumerate(wires)],
    )

    def run():
        return api._schematic(page, wires, range(4), (0, 0))

    assert run()["estimated_tips_inside_ink"] == 4
    page.curves.pop()
    with pytest.raises(ValueError, match="printed marks"):
        run()
    page.curves.append(circle)
    page.lines[0] = line(*wires[0])
    with pytest.raises(ValueError, match="missing controls"):
        run()
    path[1] = ("c", p(r, h + 0.03), p(h, r), p(0, r))
    with pytest.raises(ValueError, match="different circle"):
        run()
