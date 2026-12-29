"""Synthetic supply marks, independent terminal domains and a remote guide."""

import importlib
from collections import Counter
from copy import deepcopy
from decimal import localcontext
from itertools import combinations, permutations
from pathlib import Path
from xml.etree import ElementTree as et

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_double_supply")


def _wire(parent, start, end, layer="91"):
    return et.SubElement(
        parent,
        "wire",
        x1=str(start[0]),
        y1=str(start[1]),
        x2=str(end[0]),
        y2=str(end[1]),
        layer=layer,
        width="0.1",
    )


def _path(parent, points, layer="91"):
    for start, end in zip(points, points[1:], strict=False):
        _wire(parent, start, end, layer)


def _dot(segment, x, y):
    return et.SubElement(segment, "junction", x=str(x), y=str(y))


def _pair():
    source = et.fromstring("""<eagle><drawing><schematic>
        <libraries><library name="Test">
        <packages><package name="surface"><smd name="1" layer="1" x="0" y="0" dx="1" dy="1"/>
        </package><package name="hole"><pad name="1" x="0" y="0" drill="0.2" diameter="0.5"/>
        </package></packages><symbols/><devicesets/></library></libraries><parts/>
        <sheets><sheet><instances/><nets><net name="Supply"/><net name="Filler"/></nets>
        </sheet></sheets>
        </schematic></drawing></eagle>""")
    board = et.fromstring("""<eagle><drawing><layers>
        <layer name="Top" number="1" active="yes"/>
        <layer name="Bottom" number="16" active="yes"/>
        <layer name="Unrouted" number="19" active="yes"/>
        </layers><board>
        <designrules><param name="layerSetup" value="(1*16)"/></designrules>
        <libraries><library name="Test"/></libraries><elements/>
        <signals><signal name="Supply"/><signal name="Filler"/></signals>
        </board></drawing></eagle>""")
    board.find(".//library").append(deepcopy(source.find(".//packages")))
    for kind in ("surface", "hole", "flag"):
        symbol = et.SubElement(source.find(".//symbols"), "symbol", name=kind)
        pin = et.SubElement(symbol, "pin", name="Supply" if kind == "flag" else "P", x="0", y="0")
        model = et.SubElement(source.find(".//devicesets"), "deviceset", name=kind)
        et.SubElement(et.SubElement(model, "gates"), "gate", name="G", symbol=kind)
        device = et.SubElement(et.SubElement(model, "devices"), "device", name="")
        if kind == "flag":
            pin.set("direction", "sup")
        else:
            device.set("package", kind)
            et.SubElement(et.SubElement(device, "connects"), "connect", gate="G", pin="P", pad="1")

    net, filler = source.find(".//nets")
    main, other = board.find(".//signals")
    locs = [(2 * i, 0) for i in range(13)] + [(30, 4), (34, 4), (37, 5), (0, 40), (1, 40)]

    def terminal(seg, x, y, *, flag=False, signal=main):
        i = len(board.find(".//elements"))
        name = f"device{i}" if not flag else "symbol" + str(len(source.find(".//parts")))
        kind = "flag" if flag else ("hole" if 13 <= i <= 15 else "surface")
        et.SubElement(
            source.find(".//parts"), "part", name=name, library="Test", deviceset=kind, device=""
        )
        et.SubElement(
            source.find(".//instances"), "instance", part=name, gate="G", x=str(x), y=str(y)
        )
        et.SubElement(seg, "pinref", part=name, gate="G", pin="Supply" if flag else "P")
        if not flag:
            a, b = locs[i]
            et.SubElement(
                board.find(".//elements"),
                "element",
                name=name,
                library="Test",
                package=kind,
                x=str(a),
                y=str(b),
                value="",
            )
            et.SubElement(signal, "contactref", element=name, pad="1")

    # Four bare tips, three physical pins, one symbol and one bent lead.
    seg = et.SubElement(net, "segment")
    for u, v in [((-10, 0), (-0.2, 0)), ((10, 0), (0.2, 0)), ((8, 8), (0, 8))]:
        terminal(seg, *u)
        _wire(seg, u, v)
    _wire(seg, (0, 8), (0, 0.2))
    terminal(seg, 0, -10, flag=True)
    _wire(seg, (0, -10), (0, -0.2))
    _dot(seg, 0, 0).tail = "\n  "
    _dot(seg, 0, 0)

    def chain(y, count, pins, marks, supply):
        seg = et.SubElement(net, "segment")
        terminal(seg, supply, y, flag=True)
        for x in pins:
            terminal(seg, x, y)
        _path(seg, [(4 * i, y) for i in range(count + 1)])
        for x in marks:
            _dot(seg, x, y)

    chain(30, 1, [4], [], 0)
    chain(60, 7, [0, 4, 8, 16, 28], [4, 8, 12, 16], 12)
    chain(120, 4, [4, 8, 12, 16], [4, 8, 12], 0)
    seg = et.SubElement(net, "segment")
    terminal(seg, -4, 90, flag=True)
    _path(seg, [(-4, 90), (0, 90), (6, 90), (10, 90)])
    terminal(seg, 10, 90)
    for x in (0, 6):
        _dot(seg, x, 90)
        _wire(seg, (x, 90), (x, 96))
        terminal(seg, x, 96)

    # Additional single-record sites prevent a local check from silently
    # accepting a second duplicate on another signal.
    row = et.SubElement(filler, "segment")
    _path(row, [(x, 150) for x in range(76)])
    for x in range(1, 75):
        _dot(row, x, 150)
    for x in (0, 75):
        terminal(row, x, 150, signal=other)
    _wire(other, (0, 40), (1, 40), "1")

    _path(main, [(x, 0) for x in range(38)], "1")
    for x, y in [(30, 4), (34, 4), (37, 5)]:
        et.SubElement(main, "via", x=str(x), y="0", extent="1-16", drill="0.1")
        _path(main, [(x, z) for z in range(y + 1)], "16")
    _wire(main, (10, 0.2), (10.2, 0.2), "1")
    guide = _wire(main, (10, 0), (10, 0.2), "19")
    guide.attrib.update(width="0", extent="1-1")
    return source, board


def _run(api, source, board):
    return api.inspect(et.tostring(source), et.tostring(board))


def _expected():
    return {
        "status": "double_supply_observed",
        "arms": 4,
        "local_pads": 3,
        "remote_leaf_pads": 1,
        "signal_pads": 16,
        "single_sites": 83,
        "center_records": 2,
        "records_preserved": True,
        "subsets": 16,
        "partitions": 15,
        "object_assignments": 16,
        "missing_pairs": 42,
        "three_arm_missing": 39,
        "local_subset_solutions": 2,
        "local_partition_solutions": 2,
        "local_object_solutions": 4,
        "leaf_subset_solutions": 1,
        "leaf_partition_solutions": 1,
        "leaf_object_solutions": 2,
        "leaf_runner_up": 3,
        "signal_subset_solutions": 1,
        "signal_partition_solutions": 1,
        "signal_object_solutions": 2,
        "signal_runner_up": 15,
        "unrouted": 1,
        "other_segment": True,
        "separate_stub_edges": 1,
        "centres_inside_one_pad": True,
        "board_complete": False,
        "physical_continuity_verified": False,
        "review_only": True,
        "write_authorized": False,
        "object_identity_verified": False,
        "engineering_verified": False,
    }


@pytest.mark.parametrize("reverse", [False, True])
def test_synthetic_identity_and_no_repairs(api, monkeypatch, reverse):
    source, board = _pair()
    if reverse:
        for doc in source, board:
            for segment in [*doc.iter("segment"), *doc.iter("signal"), *doc.iter("net")]:
                segment[:] = reversed(segment)
            for w in doc.iter("wire"):
                for axis in "xy":
                    a, b = axis + "1", axis + "2"
                    w.attrib[a], w.attrib[b] = w.attrib[b], w.attrib[a]

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected file access or repair")

    for key in ("repair", "plan", "patch", "combine"):
        monkeypatch.setattr(api.sheet, key, forbidden)
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    with localcontext() as context:
        context.prec = 2
        assert _run(api, source, board) == _expected()
        assert context.prec == 2


_ERROR = "^unverified double supply$"


@pytest.mark.parametrize("bad", [None, bytearray(b"<eagle/>"), "", b"", b"x" * 2**21])
def test_out_of_scope_arguments_rejected_before_parsing(api, monkeypatch, bad):
    monkeypatch.setattr(api, "_sheet", lambda *_: pytest.fail("unexpected parser call"))
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(bad, b"board")
    with pytest.raises(ValueError, match=_ERROR):
        api.inspect(b"source", bad)


@pytest.mark.parametrize("bad", [b"<!ENTITY x 'hidden'>", b"<eagle>", b"\x00", b"\xff"])
def test_invalid_documents_fail_closed_without_reflecting_input(api, bad):
    s, b = map(et.tostring, _pair())
    for docs in ((s, bad), (bad, b)):
        with pytest.raises(ValueError, match=_ERROR):
            api.inspect(*docs)


def test_ordered_byte_spans_even_when_the_two_tags_are_identical(api):
    s, b = _pair()
    raw = et.tostring(s)
    page = s.find(".//sheet")
    slots, singles = api._records(raw, page, 0, (0, 0))
    first, second = slots
    assert singles == 83 and first[1] < second[0]
    assert raw[slice(*first)] == raw[slice(*second)] and raw[first[1] : second[0]] == b"\n  "
    # The pair is recognized independently of absolute offsets.
    assert api.inspect(b"\n" + raw, et.tostring(b)) == _expected()


@pytest.mark.parametrize(
    "fault",
    [
        "removed",
        "third",
        "foreign_duplicate",
        "elsewhere",
        "new_owner",
        "extra_field",
        "different_spelling",
        "reordered_attributes",
        "different_coordinate",
        "hidden_body",
        "intervening_text",
        "intervening_entity",
        "extra_local_site",
        "extra_foreign_site",
        "missing_foreign_site",
        "same_marks_shifted",
        "marker_as_text",
    ],
)
def test_raw_identity_and_ownership_are_never_collapsed(api, fault):
    source, board = _pair()
    main, filler = source.find(".//nets")
    local = main[0]
    first, second = local.findall("junction")
    other = filler.find("segment")
    match fault:
        case "removed":
            local.remove(first)
        case "third":
            local.append(deepcopy(first))
        case "foreign_duplicate":
            other.append(deepcopy(other.find("junction")))
        case "elsewhere":
            local.remove(second)
            other.append(second)
        case "new_owner":
            local.remove(second)
            main[1].append(second)
        case "extra_field":
            for marker in first, second:
                marker.set("hidden", "yes")
        case "different_spelling":
            second.set("x", "0.00")
        case "reordered_attributes":
            second.set("x", second.attrib.pop("x"))
        case "different_coordinate":
            first.set("x", "0.000000001")
        case "hidden_body":
            et.SubElement(second, "wire")
        case "intervening_text":
            first.tail = "payload"
        case "intervening_entity":
            ref = local.find("pinref")
            local.remove(ref)
            local.insert(list(local).index(second), ref)
        case "extra_local_site":
            _dot(local, 0, 8)
        case "extra_foreign_site":
            _dot(other, 0, 150)
        case "missing_foreign_site":
            other.remove(other.find("junction"))
        case "same_marks_shifted":
            for marker in first, second:
                marker.set("y", "0.000000001")
        case "marker_as_text":
            local.remove(first)
            local.text = et.tostring(first, encoding="unicode")
    with pytest.raises(ValueError, match=_ERROR):
        _run(api, source, board)


@pytest.mark.parametrize(
    "fault",
    [
        "axis",
        "tip",
        "touch",
        "long_gap",
        "fold",
        "supply_at_tip",
        "stray_pin",
        "local_label",
        "local_supply",
        "bad_signal_name",
        "remote_entry",
        "remote_mark",
        "remote_extra_pin",
        "remote_gap",
        "remote_diagonal",
        "remote_label",
        "competing_net",
        "foreign_crossing",
        "foreign_extension",
        "near_extension",
        "remote_alias",
        "supply_alias",
        "unknown_vertex",
    ],
)
def test_local_or_remote_schematic_conflict_is_rejected_before_board(api, monkeypatch, fault):
    source, board = _pair()
    main, filler = source.find(".//nets")
    local, leaf, middle, *_ = main
    wires = local.findall("wire")
    instances = source.find(".//instances")
    match fault:
        case "axis":
            wires[0].set("y2", "0.3")
        case "tip":
            wires[0].set("x2", "0.1")
        case "touch":
            wires[0].set("x2", "0")
        case "long_gap":
            wires[0].set("x2", "-0.600000001")
        case "fold":
            wires[2].set("x1", "0")
        case "supply_at_tip":
            instances[3].set("y", "-0.2")
        case "stray_pin":
            instances[0].set("x", "-5")
        case "local_label":
            et.SubElement(local, "label", x="2", y="0", layer="95", size="1")
        case "local_supply":
            local.remove(local.findall("pinref")[-1])
        case "bad_signal_name":
            main.set("name", "other")
        case "remote_entry":
            leaf.remove(leaf.find("pinref"))
        case "remote_mark":
            _dot(leaf, 4, 30)
        case "remote_extra_pin":
            leaf.append(deepcopy(leaf.find("pinref")))
        case "remote_gap":
            middle.find("wire").set("x2", "3.8")
        case "remote_diagonal":
            middle.find("wire").set("y1", "62")
        case "remote_label":
            et.SubElement(leaf, "label", x="0", y="30", layer="95", size="1")
        case "competing_net":
            et.SubElement(source.find(".//nets"), "net", name="sUpPlY")
        case "foreign_crossing" | "foreign_extension" | "near_extension":
            x = {"foreign_crossing": 3, "foreign_extension": 0.1, "near_extension": 0.5}[fault]
            end = 0.5 if fault == "near_extension" else -1
            _path(filler[0], [(0, 150), (0, 145), (x, 145), (x, end)])
        case "remote_alias":
            instances[5].set("x", "0")
        case "supply_alias":
            symbol = source.find(".//symbol[@name='flag']/pin")
            symbol.set("direction", "in")
        case "unknown_vertex":
            et.SubElement(middle, "node")
    monkeypatch.setattr(api, "_board", lambda *_: pytest.fail("board cannot select the centre"))
    with pytest.raises(ValueError, match=_ERROR):
        _run(api, source, board)


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "extra",
        "foreign",
        "cross_layer",
        "extent",
        "copper_width",
        "exotic_field",
        "point",
        "unplaced",
        "other_pad",
        "local_pad",
        "leaf_pad",
        "foreign_at_guide",
        "outside_land",
        "stub_moved",
        "stub_width",
        "wrong_pad",
        "lost_via",
        "topology",
        "mismatched_shape",
        "mismatched_map",
        "unsupported_pad",
        "bad_diameter",
        "hidden",
    ],
)
def test_unrouted_link_must_belong_to_distinct_segment_of_same_signal(api, fault):
    source, board = _pair()
    main, other = board.find(".//signals")
    guide = main.find("wire[@layer='19']")
    stub = main.findall("wire")[-2]
    match fault:
        case "missing":
            main.remove(guide)
        case "extra":
            other.append(deepcopy(guide))
        case "foreign":
            main.remove(guide)
            other.append(guide)
        case "cross_layer":
            guide.set("layer", "16")
        case "extent":
            guide.set("extent", "1-16")
        case "copper_width":
            guide.set("width", "0.1")
        case "exotic_field":
            guide.set("curve", "90")
        case "point":
            guide.set("y2", "0")
        case "unplaced":
            guide.set("x1", "10.01")
        case "other_pad":
            guide.set("x2", "12")
        case "local_pad" | "leaf_pad":
            x = 2 if fault == "local_pad" else 6
            guide.attrib.update(x1=str(x), x2=str(x))
            stub.attrib.update(x1=str(x), x2=str(x + 0.2))
        case "foreign_at_guide":
            _wire(other, (9, 0.1), (11, 0.1), "1")
        case "outside_land":
            stub.set("x2", "10.5")
        case "stub_moved":
            stub.set("y1", "0.200000001")
        case "stub_width":
            stub.set("width", "0")
        case "wrong_pad":
            main.find("contactref").set("pad", "2")
        case "lost_via":
            main.remove(main.find("via"))
        case "topology":
            main.find("wire").set("x2", "1.000000001")
        case "mismatched_shape":
            board.find(".//smd").set("dx", "2")
        case "mismatched_map":
            source.find(".//connect").set("pad", "2")
        case "unsupported_pad":
            for doc in source, board:
                doc.find(".//smd").set("roundness", "100")
        case "bad_diameter":
            board.find(".//pad").set("diameter", "0.01")
        case "hidden":
            board.find(".//board").append(deepcopy(guide))
    with pytest.raises(ValueError, match=_ERROR):
        _run(api, source, board)


def _assign(order):
    roles = {i: order[min(i, 3)] for i in range(16)}
    pairs = [(a, b) for a, b in combinations(roles, 2) if roles[a] != roles[b]]
    return roles, pairs


@pytest.mark.parametrize("order", list(permutations(range(4))))
def test_order_independent_pair_evidence(api, order):
    roles, pairs = _assign(order)
    assert sorted(Counter(roles.values()).values()) == [1, 1, 1, 13]
    out = api._hypotheses(roles, {0, 1, 2}, {3}, ((1, 2), (3, 4)), pairs)
    assert len(out) == 16 and out == {k: _expected()[k] for k in out}


def test_equal_count_wrong_missing_pair_is_not_a_solution(api):
    roles, pairs = _assign(range(4))
    assert (3, 4) not in pairs
    pairs[-1] = (3, 4)
    with pytest.raises(ValueError):
        api._hypotheses(roles, {0, 1, 2}, {3}, ((1, 2), (3, 4)), pairs)


def test_unused_symbol_pin_alias_is_still_ambiguous(api):
    source, board = _pair()
    symbol = source.find(".//symbol[@name='surface']")
    et.SubElement(symbol, "pin", name="shadow", x="1", y="1")
    links = source.find(".//deviceset[@name='surface']/devices/device/connects")
    et.SubElement(links, "connect", gate="G", pin="shadow", pad="1")
    with pytest.raises(ValueError, match=_ERROR):
        _run(api, source, board)


@pytest.mark.parametrize(
    "tag,field,value",
    [
        ("layer[@number='1']", "active", "no"),
        ("layer[@number='16']", "name", "Another"),
        ("layer[@number='19']", "name", "Top"),
        ("param", "value", "(1*2*16)"),
        ("signal", "hidden", "1"),
        ("wire[@layer='16']", "curve", "90"),
    ],
)
def test_board_metadata_must_agree_with_observed_layers(api, tag, field, value):
    source, board = _pair()
    node = board.find(".//" + tag)
    node.set(field, value)
    with pytest.raises(ValueError, match=_ERROR):
        _run(api, source, board)


@pytest.mark.parametrize("fault", ["coincident", "signal_alias", "payload", "tail"])
def test_matching_totals_cannot_hide_ambiguous_board_evidence(api, fault):
    src, pcb = _pair()
    signal = pcb.find(".//signal")
    if fault == "coincident":
        # Keep all wire endpoints and references. Two pads now share one centre.
        pcb.find(".//element").set("x", "2")
    elif fault == "signal_alias":
        et.SubElement(pcb.find(".//signals"), "signal", name="supply")
    elif fault == "payload":
        signal.text = "hidden"
    else:
        signal[0].tail = "hidden"
    with pytest.raises(ValueError, match=_ERROR):
        _run(api, src, pcb)
