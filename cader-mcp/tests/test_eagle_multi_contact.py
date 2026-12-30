"""Synthetic multi-contact evidence. No original, board or corpus fixtures."""

import importlib
from collections import defaultdict
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_multi_contact")


def _generate(reverse=False):
    """Build five complete networks around a broken cross in arbitrary units."""
    packages = []
    symbols = []
    models = []
    parts = []
    instances = []
    runs = defaultdict(list)

    def endpoint(x, y, count):
        name = f"U{len(parts)}"
        pin = "K" if count else "Power"
        direction = "" if count else ' direction="sup"'
        symbols.append(
            f'<symbol name="{name}"><pin name="{pin}" x="{x}" y="{y}"{direction}/></symbol>'
        )
        prefix = (
            f'<deviceset name="{name}"><gates><gate name="G" symbol="{name}"/></gates><devices>'
        )
        device = '<device name=""/>'
        if count:
            land = '<pad name="H" x="0" y="0" drill="1"/>'
            targets = "H"
            if count == 3:
                for label, layer in (("P", "1"), ("Q", "16")):
                    land += (
                        f'<smd name="{label}" x="3" y="0" layer="{layer}" '
                        'dx="2" dy="1" roundness="0" cream="no"/>'
                    )
                targets = "H P Q"
            elif count == 2:
                land += '<pad name="B" x="5" y="0" drill="1"/>'
                targets = "H B"
            packages.append(f'<package name="{name}">{land}</package>')
            device = (
                f'<device name="" package="{name}"><connects>'
                f'<connect gate="G" pin="K" pad="{targets}"/></connects></device>'
            )
        models.append(prefix + device + "</devices></deviceset>")
        parts.append(f'<part name="{name}" library="A" deviceset="{name}" device=""/>')
        instances.append(f'<instance part="{name}" gate="G" x="0" y="0"/>')
        return f'<pinref part="{name}" gate="G" pin="{pin}"/>'

    def segment(refs, edges, dots=(), label=None, net="Power"):
        body = [endpoint(*ref) for ref in refs]
        body.extend(f'<junction x="{x}" y="{y}"/>' for x, y in dots)
        if label:
            x, y, end = label
            opt = ' xref="yes"' if end else ""
            body.append(f'<label x="{x}" y="{y}" size="1" layer="95"{opt}/>')
        for start, stop in edges:
            (x, y), (u, v) = (stop, start) if reverse else (start, stop)
            body.append(f'<wire x1="{x}" y1="{y}" x2="{u}" y2="{v}" layer="91" width="0.1"/>')
        if reverse:
            body.reverse()
        runs[net].append("<segment>" + "".join(body) + "</segment>")

    segment(
        [(-6, 2, 1), (6, 2, 1), (0, -5, 1), (0, 6, 0)],
        [
            ((-1, 0), (-6, 0)),
            ((-6, 0), (-6, 2)),
            ((2, 0), (6, 0)),
            ((6, 0), (6, 2)),
            ((0, -1), (0, -5)),
            ((0, 2), (0, 6)),
        ],
        [(0, 0)],
    )
    for x in (14, 24, 34):
        segment([(x, 8, 1), (x + 5, 8, 0)], [((x, 8), (x + 5, 8))])
    for x in (50, 80):
        segment([(x, 0, 1), (x + 20, 4, 0)], [((x, 0), (x + 20, 0)), ((x + 20, 0), (x + 20, 4))])
    for x in (110, 125):
        segment(
            [(x - 5, 0, 1), (x + 5, 0, 1), (x, 6, 0)],
            [((x - 5, 0), (x, 0)), ((x, 0), (x + 5, 0)), ((x, 0), (x, 6))],
            [(x, 0)],
        )
    segment(
        [(140 + 2 * i, 0, 3) for i in range(4)] + [(148, 0, 0)],
        [((x, 0), (x + 2, 0)) for x in (140, 142, 144, 146)],
        [(142, 0), (144, 0), (146, 0)],
    )
    for i, signal in enumerate(("Red", "Blue", "Green", "Orange")):
        x = 54 + i * 4
        segment([(x, -4, 1)], [((x, -4), (x, 4))], label=(x, 4, True), net=signal)
        y = i * 10
        if not i:
            segment(
                [(160, y, 1), (164, y, 1), (172, y, 2)],
                [((x, y), (x + 4, y)) for x in (160, 164, 168)],
                [(164, y)],
                (166, y, False),
                signal,
            )
        else:
            for x, t in ((160, 1), (170, 3)):
                segment([(x, y, t)], [((x, y), (x + 5, y))], label=(x + 5, y, True), net=signal)

    nets = [
        f'<net name="{name}">{"".join(rows[::-1] if reverse else rows)}</net>'
        for name, rows in runs.items()
    ]
    if reverse:
        nets.reverse()
    return f"""<eagle><drawing><schematic><libraries><library name="A">
<packages>{"".join(packages)}</packages><symbols>{"".join(symbols)}</symbols>
<devicesets>{"".join(models)}</devicesets></library></libraries><parts>{"".join(parts)}</parts>
<sheets><sheet><instances>{"".join(instances)}</instances><nets>{"".join(nets)}</nets>
</sheet></sheets></schematic></drawing></eagle>""".encode()


@pytest.mark.parametrize("reverse", [False, True])
def test_declared_key_pairs_are_distinct_from_logical_pin_pairs(api, monkeypatch, reverse):
    def forbid(*a, **kw):
        raise AssertionError("unavailable source, board or edits")

    for name in (
        "patch",
        "repair",
        "plan",
        "segment_edits",
        "shortfalls",
        "candidates",
        "reference",
    ):
        monkeypatch.setattr(api.sheet, name, forbid)
    monkeypatch.setattr(api.probe.boards, "_inventory", forbid)
    monkeypatch.setattr(api.probe.supply.tree, "_inputs", forbid)
    assert api.inspect(_generate(reverse)) == {
        "networks": 5,
        "logical_pins": 29,
        "terminals": 44,
        "logical_pairs": 135,
        "terminal_pairs": 316,
        "same_pin_terminal_pairs": 22,
        "target_logical_pins": 16,
        "target_terminals": 24,
        "target_three_key_pins": 4,
        "single_wire_leaves": 3,
        "remote_crossings": 4,
        "missing_logical": 42,
        "missing_terminals": 66,
        "local_complete_subsets": 2,
        "leaf_complete_subsets": 1,
        "complete_subsets": 1,
        "subsets": 16,
        "partitions": 15,
        "missing_with_leaves": 12,
        "review_only": True,
        "write_authorized": False,
        "engineering_verified": False,
        "physical_continuity_verified": False,
        "board_verified": False,
        "repair_authorized": False,
    }


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (b'pad="H P Q"', b'pad="H P P"'),
        (b'pad="H P Q"', b'pad="H P"'),
        (b'pad="H P Q"', b'pad="H P Z"'),
        (b'pad="H P Q"', b'pad="H P Q" route="any"'),
        (b'pad="H P Q"', b'pad="H P Q" route="all"'),
        (b'pad="H P Q"', b'pad="H P Q" other="test"'),
        (b'<smd name="Q"', b'<smd name="P"'),
        (b'<smd name="Q" x="3"', b'<smd name="Q" x="3.00001"'),
        (b'layer="16"', b'layer="1"'),
        (b'layer="16"', b'layer="14"'),
        (b'cream="no"', b'cream="yes"'),
        (b' cream="no"', b""),
        (b'dx="2"', b'dx="0"'),
        (b'dy="1"', b'dy="-1"'),
        (b'roundness="0"', b'roundness="110"'),
        (b'drill="1"', b'drill="0"'),
        (b'<pinref part="U0"', b'<pinref part="U1"'),
        (b'<pin name="Power"', b'<pin name="Other"'),
        (b'<net name="Orange">', b'<net name="red">'),
        (b'<junction x="0" y="0"/>', b""),
        (b'<junction x="0" y="0"/>', b'<junction x="0" y="0"/>' * 2),
        (b'<junction x="142" y="0"/>', b""),
        (b'<junction x="144" y="0"/>', b'<junction x="144" y="0"/>' * 2),
        (b'<junction x="146"', b'<junction x="147"'),
        (b'<junction x="164" y="0"/>', b""),
        (b'<junction x="110"', b'<junction x="115"'),
        (b'<label x="54" y="4"', b'<label x="54" y="0"'),
        (b'<label x="54" y="4"', b'<label x="54" y="3"'),
        (b'<label x="54"', b'<label x="54" rot="R45"'),
        (b'<label x="54"', b'<label x="54" script="unknown"'),
        (b'<label x="54"', b'<junction x="54" y="0"/><label x="54"'),
        (b'<label x="166"', b'<label x="164"'),
        (b'<label x="166"', b'<label x="166" xref="yes"'),
        (b'layer="95"', b'layer="90"'),
        (b'size="1"', b'size="0.0"'),
        (b'xref="yes"', b'xref="no"'),
        (b'x2="54" y2="4"', b'x2="54" y2="0"'),
        (b'x2="70" y2="0"', b'x2="70" y2="0.001"'),
        (b'x2="70" y2="0"', b'x2="70" y2="0" curve="1"'),
        (b'width="0.1"', b'width="0.0"'),
        (b'x1="-1"', b'x1="0"'),
        (b'x1="-1"', b'x1="3"'),
        (b'x1="-1"', b'x1="-7"'),
        (b'x1="14"', b'x1="14.0001"'),
    ],
)
def test_rejects_broken_supply_package_or_foreign_witness(api, before, after):
    raw = _generate()
    assert before in raw
    with pytest.raises(ValueError, match="^unverified multi-contact supply$"):
        api.inspect(raw.replace(before, after, 1))


@pytest.mark.parametrize(
    "data", [b"", b"<eagle/>", None, bytearray(b"<eagle/>"), b"<", b" " * (2**21)]
)
def test_incomplete_or_oversized_inputs(api, data):
    with pytest.raises(ValueError, match="^unverified multi-contact supply$"):
        api.inspect(data)


@pytest.mark.parametrize("value", [b"-0.6001", b"-0.6", b"-0.1", b"0", b"1"])
def test_terminal_and_wire_move_together_at_foreign_crossing(api, value):
    raw = (
        _generate()
        .replace(b'x="54" y="-4"', b'x="54" y="' + value + b'"')
        .replace(b'x1="54" y1="-4"', b'x1="54" y1="' + value + b'"')
    )
    if value == b"-0.6001":
        assert api.inspect(raw)["remote_crossings"] == 4
    else:
        with pytest.raises(ValueError):
            api.inspect(raw)


def test_same_centers_different_layers_require_external_binding(api):
    raw = _generate()
    # Reversing both surface declarations keeps abstract roles and network
    # assignments. It cannot be identified by the anonymous observations.
    variant = (
        raw.replace(b'layer="1"', b'layer="tmp"', 1)
        .replace(b'layer="16"', b'layer="1"', 1)
        .replace(b'layer="tmp"', b'layer="16"')
    )
    assert variant != raw
    assert api.inspect(variant) == api.inspect(raw)
    assert api.inspect(variant)["board_verified"] is False
    # Collapsing both onto one layer keeps the pad map, but fails the role.
    collision = raw.replace(b'layer="16"', b'layer="1"', 1)
    assert api.probe.boards.predict(raw) == api.probe.boards.predict(collision)
    with pytest.raises(ValueError):
        api.inspect(collision)


def test_missing_identity_change_is_rejected_even_at_same_cardinality(api, monkeypatch):
    old = api.sheet.inspect_sheet

    def pretend(*args):
        snapshot = old(*args)
        observed = snapshot[0]["missing"]
        assert len(observed) == 66
        observed[0] = observed[1]
        return snapshot

    monkeypatch.setattr(api.sheet, "inspect_sheet", pretend)
    with pytest.raises(ValueError):
        api.inspect(_generate())


def test_any_intermediate_subset_disagreement_is_fatal(api, monkeypatch):
    actual = api.sheet.components
    captured = []

    def corrupted(wires, ids):
        groups = actual(wires, ids)
        if len(ids) == 6 and isinstance(wires, list):
            joins = sum(edge.count((0, 0)) for edge in wires)
            if joins == 2:
                captured.append(joins)
                return [set(ids)]
        return groups

    monkeypatch.setattr(api.sheet, "components", corrupted)
    with pytest.raises(ValueError):
        api.inspect(_generate())
    assert captured == [2]
