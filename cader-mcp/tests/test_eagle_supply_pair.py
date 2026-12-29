"""Component fixtures for schematic-only two-supply classification."""

import importlib
from decimal import localcontext
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_supply_pair")


def _fixture(*, extras=3, reverse=False, x=44):
    # No names, electrical values or terminal numbers encode the network roles.
    root = ET.Element("eagle")
    put = ET.SubElement
    doc = put(put(root, "drawing"), "schematic")
    lib = put(put(doc, "libraries"), "library", name="L")
    packages, symbols, models = [put(lib, s) for s in ("packages", "symbols", "devicesets")]
    parts = put(doc, "parts")
    page = put(put(doc, "sheets"), "sheet")
    instances = put(page, "instances")
    nets = put(page, "nets")
    contact = {"P": (0, 0), "Q": (x - 40, -5)}
    for i in range(extras):
        contact[f"S{i}"] = 6 + 2 * i, -5
    for name, pads in (("Host", contact), ("Unit", {"P": (0, 0)}), ("Zed", {}), ("Alpha", {})):
        symbol = put(symbols, "symbol", name=name)
        model = put(models, "deviceset", name=name)
        put(put(model, "gates"), "gate", name="G", symbol=name)
        variant = put(put(model, "devices"), "device", name="")
        if not pads:
            put(symbol, "pin", name=name, x="0", y="0", direction="sup")
            continue
        variant.set("package", name)
        package = put(packages, "package", name=name)
        mapping = put(variant, "connects")
        for i, (pin, (a, b)) in enumerate(pads.items()):
            put(symbol, "pin", name=pin, x=str(a), y=str(b))
            pad = str(9 - i)
            put(mapping, "connect", gate="G", pin=pin, pad=pad)
            put(package, "pad", name=pad, x=str(2 * i), y="0", drill="1")

    def part(name, kind, a, b):
        put(parts, "part", name=name, library="L", deviceset=kind, device="")
        put(instances, "instance", part=name, gate="G", x=str(a), y=str(b))
        return (name, "P" if kind == "Unit" else kind)

    def group(net, pins, wires, *, label=None, fork=None):
        seg = put(net, "segment")
        for owner, key in pins:
            put(seg, "pinref", part=owner, gate="G", pin=key)
        if fork:
            put(seg, "junction", x=str(fork[0]), y=str(fork[1]))
        if label:
            put(seg, "label", x=str(label[0]), y=str(label[1]), size="1", layer="95")
        for a, b, c, d in wires:
            put(seg, "wire", x1=str(a), y1=str(b), x2=str(c), y2=str(d), layer="91", width="0.1")

    part("Component", "Host", 40, 0)
    left = put(nets, "net", name="Zed")
    right = put(nets, "net", name="Alpha")
    group(
        left, [("Component", "P"), part("Main", "Zed", 54, 10)], [(40, 0, 54, 0), (54, 0, 54, 10)]
    )
    group(
        left,
        [part("A", "Unit", -20, 0), part("B", "Unit", 0, 0), part("Ref", "Zed", -10, 10)],
        [(-20, 0, -10, 0), (-10, 0, 0, 0), (-10, 0, -10, 10)],
        fork=(-10, 0),
    )
    group(right, [("Component", "Q"), part("Aux", "Alpha", 39, 5)], [(x, -5, x, 5), (x, 5, 39, 5)])
    group(right, [part("C", "Unit", 70, 0), part("Remote", "Alpha", 80, 0)], [(70, 0, 80, 0)])
    for i in range(extras):
        u = 46 + 2 * i
        label_net = put(nets, "net", name=f"Signal{i}")
        group(label_net, [("Component", f"S{i}")], [(u, -5, u, 5)], label=(u, 3))
        v = 20 + 5 * i
        group(label_net, [part(f"Peer{i}", "Unit", 70, v)], [(70, v, 80, v)], label=(75, v))
    if reverse:
        nets[:] = reversed(nets)
        for net in nets:
            net[:] = reversed(net)
            for seg in net:
                seg[:] = reversed(seg)
        for wire in nets.iter("wire"):
            for axis in "xy":
                attrs = wire.attrib
                p, q = axis + "1", axis + "2"
                attrs[p], attrs[q] = attrs[q], attrs[p]
    return ET.tostring(root)


@pytest.mark.parametrize("extras", [0, 1, 3])
@pytest.mark.parametrize("reverse", [False, True])
def test_only_complete_sheet_counts_no_board_or_name_order(api, monkeypatch, extras, reverse):
    raw = _fixture(extras=extras, reverse=reverse)

    def forbidden(*args, **kwargs):
        raise AssertionError("unexpected repair, board or file operation")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(api.base.boards, "_inventory", forbidden)
    monkeypatch.setattr(api.base.boards, "reference", forbidden)
    monkeypatch.setattr(api.sheet, "repair", forbidden)
    monkeypatch.setattr(api.sheet, "patch", forbidden)
    with localcontext() as ctx:
        ctx.prec = 2
        observation, keys = api._probe(raw)
        assert keys == (("Component", "9"), ("Component", "8"))
        assert observation == api.inspect(raw)
        disguised = raw.replace(b"Zed", b"GND").replace(b"Alpha", b"Supply")
        assert api._probe(disguised) == (observation, keys)
    assert observation == {
        "status": "observed_pair_only",
        "branched_segments": 2,
        "branched_pads": 3,
        "branched_edges": 5,
        "branched_forks": 1,
        "branched_crossing_edges": 2,
        "branched_other_crossings": extras,
        "single_segments": 2,
        "single_pads": 2,
        "single_edges": 3,
        "single_crossing_edges": 2,
        "single_other_crossings": 0,
        "supply_symbols": 4,
        "mutual_crossings": 1,
        "same_device": True,
        "isolation_verified": False,
        "engineering_verified": False,
        "review_only": True,
        "write_authorized": False,
    }


@pytest.mark.parametrize("x", [38, 40, 40.4, 40.6, 46, 53.5, 54])
def test_no_unique_clear_interior(api, x):
    with pytest.raises(ValueError, match="^unverified supply pair$"):
        api.inspect(_fixture(x=x))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b'<junction x="-10" y="0" />', b""),
        (b'<junction x="-10" y="0" />', b'<junction x="-10" y="0" />' * 2),
        (b'part="Remote" gate="G" x="80"', b'part="Remote" gate="G" x="81"'),
        (b'<pinref part="Remote" gate="G" pin="Alpha" />', b""),
        (b'<pinref part="Main" gate="G" pin="Zed" />', b""),
        (b'pin="Q" pad="8"', b'pin="Q" pad="9"'),
        (b'pin="Q" pad="8"', b'pin="Q" pad="7 8"'),
        (b'pin="S2" pad="5"', b'pin="S2" pad="4"'),
        (b'name="8" x="2" y="0"', b'name="8" x="0" y="0"'),
        (b'name="5" x="8" y="0"', b'name="5" x="2" y="0"'),
        (b'<pad name="8"', b'<pad name="4" x="10" y="0" drill="1" /><pad name="8"'),
        (b'name="Zed" x="0" y="0" direction="sup"', b'name="Alpha" x="0" y="0" direction="sup"'),
        (b'name="Alpha" x="0" y="0" direction="sup"', b'name="Alpha" x="0" y="0" direction="in"'),
        (b'name="Alpha"><segment>', b'name="alpha"><segment>'),
        (b'x="46" y="3" size="1"', b'x="46" y="0" size="1"'),
        (b'x="48" y="3" size="1"', b'x="47" y="3" size="1"'),
        (b'x="50" y="3" size="1"', b'x="50" y="3" size="0"'),
        (b'x="75" y="20" size="1"', b'x="75" y="22" size="1"'),
        (b'<label x="46" y="3" size="1" layer="95" />', b""),
        (b'<label x="75" y="20" size="1" layer="95" />', b""),
        (b'x1="70" y1="0" x2="80"', b'x1="70" y1="0" x2="79"'),
        (b'x1="44" y1="-5" x2="44"', b'x1="44" y1="-4" x2="44"'),
        (b'x1="54" y1="0" x2="54"', b'x1="53" y1="0" x2="54"'),
        (b'x1="-10" y1="0" x2="0"', b'x1="-9" y1="0" x2="0"'),
        (b'name="Signal2"', b'name="signal1"'),
        (b'"Peer0"', b'"a"'),
        (b"<sheets>", b"<sheets><sheet />"),
        (b"<drawing>", b"<drawing><board />"),
        (b"<eagle>", b'<!DOCTYPE eagle [<!ENTITY a "x">]><eagle>'),
    ],
)
def test_ambiguous_malformed_or_incomplete(api, old, new):
    raw = _fixture()
    assert old in raw
    with pytest.raises(ValueError, match="^unverified supply pair$"):
        api.inspect(raw.replace(old, new, 1))


@pytest.mark.parametrize("index", [0, 1, 2, 3, 4, 5])
@pytest.mark.parametrize("kind", ["label", "junction"])
def test_mark_at_crossing_rejected_regardless_of_owner(api, index, kind):
    root = ET.fromstring(_fixture())
    segment = root.findall(".//segment")[index]
    extra = {"size": "1", "layer": "95"} if kind == "label" else {}
    ET.SubElement(segment, kind, x="44", y="0", **extra)
    with pytest.raises(ValueError, match="^unverified supply pair$"):
        api.inspect(ET.tostring(root))


@pytest.mark.parametrize("raw", [None, "local.sch", b"", b"<secret>", b"<eagle>" * 300000])
def test_bounded_raw_bytes_only(api, raw):
    with pytest.raises(ValueError, match="^unverified supply pair$"):
        api.inspect(raw)


def _plain_pair(root, coords):
    # An independently anchored complete two-pad line. The older graph
    # check accepts it even when it trespasses on one of our supply paths.
    sheet = root.find("drawing/schematic")
    page = sheet.find("sheets/sheet")
    net = ET.SubElement(page.find("nets"), "net", name="Unrelated")
    seg = ET.SubElement(net, "segment")
    for name, (x, y) in zip(("Foreign1", "Foreign2"), coords, strict=True):
        ET.SubElement(
            sheet.find("parts"), "part", name=name, deviceset="Unit", device="", library="L"
        )
        ET.SubElement(page.find("instances"), "instance", part=name, gate="G", x=str(x), y=str(y))
        ET.SubElement(seg, "pinref", part=name, gate="G", pin="P")
    (x, y), (u, v) = coords
    ET.SubElement(seg, "wire", x1=str(x), y1=str(y), x2=str(u), y2=str(v), layer="91", width="0.1")


@pytest.mark.parametrize(
    "coords",
    [
        ((44, -8), (44, 8)),  # third wire at the mutual crossing
        ((42, 0), (43, 0)),  # overlapping part of a supply path
        ((42, -1), (42, 0)),  # endpoint inside a supply line
        ((42, -2), (42, 2)),  # extra clean crossing but without a labelled host pin
        ((38, -1), (45, -1)),  # another crossing on the opposite supply path
        ((-15, -3), (-15, 3)),  # a nonlocal branch
        ((75, -3), (75, 3)),  # another segment on the single-terminal side
        ((45, 2), (47, 2)),  # the third labelled lead itself must be clear
    ],
)
def test_graph_consistency_alone_does_not_exclude_foreign_contacts(api, coords):
    root = ET.fromstring(_fixture())
    _plain_pair(root, coords)
    raw = ET.tostring(root)
    proof = api.sheet.inspect_sheet(raw, *api.base.boards.predict(raw))[0]
    assert not any(proof[k] for k in ("faults", "missing", "unexpected"))
    with pytest.raises(ValueError, match="^unverified supply pair$"):
        api.inspect(raw)


def test_second_candidate_before_role_filtering(api):
    root = ET.fromstring(_fixture(extras=0))
    # Add an identical device at a distance and repeat just the two local
    # supply paths. Matching branch-role order cannot select a unique site.
    doc = root.find("drawing/schematic")
    for part in ("Component", "Main", "Aux"):
        node = doc.find(f"parts/part[@name='{part}']")
        instance = doc.find(f"sheets/sheet/instances/instance[@part='{part}']")
        ET.SubElement(doc.find("parts"), "part", {**node.attrib, "name": part + "Copy"})
        ET.SubElement(
            doc.find("sheets/sheet/instances"),
            "instance",
            {**instance.attrib, "part": part + "Copy", "x": str(100 + int(instance.get("x")))},
        )
    for net in doc.findall("sheets/sheet/nets/net"):
        item = ET.fromstring(ET.tostring(net.find("segment")))
        for r in item.findall("pinref"):
            r.set("part", r.get("part") + "Copy")
        for wire in item.findall("wire"):
            for key in ("x1", "x2"):
                wire.set(key, str(100 + int(wire.get(key))))
        net.append(item)
    raw = ET.tostring(root)
    with pytest.raises(ValueError, match="ambiguous supply pair"):
        api._probe(raw)


def test_same_geometry_different_owner(api):
    root = ET.fromstring(_fixture())
    doc = root.find("drawing/schematic")
    ET.SubElement(
        doc.find("parts"), "part", name="Outside", deviceset="Unit", device="", library="L"
    )
    ET.SubElement(
        doc.find("sheets/sheet/instances"), "instance", part="Outside", gate="G", x="44", y="-5"
    )
    ref = doc.find(".//pinref[@pin='Q']")
    ref.set("part", "Outside")
    ref.set("pin", "P")
    raw = ET.tostring(root)
    with pytest.raises(ValueError, match="ambiguous supply pair"):
        api._probe(raw)


def test_unreferenced_physical_alias_rejects(api):
    root = ET.fromstring(_fixture())
    lib = root.find("drawing/schematic/libraries/library")
    ET.SubElement(lib.find("symbols/symbol[@name='Unit']"), "pin", name="R", x="50", y="50")
    links = lib.find("devicesets/deviceset[@name='Unit']/devices/device/connects")
    ET.SubElement(links, "connect", gate="G", pin="R", pad="9")
    raw = ET.tostring(root)
    assert api.base.boards.predict(raw) == api.base.boards.predict(_fixture())
    with pytest.raises(ValueError, match="ambiguous terminal mapping"):
        api._probe(raw)
