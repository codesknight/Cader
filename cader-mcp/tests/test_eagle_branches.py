"""Post-reveal branch controls with synthetic EAGLE XML. No CAD dependencies."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_branches")


def sample(*, double=False, split=False, x=-5):
    """Three direct leads plus one subtree. The supply has two remote witnesses."""
    center, turn, second = (0, 0), (10, 0), (15, 0)
    owners = {"A": (-10, 0), "B": (0, -10), "C": (0, 10), "D": (10, 10)}
    conductors = [
        (owners["A"], center),
        (center, owners["B"]),
        (center, owners["C"]),
        (turn, center),
        (turn, owners["D"]),
    ]
    dots = [center, turn]
    if double:
        owners["E"] = (15, 10)
        dots.append(second)
        conductors.extend([(turn, second), (second, (20, 0)), (second, owners["E"])])
    else:
        conductors.append((turn, (20, 0)))
    pins = [(p, "P") for p in owners] + [("D", "Q")]
    segments = [("N", pins, conductors, dots)]
    for i, (a, b) in enumerate(
        [
            ((x, 3), (x, -3)),
            ((8, 5), (17, 5)),
            ((12, -3), (12, 3)),
            ((31, -5), (31, 5)),
            ((41, -5), (41, 5)),
        ]
    ):
        lead, port = f"F{i}", f"S{i}"
        owners[lead] = a
        owners[port] = b
        wires = [(a, (31, 0)), ((31, 0), b)] if split and i == 3 else [(a, b)]
        segments.append(("V", [(lead, "P"), (port, "V")], wires, []))
    packages = (
        '<packages><package name="K"><smd name="1"/></package>'
        '<package name="J"><smd name="1"/><smd name="2"/></package></packages>'
    )
    parts, instances, elements = [], [], []
    for name, (px, py) in owners.items():
        supply = name.startswith("S")
        kind = "V" if supply else "D" if name == "D" else "K"
        parts.append(f'<part name="{name}" library="L" deviceset="{kind}" device=""/>')
        instances.append(f'<instance part="{name}" gate="G" x="{px}" y="{py}"/>')
        if not supply:
            package = "J" if name == "D" else "K"
            elements.append(f'<element name="{name}" library="L" package="{package}" value=""/>')
    nets, signals = [], []
    for net in ("N", "V"):
        nets.append(f'<net name="{net}">')
        signals.append(f'<signal name="{net}">')
        for key, refs, edges, marks in segments:
            if key != net:
                continue
            nets.append("<segment>")
            for name, pin in refs:
                nets.append(f'<pinref part="{name}" gate="G" pin="{pin}"/>')
                if pin != "V":
                    pad = 2 if pin == "Q" else 1
                    signals.append(f'<contactref element="{name}" pad="{pad}"/>')
            for px, py in marks:
                nets.append(f'<junction x="{px}" y="{py}"/>')
            for (a, b), (c, d) in edges:
                nets.append(f'<wire x1="{a}" y1="{b}" x2="{c}" y2="{d}" layer="91"/>')
            nets.append("</segment>")
        nets.append("</net>")
        signals.append("</signal>")
    source = f"""<eagle><drawing><schematic><libraries><library name="L">{packages}
<symbols><symbol name="K"><pin name="P" x="0" y="0"/></symbol>
<symbol name="D"><pin name="P" x="0" y="0"/><pin name="Q" x="10" y="-10"/></symbol>
<symbol name="V"><pin name="V" direction="sup" x="0" y="0"/></symbol></symbols>
<devicesets>
<deviceset name="K"><gates><gate name="G" symbol="K"/></gates>
<devices><device name="" package="K"><connects>
<connect gate="G" pin="P" pad="1"/></connects></device></devices></deviceset>
<deviceset name="D"><gates><gate name="G" symbol="D"/></gates>
<devices><device name="" package="J"><connects>
<connect gate="G" pin="P" pad="1"/><connect gate="G" pin="Q" pad="2"/>
</connects></device></devices></deviceset>
<deviceset name="V"><gates><gate name="G" symbol="V"/></gates>
<devices><device name=""/></devices></deviceset>
</devicesets></library></libraries><parts>{"".join(parts)}</parts>
<sheets><sheet><instances>{"".join(instances)}</instances>
<nets>{chr(10).join(nets)}</nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board><libraries><library name="L">{packages}</library>
</libraries><elements>{"".join(elements)}</elements>
<signals>{"".join(signals)}</signals></board></drawing></eagle>"""
    return source.encode(), board.encode()


def damaged(api, **kwargs):
    source, board = sample(**kwargs)
    edits = {
        0: ("x2", "0", "-0.4"),
        1: ("y1", "0", "-0.4"),
        2: ("y1", "0", "0.4"),
        3: ("x2", "0", "0.4"),
    }
    return api.sheet.patch(source, edits), board


def test_frozen_first_mark_is_distinct_from_prior_direct_lead_cases(api):
    assert len(api.previous.P372) == 35 and len(api.DAMAGE) == len(set(api.DAMAGE.values())) == 6
    assert {k for k in api.DAMAGE if k.startswith(api.MIC)} == api.previous.DAMAGE.keys()
    assert not set(api.DAMAGE.values()) & set(api.previous.DAMAGE.values())
    assert api.DAMAGE.keys() < api.previous.P372.keys()


@pytest.mark.parametrize("double", [False, True])
def test_exact_reversible_tree_after_prior_refusals(api, double):
    bad, board = damaged(api, double=double)
    devices, pads, _ = api.boards._inventory(bad, board)
    with pytest.raises(ValueError, match="unverified four-arm contact"):
        api.sheet.repair(bad, devices, pads, api.contacts.LIMIT)
    with pytest.raises(ValueError):
        api.previous.simulate(bad, board)
    with pytest.raises(ValueError):
        api.previous.fanout.simulate(bad, board)
    fixed, edits, stats = api.simulate(bad, board)
    assert fixed == sample(double=double)[0]
    assert set(edits) == {0, 1, 2, 3}
    assert stats == {"crossings": 3 + double, "missing": 9 + 3 * double, "matched": 20 + 5 * double}
    assert api.sheet.patch(fixed, api._inverse(edits)) == bad


def test_unmarked_supply_paths_must_have_two_independent_one_wire_witnesses(api):
    # Electrically continuous, but a split lead no longer counts as an independent witness.
    with pytest.raises(ValueError, match="insufficient independent supply paths"):
        api.simulate(*damaged(api, split=True))


def test_unmarked_cross_between_two_distant_supply_segments_is_ambiguous(api):
    source, board = damaged(api)
    # Neither the four gaps nor their existing intersections change. The
    # longer supply edge now crosses another branch of its own net.
    source = source.replace(
        b'part="S2" gate="G" x="12" y="3"', b'part="S2" gate="G" x="12" y="7"'
    ).replace(b'x2="12" y2="3"', b'x2="12" y2="7"')
    with pytest.raises(ValueError, match="additional supply contact"):
        api.simulate(source, board)


@pytest.mark.parametrize("x", [-12, -10, -9.7, -0.8, -0.4, -0.2, 0, 10])
def test_missing_endpoint_nearby_overlapping_and_gap_crossings_are_blocked(api, x):
    with pytest.raises(ValueError):
        api.simulate(*damaged(api, x=x))


@pytest.mark.parametrize(
    "mode",
    [
        "duplicate_center",
        "duplicate_fork",
        "unmarked_fork",
        "spare_mark",
        "occupied_fork",
        "coincident_anchor",
        "foreign_pin",
        "crossing_pin",
        "supply_label",
        "wrong_supply",
        "junction_at_crossing",
        "foreign_label_at_gap",
        "overlap",
        "cycle",
        "short_dangling",
        "second_gap",
        "third_wire",
        "multi_pad",
        "missing_pad",
        "swapped_pads",
        "wrong_device",
    ],
)
def test_ambiguous_contacts_and_mapping_conflicts_do_not_produce_edits(api, mode):
    source, board = damaged(api)
    center = b'<junction x="0" y="0"/>'
    fork = b'<junction x="10" y="0"/>'
    if mode == "duplicate_center":
        source = source.replace(center, center * 2)
    elif mode == "duplicate_fork":
        source = source.replace(fork, fork * 2)
    elif mode == "unmarked_fork":
        source = source.replace(fork, b"")
    elif mode == "spare_mark":
        source = source.replace(fork, fork + b'<junction x="1" y="0"/>')
    elif mode in ("occupied_fork", "coincident_anchor", "foreign_pin", "crossing_pin"):
        dx, dy = {
            "occupied_fork": (0, -10),
            "coincident_anchor": (0, 0),
            "foreign_pin": (0, -4),
            "crossing_pin": (0, -5),
        }[mode]
        extra = f'<pin name="spare" x="{dx}" y="{dy}"/>'.encode()
        source = source.replace(b'<pin name="Q"', extra + b'<pin name="Q"')
    elif mode == "supply_label":
        source = source.replace(b'<pinref part="S0"', b'<label x="-5" y="-3"/><pinref part="S0"')
    elif mode == "wrong_supply":
        source = source.replace(b'net name="V"', b'net name="Z"')
        board = board.replace(b'signal name="V"', b'signal name="Z"')
    elif mode == "junction_at_crossing":
        source = source.replace(b'<pinref part="S0"', b'<junction x="-5" y="0"/><pinref part="S0"')
    elif mode == "foreign_label_at_gap":
        source = source.replace(b'<pinref part="F1"', b'<label x="0.1" y="0"/><pinref part="F1"')
    elif mode in ("overlap", "cycle", "short_dangling", "third_wire"):
        segments = {
            "overlap": [(10, 0, 10, 2)],
            "cycle": [(10, 10, 20, 10), (20, 10, 20, 0)],
            "short_dangling": [(10, 0, 10, -1)],
            "third_wire": [(-5, 0, -6, 0)],
        }
        wires = b"".join(
            f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" layer="91"/>\n'.encode()
            for x, y, u, v in segments[mode]
        )
        source = source.replace(b"</segment>", wires + b"</segment>", 1)
    elif mode == "second_gap":
        source = source.replace(b'x1="10" y1="0" x2="10"', b'x1="10" y1="0.2" x2="10"')
    elif mode == "multi_pad":
        source = source.replace(b'pin="Q" pad="2"', b'pin="Q" pad="1 2"')
    elif mode == "missing_pad":
        board = board.replace(b'<contactref element="D" pad="2"/>', b"")
    elif mode == "swapped_pads":
        board = board.replace(b'element="F2"', b'element="TEMP"')
        board = board.replace(b'element="B"', b'element="F2"').replace(
            b'element="TEMP"', b'element="B"'
        )
    elif mode == "wrong_device":
        board = board.replace(
            b'element name="D" library="L" package="J"', b'element name="D" library="L" package="K"'
        )
    assert (source, board) != damaged(api)
    with pytest.raises(ValueError):
        api.simulate(source, board)


@pytest.mark.parametrize("mode", ["changed_crossing", "broken_inverse", "audit_drift"])
def test_final_reread_and_rollback_are_required(api, monkeypatch, mode):
    bad, board = damaged(api)
    if mode == "broken_inverse":
        monkeypatch.setattr(api, "_inverse", lambda _: {})
        reason = "inverse failed"
    else:
        owner, name = (api, "_crossings") if mode == "changed_crossing" else (api.lands, "audit")
        original = getattr(owner, name)
        calls = []

        def observed(*args):
            value = original(*args)
            calls.append(value)
            return value if len(calls) == 1 else {}

        monkeypatch.setattr(owner, name, observed)
        reason = "changed crossing" if mode == "changed_crossing" else "incomplete recovery"
    with pytest.raises(ValueError, match=reason):
        api.simulate(bad, board)


def register(api, monkeypatch, name="t"):
    source, board = sample()
    bad, _ = damaged(api)
    pair = api.sha(source), api.sha(board)
    monkeypatch.setattr(api.previous, "P372", {name: pair})
    monkeypatch.setattr(api, "DAMAGE", {name: api.sha(bad)})
    return source, board


def test_unfrozen_source_board_or_damage_is_fatal(api, monkeypatch):
    source, board = register(api, monkeypatch)
    assert api._trial("t", source, board)["status"] == "exact"
    for data, pcb in [(source + b" ", board), (source, board + b" ")]:
        with pytest.raises(ValueError, match="unfrozen input"):
            api._trial("t", data, pcb)
    monkeypatch.setitem(api.DAMAGE, "t", "0" * 64)
    with pytest.raises(ValueError, match="different trial"):
        api._trial("t", source, board)


def test_unexpected_acceptance_or_incorrect_repair_cannot_be_scored(api, monkeypatch):
    key = api.FTDI + "00"
    pair = register(api, monkeypatch, key)
    with pytest.raises(AssertionError, match="duplicate center unexpectedly accepted"):
        api._trial(key, *pair)
    source, board = register(api, monkeypatch)
    monkeypatch.setattr(api, "simulate", lambda *_: (source, {}, {}))
    with pytest.raises(AssertionError, match="incorrect repair"):
        api._trial("t", source, board)


def test_full_original_evidence_precedes_review_and_output_is_pinned(api, monkeypatch, tmp_path):
    source, board = register(api, monkeypatch)
    (tmp_path / "t.sch").write_bytes(source)
    (tmp_path / "t.brd").write_bytes(board)
    expected = {"t": api._trial("t", source, board)}
    raw = json.dumps(expected, indent=2).replace("\n", "\r\n").encode()
    monkeypatch.setattr(api, "REFERENCE", api.sha(raw))
    digest = api.DAMAGE["t"]
    baseline = {"digest": digest, "recovery": "refused"}
    paired = {"digest": digest, "status": "refused"}

    def earlier(folder, root):
        assert folder == tmp_path
        root.mkdir()
        for file, field, value in (("audit", "natural", baseline), ("fanout", "trials", paired)):
            data = {"t": {"admitted": True, field: [value]}}
            (root / (file + ".json")).write_text(json.dumps(data))

    monkeypatch.setattr(api.previous, "measure", earlier)
    out = tmp_path / "out"
    assert api.measure(tmp_path, out) == expected
    assert (out / "branches.json").read_bytes() == raw
    with pytest.raises(FileExistsError):
        api.measure(tmp_path, out)
    paired["status"] = "recovered"
    with pytest.raises(ValueError, match="different first-round evidence"):
        api.measure(tmp_path, tmp_path / "changed")
    paired["status"] = "refused"
    monkeypatch.setattr(api, "REFERENCE", "0" * 64)
    with pytest.raises(ValueError, match="different post-reveal result"):
        api.measure(tmp_path, tmp_path / "changed-result")
