"""Synthetic double-tee rail and a distinct supply sharing one component."""

import importlib
from decimal import localcontext
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_supply_peer")


def _example(*, reverse=False, extra=False, split=False, different_owner=False, x=44, foreign=None):
    # The local tree is at the origin. The remote and crossing paths have one
    # pad each, and are the only wire pair meeting at the intended intersection.
    first, second = "Rail_A", "Rail_B"
    body = [
        (-20, 0, -10, 0),
        (-10, 10, -10, 0),
        (-10, 0, -0.4, 0),
        (0.4, 0, 10, 0),
        (10, 0, 20, 0),
        (10, 10, 10, 0),
        (0, -10, 0, -0.4),
        (0, 0.4, 0, 10),
    ]
    remote = [(40, 0, 50, 0), (50, 0, 50, 10)]
    neighbor = [(x, -5, x, 5), (x, 5, 39, 5)]
    if split:
        neighbor[:1] = [(x, -5, x, -3), (x, -3, x, 5)]
    parts = {
        "A": ("One", -20, 0),
        "B": ("One", -10, 10),
        "C": ("One", 20, 0),
        "D": ("One", 10, 10),
        "E": ("One", 0, -10),
        "Host": ("Pair", 40, 0),
        "Local": (first, 0, 10),
        "Main": (first, 50, 10),
        "Separate": (second, 39, 5),
    }
    if different_owner:
        parts["New"] = ("One", x, -5)
    groups = {
        first: [
            (["A", "B", "C", "D", "E", "Local"], body, [(-10, 0), (0, 0), (10, 0)]),
            (["Host", "Main"], remote, []),
        ],
        second: [(["New" if different_owner else "OtherPin", "Separate"], neighbor, [])],
    }
    if extra:
        parts["Station"] = ("One", 70, 0)
        parts["Aux"] = (second, 80, 0)
        groups[second].append((["Station", "Aux"], [(70, 0, 80, 0)], []))
        if foreign is None:
            foreign = (75, -5, 75, 5)
    if foreign:
        parts["F"] = ("One", *foreign[:2])
        parts["G"] = ("One", *foreign[2:])
        groups["Another"] = [(["F", "G"], [foreign], [])]
    child = ET.SubElement
    root = ET.Element("eagle")
    doc = child(child(root, "drawing"), "schematic")
    lib = child(child(doc, "libraries"), "library", name="L")
    packages, symbols, models = [child(lib, s) for s in ("packages", "symbols", "devicesets")]
    for kind in ("One", "Pair", first, second):
        shape = child(symbols, "symbol", name=kind)
        model = child(models, "deviceset", name=kind)
        child(child(model, "gates"), "gate", name="G", symbol=kind)
        device = child(child(model, "devices"), "device", name="")
        if kind in (first, second):
            child(shape, "pin", name=kind, x="0", y="0", direction="sup")
            continue
        device.set("package", kind)
        package = child(packages, "package", name=kind)
        links = child(device, "connects")
        pins = [("P", 0, 0)]
        if kind == "Pair":
            pins.append(("Q", x - 40, -5))
        for j, (pin, u, v) in enumerate(pins, 1):
            child(shape, "pin", name=pin, x=str(u), y=str(v))
            child(links, "connect", gate="G", pin=pin, pad=str(j))
            child(package, "smd", name=str(j), x=str(j * 2), y="0", dx="1", dy="1", layer="1")
    table = child(doc, "parts")
    page = child(child(doc, "sheets"), "sheet")
    instances = child(page, "instances")
    for owner, (kind, u, v) in parts.items():
        child(table, "part", name=owner, library="L", deviceset=kind, device="")
        child(instances, "instance", part=owner, gate="G", x=str(u), y=str(v))
    nets = child(page, "nets")
    for name, components in reversed(groups.items()) if reverse else groups.items():
        net = child(nets, "net", name=name)
        for owners, lines, dots in reversed(components) if reverse else components:
            node = child(net, "segment")
            for owner in owners:
                if owner == "OtherPin":
                    child(node, "pinref", part="Host", gate="G", pin="Q")
                else:
                    pin = parts[owner][0] if parts[owner][0] in (first, second) else "P"
                    child(node, "pinref", part=owner, gate="G", pin=pin)
            for a, b in dots:
                child(node, "junction", x=str(a), y=str(b))
            if reverse:
                lines = [(u, v, a, b) for a, b, u, v in reversed(lines)]
            for a, b, u, v in lines:
                child(
                    node,
                    "wire",
                    x1=str(a),
                    y1=str(b),
                    x2=str(u),
                    y2=str(v),
                    width="0.1524",
                    layer="91",
                )
    ET.indent(root, space="")
    return ET.tostring(root)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("extra", [False, True])
@pytest.mark.parametrize("split", [False, True])
def test_isolated_schematic_and_no_contents(api, monkeypatch, reverse, extra, split):
    data = _example(reverse=reverse, extra=extra, split=split)

    def forbidden(*args, **kwargs):
        raise AssertionError("unexpected file, board, patch or planner")

    monkeypatch.setattr(api.sheet, "patch", forbidden)
    monkeypatch.setattr(api.sheet, "repair", forbidden)
    monkeypatch.setattr(api.base.boards, "_inventory", forbidden)
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    with localcontext() as ctx:
        ctx.prec = 2
        actual = api.inspect(data)
        renamed = data.replace(b"Rail_A", b"NoSecrets").replace(b"Rail_B", b"AlsoPrivate")
        assert actual == api.inspect(renamed)
    assert actual == {
        "status": "bounded_candidate_only",
        "free_tips": 4,
        "secondary_forks": 2,
        "local_pads": 5,
        "remote_pads": 1,
        "remote_edges": 2,
        "missing_local": 8,
        "missing_including_remote": 13,
        "subsets": 16,
        "local_complete": 2,
        "all_complete": 1,
        "partitions": 15,
        "local_partition_solutions": 2,
        "network_partition_solutions": 1,
        "review_only": True,
        "write_authorized": False,
        "engineering_verified": False,
        "remote_crossings": 1,
        "crossing_pads": 1,
        "crossing_edges": 2 + int(split),
        "crossing_supplies": 1,
        "crossing_unmarked": True,
        "crossing_same_device": True,
        "crossing_signal_segments": 1 + int(extra),
        "crossing_signal_pads": 1 + int(extra),
        "crossing_signal_other_crossings": int(extra),
        "isolation_verified": False,
    }
    with pytest.raises(ValueError, match="^unverified supply cross$"):
        api.base.inspect(data)


def test_external_subset_grading_and_separate_no_crossing_mode(api):
    data = _example(extra=True)
    report, pos, remote, edits, masks = api._probe(data)
    assert pos != remote and len(edits) == 4 and len(masks) == report["subsets"] == 16
    devices, pads = api.base.boards.predict(data)
    for mask, gaps in enumerate(masks):
        subset = {k: v for j, (k, v) in enumerate(edits.items()) if mask & (1 << j)}
        variant = api.sheet.patch(data, subset)
        proof = api.sheet.inspect_sheet(variant, devices, pads)[0]
        assert set(map(tuple, proof["missing"])) == gaps
        assert not proof["unexpected"]
        assert (not gaps) == (mask == 15)
        if subset:
            with pytest.raises(ValueError):
                api.inspect(variant)
    clear = _example(x=37)
    assert api.base.inspect(clear)["status"] == "bounded_candidate_only"
    with pytest.raises(ValueError, match="^unverified peer crossing$"):
        api.inspect(clear)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"different_owner": True},
        {"x": 40},
        {"x": 40.4},
        {"x": 49.6},
        {"x": 50},
        {"x": 50.1},
        {"foreign": (41, 0, 47, 0)},  # overlaps remote
        {"foreign": (44, -8, 44, 8)},  # third wire at the crossing
        {"foreign": (47, -2, 47, 2)},  # extra contact on target peer
        {"foreign": (41, 4, 41, 6)},  # extra contact on the opposite path
        {"foreign": (-15, -1, -15, 1)},  # existing local branch
        {"foreign": (-0.2, -2, -0.2, 2)},  # would meet an extension only
        {"foreign": (-0.2, 0.1, -0.2, 0.2)},  # inside extension clearance
        {"extra": True, "foreign": (75, -1, 75, 0)},  # endpoint contact on a further segment
        {"extra": True, "foreign": (75, -1, 75, 0.1)},
    ],
)
def test_unverified_geometry(api, kwargs):
    with pytest.raises(ValueError, match="^unverified peer crossing$"):
        api.inspect(_example(**kwargs))


def test_either_edge_can_cross_but_not_both(api):
    # Moving the vertical run past the remote bend transfers the crossing
    # to the horizontal run. Both geometries have just one interior contact.
    assert api.inspect(_example(x=51)) == api.inspect(_example())
    twice = _example().replace(b'x="39"', b'x="55"').replace(b'x2="39"', b'x2="55"')
    state = api.base._local(twice)
    assert len(list(api.base._contacts(state.snapshot, state.remote))) == 2
    with pytest.raises(ValueError, match="^unverified peer crossing$"):
        api.inspect(twice)


@pytest.mark.parametrize(
    ("old", "bad"),
    [
        (b'<junction x="-10" y="0" />', b""),
        (b'<pinref part="Main" gate="G" pin="Rail_A" />', b""),
        (b'<pinref part="Separate" gate="G" pin="Rail_B" />', b""),
        (b'<pinref part="Aux" gate="G" pin="Rail_B" />', b""),
        (b'pin="Q" pad="2"', b'pin="Q" pad="1"'),
        (b'pin="Q" pad="2"', b'pin="Q" pad="3"'),
        (b'name="2" x="4"', b'name="2" x="2"'),
        (b'part="Aux" gate="G" x="80"', b'part="Aux" gate="G" x="90"'),
        (
            b'name="Rail_B" x="0" y="0" direction="sup"',
            b'name="Rail_A" x="0" y="0" direction="sup"',
        ),
        (b"</nets>", b'<net name="rail_b"><segment /></net></nets>'),
        (b'x1="44" y1="-5"', b'x1="44" y1="-3"'),
        (b'x1="70" y1="0"', b'x1="71" y1="0"'),
        (b'x1="75" y1="-5"', b'x1="75" y1="0"'),
    ],
)
def test_missing_anchor_package_or_foreign_signal_evidence(api, old, bad):
    data = _example(extra=True)
    assert old in data
    with pytest.raises(ValueError, match="^unverified peer crossing$"):
        api.inspect(data.replace(old, bad, 1))


@pytest.mark.parametrize("part", ["Host", "Station", "Aux", "Separate"])
def test_case_collisions_are_not_distinct_owners(api, part):
    # References remain valid and case-sensitive. The same folded name still
    # cannot be taken as independent corroboration of a distinct device.
    data = _example(extra=True).replace(f'"{part}"'.encode(), b'"a"')
    assert len(api.sheet.inspect_sheet(data, *api.base.boards.predict(data))[0]["missing"]) == 13
    with pytest.raises(ValueError, match="^unverified peer crossing$"):
        api.inspect(data)


@pytest.mark.parametrize("part", ["Local", "Main", "Separate", "Aux", "F"])
@pytest.mark.parametrize(
    "decoration", ['<junction x="44" y="0"/>', '<label x="44" y="0" layer="95" size="1"/>']
)
def test_third_party_mark_or_label_at_crossing(api, part, decoration):
    root = ET.fromstring(_example(extra=True))
    (node,) = [
        s for s in root.findall(".//segment") if s.find(f"pinref[@part='{part}']") is not None
    ]
    node.append(ET.fromstring(decoration))
    with pytest.raises(ValueError, match="^unverified peer crossing$"):
        api.inspect(ET.tostring(root))


@pytest.mark.parametrize(
    "data", [b"", None, bytearray(), b"<eagle/>", "private.sch", b"z" * (2**21)]
)
def test_fixed_error_on_bad_document(api, data):
    with pytest.raises(ValueError, match="^unverified peer crossing$"):
        api.inspect(data)
