"""Synthetic supply trees. No clean XML, board or injection table is provided."""

import importlib
from decimal import localcontext
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_ground_probe")


def _sheet(*, tee=True, records=1, reverse=0, direct=True, leaf=True, near="0.27"):
    parts = {"A": (-16 if tee else -8, 0), "C": (18, 0), "D": (0, -15), "S": (0, 11)}
    segments = []
    center = '<junction x="0" y="0"/>'
    marks = center * records
    lines = [(-8, 0, -1.3, 0), (0.71, 0, 18, 0), (0, -15, 0, -0.91), (0, near, 0, 11)]
    if tee:
        parts["B"] = (-8, 5)
        lines.extend([(-16, 0, -8, 0), (-8, 5, -8, 0)])
        marks += '<junction x="-8" y="0"/>'
    segments.append((list(parts), lines, marks))
    if leaf:
        parts.update(E=(22, 6), T=(25, 6))
        segments.append(("ET", [(22, 6, 25, 6)], ""))
    if direct:
        parts.update(F=(30, 10), U=(30, 10))
        segments.append(("FU", [], ""))
    instances = []
    names = []
    items = []
    for name, (x, y) in parts.items():
        model = "Supply" if name in "STU" else "Package"
        names.append(f'<part name="{name}" library="L" deviceset="{model}" device=""/>')
        instances.append(f'<instance part="{name}" gate="g" x="{x}" y="{y}"/>')
    for keys, edges, dots in segments:
        refs = "".join(
            f'<pinref part="{k}" gate="g" pin="{"LineA" if k in "STU" else "P"}"/>' for k in keys
        )
        paths = []
        for i, (a, b, c, d) in enumerate(edges):
            if reverse & (1 << i):
                a, b, c, d = c, d, a, b
            paths.append(f'<wire x1="{a}" y1="{b}" x2="{c}" y2="{d}" width="0.1" layer="91"/>')
        if reverse:
            paths.reverse()
        items.append(f"<segment>{refs}{dots}{''.join(paths)}</segment>")
    if reverse:
        items.reverse()
    return f"""<eagle><drawing><schematic><libraries><library name="L">
<packages><package name="Q"><smd name="1" layer="1" x="0" y="0" dx="1" dy="1"/></package></packages>
<symbols><symbol name="Std"><pin name="P" x="0" y="0"/></symbol>
<symbol name="Src"><pin name="LineA" x="0" y="0" direction="sup"/></symbol></symbols>
<devicesets><deviceset name="Package"><gates><gate name="g" symbol="Std"/></gates>
<devices><device name="" package="Q"><connects><connect gate="g" pin="P" pad="1"/>
</connects></device></devices></deviceset><deviceset name="Supply">
<gates><gate name="g" symbol="Src"/></gates><devices><device name=""/></devices>
</deviceset></devicesets></library></libraries><parts>{"".join(names)}</parts>
<sheets><sheet><instances>{"".join(instances)}</instances>
<nets><net name="LineA">{"".join(items)}</net></nets>
</sheet></sheets></schematic></drawing></eagle>""".encode()


def _forbidden(*_args, **_kwargs):
    raise AssertionError("unexpected access to a planning, reference or editing function")


def _refused(api, data):
    with pytest.raises(ValueError, match="^unverified supply candidate$"):
        api.inspect(data)


@pytest.mark.parametrize("reverse", range(16))
@pytest.mark.parametrize("tee", [False, True])
def test_unordered_asymmetric_free_rays(api, monkeypatch, reverse, tee):
    data = _sheet(tee=tee, records=2 if not tee else 1, reverse=reverse, direct=tee)
    for name in ("repair", "plan", "patch", "combine", "shortfalls", "candidates", "segment_edits"):
        monkeypatch.setattr(api.sheet, name, _forbidden)
    monkeypatch.setattr(Path, "read_bytes", _forbidden)
    monkeypatch.setattr(api.leaves, "_diagnose", _forbidden)
    monkeypatch.setattr(api.supply, "_center", _forbidden)
    with localcontext() as context:
        context.prec = 2
        result = api.inspect(data)
    assert result == {
        "exposed_tips": 4,
        "opposing_horizontal": 1,
        "opposing_vertical": 1,
        "geometric_candidates": 1,
        "arms": 4,
        "secondary_junctions": int(tee),
        "center_records": 1 if tee else 2,
        "marker_identity_unique": tee,
        "local_pads": 4 if tee else 3,
        "remote_pads": 2 if tee else 1,
        "single_wire_leaves": 1,
        "direct_supply_contacts": int(tee),
        "missing_local": 5 if tee else 3,
        "missing_network": 13 if tee else 6,
        "missing_with_leaves": 9 if tee else 6,
        "missing_leaves_if_supply_omitted": 4 if tee else 3,
        "subsets": 16,
        "partitions": 15,
        "local_complete": 2,
        "with_leaves_complete": 1,
        "local_partition_solutions": 2,
        "leaf_partition_solutions": 1,
        "candidate_only": True,
        "review_only": True,
        "physical_continuity_verified": False,
        "write_authorized": False,
    }


def test_discovery_cannot_read_role_or_marker_evidence(api, monkeypatch):
    data = _sheet()
    expected = api._discover(data)[0]
    assert expected.center == (0, 0) and len(expected.heads) == 4
    monkeypatch.setattr(api.boards, "predict", _forbidden)
    monkeypatch.setattr(api.sheet, "inspect_sheet", _forbidden)
    monkeypatch.setattr(api.sheet, "ports", _forbidden)
    for old, new in [
        (b'<junction x="0" y="0"/>', b""),
        (b'<junction x="0" y="0"/>', b'<junction x="1" y="0"/>'),
        (b'<net name="LineA">', b'<net name="Anything">'),
        (b'direction="sup"', b'direction="in"'),
        (b'<pinref part="C" gate="g" pin="P"/>', b""),
        (b'<junction x="-8" y="0"/>', b""),
    ]:
        assert old in data
        assert api._discover(data.replace(old, new))[0] == expected


def test_competing_geometry_refuses_before_a_marker_or_net_can_choose(api, monkeypatch):
    extra = b"".join(
        f'<wire x1="{a}" y1="{b}" x2="{c}" y2="{d}" width="0.1" layer="91"/>'.encode()
        for a, b, c, d in [(20, 21, 24, 21), (26, 21, 28, 21), (25, 18, 25, 20), (25, 22, 25, 24)]
    )
    raw = _sheet().replace(b"</net>", b"<segment>" + extra + b"</segment></net>")
    monkeypatch.setattr(api.boards, "predict", _forbidden)
    _refused(api, raw)


def test_supply_identity_and_marker_count_are_separate(api):
    reports = [api.inspect(_sheet(records=n)) for n in (1, 2)]
    first, second = reports
    assert second == {**first, "center_records": 2, "marker_identity_unique": False}
    renamed = _sheet().replace(b"LineA", b"arbitrary_source")
    assert api.inspect(renamed) == first
    assert api.inspect(_sheet(near="2.713")) == first


@pytest.mark.parametrize("near", ["0.025", "0.099", "0.1"])
def test_centerline_intersection_is_insufficient_with_thick_strokes(api, near):
    raw = _sheet(near=near)
    assert api._discover(raw)[0].center == (0, 0)
    _refused(api, raw)


@pytest.mark.parametrize(
    "input_kind", ["no-mark", "triple", "direct-only", "no-peer", "mutable", "xml", "large"]
)
def test_refuse_unsupported_material(api, input_kind):
    data = {
        "no-mark": _sheet(records=0),
        "triple": _sheet(records=3),
        "direct-only": _sheet(leaf=False),
        "no-peer": _sheet(leaf=False, direct=False),
        "mutable": bytearray(_sheet()),
        "xml": b"<!ENTITY x><eagle/>",
        "large": b"x" * (2**21),
    }[input_kind]
    _refused(api, data)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'<junction x="-8" y="0"/>', b""),
        (b'<junction x="0" y="0"/>', b'<junction x="0" y="1"/>'),
        (b'<junction x="0" y="0"/>', b'<junction x="0" y="0"/><junction x="0.0" y="0"/>'),
        (b'<junction x="-8" y="0"/>', b'<junction x="-8" y="0"/><junction x="-8" y="0"/>'),
        (b'part="U" gate="g" x="30"', b'part="U" gate="g" x="31"'),
        (b'part="S" gate="g" x="0"', b'part="S" gate="g" x="1"'),
        (b'pin="LineA"', b'pin="missing"'),
        (b'pin="P" pad="1"', b'pin="P" pad="2"'),
        (b'direction="sup"', b'direction="in"'),
        (b'<net name="LineA">', b'<net name="OTHER">'),
        (b'x2="-1.3"', b'x2="1.3"'),
        (b'x1="0.71"', b'x1="0"'),
        (b'x1="22" y1="6"', b'x1="22" y1="7"'),
        (b'width="0.1"', b'width="0"'),
        (b'width="0.1"', b'width="0.2"'),
        (b'layer="91"', b'layer="92"'),
        (b'layer="91"', b'layer="91" curve="15"'),
        (b"</segment>", b'<label x="0" y="0" layer="95" size="1"/></segment>'),
        (b"</segment>", b'<wire x1="-9" y1="0" x2="-8" y2="0" width="0.1" layer="91"/></segment>'),
        (
            b"</segment>",
            b'<wire x1="-2" y1="0.05" x2="-1" y2="0.05" width="0.1" layer="91"/></segment>',
        ),
    ],
)
def test_refuse_inconsistent_evidence(api, old, new):
    raw = _sheet()
    assert old in raw
    _refused(api, raw.replace(old, new, 1))


def test_identity_checks_survive_equal_pair_count(api, monkeypatch):
    original = api.sheet.inspect_sheet

    def duplicate(*args):
        snapshot = original(*args)
        missing = snapshot[0]["missing"]
        missing[-1] = missing[0]
        return snapshot

    monkeypatch.setattr(api.sheet, "inspect_sheet", duplicate)
    _refused(api, _sheet())


@pytest.mark.parametrize("turns", [0, 1, 2, 3])
def test_translation_and_axis_permutations(api, turns):
    root = api.sheet.ET.fromstring(_sheet(records=2))
    expected = api.inspect(_sheet(records=2))
    for e in root.findall("drawing/schematic/sheets/sheet//*"):
        if e.tag not in ("wire", "instance", "junction"):
            continue
        for side in ("1", "2") if e.tag == "wire" else ("",):
            x, y = api.sheet.xy(e, side)
            for _ in range(turns):
                x, y = -y, x
            e.set("x" + side, str(x * 2 - 113))
            e.set("y" + side, str(y * 2 + 87))
    shifted = api.sheet.ET.tostring(root)
    assert api._discover(shifted)[0].center == (-113, 87)
    assert api.inspect(shifted) == expected


def test_multiwire_membership_is_not_a_leaf_or_direct_contact(api):
    data = _sheet().replace(b'part="U" gate="g" x="30"', b'part="U" gate="g" x="38"')
    bridge = (
        b'<wire x1="30" y1="10" x2="34" y2="10" width="0.1" layer="91"/>'
        b'<wire x1="34" y1="10" x2="38" y2="10" width="0.1" layer="91"/>'
    )
    data = data.replace(b"</segment></net>", bridge + b"</segment></net>")
    report = api.inspect(data)
    assert report["single_wire_leaves"] == 1 and report["remote_pads"] == 2
    assert report["direct_supply_contacts"] == 0 and report["missing_with_leaves"] == 9
    double = b'<junction x="34" y="10"/>' * 2
    _refused(api, data.replace(bridge, double + bridge))
    _refused(api, data.replace(b'x2="38"', b'x2="37.99"'))


def test_case_folded_device_collision_is_unsupported(api):
    raw = _sheet()
    duplicate = raw.replace(b'name="U" library=', b'name="a" library=').replace(
        b'part="U"', b'part="a"'
    )
    assert api._discover(duplicate)[0] == api._discover(raw)[0]
    _refused(api, duplicate)
