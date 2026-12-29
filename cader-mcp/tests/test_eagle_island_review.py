"""Synthetic layered forests, terminal-free components and paired review binding."""

import importlib
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as et

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_island_review")


def _pad(placed, signal, x, y, *, through=False, layer="1"):
    index = len(placed)
    k = (f"placed-{index}", "1")
    et.SubElement(signal, "contactref", element=k[0], pad=k[1])
    layers = ("1", "16") if through else (layer,)
    placed[k] = ({(layer, (Decimal(x), Decimal(y))) for layer in layers}, (Decimal(".1"),) * 2)
    return k


def _wire(signal, x, a, y, b, layer="1"):
    return et.SubElement(
        signal, "wire", x1=str(x), x2=str(y), y1=str(a), y2=str(b), layer=layer, width="0.1"
    )


def _via(signal, x, y):
    return et.SubElement(signal, "via", x=str(x), y=str(y), extent="1-16", drill="0.2")


def _shared():
    pcb = et.fromstring("<board><signals><signal name='X'/><signal name='Y'/></signals></board>")
    net, other = pcb[0]
    placed = {}
    pin = _pad(placed, net, 1, 10, through=True)
    for y, base in [(1, 1), (10, 3)]:
        for i in range(4):
            _pad(placed, net, base + 2 * i, y)
    for i in [1, 3, 7]:
        _wire(net, i, 1, i + 2, 1)
    for x, y in [(9, 1), (10, 6), (6, 5), (3, 6)]:
        _via(net, x, y)
    return pcb, net, other, placed, pin


def _run(api, pcb, net, placed, pin):
    edges, skipped = api.routes._routes(pcb)
    assert not skipped
    return api._shared(edges, placed, net, set(placed), pin)


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "reverse",
        "lost",
        "twice",
        "move",
        "foreign",
        "foreign_mid",
        "foreign_overlap",
        "close_track",
        "touch_pad",
        "touch_via",
        "at_same_pad",
        "under_pad",
        "on_track",
        "through",
        "under_orphan",
        "orphan_wire",
        "double",
        "open",
        "cycle",
        "wrong_site",
        "via_overlap",
        "via_detail",
        "wrong_type",
        "via_extent",
        "opposite_plane",
        "other_hits_pin",
        "other_layer",
        "duplicate_ref",
        "wrong_ref",
        "bad_layer",
        "shared_pin",
    ],
)
def test_all_unanchored_components_must_be_explained(api, fault):
    pcb, net, other, placed, pin = _shared()
    first, orphan, *_ = net.findall("via")
    match fault:
        case "reverse":
            net[:] = reversed(list(net))
            for w in net.findall("wire"):
                a, b = w.get("x1"), w.get("x2")
                w.set("x1", b)
                w.set("x2", a)
        case "lost":
            net.remove(orphan)
        case "twice":
            _via(net, 10, 6)
        case "move":
            orphan.set("x", "9")
            orphan.set("y", "1.02")
        case "foreign":
            _wire(other, 10, 6, 12, 6)
        case "foreign_mid":
            _wire(other, 9, 6, 13, 6, "16")
        case "foreign_overlap":
            _wire(other, 11, 6, 10, 6, "16")
        case "close_track":
            _wire(other, 9, 6.1, 11, 6)
        case "touch_pad":
            orphan.set("x", "5.18")
            orphan.set("y", "10")
        case "touch_via":
            _via(other, 10.18, 6)
        case "at_same_pad":
            orphan.set("x", "1")
            orphan.set("y", "10")
        case "under_pad":
            _wire(net, 5, 1, 5, 12)
        case "on_track":
            _via(net, 4, 1)
        case "through":
            _via(net, 10.15, 6)
        case "under_orphan":
            _wire(net, 0, 6, 5, 6)
        case "orphan_wire":
            _wire(net, 11, 8, 13, 8)
        case "double":
            _wire(net, 3, 1, 1, 1)
        case "open":
            net.remove(net.find("wire"))
        case "cycle":
            _wire(net, 1, 1, 3, 3)
            _wire(net, 3, 3, 5, 1)
        case "wrong_site":
            pin = list(placed)[1]
        case "via_overlap":
            orphan.set("x", "6.001")
            orphan.set("y", "5")
        case "via_detail":
            orphan.set("diameter", "0.5")
        case "wrong_type":
            net.remove(first)
            _via(net, 8, 3)
        case "via_extent":
            orphan.set("extent", "2-16")
        case "opposite_plane":
            net.find("wire").set("layer", "16")
        case "other_hits_pin":
            _wire(other, 1, 10, 12, 10, "16")
        case "other_layer":
            _wire(other, 1, 1, 3, 1)
        case "duplicate_ref":
            net.append(net.find("contactref"))
        case "wrong_ref":
            net.find("contactref").set("element", "absent")
        case "bad_layer":
            net.find("wire").set("layer", "2")
        case "shared_pin":
            placed[pin] = placed[list(placed)[1]]
    if fault not in {"ok", "reverse"}:
        with pytest.raises(ValueError):
            _run(api, pcb, net, placed, pin)
        return
    assert _run(api, pcb, net, placed, pin) == {
        "components": 5,
        "via_only": 3,
        "tracks": 3,
        "vias": 4,
        "endpoints": 4,
        "without_endpoint": 5,
        "routed_pairs": 3,
        "one_pad_trees": 1,
        "three_pad_trees": 1,
        "terminal_only_refused": True,
    }


@pytest.mark.parametrize(
    "fault", ["ok", "lost", "short", "unplaced", "extra", "fold", "close", "floating", "polygon"]
)
def test_one_terminal_can_have_two_distinct_layer_endpoints_without_a_graph_edge(api, fault):
    pcb = et.fromstring("<board><signals><signal name='Z'/></signals></board>")
    net = pcb[0][0]
    placed = {}
    pin = _pad(placed, net, 1, 1, through=True)
    _pad(placed, net, 3, 1)
    _pad(placed, net, 5, 1)
    _pad(placed, net, 1, 4, layer="16")
    _wire(net, 1, 1, 3, 1)
    _wire(net, 3, 1, 5, 1)
    back = _wire(net, 1, 1, 1, 4, "16")
    match fault:
        case "lost":
            net.remove(back)
        case "short":
            _via(net, 1, 1)
        case "unplaced":
            _pad(placed, net, 1, 6)
        case "extra":
            _via(net, 6, 6)
        case "fold":
            _wire(net, 1, 1, 5, 1)
        case "close":
            _wire(net, 1, 4, 1, 1, "16")
        case "floating":
            back.set("x1", "2")
        case "polygon":
            et.SubElement(net, "polygon")
    edges, _ = api.routes._routes(pcb)
    args = edges, placed, net, set(placed), pin
    if fault != "ok":
        with pytest.raises(ValueError):
            api._auxiliary(*args)
        return
    assert api._auxiliary(*args) == (2, 4, 6)
    with pytest.raises(ValueError, match="multiple layer hits"):
        api.peer._pieces(*args[:-1])


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "corners",
        "shift",
        "layer",
        "curve",
        "extra",
        "width",
        "hidden",
        "isolate",
        "diagonal",
        "duplicate",
        "missing",
        "other",
        "boundary",
        "foreign",
        "touch",
        "nan",
        "scientific",
        "interior",
    ],
)
def test_two_rectangles_do_not_assign_every_enclosed_center_to_one_signal(api, fault):
    pcb, net, other, placed, _ = _shared()
    for layer in ("16", "1"):
        p = et.SubElement(net, "polygon", layer=layer, width="0.2", isolate="0.3")
        for x, y in [(0, 0), (0, 15), (15, 15), (15, 0)]:
            et.SubElement(p, "vertex", x=str(x), y=str(y))
    a, b = net.findall("polygon")
    match fault:
        case "corners":
            b[:] = [b[2], b[1], b[0], b[3]]
        case "shift":
            b[1].set("y", "14")
            b[2].set("y", "14")
        case "layer":
            a.set("layer", "1")
        case "curve":
            a[1].set("curve", "90")
        case "extra":
            a.append(a[0])
        case "width":
            a.set("width", "0.3")
        case "hidden":
            et.SubElement(b[0], "via")
        case "isolate":
            a.set("isolate", "-1")
        case "diagonal":
            a[1], a[2] = a[2], a[1]
        case "duplicate":
            a[1] = a[2]
        case "missing":
            net.remove(b)
        case "other":
            et.SubElement(other, "polygon")
        case "boundary":
            _pad(placed, other, 0, 4)
        case "foreign":
            _wire(other, 1, 12, 16, 12)
        case "touch":
            _via(other, 15, 9)
        case "nan":
            a.set("width", "NaN")
        case "scientific":
            a[2].set("x", "15e0")
        case "interior":
            a[1].set("x", "4")
    edges, _ = api.routes._routes(pcb)
    if fault not in {"ok", "corners"}:
        with pytest.raises(ValueError):
            api._boundaries(pcb, net, placed, edges)
        return
    _pad(placed, other, 12, 12)
    assert api._boundaries(pcb, net, placed, edges) == 10


@pytest.mark.parametrize(
    "fault", ["ok", "flip", "stale", "unknown", "mixed", "old", "pdf", "date", "tamper", "edit"]
)
@pytest.mark.parametrize("mode", ["supply_islands", "pad_touch"])
def test_bind_two_distinct_branches_without_falling_back(api, monkeypatch, tmp_path, mode, fault):
    host = importlib.import_module("eagle_power_review")
    peer = importlib.import_module("eagle_peer_review")
    touch = importlib.import_module("eagle_pad_touch")
    campaign = "p398-20261229"
    a, b = api.sheet.sha(b"a"), api.sheet.sha(b"b")
    c, d = api.sheet.sha(b"c"), api.sheet.sha(b"d")
    for lib, pins in [(api, (a, b)), (peer, (c, d))]:
        monkeypatch.setattr(lib, "SOURCE_SHA256", pins[0])
        monkeypatch.setattr(lib, "BOARD_SHA256", pins[1])
    assert host._registered(campaign) == {api.NAME: (a, b), peer.NAME: (c, d)}
    name, values, digests = (
        (api.NAME, (b"a", b"b"), (a, b))
        if mode == "supply_islands"
        else (peer.NAME, (b"c", b"d"), (c, d))
    )
    path = tmp_path / ".cader" / "runs" / campaign / "holdout" / "public" / name
    path.parent.mkdir(parents=True)
    for ext, raw in zip((".sch", ".brd"), values, strict=True):
        path.with_suffix(ext).write_bytes(raw)
    called = []

    def record(which, files):
        called.append((which, files))
        return {"review_only": True}

    monkeypatch.setattr(api, "inspect", lambda *files: record("supply_islands", files))
    monkeypatch.setattr(touch, "inspect", lambda *files: record("pad_touch", files))
    x, y = digests
    snapshot = host.review(tmp_path, "snapshot", campaign, x, y)
    assert snapshot == {"scope": mode, "schematic_sha256": x, "board_sha256": y} and not called
    action, pdf = "inspect", None
    match fault:
        case "ok":
            assert host.review(tmp_path, action, campaign, x, y) == {
                "binding": snapshot,
                "observations": {"review_only": True},
            }
            assert called == [(mode, values)]
            return
        case "flip":
            x, y = y, x
        case "stale":
            path.with_suffix(".brd").write_bytes(b"stale")
        case "unknown":
            x = "a" * 64
        case "mixed":
            y = d if y == b else b
        case "old":
            campaign = "p393-20261229"
        case "pdf":
            pdf = "e" * 64
        case "date":
            campaign = "p398-20261230"
        case "tamper":
            path.with_suffix(".sch").write_bytes(b"other")
        case "edit":
            action = "repair"
    with pytest.raises((OSError, ValueError)):
        host.review(tmp_path, action, campaign, x, y, pdf)
    assert not called


@pytest.mark.parametrize(
    "src,brd", [(None, None), (b"", b""), ("x", b"a"), (b"PRIVATE", b"a"), (b"z" * (2**21), b"b")]
)
def test_unregistered_input_fails_before_parsing(api, monkeypatch, src, brd):
    monkeypatch.setattr(api.pair, "_probe", lambda *_: pytest.fail("unregistered source"))
    with pytest.raises(ValueError, match="^unverified island review$"):
        api.inspect(src, brd)


def _connector():
    pcb, shared, branched, placed, second = _shared()
    rules = et.SubElement(pcb, "designrules")
    et.SubElement(rules, "param", name="layerSetup", value="(1*16)")
    for layer in ("1", "16"):
        p = et.SubElement(shared, "polygon", layer=layer, width="0.2", isolate="0.3")
        for x, y in [(0, 0), (0, 35), (25, 35), (25, 0)]:
            et.SubElement(p, "vertex", x=str(x), y=str(y))

    def terminal(signal, index, y):
        key = ("connector", str(index))
        placed[key] = (
            {(layer, (Decimal(1), Decimal(y))) for layer in ("1", "16")},
            (Decimal(".1"),) * 2,
        )
        et.SubElement(signal, "contactref", element=key[0], pad=key[1])
        return key

    shared.remove(shared.find("contactref"))
    del placed[second]
    second = terminal(shared, 2, 10)
    first = terminal(branched, 1, 16)
    for i in (3, 5, 7, 9):
        _pad(placed, branched, i, 16)
    _pad(placed, branched, 14, 16, layer="16")
    for i in range(1, 13):
        _wire(branched, i, 16, i + 1, 16)
    _via(branched, 13, 16)
    _wire(branched, 13, 16, 14, 16, "16")
    for index, y in enumerate((20, 24, 28), 3):
        net = et.SubElement(pcb[0], "signal", name=f"side-{index}")
        terminal(net, index, y)
        _pad(placed, net, 3, y)
        _wire(net, 1, y, 3, y)
    _wire(net, 3, 28, 5, 28)
    _pad(placed, net, 5, 28)
    _wire(net, 1, 28, 1, 32, "16")
    _pad(placed, net, 1, 32, layer="16")
    pads = {
        (r.get("element"), r.get("pad")): n.get("name")
        for n in pcb[0]
        for r in n.findall("contactref")
    }
    return pcb, placed, pads, first, second


@pytest.mark.parametrize(
    "fault",
    [
        "ok",
        "ordered",
        "layer",
        "more_layers",
        "unknown",
        "wrong_owner",
        "pin",
        "stack",
        "named",
        "curve",
        "foreign",
        "same_net",
        "via",
        "via_wire",
        "duplicate",
        "pin_count",
        "missing",
        "label",
        "unrouted",
        "side",
    ],
)
def test_connector_partitions_and_supply_cut_controls(api, fault):
    pcb, placed, pads, first, second = _connector()
    shared, supply, *aux = pcb[0]
    match fault:
        case "ordered":
            pcb[0][:] = list(reversed(pcb[0]))
            for sig in pcb[0]:
                sig[:] = list(reversed(sig))
        case "layer":
            pcb[1][0].set("value", "(1*2*15*16)")
        case "more_layers":
            pcb[1].append(pcb[1][0])
        case "unknown":
            _pad(placed, shared, 18, 18)
        case "wrong_owner":
            first = next(k for k in pads if k[0] != "connector")
        case "pin":
            first, second = second, first
        case "stack":
            placed[first][0].pop()
        case "named":
            shared.set("hidden", "1")
        case "curve":
            supply.find("wire").set("curve", "90")
        case "foreign":
            _wire(aux[0], 13, 16, 15, 16)
        case "same_net":
            pads[second] = pads[first]
        case "via":
            supply.remove(supply.find("via"))
        case "via_wire":
            _wire(shared, 3, 6, 6, 5)
        case "duplicate":
            et.SubElement(supply.find("contactref"), "via")
        case "pin_count":
            pads["connector", "6"] = "X"
        case "missing":
            aux[1].remove(aux[1].find("wire"))
        case "label":
            shared.find("contactref").set("route", "any")
        case "unrouted":
            _wire(aux[0], 10, 1, 11, 1, "19")
        case "side":
            aux[2].findall("wire")[-1].set("layer", "1")
    if fault not in {"ok", "ordered"}:
        with pytest.raises(ValueError):
            api._layout(pcb, placed, pads, first, second)
        return
    result = api._layout(pcb, placed, pads, first, second)
    assert result["centres_inside_both"] == len(placed) == 23
    assert result["supply"]["supply_cut_refusals"] == 14
    assert result["shared"]["via_only"] == 3
    assert result["additional"] == {
        "single_layer_pins": 2,
        "split_layer_pins": 1,
        "routed_pairs": 6,
        "declared_pairs": 8,
        "plating_verified": False,
    }
