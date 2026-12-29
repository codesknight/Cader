"""Synthetic topology and layer swaps. No registered project files are needed."""

import importlib
from copy import deepcopy
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path
from xml.etree import ElementTree as et

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_layer_audit")


_ERROR = "^unverified layer audit$"


def _wire(signal, start, stop, layer="1"):
    return et.SubElement(
        signal,
        "wire",
        x1=str(start[0]),
        y1=str(start[1]),
        x2=str(stop[0]),
        y2=str(stop[1]),
        width="0.1",
        layer=layer,
    )


def _via(signal, x, y):
    return et.SubElement(signal, "via", x=str(x), y=str(y), extent="1-16", drill="0.2")


def _fixture():
    # Two synthetic components hold all top sites and all through sites. Place
    # disjoint straight chains at y=0,10,... and two special nets below them.
    source = et.fromstring("""<eagle><drawing><schematic>
        <libraries><library name="L"><packages/><symbols/><devicesets/></library></libraries>
        <parts/><sheets><sheet><instances/><nets/></sheet></sheets>
        </schematic></drawing></eagle>""")
    board = et.fromstring("""<eagle><drawing><layers/><board>
        <libraries><library name="L"/></libraries>
        <designrules><param name="layerSetup" value="(1*16)"/></designrules>
        <elements/><signals/></board></drawing></eagle>""")
    for i in range(1, 17):
        et.SubElement(
            board.find(".//layers"),
            "layer",
            number=str(i),
            name={1: "Top", 16: "Bottom"}.get(i, f"inside{i}"),
            active="yes" if i in (1, 16) else "no",
        )
    lib = source.find(".//library")
    packages = {}
    symbols = {}
    links = {}
    for name in ["holes", "surface"]:
        packages[name] = et.SubElement(lib.find("packages"), "package", name=name)
        symbols[name] = et.SubElement(lib.find("symbols"), "symbol", name=name)
        model = et.SubElement(lib.find("devicesets"), "deviceset", name=name)
        et.SubElement(et.SubElement(model, "gates"), "gate", name="G", symbol=name)
        device = et.SubElement(et.SubElement(model, "devices"), "device", name="", package=name)
        links[name] = et.SubElement(device, "connects")
        et.SubElement(
            source.find(".//parts"), "part", name=name, library="L", deviceset=name, device=""
        )
        et.SubElement(source.find(".//instances"), "instance", part=name, gate="G", x="0", y="0")
        et.SubElement(
            board.find(".//elements"),
            "element",
            name=name,
            library="L",
            package=name,
            value="",
            x="0",
            y="0",
        )

    def net(name):
        et.SubElement(source.find(".//nets"), "net", name=name)
        return et.SubElement(board.find(".//signals"), "signal", name=name)

    def pad(signal, x, y, *, through=False):
        name = "holes" if through else "surface"
        package = packages[name]
        label = str(len(package))
        pt = {"name": label, "x": str(x), "y": str(y)}
        if through:
            et.SubElement(package, "pad", **pt, diameter="0.4", drill="0.2")
        else:
            et.SubElement(package, "smd", **pt, layer="1", dx="0.2", dy="0.2")
        et.SubElement(symbols[name], "pin", **pt)
        et.SubElement(links[name], "connect", gate="G", pin=label, pad=label)
        et.SubElement(signal, "contactref", element=name, pad=label)
        segment = et.SubElement(source.find(".//nets")[-1], "segment")
        et.SubElement(segment, "pinref", part=name, pin=label, gate="G")
        _wire(segment, (x, y), (x, y + 1), "91")
        if signal.get("name") == "fork":
            et.SubElement(segment, "label", x=str(x), y=str(y + 1), layer="95", size="1")
        return name, label

    # top tracks, bottom tracks, internal sites, through-hole right end
    chains = [
        (11, 2, [1, 2, 5, 8], True),
        (7, 2, [3], True),
        (7, 2, [4], True),
        (7, 3, [2, 4], True),
        (8, 3, [2, 4], True),
        (6, 0, [2], True),
        (5, 0, [], True),
        (3, 0, [], True),
        (6, 0, [1], False),
        (4, 0, [3], False),
        (6, 0, [3], False),
        (6, 0, [4], False),
        (3, 0, [], False),
        (5, 0, [], False),
        (3, 0, [], False),
    ]
    for j, (top, bottom, mid, through) in enumerate(chains):
        n = net(f"chain{j}")
        y = 10 * j
        for x in range(top + bottom):
            _wire(n, (x, y), (x + 1, y), "1" if x < top else "16")
        if bottom:
            _via(n, top, y)
        for x in [0, *mid]:
            pad(n, x, y)
        terminal = pad(n, top + bottom, y, through=through)
        if j == 0:
            supply = terminal

    # Two trees. Only the pad at (6,160) is incident to both, once per face.
    n = net("fork")
    for x in range(9):
        _wire(n, (x, 160), (x + 1, 160), "16" if x < 6 else "1")
    pad(n, 6, 160, through=True)
    pad(n, 9, 160)
    for x, length in [(0, 1), (4, 3)]:
        _via(n, x, 160)
        for y in range(160, 160 + length):
            _wire(n, (x, y), (x, y + 1))
        pad(n, x, 160 + length)

    n = net("plane")
    shared = pad(n, 0, 190, through=True)
    for y in (180, 190):
        for x in (2, 4, 6, 8):
            pad(n, x, y)
    for x in (2, 4, 8):
        _wire(n, (x, 180), (x + 2, 180))
    for x in (10, 12, 14, 16):
        _via(n, x, 180)
    for layer in ("1", "16"):
        shape = et.SubElement(n, "polygon", layer=layer, width="0.1", isolate="0.3")
        for x, y in [(-2, -2), (20, -2), (20, 195), (-2, 195)]:
            et.SubElement(shape, "vertex", x=str(x), y=str(y))
    board.find(".//library").append(deepcopy(lib.find("packages")))
    return source, board, (supply, shared)


def _bind(api, monkeypatch, source, board, keys):
    a, b = et.tostring(source), et.tostring(board)
    monkeypatch.setattr(api, "SOURCE_SHA256", api.sheet.sha(a))
    monkeypatch.setattr(api, "BOARD_SHA256", api.sheet.sha(b))
    # Isolate the unrelated schematic crossing probe. Endpoint, package,
    # pinref, contactref, route and component checks all use the generated XML.
    monkeypatch.setattr(api.pair, "_probe", lambda _: ({}, keys))
    return a, b


@pytest.mark.parametrize("reverse", [False, True])
def test_whole_board_only_aggregate_counts(api, monkeypatch, reverse):
    source, board, keys = _fixture()
    if reverse:
        signals = board.find(".//signals")
        signals[:] = reversed(signals)
        for net in signals:
            net[:] = reversed(net)
            for line in net.findall("wire"):
                for axis in "xy":
                    a, b = axis + "1", axis + "2"
                    line.attrib[a], line.attrib[b] = line.attrib[b], line.attrib[a]
    a, b = _bind(api, monkeypatch, source, board, keys)

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected I/O or repair")

    for obj, name in [
        (Path, "read_bytes"),
        (Path, "write_bytes"),
        (api.sheet, "patch"),
        (api.sheet, "repair"),
    ]:
        monkeypatch.setattr(obj, name, forbidden)
    with localcontext() as c:
        c.prec = 2
        result = api.inspect(a, b)
        assert c.prec == 2
    assert result == {
        "status": "layer_audit_only",
        "signals": 17,
        "pads": 58,
        "pad_sites": 68,
        "active_pads": 53,
        "active_sites": 54,
        "top_tracks": 97,
        "bottom_tracks": 18,
        "vias": 11,
        "wire_trees": 26,
        "trees": 22,
        "vertices": 148,
        "split_pads": 1,
        "split_top_tree_pads": 2,
        "split_bottom_tree_pads": 3,
        "single_tree_signals": 15,
        "shared_trees": 5,
        "top_only_through_pads": 3,
        "bottom_only_through_pads": 5,
        "through_without_endpoint": 1,
        "surface_without_endpoint": 4,
        "two_face_vias": 7,
        "one_face_vias": 1,
        "via_only_trees": 3,
        "coincident_sites": 8,
        "layer_variants": 2145,
        "same_pad_variants": 137,
        "same_pad_via_variants": 46,
        "dangling_variants": 46,
        "review_only": True,
        "write_authorized": False,
        "physical_continuity_verified": False,
        "plating_verified": False,
        "pour_verified": False,
        "drc_verified": False,
        "engineering_verified": False,
    }


def test_wrong_originals_fail_before_any_xml_processing(api, monkeypatch):
    a, b = _bind(api, monkeypatch, *_fixture())
    monkeypatch.setattr(api, "_audit", lambda *_: pytest.fail("unexpected XML processing"))
    for pair in (
        (a + b" ", b),
        (a, b + b" "),
        (b, a),
        (None, b),
        (a, "private"),
        (bytearray(a), b),
        (b"", b),
        (a, b"x" * 2**21),
    ):
        with pytest.raises(ValueError, match=_ERROR):
            api.inspect(*pair)


@pytest.mark.parametrize("data", [b"<!ENTITY leak 'text'>", b"<eagle>", b"\x00", b"\xff"])
def test_rebound_malformed_xml_has_redacted_error(api, monkeypatch, data):
    a, b = _bind(api, monkeypatch, *_fixture())
    with monkeypatch.context() as m:
        m.setattr(api, "SOURCE_SHA256", api.sheet.sha(data))
        with pytest.raises(ValueError, match=_ERROR):
            api.inspect(data, b)
    monkeypatch.setattr(api, "BOARD_SHA256", api.sheet.sha(data))
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(a, data)


@pytest.mark.parametrize(
    "side,path,key,value",
    [
        ("S", "pinref", "pin", "missing"),
        ("S", "pinref", "gate", "other"),
        ("S", "connect", "pad", "0 1"),
        ("S", "connect", "gate", "X"),
        ("S", "instance", "part", "new"),
        ("S", "part", "library", "missing"),
        ("S", "pad", "drill", "0.01"),
        ("S", "smd", "x", "0.000000001"),
        ("B", "element", "rot", "MR0"),
        ("B", "element", "x", "0.1"),
        ("B", "pad", "drill", "1"),
        ("B", "smd", "layer", "16"),
        ("B", "layer", "name", "unknown"),
        ("B", "layer", "active", "no"),
        ("B", "layer[@number='8']", "active", "yes"),
        ("B", "param", "value", "(1*2*16)"),
        ("B", "signal", "name", "wrong"),
        ("B", "signal", "class", "X"),
        ("B", "contactref", "pad", "XXX"),
        ("B", "contactref", "route", "all"),
        ("B", "via", "diameter", "0.5"),
        ("B", "via", "extent", "2-16"),
        ("B", "via", "x", "0.000000001"),
        ("B", "via", "drill", "0"),
        ("B", "wire", "layer", "19"),
        ("B", "wire", "layer", "2"),
        ("B", "wire", "curve", "90"),
        ("B", "wire", "width", "0"),
        ("B", "wire", "x1", "1"),
        ("B", "wire", "x2", "1.000000001"),
        ("B", "polygon", "layer", "16"),
        ("B", "polygon", "isolate", "0.1"),
        ("B", "vertex", "curve", "10"),
        ("B", "vertex", "x", "-1"),
    ],
)
def test_rebinding_does_not_override_structure(api, monkeypatch, side, path, key, value):
    source, board, keys = _fixture()
    doc = source if side == "S" else board
    target = doc.find(".//" + path)
    assert target.get(key) != value
    target.set(key, value)
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(*_bind(api, monkeypatch, source, board, keys))


@pytest.mark.parametrize(
    "fault",
    [
        "lost_via",
        "hidden_via",
        "duplicate_setup",
        "duplicate_wire",
        "extra_copper",
        "orphan_on_track",
        "orphan_on_pad",
        "orphan_on_sibling",
        "wrong_owner",
        "pad_mirror",
        "roundness",
        "unlabelled",
        "substituted",
        "split_swap",
        "via_swap",
        "single_net_gap",
        "stationary_cycle",
        "shifted_contours",
    ],
)
def test_unexplained_layer_or_endpoint_evidence_refused(api, monkeypatch, fault):
    source, board, keys = _fixture()
    plane = board.find(".//signal[@name='plane']")
    fork = board.find(".//signal[@name='fork']")
    orphan = plane.findall("via")[-1]
    match fault:
        case "lost_via":
            plane.remove(orphan)
        case "hidden_via":
            plane.remove(orphan)
            board.find(".//board").append(orphan)
        case "duplicate_setup":
            board.find(".//designrules").append(deepcopy(board.find(".//param")))
        case "duplicate_wire":
            fork.append(deepcopy(fork.find("wire")))
        case "extra_copper":
            _wire(board.find(".//board"), (0, 0), (0, 10))
        case "orphan_on_track":
            orphan.attrib.update(x="2.5", y="160")
        case "orphan_on_pad":
            orphan.attrib.update(x="0", y="190")
        case "orphan_on_sibling":
            orphan.set("x", "14")
        case "wrong_owner":
            plane.remove(orphan)
            fork.append(orphan)
        case "pad_mirror":
            for doc in source, board:
                doc.find(".//pad").set("rot", "MR90")
        case "roundness":
            for doc in source, board:
                doc.find(".//smd").set("roundness", "20")
        case "unlabelled":
            seg = source.find(".//net[@name='fork']/segment")
            seg.remove(seg.find("label"))
        case "substituted":
            keys = (keys[0], ("surface", "0"))
        case "split_swap":
            lines = fork.findall("wire")
            lines[5].set("layer", "1")
            lines[6].set("layer", "16")
        case "via_swap":
            lines = board.find(".//signal[@name='chain0']").findall("wire")
            lines[10].set("layer", "16")
            lines[11].set("layer", "1")
        case "single_net_gap":
            board.find(".//signal[@name='chain8']/wire").set("x2", "1.5")
        case "stationary_cycle":
            lines = board.find(".//signal[@name='chain8']").findall("wire")
            lines[3].set("x2", "2")
        case "shifted_contours":
            for shape in plane.findall("polygon"):
                for vertex in shape:
                    if vertex.get("x") == "20":
                        vertex.set("x", "15")
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(*_bind(api, monkeypatch, source, board, keys))


@pytest.mark.parametrize("layer", ["1", "16"])
@pytest.mark.parametrize(
    "x,y,collision",
    [
        ("3", "0", True),
        ("3", "0.15", True),
        ("3", "0.150000001", False),
        ("0", "0", True),
        ("-0.15", "0", True),
        ("-0.150000001", "0", False),
        ("-0.09", "0.12", True),
        ("-0.09", "0.120000001", False),
    ],
)
def test_via_against_exact_foreign_track_width(api, layer, x, y, collision):
    line = (layer, (D(0), D(0))), (layer, (D(6), D(0))), None, object(), D("0.05")
    p = (D(x), D(y))
    via = ("1", p), ("16", p), None, object(), D("0.1")
    if collision:
        with pytest.raises(ValueError, match="foreign drill contact"):
            api._drills([line], [via], {})
    else:
        api._drills([line], [via], {})


def test_swap_preserves_all_pad_and_via_counts_but_breaks_both_trees(api):
    _, board, _ = _fixture()
    root = board.find("drawing/board")
    sites = api._sites(api.routes._pads(root))
    net = root.find(".//signal[@name='fork']")

    def observe():
        edges = [row for row in api.routes._routes(root)[0] if row[3] is net]
        points = set(sites) | {p for a, b, e, *_ in edges if e.tag == "via" for p in (a, b)}
        counts = api._hits([e for e in edges if e[2].tag == "wire"])
        graph = api.routes._graph(edges)
        return (
            {p: counts[p] for p in points},
            len(graph) - len(edges),
            len(api._unclaimed(graph, sites)),
        )

    expected, trees, loose = observe()
    assert (trees, loose) == (2, 0)
    lines = net.findall("wire")
    lines[5].set("layer", "1")
    lines[6].set("layer", "16")
    assert observe() == (expected, 4, 4)


def test_layer_search_is_bounded_before_permutations(api):
    with pytest.raises(ValueError, match="layer trial limit"):
        api._variants([(("1", (0, 0)), ("1", (1, 1)))] * 14, [], {})


@pytest.mark.parametrize(
    "fault",
    [
        "dangling",
        "via_owner",
        "pad_owner",
        "duplicate_via",
        "hidden_branch",
        "cycle",
        "wire_only_island",
    ],
)
def test_wire_faces_must_be_accounted_for_before_using_vias(api, fault):
    _, board, _ = _fixture()
    root = board.find("drawing/board")
    sites = api._sites(api.routes._pads(root))
    pads = {
        (r.get("element"), r.get("pad")): n.get("name")
        for n in root.find("signals")
        for r in n.findall("contactref")
    }
    net = root.find(".//signal[@name='chain0']")
    via = net.find("via")
    match fault:
        case "dangling":
            net.find("wire").set("x2", "0.8")
        case "via_owner":
            net.remove(via)
            root.find(".//signal[@name='plane']").append(via)
        case "pad_owner":
            pads["holes", "0"] = "unverified"
        case "duplicate_via":
            net.append(deepcopy(via))
        case "hidden_branch":
            _wire(net, (4, 0), (4, 2))
        case "cycle":
            _wire(net, (0, 0), (11, 0))
        case "wire_only_island":
            _wire(net, (1, 1), (2, 1))
            _via(net, 1, 1)
            _via(net, 2, 1)
    edges, _ = api.routes._routes(root)
    with pytest.raises(ValueError):
        api._wire_trees(
            [e for e in edges if e[2].tag == "wire"],
            [e for e in edges if e[2].tag == "via"],
            sites,
            pads,
        )


def test_unmarked_same_signal_drill_inside_a_track_is_not_an_endpoint(api):
    owner = object()
    via = ("1", (1, 0)), ("16", (1, 0)), None, owner, D("0.1")
    wire = ("16", (0, 0)), ("16", (2, 0)), None, owner, D("0.05")
    with pytest.raises(ValueError, match="unmarked via"):
        api._drills([wire], [via], {})
    api._drills([(via[1], *wire[1:])], [via], {})


def test_largest_layer_search_has_35_unclaimed_leaf_witnesses(api):
    _, board, _ = _fixture()
    root = board.find("drawing/board")
    sites = api._sites(api.routes._pads(root))
    net = root.find(".//signal[@name='fork']")
    edges = [e for e in api.routes._routes(root)[0] if e[3] is net]
    assert api._variants(
        [e for e in edges if e[2].tag == "wire"], [e for e in edges if e[2].tag == "via"], sites
    ) == {
        "layer_variants": 1715,
        "same_pad_variants": 111,
        "same_pad_via_variants": 35,
        "dangling_variants": 35,
    }
