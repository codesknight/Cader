"""Independent XML controls for four leads with two marked secondary junctions."""

import importlib
from decimal import localcontext
from pathlib import Path
from xml.etree import ElementTree as et

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return importlib.import_module("eagle_six_tree")


def _wire(a, b, layer="91"):
    return f'<wire x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" width="0.15" layer="{layer}"/>'


def example(*, split=False, reverse=False, air=False):
    second = -10 if split else 20
    pins = [(-20, 0), (0, -10), (0, 10), (10, 10), (30, 0), (second, -10)]
    ends = [(second, 0) if split else pins[0], pins[1], pins[2], (10, 0)]
    intact = [(v, (0, 0)) for v in ends]
    broken = list(zip(ends, [(-0.4, 0), (0, -0.4), (0, 0.4), (0.4, 0)], strict=True))
    tail = [((10, 0), pins[3]), ((second, 0), pins[5])]
    if split:
        tail += [((second, 0), pins[0]), ((10, 0), pins[4])]
    else:
        tail += [((10, 0), (second, 0)), ((second, 0), pins[4])]
    locations = pins + [(40, -10), (40, 10)]
    footprint = (
        '<libraries><library name="L"><packages><package name="K">'
        '<smd name="1" x="0" y="0" dx="1" dy="1" layer="1"/></package></packages>'
    )
    models = (
        '<symbols><symbol name="P"><pin name="A" x="0" y="0"/></symbol></symbols>'
        '<devicesets><deviceset name="K"><gates><gate name="G" symbol="P"/></gates>'
        '<devices><device name="" package="K"><connects><connect gate="G" pin="A" pad="1"/>'
        "</connects></device></devices></deviceset></devicesets>"
    )
    parts = "".join(f'<part name="D{i}" library="L" deviceset="K" device=""/>' for i in range(8))
    inst = "".join(
        f'<instance part="D{i}" gate="G" x="{x}" y="{y}"/>' for i, (x, y) in enumerate(locations)
    )

    def net(arms):
        out = []
        for name, ix, rows in [("net1", range(6), arms + tail), ("net2", [6, 7], [locations[6:]])]:
            out.append(f'<net name="{name}"><segment>')
            out.extend(f'<pinref part="D{i}" gate="G" pin="A"/>' for i in ix)
            if name == "net1":
                out.extend(f'<junction x="{x}" y="0"/>' for x in [0, 10, second])
            out.extend(_wire(b, a) if reverse else _wire(a, b) for a, b in rows)
            out.append("</segment></net>")
        return "\n".join(out)

    def schematic(arms):
        return (
            f"<eagle><drawing><schematic>{footprint}{models}</library></libraries>"
            f"<parts>{parts}</parts><sheets><sheet><instances>{inst}</instances><nets>{net(arms)}"
            "</nets></sheet></sheets></schematic></drawing></eagle>"
        ).encode()

    placed = "".join(
        f'<element name="D{i}" package="K" library="L" value="" x="{10 * i}" y="0"/>'
        for i in range(8)
    )
    rows = []
    for name, ix in [("net1", list(range(6))), ("net2", [6, 7])]:
        rows.append(f'<signal name="{name}">')
        rows.extend(f'<contactref element="D{i}" pad="1"/>' for i in ix)
        rows.extend(_wire((i * 10, 0), (i * 10 + 10, 0), "1") for i in ix[:-1])
        if name == "net2" and air:
            rows.extend(
                [
                    _wire((70.1, 0), (70.3, 0), "1"),
                    '<wire x1="70" y1="0" x2="70.1" y2="0" layer="19" width="0" extent="1-1"/>',
                ]
            )
        rows.append("</signal>")
    board = (
        f"<eagle><drawing><board>{footprint}</library></libraries><elements>{placed}</elements>"
        f"<signals>{''.join(rows)}</signals></board></drawing></eagle>"
    ).encode()
    return schematic(broken), board, schematic(intact)


@pytest.mark.parametrize("split", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("air", [False, True])
def test_two_secondary_tees_and_independent_partitions(api, split, reverse, air):
    damaged, board, expected = example(split=split, reverse=reverse, air=air)
    with localcontext() as ctx:
        ctx.prec = 3
        local = api.inspect(damaged)
        fixed, edits, stats = api.simulate(damaged, board)
    assert fixed == expected
    assert api.sheet.patch(fixed, api.branches._inverse(edits)) == damaged
    assert list(edits) == list(range(4))
    assert local["arm_sizes"] == stats["arm_sizes"] == ([1, 1, 2, 2] if split else [1, 1, 1, 3])
    assert local["missing_pairs"] == stats["missing_pairs"] == (13 if split else 12)
    assert stats["matched_after"] == 16
    assert stats["subsets_tested"] == 16 and stats["complete_masks"] == [15]
    assert stats["route"]["terminals"] == 6 and stats["route"]["edge_cuts"] == 5
    other = stats["route"]["other_signals"]
    assert other["unrouted"] == int(air) and not other["physical_continuity_verified"]
    if air:
        assert other["foreign_contacts"] == 2 and not other["board_complete"]
        assert other["centres_inside_one_pad"] and other["separate_stub_edges"] == 1
    assert stats["review_only"] and not any(
        stats[k]
        for k in (
            "write_authorized",
            "projection_authorized",
            "repair_authorized",
            "physical_continuity_verified",
            "electrical_verified",
            "engineering_verified",
        )
    )


@pytest.mark.parametrize(
    "fault",
    [
        "extra",
        "foreign",
        "missing_tee",
        "bad_mark",
        "duplicate",
        "same_point",
        "two_faults",
        "bridge",
        "disconnect",
        "long_tip",
        "short_tip",
        "angle",
        "wrong_end",
        "missing_pin",
        "lost_pin",
        "invisible",
        "bad_tag",
        "label",
        "bad_width",
        "wire_attr",
        "coincident",
        "unknown_part",
        "wrapped",
        "bus",
        "role",
        "duplicate_net",
        "layer",
    ],
)
def test_incomplete_or_ambiguous_forest_refuses_without_board(api, fault, monkeypatch):
    damaged, _, _ = example()
    root = et.fromstring(damaged)
    page = root.find("drawing/schematic/sheets/sheet")
    net, other = page.findall("nets/net/segment")
    a, b, c, d, *_ = net.findall("wire")
    center, tee, last = net.findall("junction")
    match fault:
        case "extra":
            net.append(et.fromstring(_wire((20, 0), (22, 2))))
        case "foreign":
            other.append(et.fromstring(_wire((-5, -4), (-5, 4))))
        case "missing_tee":
            net.remove(tee)
        case "bad_mark":
            last.set("x", "19.999")
        case "duplicate":
            net.append(center)
        case "same_point":
            last.set("x", "10")
        case "two_faults":
            other.find("wire").set("y2", "8")
        case "bridge":
            net.append(et.fromstring(_wire((-0.4, 0), (0.4, 0))))
        case "disconnect":
            net.remove(net.findall("wire")[-1])
        case "long_tip":
            a.set("x2", "-1.1")
        case "short_tip":
            b.set("y2", "0")
        case "angle":
            d.set("y2", "0.1")
        case "wrong_end":
            c.set("y2", "-0.4")
        case "missing_pin":
            net.remove(net.find("pinref"))
        case "lost_pin":
            net.find("pinref").set("pin", "B")
        case "invisible":
            et.SubElement(other, "junction", x="0", y="0")
        case "bad_tag":
            et.SubElement(net, "unknown")
        case "label":
            et.SubElement(net, "label", x="10", y="0", layer="95")
        case "bad_width":
            d.set("width", "NaN")
        case "wire_attr":
            d.set("curve", "90")
        case "coincident":
            page.find("instances/instance").set("x", "0")
        case "unknown_part":
            page.find("instances/instance").set("part", "removed")
        case "wrapped":
            page.append(et.Element("nets"))
        case "bus":
            et.SubElement(et.SubElement(page, "busses"), "bus")
        case "role":
            root.find(".//smd").set("layer", "44")
        case "duplicate_net":
            page.find("nets").append(page.find("nets/net"))
        case "layer":
            d.set("layer", "92")
    monkeypatch.setattr(
        api.tree, "_inputs", lambda *_: pytest.fail("board during schematic inspection")
    )
    with pytest.raises(ValueError):
        api.inspect(et.tostring(root))


@pytest.mark.parametrize(
    "fault",
    [
        "first_cut",
        "tail_cut",
        "shift",
        "dup",
        "branch",
        "hidden_pad",
        "via",
        "arc",
        "other_layer",
        "foreign_line",
        "foreign_cross",
        "foreign_pad",
        "nested",
        "outline",
        "route_key",
        "swapped",
        "skip_target",
        "bad_extent",
        "wrong_width",
        "wrong_layer",
        "stub_size",
        "stub_absent",
        "stub_extra",
        "stub_mismatch",
        "stub_on_main",
        "track_through",
        "marker_missing",
        "no_main",
        "bad_main",
        "other_zone",
        "duplicate_air",
        "short",
        "nonzero",
        "coincident",
        "zero",
        "endpoint",
        "payload",
        "unrouted_extra",
        "misplaced",
        "spare",
        "interior",
        "additional_target",
    ],
)
def test_every_target_edge_and_the_foreign_record_have_separate_controls(api, fault):
    damaged, board, _ = example(air=True)
    root = et.fromstring(board)
    target, other = root.findall(".//signal")
    first, *_, last = target.findall("wire")
    main, stub, air = other.findall("wire")
    match fault:
        case "first_cut":
            target.remove(first)
        case "tail_cut":
            target.remove(last)
        case "shift":
            first.set("x1", "0.00001")
        case "dup":
            target.append(first)
        case "branch":
            target.append(et.fromstring(_wire((10, 0), (10, 9), "1")))
        case "hidden_pad":
            root.find(".//smd").set("dx", "0.9")
        case "via":
            et.SubElement(target, "via", x="10", y="0", extent="1-16", drill="0.3")
        case "arc":
            first.set("curve", "90")
        case "other_layer":
            last.set("layer", "16")
        case "foreign_line":
            other.append(et.fromstring(_wire((10, 0), (10, 4), "1")))
        case "foreign_cross":
            other.append(et.fromstring(_wire((5, -4), (5, 4), "1")))
        case "foreign_pad":
            root.find(".//element[@name='D6']").set("x", "10")
        case "nested":
            et.SubElement(target.find("contactref"), "wire")
        case "outline":
            et.SubElement(target, "polygon", layer="1")
        case "route_key":
            target.find("contactref").set("route", "any")
        case "swapped":
            target.find("contactref").set("element", "D6")
        case "skip_target":
            other.remove(air)
            target.append(air)
        case "bad_extent":
            air.set("extent", "1-16")
        case "wrong_width":
            air.set("width", "0.1")
        case "wrong_layer":
            stub.set("layer", "16")
        case "stub_size":
            stub.set("x2", "70.5")
        case "stub_absent":
            other.remove(stub)
        case "stub_extra":
            other.append(et.fromstring(_wire((70.3, 0), (70.4, 0), "1")))
        case "stub_mismatch":
            stub.set("x1", "70.101")
        case "stub_on_main":
            stub.set("x2", "70")
        case "track_through":
            other.append(et.fromstring(_wire((70.05, 0), (70.05, 3), "1")))
        case "marker_missing":
            air.set("x1", "69.999")
        case "no_main":
            other.remove(main)
        case "bad_main":
            main.set("x2", "70.1")
        case "other_zone":
            et.SubElement(other, "polygon", layer="16")
        case "duplicate_air":
            other.append(air)
        case "short":
            air.set("x2", "70")
        case "nonzero":
            air.set("width", "0.001")
        case "coincident":
            air.set("x2", "60")
        case "zero":
            main.set("x1", "70")
        case "endpoint":
            air.set("y1", "-1")
        case "payload":
            et.SubElement(air, "wire")
        case "unrouted_extra":
            air.set("net", "unknown")
        case "misplaced":
            root.find(".//element[@name='D7']").set("x", "69.9")
        case "spare":
            other.append(et.fromstring(_wire((75, 2), (76, 3), "1")))
        case "interior":
            first.set("x2", "15")
        case "additional_target":
            target.append(et.fromstring(_wire((0, 5), (7, 5), "1")))
    with pytest.raises(ValueError, match="^unverified six-terminal trial$"):
        api.simulate(damaged, et.tostring(root))


def test_aggregate_pair_count_alone_cannot_establish_a_unique_mask(api, monkeypatch):
    damaged, board, _ = example()
    subsets = api.tree.four._subsets

    def changed(*args):
        result = subsets(*args)
        result["matched_pairs"][3] += 1
        return result

    monkeypatch.setattr(api.tree.four, "_subsets", changed)
    with pytest.raises(ValueError):
        api.simulate(damaged, board)


def test_malformed_or_intact_input_cannot_grant_a_candidate(api):
    damaged, board, source = example()
    for pair in [(source, board), (damaged, b"bad"), (b"", board), (None, board), (board, damaged)]:
        with pytest.raises(ValueError, match="^unverified six-terminal trial$"):
            api.simulate(*pair)


@pytest.mark.parametrize(
    ("source", "board"),
    [
        (None, b"b"),
        (b"s", bytearray(b"b")),
        (b"", b"b"),
        (b"s", b""),
        (b"s" * (2**21), b"b"),
        (b"s", b"b" * (2**21)),
        (b"new", b"b"),
        (b"s", b"new"),
        (b"b", b"s"),
    ],
    ids=[
        "null",
        "mutable",
        "empty_sheet",
        "empty_board",
        "size_sheet",
        "size_board",
        "changed_sheet",
        "changed_board",
        "swapped",
    ],
)
def test_comparison_requires_both_exact_editions(api, monkeypatch, source, board):
    grader = importlib.import_module("eagle_p399")
    monkeypatch.setattr(grader, "SOURCE_SHA256", api.sheet.sha(b"s"))
    monkeypatch.setattr(grader, "BOARD_SHA256", api.sheet.sha(b"b"))
    monkeypatch.setattr(grader, "_compare", lambda *_: pytest.fail("unexpected grading"))
    with pytest.raises(ValueError, match="^unverified transfer comparison$"):
        grader.inspect(source, board)


@pytest.mark.parametrize("fault", ["none", "original", "edits", "local", "intact", "board"])
def test_post_reveal_grading_needs_an_independent_inverse(api, monkeypatch, fault):
    grader = importlib.import_module("eagle_p399")
    damaged, board, source = example(air=True)
    _, edits, expected = api.simulate(damaged, board)
    injection = api.branches._inverse(edits)
    if fault == "none":
        assert grader._grade(damaged, board, source, injection) == expected
        return
    if fault == "intact":
        assert grader._grade(source, board, source, injection) is None
        return
    if fault == "original":
        source += b"\n"
    if fault == "edits":
        injection.popitem()
    if fault == "local":
        observed = api.inspect(damaged)
        monkeypatch.setattr(api, "inspect", lambda _: {**observed, "missing_pairs": 13})
    if fault == "board":
        board = b""
    with pytest.raises(ValueError):
        grader._grade(damaged, board, source, injection)


@pytest.mark.parametrize("split", [True, False])
@pytest.mark.parametrize("reverse", [True, False])
def test_rebuild_checks_injection_bytes_and_count(api, monkeypatch, split, reverse):
    review = importlib.import_module("eagle_branch_review")
    damaged, _, source = example(split=split, reverse=reverse)
    correct = api.sheet.sha(damaged)
    for controls in [(), ("1" * 64,), (correct, correct)]:
        monkeypatch.setattr(review.trial, "DAMAGE", controls)
        with pytest.raises(ValueError):
            review._rebuild(source)
    monkeypatch.setattr(review.trial, "DAMAGE", (correct,))
    assert review._rebuild(source) == [damaged]
    monkeypatch.setattr(review.branches, "_inverse", lambda changes: {})
    with pytest.raises(ValueError):
        review._rebuild(source)
