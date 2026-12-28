"""Robo-Badge post-reveal controls. No external corpus, PDF, model or CAD needed."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_robo")


DOT = '<junction x="0" y="0"/>'
STACK = '<designrules><param name="layerSetup" value="(1*16)"/></designrules>'


def wire(x, y, u, v, layer=91):
    width = "0.1524" if layer == 91 else "0.4064"
    return f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" width="{width}" layer="{layer}"/>\n'


def sample(cross=False):
    points = [(0, 10), (0, -10), (-5, 5), (5, 5)]
    if cross:
        points = [(10, 0), (-10, 0), (0, 10), (0, -10), (-8, 4), (8, 4), (-4, -8)]
    parts, inst, els, pins, contacts = [], [], [], [], []
    for j, (x, y) in enumerate(points):
        device = "S" if cross or not j else "T"
        parts.append(f'<part name="A{j}" library="L" deviceset="K" device="{device}"/>')
        inst.append(f'<instance part="A{j}" gate="G" x="{x}" y="{y}"/>')
        els.append(
            f'<element name="A{j}" library="L" package="{device}" value="" x="{4 * j}" y="0"/>'
        )
        pins.append(f'<pinref part="A{j}" gate="G" pin="P"/>')
        contacts.append(f'<contactref element="A{j}" pad="P"/>')
    library = """<library name="L"><packages><package name="S">
<smd name="P" x="0" y="0" dx="0.5" dy="0.5" layer="1"/></package>
<package name="T"><pad name="P" x="0" y="0" drill="0.8" diameter="1.3" shape="square"/>
</package></packages>"""
    devices = "".join(
        f'<device name="{c}" package="{c}"><connects><connect gate="G" pin="P" pad="P"/>'
        "</connects></device>"
        for c in "ST"
    )
    main = f"""<net name="N"><segment>{"".join(pins[:4])}{DOT}
{wire(0, 0.4, 0, 10)}{wire(0, -0.4, 0, -10)}{wire(-0.4, 0, -5, 0)}{wire(-5, 0, -5, 5)}
{wire(0.4, 0, 5, 0)}{wire(5, 0, 5, 5)}</segment></net>"""
    extra = wire(4, 0, 4, 0.464, 16) + wire(4, 0.464, 3.978, 0.486, 16)
    if cross:
        main = f"""<net name="N"><segment>{"".join(pins[:3])}
{wire(0.4, 0, 10, 0)}{wire(-0.4, 0, -10, 0)}{wire(0, 0.4, 0, 10)}{DOT}{pins[3]}
{wire(0, -0.4, 0, -10)}{DOT}</segment></net>
<net name="H"><segment>{"".join(pins[4:])}
{wire(-8, 4, -4, 4)}{wire(-4, 4, 8, 4)}{wire(-4, 4, -4, -8)}
<junction x="-4" y="4"/></segment></net>"""
        extra = f"""</signal><signal name="H">{"".join(contacts[4:])}
{wire(16, 0, 20, 0, 1)}{wire(20, 0, 24, 0, 1)}"""
    damaged = f"""<eagle><drawing><schematic><libraries>{library}
<symbols><symbol name="K"><pin name="P" x="0" y="0"/></symbol></symbols>
<devicesets><deviceset name="K"><gates><gate name="G" symbol="K"/></gates>
<devices>{devices}</devices></deviceset></devicesets></library></libraries>
<parts>{"".join(parts)}</parts><sheets><sheet><instances>{"".join(inst)}</instances>
<nets>{main}</nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board><libraries>{library}</library></libraries>
{STACK}<elements>{"".join(els)}</elements>
<signals><signal name="N">{"".join(contacts[:4])}
{wire(0, 0, 4, 0, 1)}{wire(4, 0, 8, 0, 1)}{wire(8, 0, 12, 0, 1)}
{extra}</signal></signals></board></drawing></eagle>"""
    return damaged.encode(), board.encode()


@pytest.mark.parametrize("cross", [False, True])
def test_only_the_complete_coordinate_hypothesis_survives(api, cross):
    result = api.review(*sample(cross))
    assert result["baseline"] == "refused" and result["inverse"]
    assert result["subsets"]["complete"] == result["subsets"]["fault_free"] == [15]
    assert result["preserved_crossings"] == (2 if cross else 0)
    assert result["preserved_markers"] == (2 if cross else 1)
    assert result["board"]["routes"]["N"]["lost_pairs_by_single_top_cut"] == [3, 3, 4]
    if cross:
        assert result["board"]["routes"]["H"]["top_pairs"] == 3
    else:
        tail = result["board"]["routes"]["N"]["bottom_tail"]
        assert tail["centreline_inside_square"] and not tail["width_inside_square"]
        assert tail["max_overhang_mm"] == "0.0392" and not tail["used_for_connectivity"]
    assert not result["marker_identity_resolved"] and not result["projection_authorized"]
    assert not result["write_authorized"] and not result["electrical_verified"]
    assert not set(result) & {"candidate", "plan", "edits", "assignment"}


@pytest.mark.parametrize(
    ("cross", "before", "after"),
    [
        (False, DOT, DOT * 2),
        (False, DOT, '<junction x="0" y="0" grouprefs="foreign"/>'),
        (False, 'x1="-0.4"', 'x1="-0.3"'),
        (False, 'x2="-5" y2="5"', 'x2="5" y2="0"'),
        (False, 'x2="5" y2="5"', 'x2="4" y2="5"'),
        (True, DOT, ""),
        (True, DOT, '<junction y="0" x="0"/>'),
        (True, DOT, '<junction x="0" y="1"/>'),
        (True, DOT, '<junction x="0" y="0" grouprefs="other"/>'),
        (True, '<junction x="-4" y="4"/>', '<junction x="-4" y="0"/>'),
        (True, '<junction x="-4" y="4"/>', '<junction x="-4" y="4"/>' * 2),
        (True, 'x2="-4" y2="-8"', 'x2="-4" y2="0"'),
    ],
)
def test_ambiguous_marks_shortfall_or_crossing_is_rejected(api, cross, before, after):
    damaged, board = sample(cross)
    assert before.encode() in damaged
    with pytest.raises(ValueError):
        api.review(damaged.replace(before.encode(), after.encode(), 1), board)


@pytest.mark.parametrize(
    ("cross", "before", "after"),
    [
        (False, "1*16", "1+2*15+16"),
        (False, 'shape="square"', 'shape="round"'),
        (False, 'diameter="1.3"', 'diameter="1.4"'),
        (False, wire(4, 0, 8, 0, 1), ""),
        (False, wire(4, 0, 8, 0, 1), wire(4, 0, 8, 0, 16)),
        (False, wire(4, 0, 8, 0, 1), wire(4, 0, 8, 0, 1) * 2),
        (False, wire(4, 0, 8, 0, 1), wire(4, 0, 8, 0, 1) + '<polygon layer="1"/>'),
        (False, wire(4, 0.464, 3.978, 0.486, 16), ""),
        (False, wire(4, 0.464, 3.978, 0.486, 16), wire(4, 0.464, 4, 0.65, 16)),
        (False, wire(4, 0.464, 3.978, 0.486, 16), wire(4, 0.464, 8, 0, 16)),
        (True, wire(16, 0, 20, 0, 1), ""),
        (True, wire(16, 0, 20, 0, 1), wire(12, 0, 20, 0, 1)),
        (True, wire(16, 0, 20, 0, 1), wire(16, 0, 20, 0, 19)),
        (True, wire(16, 0, 20, 0, 1), wire(16, 0, 20, 0, 1) + wire(0, 0.1, 1, 0.1, 1)),
    ],
)
def test_board_must_independently_support_both_nets_and_all_layers(api, cross, before, after):
    damaged, board = sample(cross)
    assert before.encode() in board
    with pytest.raises(ValueError):
        api.review(damaged, board.replace(before.encode(), after.encode(), 1))


def test_rotated_foreign_pads_form_obstacles_only(api):
    xml = """<board><libraries><library name="L"><packages><package name="PAD-WEARABLE">
    <pad name="1" x="0" y="0" drill="2.5" diameter="3.81"/>
    <smd name="2" x=".5" y="0" dx="5" dy="4" layer="1"/>
    <smd name="3" x=".5" y="0" dx="5" dy="4" layer="16"/>
    </package></packages></library></libraries><elements>
    <element name="E" library="L" package="PAD-WEARABLE" rot="R67" x="2" y="1"/>
    </elements></board>"""
    board = api.sheet.ET.fromstring(xml)
    pads, bounds = api._obstacles(board, set())
    assert not pads and len(bounds) == 3
    assert bounds["E", "2"] == ({("1", (2, 1)), ("16", (2, 1))}, (5, 5))
    assert board.find("elements/element").get("rot") == "R67"
    with pytest.raises(ValueError, match="oblique"):
        api._obstacles(board, {("E", "2")})
    with pytest.raises(ValueError, match="oblique"):
        api._obstacles(api.sheet.ET.fromstring(xml.replace("PAD-WEARABLE", "other")), set())


def test_doubled_via_rings_cannot_hide_a_missing_or_moved_centre(api):
    anchors = [(0, 0), (1, 3), (2, 1)]
    drawn = [(5.668 * x + 12, 5.668 * y + 15) for x, y in anchors] * 2
    _, error = api._register(anchors, drawn)
    assert error == 0
    for wrong in [drawn[1:], drawn[1:] + drawn[1:2], drawn[1:] + [(12.1, 15)]]:
        with pytest.raises(ValueError):
            api._register(anchors, wrong)


def test_mismatching_archive_or_pdf_rejected_without_optional_dependencies(api, tmp_path):
    (tmp_path / "freeze.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="frozen record"):
        api.measure(tmp_path)
    with pytest.raises(ValueError, match="release"):
        api.publication(b"%PDF", None, None, None)


@pytest.mark.parametrize(
    "changed", [None, "predictions", "results", "audit", "fanout", "sch", "brd"]
)
def test_public_replay_normalizes_only_scores_and_checks_all_six_files(
    api, tmp_path, monkeypatch, changed
):
    output = tmp_path / "scores"
    output.mkdir()
    payload = {api.NAME: {"natural": [1], "trials": [2]}}
    canonical = (json.dumps(payload) + "\n").encode()
    digests = dict.fromkeys(api.FIRST, api.sha(canonical))
    monkeypatch.setattr(api, "FIRST", digests)
    for stem in digests:
        extra = b" " if stem == changed else b""
        (output / (stem + ".json")).write_bytes(canonical.replace(b"\n", b"\r\n") + extra)
    (tmp_path / api.NAME).parent.mkdir()
    monkeypatch.setattr(api, "PAIR", (api.sha(b"sch\n"), api.sha(b"brd\n")))
    for ext in ("sch", "brd"):
        data = ext.encode() + (b"\r\n" if ext == changed else b"\n")
        (tmp_path / (api.NAME + "." + ext)).write_bytes(data)
    if changed is None:
        assert api._archive(tmp_path, output) == (tmp_path, b"sch\n", b"brd\n", [1], [2])
    else:
        with pytest.raises(ValueError, match="frozen"):
            api._archive(tmp_path, output)
