"""Synthetic tests for counting subsets without writing a repaired drawing."""

import importlib
import inspect
import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_supply_masks")


def wire(x, y, u, v, layer=91):
    return f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" width="0.15" layer="{layer}"/>'


def pair(*, dependent=False, extra=False, crossing=False, shared=False, reverse=False):
    # Left and bottom arms always have device pins. The supply is either
    # behind an inline pin or alone on the top arm. The PCB is independent.
    devices = {
        "Alpha": (-10, 0),
        "Beta": (0, -10),
        "Gamma": (20, 0) if dependent else (0, 10),
        "Delta": (10, 10) if dependent else (10, 0),
        "Peer": (50, 0),
    }
    supplies = {"Local": (0, 10) if dependent else (20, 0), "Remote": (55, 5)}
    body = [(-10, 0, -0.4, 0), (0, -0.4, 0, -10), (0, 10, 0, 0.4), (0.4, 0, 10, 0), (10, 0, 20, 0)]
    if dependent:
        body.append((10, 0, 10, 10))
    local_labels = [] if dependent else ['<label x="18" y="1" size="1" layer="95"/>']
    segments = [
        (["Alpha", "Beta", "Gamma", "Delta", "Local"], [(0, 0), (10, 0)], body, local_labels),
        (["Peer", "Remote"], [], [(50, 0, 55, 0), (55, 0, 55, 5)], []),
    ]
    if extra:
        devices.update({"Short": (70, 0), "Repeat": (80, 0), "Spur": (80, 10)})
        supplies.update({"Touch": (70, 0), "Twice": (90, 0)})
        segments.extend(
            [
                (["Short", "Touch"], [], [], []),
                (
                    ["Repeat", "Spur", "Twice"],
                    [(80, 0)],
                    [(90, 0, 80, 0), (90, 0, 80, 0), (80, 0, 80, 10)],
                    [],
                ),
            ]
        )
    net = "Rail_Confidential"
    groups = {net: segments}
    if crossing:
        devices.update({"U": (-5, -3), "V": (-5, 3)})
        groups["Foreign"] = [(["U", "V"], [], [(-5, -3, -5, 3)], [])]
    order = list(devices)
    owners = {p: (p, "P", "1") for p in devices}
    if shared:
        # One package owns three different physical pins across two arms.
        assert dependent
        owners["Beta"] = ("Alpha", "Q", "2")
        owners["Delta"] = ("Alpha", "R", "3")
        devices.pop("Beta")
        devices.pop("Delta")
        devices["Alpha"] = (0, 0)
    packages = []
    symbols = []
    models = []
    pin_table = {
        "K": [("P", 0, 0, 0)],
        "Many": [("P", -10, 0, 0), ("Q", 0, -10, 10), ("R", 10, 10, 30)],
        "Power": [(net, 0, 0, 0)],
    }
    for kind, items in pin_table.items():
        lands = []
        pins = []
        links = []
        for i, (pin, x, y, px) in enumerate(items, 1):
            direction = ' direction="sup"' if kind == "Power" else ""
            pins.append(f'<pin name="{pin}" x="{x}" y="{y}"{direction}/>')
            lands.append(f'<smd name="{i}" x="{px}" y="0" dx="1" dy="1" layer="1"/>')
            links.append(f'<connect gate="G" pin="{pin}" pad="{i}"/>')
        symbols.append(f'<symbol name="{kind}">{"".join(pins)}</symbol>')
        if kind == "Power":
            model = '<device name=""/>'
        else:
            packages.append(f'<package name="{kind}">{"".join(lands)}</package>')
            model = (
                f'<device name="" package="{kind}"><connects>{"".join(links)}</connects></device>'
            )
        models.append(
            f'<deviceset name="{kind}"><gates><gate name="G" symbol="{kind}"/></gates>'
            f"<devices>{model}</devices></deviceset>"
        )
    parts = []
    instances = []
    elements = []
    for p, (x, y) in (devices | supplies).items():
        kind = "Power" if p in supplies else "Many" if shared and p == "Alpha" else "K"
        parts.append(f'<part name="{p}" library="L" deviceset="{kind}" device=""/>')
        instances.append(f'<instance part="{p}" gate="G" x="{x}" y="{y}"/>')
        if p in devices:
            elements.append(
                f'<element name="{p}" library="L" package="{kind}" value="" '
                f'x="{10 * order.index(p)}" y="0"/>'
            )
    nets = []
    signals = []
    for signal, rows in groups.items():
        nets.append(f'<net name="{signal}">')
        signals.append(f'<signal name="{signal}">')
        for members, marks, edges, labels in rows:
            nets.append("<segment>")
            for member in members:
                p, pin, pad = owners.get(member, (member, net, None))
                nets.append(f'<pinref part="{p}" gate="G" pin="{pin}"/>')
                if pad:
                    signals.append(f'<contactref element="{p}" pad="{pad}"/>')
            nets.extend(f'<junction x="{x}" y="{y}"/>' for x, y in marks)
            nets.extend(labels)
            nets.extend(wire(u, v, x, y) if reverse else wire(x, y, u, v) for x, y, u, v in edges)
            nets.append("</segment>")
        nets.append("</net>")
        signals.append("</signal>")
    lib = f'<libraries><library name="L"><packages>{"".join(packages)}</packages>'
    drawing = f"""<eagle><drawing><schematic>{lib}
<symbols>{"".join(symbols)}</symbols><devicesets>{"".join(models)}</devicesets></library></libraries>
<parts>{"".join(parts)}</parts><sheets><sheet><instances>{"".join(instances)}</instances>
<nets>{chr(10).join(nets)}</nets></sheet></sheets></schematic></drawing></eagle>"""
    board = f"""<eagle><drawing><board>{lib}</library></libraries>
<elements>{"".join(elements)}</elements>
<signals>{"".join(signals)}</signals></board></drawing></eagle>"""
    return drawing.encode(), board.encode()


def check_scope(result):
    assert result["review_only"] is True
    for key in (
        "write_authorized",
        "projection_authorized",
        "repair_authorized",
        "engineering_verified",
        "electrical_verified",
        "route_verified",
    ):
        assert result[key] is False
    assert all(type(v) in (bool, int) for k, v in result.items() if k != "status")
    assert not any(
        name in json.dumps(result) for name in ("Rail_Confidential", "Alpha", "Delta", "Peer")
    )


@pytest.mark.parametrize("dependent", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_no_source_or_patch_used(api, monkeypatch, dependent, reverse):
    damaged, board = pair(dependent=dependent, reverse=reverse)
    assert list(inspect.signature(api.inspect).parameters) == ["damaged", "board"]

    def forbidden(*args, **kwargs):
        raise AssertionError("diagnostic invoked a repair operation")

    for module, method in [
        (api.sheet, "patch"),
        (api.sheet, "repair"),
        (api.tree, "simulate"),
        (api.four, "_subsets"),
    ]:
        monkeypatch.setattr(module, method, forbidden)
    result = api.inspect(damaged, board)
    check_scope(result)
    assert result["status"] == "counted"
    assert result["subsets"] == 16
    assert result["local_complete"] == (2 if dependent else 1)
    assert result["with_remote_complete"] == result["simple_peer_controls"] == 1
    assert result["requires_remote"] is dependent
    assert result["local_missing_pairs"] == (5 if dependent else 6)
    assert result["cross_segment_missing_pairs"] == (4 if dependent else 3)
    assert result["secondary_degree"] == (3 if dependent else 2)
    assert result["secondary_at_device"] is not dependent
    assert result["local_labels"] == int(not dependent)
    assert result["local_terminals"] == 4 and result["network_terminals"] == 5
    assert result["local_trace_endpoints"] == result["network_trace_endpoints"] == 0
    assert result["trace_endpoints_insufficient"]


def test_coincident_and_duplicate_peers_do_not_become_controls(api):
    bad, board = pair(dependent=True, shared=True, extra=True, crossing=True)
    result = api.inspect(bad, board)
    check_scope(result)
    assert result["status"] == "counted" and result["requires_remote"]
    assert result["local_devices"] == 2 and result["local_terminals"] == 4
    assert result["supply_segments"] == 4 and result["network_terminals"] == 8
    assert result["coincident_peer_segments"] == result["duplicate_peer_wires"] == 1
    assert result["simple_peer_controls"] == 1
    assert result["local_crossings"] == result["network_crossings"] == 1
    assert result["cross_segment_missing_pairs"] == 16
    assert result["with_remote_complete"] == 1
    # An isolated label makes the only simple peer ineligible. Do not
    # substitute the touching pair or the duplicate-wire segment.
    peer = wire(50, 0, 55, 0).encode()
    tagged = bad.replace(peer, b'<label x="51" y="6" layer="95" size="1"/>' + peer)
    assert api.inspect(tagged, board)["status"] == "refused"


@pytest.mark.parametrize("dependent", [True, False])
def test_separate_enumeration_using_controlled_fixture_xml(api, dependent):
    # Only this test changes synthetic XML. Do not invoke the new partition
    # counter or its internal mask order to construct the reference.
    bad, board = pair(dependent=dependent, extra=True)
    report = api.inspect(bad, board)
    _, _, _, devices, pads = api.tree._inputs(bad, board)
    collection = api.sheet.inspect_sheet(bad, devices, pads)
    local = collection[2][0][2].keys()
    fields = [b'x2="-0.4"', b'y1="-0.4"', b'y2="0.4"', b'x1="0.4"']
    outcomes = set()
    local_complete = full_complete = 0
    for mask in range(16):
        data = bad
        for bit, token in enumerate(fields):
            assert data.count(token) == 1
            if mask & (1 << bit):
                data = data.replace(token, token[:3] + b'"0"')
        outcomes.add(data)
        proof = api.sheet.inspect_sheet(data, devices, pads)[0]
        assert not proof["unexpected"]
        local_complete += not any(set(edge) <= local for edge in proof["missing"])
        full_complete += not proof["missing"]
    assert len(outcomes) == report["subsets"]
    assert (local_complete, full_complete) == (
        report["local_complete"],
        report["with_remote_complete"],
    )


def test_supply_name_and_layout_order_are_not_data_keys(api):
    bad, board = pair(dependent=True, shared=True)
    orig = api.inspect(bad, board)
    renamed = [
        raw.replace(b"Rail_Confidential", b"OtherSupply").replace(b"Alpha", b"ChangedOwner")
        for raw in (bad, board)
    ]
    assert api.inspect(*renamed) == orig
    assert api.inspect(*pair(dependent=True, shared=True, reverse=True)) == orig


def test_counted_never_promotes_prior_refusal(api):
    bad, board = pair()
    assert api.inspect(bad, board)["status"] == "counted"
    with pytest.raises(ValueError):
        api.tree.simulate(bad, board)
    _, _, _, devices, pads = api.tree._inputs(bad, board)
    with pytest.raises(ValueError):
        api.sheet.repair(bad, devices, pads, api.sheet.D("0.6"))


def test_routes_require_matching_layer_and_explicit_local_endpoint(api):
    bad, board = pair(crossing=True)
    extra = (
        wire(0, 0, 10, 0, 16)
        + wire(10, 0, 20, 0, 19)
        + '<polygon width="0.16" layer="1"><vertex x="0" y="0"/>'
        '<vertex x="3" y="2"/><vertex x="1" y="5"/></polygon>'
        + '<via x="30" y="0" extent="1-16" drill="0.4"/>'
    )
    modified = board.replace(b"</signal>", extra.encode() + b"</signal>", 1)
    modified = modified.replace(
        b'<signal name="Foreign">', b'<signal name="Foreign">' + wire(20, 0, 10, 0, 1).encode()
    )
    counts = api.inspect(bad, modified)
    assert counts["network_trace_endpoints"] == 0
    assert counts["signal_traces"] == counts["signal_airwires"] == counts["signal_polygons"] == 1
    explicit = modified.replace(b"</signal>", wire(0, 0, 40, 0, 1).encode() + b"</signal>", 1)
    report = api.inspect(bad, explicit)
    assert report["local_trace_endpoints"] == 1 and report["network_trace_endpoints"] == 2
    assert report["trace_endpoints_insufficient"]
    # Every terminal has a trace end, yet none of the edges are connected.
    all_ends = "".join(wire(x, 0, x + 1, 0, 1) for x in (0, 10, 20, 30, 40))
    result = api.inspect(bad, board.replace(b"</signal>", all_ends.encode() + b"</signal>", 1))
    check_scope(result)
    assert result["local_trace_endpoints"] == 4 and result["network_trace_endpoints"] == 5
    assert not result["trace_endpoints_insufficient"] and not result["route_verified"]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('<junction x="0" y="0"/>', ""),
        ('<junction x="10" y="0"/>', ""),
        ('<junction x="0" y="0"/>', '<junction x="0" y="0"/><junction x="0" y="0"/>'),
        ('x2="-0.4"', 'x2="-0.9"'),
        ('x2="-0.4"', 'x2="0"'),
        ('x2="-0.4"', 'x2="NaN"'),
        ('x="18" y="1"', 'x="18" y="0"'),
        ('x="18" y="1"', 'x="0" y="0"'),
        ('x="18" y="1"', 'x="0.2" y="0.1"'),
        ('layer="95"', 'layer="91"'),
        ('size="1"', 'size="NaN"'),
        ("</nets>", '<net name="rail_confidential"/></nets>'),
        ('<pinref part="Remote" gate="G" pin="Rail_Confidential"/>', ""),
        ('direction="sup"', 'direction="in"'),
        ('<pinref part="Peer" gate="G" pin="P"/>', ""),
        ("</sheets>", "<sheet/></sheets>"),
        (wire(50, 0, 55, 0), wire(50, 0, 55, 0) + wire(50, 0, 55, 0)),
        ("<segment>", "<segment><unsupported/>"),
    ],
)
def test_incomplete_or_unverified_schematic(api, old, new):
    bad, board = pair()
    assert old.encode() in bad
    report = api.inspect(bad.replace(old.encode(), new.encode(), 1), board)
    check_scope(report)
    assert report["status"] == "refused" and "local_complete" not in report


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('<contactref element="Peer" pad="1"/>', ""),
        ('<contactref element="Alpha" pad="1"/>', '<contactref element="Beta" pad="1"/>'),
        ('name="Rail_Confidential"', 'name="Unrelated"'),
        ("</signals>", '<signal name="rail_confidential"/></signals>'),
        ('dx="1"', 'dx="5"'),
        ('x="40" y="0"', 'x="not_numeric" y="0"'),
        ('x="40" y="0"', 'x="10" y="0"'),
        ("</elements>", "</elements><elements/>"),
    ],
)
def test_board_conflicts_and_wrong_geometry(api, old, new):
    bad, board = pair()
    assert old.encode() in board
    result = api.inspect(bad, board.replace(old.encode(), new.encode(), 1))
    check_scope(result)
    assert result["status"] == "refused"


@pytest.mark.parametrize(
    "payload",
    [
        None,
        0,
        b"",
        b"bad",
        b"<!ENTITY x 'secret'>",
        b"<eagle>",
        pytest.param(b"x" * (2**21), id="size"),
    ],
)
def test_invalid_document_has_no_partial_credit_or_data(api, payload):
    bad, board = pair()
    for a, b in [(bad, payload), (payload, board)]:
        result = api.inspect(a, b)
        check_scope(result)
        assert result["status"] == "refused" and "subsets" not in result
