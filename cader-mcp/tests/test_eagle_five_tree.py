"""Synthetic, locally generated EAGLE XML. No prior drawing or CAD dependency."""

import importlib
import inspect
from decimal import localcontext
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_five_tree")


def wire(p, q, layer=91):
    return f'<wire x1="{p[0]}" y1="{p[1]}" x2="{q[0]}" y2="{q[1]}" width="0.15" layer="{layer}"/>'


def sample(*, reverse=False, shared=False, crossing=False):
    # A separate, straight PCB trace through five pad centres bears no
    # resemblance to the branched schematic drawing. Also keep a second net.
    x = -4 if crossing else 40
    locations = {
        "A": (-10, 0),
        "B": (0, -10),
        "C": (0, 10),
        "D": (10, 10),
        "E": (20, 0),
        "F": (x, -4),
        "G": (x, 4),
    }
    center = (0, 0)
    tee = (10, 0)
    edges = [
        (locations["A"], center),
        (center, locations["B"]),
        (locations["C"], center),
        (center, tee),
        (tee, locations["D"]),
        (tee, locations["E"]),
    ]
    if reverse:
        edges = [(q, p) for p, q in edges]
    packages = []
    symbols = []
    models = []
    for kind in ("K", "J"):
        shapes = '<smd name="1" x="0" y="0" dx="1" dy="1" layer="1"/>'
        pins = '<pin name="P" x="0" y="0"/>'
        joins = '<connect gate="G" pin="P" pad="1"/>'
        if kind == "J":
            shapes += '<smd name="2" x="10" y="0" dx="1" dy="1" layer="1"/>'
            pins += '<pin name="Q" x="10" y="-10"/>'
            joins += '<connect gate="G" pin="Q" pad="2"/>'
        packages.append(f'<package name="{kind}">{shapes}</package>')
        symbols.append(f'<symbol name="{kind}">{pins}</symbol>')
        models.append(
            f'<deviceset name="{kind}"><gates><gate name="G" symbol="{kind}"/></gates>'
            f'<devices><device name="" package="{kind}"><connects>{joins}</connects>'
            "</device></devices></deviceset>"
        )
    library = f'<libraries><library name="L"><packages>{"".join(packages)}</packages>'
    parts = []
    placed = []
    elements = []
    nets = []
    signals = []
    for n, (key, (a, c)) in enumerate(locations.items()):
        if shared and key == "E":
            continue
        kind = "J" if shared and key == "D" else "K"
        parts.append(f'<part name="{key}" library="L" deviceset="{kind}" device=""/>')
        placed.append(f'<instance part="{key}" gate="G" x="{a}" y="{c}"/>')
        elements.append(
            f'<element name="{key}" package="{kind}" library="L" value="" x="{n * 10}" y="0"/>'
        )
    for name, owners, spans, tracks in [
        ("N", "ABCDE", edges, range(0, 40, 10)),
        ("V", "FG", [(locations["F"], locations["G"])], [50]),
    ]:
        nets.append(f'<net name="{name}"><segment>')
        signals.append(f'<signal name="{name}">')
        for owner in owners:
            key, pin, pad = ("D", "Q", "2") if shared and owner == "E" else (owner, "P", "1")
            nets.append(f'<pinref part="{key}" gate="G" pin="{pin}"/>')
            signals.append(f'<contactref element="{key}" pad="{pad}"/>')
        if name == "N":
            nets.extend(['<junction x="0" y="0"/>', '<junction x="10" y="0"/>'])
        nets.extend(wire(a, c) for a, c in spans)
        signals.extend(wire((i, 0), (i + 10, 0), 1) for i in tracks)
        nets.append("</segment></net>")
        signals.append("</signal>")
    source = f"""<eagle><drawing><schematic>{library}
<symbols>{"".join(symbols)}</symbols>
<devicesets>{"".join(models)}</devicesets></library></libraries>
<parts>{"".join(parts)}</parts><sheets><sheet><instances>{"".join(placed)}</instances>
<nets>{chr(10).join(nets)}</nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board>{library}</library></libraries>
<elements>{"".join(elements)}</elements>
<signals>{"".join(signals)}</signals></board></drawing></eagle>"""
    # Hard-coded expected axes, independent of the candidate algorithm.
    suffix = ("1", "2") if reverse else ("2", "1")
    injection = {
        0: ("x" + suffix[0], "0", "-0.4"),
        1: ("y" + suffix[1], "0", "-0.4"),
        2: ("y" + suffix[0], "0", "0.4"),
        3: ("x" + suffix[1], "0", "0.4"),
    }
    damaged = source
    for i, (field, old, new) in injection.items():
        row = wire(*edges[i])
        damaged = damaged.replace(row, row.replace(f'{field}="{old}"', f'{field}="{new}"'))
    return damaged.encode(), board.encode(), source.encode(), injection


@pytest.mark.parametrize("reverse", [False, True])
def test_exact_candidate_and_separate_grader(api, reverse):
    trial = sample(reverse=reverse)
    bad, board, original, injection = trial
    assert list(inspect.signature(api.simulate).parameters) == ["damaged", "board"]
    with localcontext() as ctx:
        ctx.prec = 3
        fixed, edits, stats = api.simulate(bad, board)
    assert fixed == original and api.sheet.patch(fixed, injection) == bad
    assert edits == {i: (field, b, a) for i, (field, a, b) in injection.items()}
    assert stats["status"] == "candidate" and "post_reveal" not in stats
    assert stats["missing_pairs"] == 9 and stats["secondary_junctions"] == 1
    assert stats["complete_masks"] == [15] and stats["subsets_tested"] == 16
    assert stats["route"] == {
        "terminals": 5,
        "trace_edges": 4,
        "edge_cuts": 4,
        "unmodeled_signal_polygons": 0,
    }
    outcome = api.grade(*trial)
    assert outcome["post_reveal"] and outcome["exact_inverse"] and outcome["edits"] == 4
    assert outcome["status"] == "recovered" and outcome["review_only"]
    assert not any(
        outcome[f]
        for f in (
            "write_authorized",
            "projection_authorized",
            "engineering_verified",
            "electrical_verified",
        )
    )
    devices, pads, _ = api.boards._inventory(bad, board)
    with pytest.raises(ValueError, match="unverified four-arm contact"):
        api.sheet.repair(bad, devices, pads, api.sheet.D("0.6"))
    with pytest.raises(ValueError, match="target inventory"):
        api.branches.simulate(bad, board)


def test_every_partial_and_clean_sheet_refused(api):
    bad, board, _, _ = sample()
    _, edits, _ = api.simulate(bad, board)
    for mask in range(1, 16):
        partial = api.sheet.patch(bad, {i: e for i, e in edits.items() if mask & (1 << i)})
        with pytest.raises(ValueError):
            api.simulate(partial, board)


@pytest.mark.parametrize(
    ("kwargs", "pattern"), [({"shared": True}, "five-device"), ({"crossing": True}, "foreign line")]
)
def test_other_trees_not_promoted(api, kwargs, pattern):
    trial = sample(**kwargs)
    with pytest.raises(ValueError, match=pattern):
        api.simulate(*trial[:2])
    outcome = api.grade(*trial)
    assert outcome["post_reveal"] and outcome["status"] == "refused"
    assert not outcome["write_authorized"]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ('<junction x="0" y="0"/>', ""),
        ('<junction x="10" y="0"/>', ""),
        ('<junction x="0" y="0"/>', '<junction x="0" y="0"/><junction x="0" y="0"/>'),
        ('<junction x="10" y="0"/>', '<junction x="10" y="0"/><label x="10" y="0"/>'),
        ('width="0.15"', 'width="0.15" curve="90"'),
        ('width="0.15"', 'width="0.5"'),
        ('x2="-0.4"', 'x2="-0.8"'),
        ('x2="-0.4"', 'x2="NaN"'),
        ('x2="-0.4"', 'x2="1e-999999"'),
        ("</sheets>", "<sheet/></sheets>"),
        ("</segment>", "</segment><segment/>"),
        ('<pinref part="A" gate="G" pin="P"/>', ""),
        ("</sheet>", wire((90, 90), (91, 90)) + "</sheet>"),
    ],
)
def test_invalid_schematic(api, before, after):
    bad, board, _, _ = sample()
    assert before.encode() in bad
    with pytest.raises(ValueError):
        api.simulate(bad.replace(before.encode(), after.encode(), 1), board)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ('<contactref element="B" pad="1"/>', ""),
        ('<contactref element="B" pad="1"/>', '<contactref element="A" pad="1"/>'),
        ('dx="1"', 'dx="2"'),
        ('layer="1"', 'layer="16"'),
        ('x="30" y="0"', 'x="31" y="0"'),
        (wire((10, 0), (20, 0), 1), ""),
        (wire((10, 0), (20, 0), 1), wire((10, 0), (20, 0), 19)),
        (wire((10, 0), (20, 0), 1), wire((10, 0), (20, 0), 1).replace("/>", ' curve="90"/>')),
        ("</signal>", wire((20, 0), (20, 7), 1) + "</signal>"),
        ("</signal>", wire((20, 0), (30, 0), 1) + "</signal>"),
        ("</signal>", wire((90, 0), (95, 0), 1) + "</signal>"),
        ("</signal>", '<polygon layer="1"/></signal>'),
        ("<signals>", "<signals>" + wire((0, 0), (30, 0), 1)),
        (wire((0, 0), (10, 0), 1), wire((0, 0), (10, 0), 1).replace("/>", ">unexpected</wire>")),
        ('<signal name="V">', '<signal name="V">' + wire((5, -2), (5, 2), 1)),
        ('<signal name="V">', '<signal name="V">' + wire((5, 0), (8, 0), 1)),
    ],
)
def test_missing_conflicting_or_nonessential_board_evidence(api, before, after):
    bad, board, _, _ = sample()
    assert before.encode() in board
    with pytest.raises(ValueError):
        api.simulate(bad, board.replace(before.encode(), after.encode(), 1))


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\x00legacy",
        b"<eagle>",
        b"<!ENTITY s 'x'>",
        pytest.param(b"x" * (2**21), id="oversized"),
        None,
    ],
)
def test_untrusted_inputs(api, data):
    bad, board, _, _ = sample()
    for inputs in ((data, board), (bad, data)):
        with pytest.raises(ValueError):
            api.simulate(*inputs)


def test_grader_rejects_invalid_ground_truth_and_wrong_candidates(api, monkeypatch):
    bad, board, original, inj = sample()
    with pytest.raises(ValueError):
        api.grade(bad, board, b"<eagle>", inj)
    with pytest.raises(ValueError):
        api.grade(bad, board, original + b"\n", inj)
    with pytest.raises(ValueError):
        api.grade(bad, board, original, dict(list(inj.items())[:3]))
    forged = {**inj, 0: ("x2", "0", "-0.3")}
    with pytest.raises(ValueError, match="natural four-arm"):
        api.grade(api.sheet.patch(original, forged), board, original, forged)
    fixed, edits, stats = api.simulate(bad, board)
    for fake in ((fixed + b" ", edits, stats), (fixed, {}, stats)):

        def wrong(damaged, pcb, answer=fake):
            assert damaged == bad and pcb == board
            return answer

        monkeypatch.setattr(api, "simulate", wrong)
        with pytest.raises(AssertionError, match="incorrect recovery"):
            api.grade(bad, board, original, inj)


def test_unmodeled_polygon_is_counted_and_never_supplies_a_track(api):
    bad, board, original, _ = sample()
    extra = (
        b'<signal name="V"><polygon layer="16" width="0.16">'
        b'<vertex x="50" y="0"/><vertex x="50" y="3"/><vertex x="53" y="1"/></polygon>'
    )
    board = board.replace(b'<signal name="V">', extra)
    fixed, _, stats = api.simulate(bad, board)
    assert fixed == original and stats["route"]["unmodeled_signal_polygons"] == 1
    assert not stats["electrical_verified"]
    with pytest.raises(ValueError):
        api.simulate(bad, board.replace(wire((10, 0), (20, 0), 1).encode(), b""))


def test_electrical_subsets_are_checked_even_when_faults_survive(api, monkeypatch):
    monkeypatch.setattr(
        api.four,
        "_subsets",
        lambda *_: {"matched_pairs": [0] * 16, "complete": [7, 15], "fault_free": [15]},
    )
    with pytest.raises(ValueError, match="ambiguous"):
        api.simulate(*sample()[:2])
