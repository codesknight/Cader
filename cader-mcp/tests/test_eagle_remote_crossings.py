"""Synthetic branches and protected intersections. No board or intact sheet."""

import importlib
from collections import defaultdict
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_remote_crossings")


def _sheet(reverse=False):
    """Build seven signals with an independent pin for every occupied position."""
    parts = defaultdict(list)
    nets = defaultdict(list)
    supplies = {}

    def segment(name, pins, lines, dots=(), label=None):
        records = []
        for owner, (x, y) in pins:
            if owner is None:
                owner = f"S{len(supplies)}"
                supplies[owner] = name
            pin = supplies.get(owner, f"P{len(parts[owner])}")
            parts[owner].append((pin, x, y))
            records.append(f'<pinref part="{owner}" gate="G" pin="{pin}"/>')
        records.extend(f'<junction x="{x}" y="{y}"/>' for x, y in dots)
        if label:
            x, y = label
            records.append(f'<label x="{x}" y="{y}" layer="95" size="1"/>')
        for first, last in lines:
            (a, b), (c, d) = (last, first) if reverse else (first, last)
            records.append(f'<wire x1="{a}" y1="{b}" x2="{c}" y2="{d}" width="0.1" layer="91"/>')
        if reverse:
            records.reverse()
        nets[name].append("<segment>" + "\n".join(records) + "</segment>")

    for x, signal in ((0, "Alpha"), (30, "Beta")):
        ends = [(x - 6, 2), (x + 6, 2), (x, -4), (x, 5)]
        left, right, down, up = (
            [(-0.9, 0), (0.8, 0), (0, -1.1), (0, 0.7)] if not x else [(x, 0)] * 4
        )
        lines = [
            (left, (x - 6, 0)),
            ((x - 6, 0), ends[0]),
            (right, (x + 6, 0)),
            ((x + 6, 0), ends[1]),
            (down, ends[2]),
            (up, ends[3]),
        ]
        segment(signal, list(zip(("A", "B", "C", None), ends, strict=True)), lines, [(x, 0)] * 2)
    segment(
        "Alpha", [("Hub", (63, -3)), (None, (64, 3))], [((63, -3), (63, 3)), ((63, 3), (64, 3))]
    )
    segment("Alpha", [("Leaf", (80, 0)), (None, (82, 0))], [((80, 0), (82, 0))])
    segment("Alpha", [("Hdr", (90, 0)), (None, (92, 2))], [((90, 0), (92, 0)), ((92, 0), (92, 2))])
    for x, owners in ((60, ("Hub", "Hub")), (100, ("L", "R"))):
        joint = (x, 0)
        segment(
            "Beta",
            [(owners[0], (x - 4, 0)), (owners[1], (x, 5)), (None, (x + 10, 5))],
            [
                ((x - 4, 0), joint),
                (joint, (x, 5)),
                (joint, (x + 10, 0)),
                ((x + 10, 0), (x + 10, 5)),
            ],
            [joint],
        )
    segment(
        "Beta", [("Hdr", (114, 0)), (None, (134, 3))], [((114, 0), (134, 0)), ((134, 0), (134, 3))]
    )
    segment(
        "Plain", [("Hub", (67, -3)), ("Leaf", (66, 3))], [((67, -3), (67, 3)), ((67, 3), (66, 3))]
    )
    for i, signal in enumerate(("One", "Two", "Three", "Four")):
        x, y = 118 + 4 * i, 140 + 10 * i
        segment(signal, [("Hdr", (x, -3))], [((x, -3), (x, 4))], label=(x, 4))
        leaves = [("Hub", (y, 0))]
        lines = [((y, 0), (y + 4, 0))]
        if i < 2:
            leaves.append(("LR"[i], (y + 4, 2)))
            lines.append(((y + 4, 0), (y + 4, 2)))
        segment(signal, leaves, lines, label=(y + 2, 0))

    models = []
    symbols = []
    placements = []
    packages = []
    definitions = []
    for name, contacts in parts.items():
        pins, links, lands = [], [], []
        for i, (pin, x, y) in enumerate(contacts):
            role = ' direction="sup"' if name in supplies else ""
            pins.append(f'<pin name="{pin}" x="{x}" y="{y}"{role}/>')
            links.append(f'<connect gate="G" pin="{pin}" pad="{i}"/>')
            lands.append(f'<smd name="{i}" x="{i}" y="0" dx="1" dy="1" layer="1"/>')
        symbols.append(f'<symbol name="{name}">{"".join(pins)}</symbol>')
        if name in supplies:
            dev = '<device name=""/>'
        else:
            packages.append(f'<package name="{name}">{"".join(lands)}</package>')
            dev = f'<device name="" package="{name}"><connects>{"".join(links)}</connects></device>'
        models.append(
            f'<deviceset name="{name}"><gates><gate name="G" symbol="{name}"/></gates>'
            f"<devices>{dev}</devices></deviceset>"
        )
        definitions.append(f'<part name="{name}" library="Lib" deviceset="{name}" device=""/>')
        placements.append(f'<instance part="{name}" gate="G" x="0" y="0"/>')
    groups = [
        f'<net name="{name}">{"".join(items[::-1] if reverse else items)}</net>'
        for name, items in nets.items()
    ]
    if reverse:
        groups.reverse()
    return f"""<eagle><drawing><schematic><libraries><library name="Lib">
<packages>{"".join(packages)}</packages><symbols>{"".join(symbols)}</symbols>
<devicesets>{"".join(models)}</devicesets></library></libraries>
<parts>{"".join(definitions)}</parts><sheets><sheet><instances>{"".join(placements)}</instances>
<nets>{"".join(groups)}</nets></sheet></sheets></schematic></drawing></eagle>""".encode()


def _args(api, raw):
    site, _, owners, *_ = api.probe._discover(raw)
    snapshot = api.sheet.inspect_sheet(raw, *api.probe.boards.predict(raw))
    (selected,) = [
        k for k, group in enumerate(snapshot[2]) if {i for i, _ in site.heads} <= set(group[1])
    ]
    return [raw, snapshot, selected, owners, site.center]


@pytest.mark.parametrize("reverse", [False, True])
def test_unordered_supply_paths_labels_and_distinct_duplicates(api, monkeypatch, reverse):
    def forbidden(*args, **kwargs):
        raise AssertionError("foreign input or editing")

    for name in ("repair", "patch", "plan", "shortfalls", "segment_edits"):
        monkeypatch.setattr(api.sheet, name, forbidden)
    monkeypatch.setattr(api.probe.boards, "_inventory", forbidden)
    monkeypatch.setattr(api.probe.supply.tree, "_inputs", forbidden)
    with api.probe.supply.tree._validation():
        report = api._check(*_args(api, _sheet(reverse)))
    assert report == {
        "networks": 7,
        "crossings": 6,
        "terminal_keys": 26,
        "center_records": 2,
        "peer_center_records": 2,
        "segments": 17,
        "wires": 39,
        "peer_segments": 4,
        "peer_terminal_keys": 8,
        "supply_ports": 8,
        "labels": 8,
        "marker_identity_unique": False,
        "electrical_isolation_verified": False,
    }


def _reject(api, raw):
    with pytest.raises(ValueError), api.probe.supply.tree._validation():
        api._check(*_args(api, raw))


@pytest.mark.parametrize("x", [b"0", b"30"])
@pytest.mark.parametrize("mutation", ["lost", "added", "lexical", "separated", "shift"])
def test_duplicate_centers_are_not_interchangeable_with_other_markings(api, x, mutation):
    raw = _sheet()
    token = b'<junction x="' + x + b'" y="0"/>'
    assert raw.count(token) == 2
    alt = {
        "lost": b"",
        "added": token * 2,
        "lexical": token.replace(b'y="0"', b'y="0.0"'),
        "separated": token + b"<!-- split records -->",
        "shift": token.replace(b'y="0"', b'y="1"'),
    }[mutation]
    _reject(api, raw.replace(token, alt, 1))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'<junction x="60" y="0"/>', b""),
        (b'<junction x="100" y="0"/>', b'<junction x="100" y="0"/>' * 2),
        (b'<label x="118" y="4"', b'<label x="118" y="1"'),
        (b'<label x="142"', b'<label x="144"'),
        (b'<label x="162"', b'<label x="164"'),
        (b'<label x="118" y="4" layer="95" size="1"/>', b""),
        (b'<label x="152"', b'<label x="150"'),
        (b'<label x="172"', b'<label x="173" xref="yes"'),
        (b'layer="95"', b'layer="91"'),
        (b'size="1"', b'size="0"'),
        (b'layer="91"', b'layer="91" curve="2"'),
        (b'width="0.1"', b'width="0.16"'),
        (b'x2="134" y2="0"', b'x2="134" y2="0.04"'),
        (b"<segment>", b'<segment other="yes">'),
        (b'<net name="Plain">', b'<net name="alpha">'),
        (b'<wire x1="60" y1="0" x2="70"', b'<junction x="63" y="0"/><wire x1="60" y1="0" x2="70"'),
        (b'<label x="126" y="4"', b'<label x="126" y="0"'),
        (b'<smd name="1" x="1"', b'<smd name="1" x="0"'),
        (b'<connect gate="G" pin="P1" pad="1"/>', b'<connect gate="G" pin="P1" pad="0"/>'),
        (b'<pinref part="S0" gate="G" pin="Alpha"/>', b""),
    ],
)
def test_rejects_role_marker_label_package_and_geometry_variants(api, old, new):
    raw = _sheet()
    assert old in raw
    _reject(api, raw.replace(old, new, 1))


@pytest.mark.parametrize("y", [b"-0.6001", b"-0.6", b"-0.05", b"0", b"0.1", b"0.6", b"1"])
def test_foreign_crossing_requires_strict_clearance_from_every_end(api, y):
    # Move the terminal with its end so the segment remains a valid tree.
    raw = (
        _sheet()
        .replace(b'x="63" y="-3"', b'x="63" y="' + y + b'"')
        .replace(b'x1="63" y1="-3"', b'x1="63" y1="' + y + b'"')
    )
    if y == b"-0.6001":
        with api.probe.supply.tree._validation():
            assert api._check(*_args(api, raw))["crossings"] == 6
    else:
        _reject(api, raw)


@pytest.mark.parametrize(
    "field",
    ["segment", "negative", "bool", "center", "owner", "zero", "omitted", "metadata", "snapshot"],
)
def test_stale_host_inputs_cannot_override_the_xml(api, field):
    with api.probe.supply.tree._validation():
        args = _args(api, _sheet())
        _, snap, k, owners, center = args
        if field == "segment":
            args[2] = k + 1
        elif field == "negative":
            args[2] = k - len(snap[2])
        elif field == "bool":
            assert k == 0
            args[2] = False
        elif field == "center":
            args[4] = (30, 0)
        elif field == "owner":
            owners[next(iter(owners))] += 1
        elif field == "zero":
            # Counter equality alone treats an extra zero as absent.
            owners[center] = 0
        elif field == "omitted":
            owners.popitem()
        elif field == "metadata":
            snap[2][k][3].chain_clear = True
        elif field == "snapshot":
            snap[1][0] = snap[1][0][::-1]
        with pytest.raises(ValueError, match="unbound graph"):
            api._check(*args)


@pytest.mark.parametrize("alt", ["occupied", "clearance", "third", "same-net", "overlap", "touch"])
def test_foreign_contacts_are_individually_protected(api, alt):
    with api.probe.supply.tree._validation():
        _, snap, *_ = _args(api, _sheet())
        _, wires, segments, pins = snap
        attached = {i: (k, set()) for k, row in enumerate(segments) for i in row[1]}
        d = api.sheet.D
        widths = [d("0.1")] * len(wires)
        reserved = set(pins)
        assert sum(map(len, api._crossings(snap, attached, reserved, widths).values())) == 12
        if alt == "occupied":
            reserved.add((d("63"), d("0")))
        elif alt == "clearance":
            reserved.add((d("63"), d("0.05")))
        elif alt == "same-net":
            # Change only the declared identity. Geometry and counts are unchanged.
            j = next(k for k, row in enumerate(segments) if row[0] == "Plain")
            segments[j] = ("Beta", *segments[j][1:])
        else:
            idx = wires.index(((60, 0), (70, 0)))
            attached[len(wires)] = attached[idx]
            widths.append(d("0.1"))
            wires.append(
                {
                    "third": ((63, 0), (63, -1)),
                    "overlap": ((60, 0), (61, 0)),
                    "touch": ((62, 0), (62, -2)),
                }[alt]
            )
        with pytest.raises(ValueError):
            api._crossings(snap, attached, reserved, widths)


def test_same_pad_and_network_totals_do_not_bind_owners(api):
    # Exchange one pin with another of the same net, keeping endpoints, owners
    # per device and full network inventories unchanged.
    raw = _sheet()
    swaps = [
        (b'<pinref part="Hub" gate="G" pin="P0"/>', b'<pinref part="Leaf" gate="G" pin="P0"/>'),
        (b'<pin name="P0" x="63" y="-3"/>', b'<pin name="P0" x="80" y="0"/>'),
    ]
    for left, right in swaps:
        assert raw.count(left) == raw.count(right) == 1
        raw = raw.replace(left, b"TEMP").replace(right, left).replace(b"TEMP", right)
    with api.probe.supply.tree._validation():
        args = _args(api, raw)
        assert api.probe.boards.predict(raw) == api.probe.boards.predict(_sheet())
        with pytest.raises(ValueError, match="different devices or carriers"):
            api._check(*args)
