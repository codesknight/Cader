"""Hand-wired model-space fixtures. No CAD server, model, or private drawing."""

import json

import pytest

from cader_mcp.native_connections import verify_connections
from cader_mcp.native_dxf import native_copy

ezdxf = pytest.importorskip("ezdxf")

WIRE = {"layer": "Wire"}
PARAMS = {"wire_layers": ["wire"], "block_ports": {"terminal": {"A": [1, 0]}}}


def drawing():
    doc = ezdxf.new("R2018")
    doc.layers.new("Wire")
    doc.blocks.new("Terminal", base_point=(20, 30)).add_circle((21, 30), 0.1)
    return doc


def terminal(model, x, y, z=0):
    ref = model.add_blockref("Terminal", (x - 1, y, z))
    return ref.dxf.handle + ":A"


def cross():
    doc = drawing()
    model = doc.modelspace()
    # The middle vertex is not a wire endpoint or an explicit junction.
    model.add_lwpolyline([(-4, 0), (0, 0), (4, 0)], dxfattribs=WIRE)
    model.add_line((0, -4), (0, 4), dxfattribs=WIRE)
    model.add_line((-4, 0), (0, 4))  # non-conducting drawing layer
    west = terminal(model, -4, 0)
    east = terminal(model, 4, 0)
    south = terminal(model, 0, -4)
    north = terminal(model, 0, 4)
    return doc, [[west, east], [south, north]]


def check(doc, nets, **options):
    report = verify_connections(doc, expected_nets=nets, **(PARAMS | options))
    json.dumps(report, allow_nan=False)
    return report


def codes(report):
    return {issue["code"] for issue in report["issues"]}


def test_crossing_without_junction_and_with_explicit_node():
    doc, nets = cross()
    separate = check(doc, nets)
    assert separate["passed"] and separate["wire_count"] == 2
    assert sorted(map(sorted, nets)) == separate["actual_nets"]
    joined = check(doc, [nets[0] + nets[1]], junctions=[[0, 0]])
    assert joined["passed"]
    assert len(joined["networks"]) == 1 and len(joined["networks"][0]["wires"]) == 2


def test_false_and_missed_connections_are_independent_port_pairs():
    doc, nets = cross()
    missing = check(doc, [nets[0] + nets[1]])
    excess = check(doc, nets, junctions=[[0, 0]])
    pairs = sorted(sorted([a, b]) for a in nets[0] for b in nets[1])
    assert not missing["passed"] and not excess["passed"]
    assert missing["missed_pairs"] == excess["false_pairs"] == pairs
    assert missing["missed_pair_count"] == excess["false_pair_count"] == 4
    assert not missing["false_pairs"] and not excess["missed_pairs"]
    [a, b], [c, d] = nets
    swapped = check(doc, [[a, c], [b, d]])
    assert swapped["missed_pair_count"] == swapped["false_pair_count"] == 2


def test_tee_and_end_to_end_connections_in_3d():
    doc = drawing()
    m = doc.modelspace()
    m.add_line((0, 0), (5, 5), dxfattribs=WIRE)
    m.add_line((5, 5), (6, 5), dxfattribs=WIRE)
    branch = m.add_line((2, 2), (2, 0), dxfattribs=WIRE)
    trio = [terminal(m, 0, 0), terminal(m, 6, 5), terminal(m, 2, 0)]
    assert check(doc, [trio])["passed"]
    branch.dxf.start = (2, 2, 1)
    gap = check(doc, [trio])
    assert not gap["passed"] and gap["missed_pair_count"] == 2
    assert "open_wire_end" in codes(gap)
    branch.dxf.start = (2, 2, 0.000002)
    assert check(doc, [trio], tolerance=0.000003)["passed"]
    assert not check(doc, [trio], tolerance=0.000001)["passed"]


def test_rotated_scaled_port_with_nonzero_block_base_then_move(tmp_path):
    doc = drawing()
    m = doc.modelspace()
    rotated = m.add_blockref(
        "Terminal", (1, 2), dxfattribs={"rotation": 90, "xscale": 2, "yscale": 3}
    )
    start = rotated.dxf.handle + ":A"
    end = terminal(m, 6, 4)
    m.add_line((1, 4), (6, 4), dxfattribs=WIRE)
    src = tmp_path / "a.dxf"
    dst = tmp_path / "b.dxf"
    doc.saveas(src)
    truth = [[start, end]]
    report = check(ezdxf.readfile(src), truth)
    assert report["passed"] and report["ports"][start] == pytest.approx([1, 4, 0])
    native_copy(src, dst, [dict(handle=rotated.dxf.handle, expected=[1, 2], move=[0, 1])])
    moved = check(ezdxf.readfile(dst), truth)
    assert not moved["passed"] and moved["missed_pairs"] == [sorted([start, end])]
    assert {"open_port", "open_wire_end"} <= codes(moved)
    assert check(ezdxf.readfile(src), truth)["passed"]


def test_two_distinct_pins_of_one_insert_are_not_an_internal_short():
    doc = drawing()
    m = doc.modelspace()
    m.add_line((1, 0), (3, 0), dxfattribs=WIRE)
    m.add_line((-1, 0), (-3, 0), dxfattribs=WIRE)
    pair = doc.blocks.new("switch")
    pair.add_line((-1, 0), (1, 0), dxfattribs=WIRE)  # symbol geometry
    h = m.add_blockref("switch", (0, 0)).dxf.handle
    pins = PARAMS["block_ports"] | {"switch": {"in": [-1, 0], "out": [1, 0]}}
    truth = [[h + ":in", terminal(m, -3, 0)], [h + ":out", terminal(m, 3, 0)]]
    assert check(doc, truth, block_ports=pins)["passed"]


def test_port_at_unmarked_crossing_does_not_bridge_wires():
    doc, truth = cross()
    ambiguous = terminal(doc.modelspace(), 0, 0)
    truth[0].append(ambiguous)
    result = check(doc, truth)
    assert not result["passed"]
    assert "ambiguous_port" in codes(result)
    assert not result["false_pairs"] and not result["missed_pairs"]


def test_partial_truth_unresolved_geometry_and_missing_layers_are_not_passes():
    doc, nets = cross()
    assert not check(doc, [])["passed"]
    assert "unlabelled_port" in codes(check(doc, nets[:1]))
    assert "missing_port" in codes(check(doc, nets + [["FFFF:X"]]))
    assert "missing_wire_layer" in codes(check(doc, nets, wire_layers=["wire", "remote"]))
    assert "unresolved_junction" in codes(check(doc, nets, junctions=[[10, 10]]))
    assert "unresolved_insert" in codes(check(doc, nets, block_ports={}))
    doc.modelspace().add_line((9, 0), (9, 1), dxfattribs=WIRE)
    unassigned = check(doc, nets)
    assert "unassigned_wire_component" in codes(unassigned) and not unassigned["passed"]


@pytest.mark.parametrize("kind", ["closed", "arc", "line", "array", "xref"])
def test_unsupported_wire_or_insert_cannot_pass(kind):
    doc, nets = cross()
    m = doc.modelspace()
    if kind == "closed":
        m.add_lwpolyline([(1, 2), (3, 4), (3, 3)], close=True, dxfattribs=WIRE)
    elif kind == "arc":
        m.add_lwpolyline([(1, 2, 1), (3, 4, 0)], format="xyb", dxfattribs=WIRE)
    elif kind == "line":
        m.add_line((0, 0), (0, 0), dxfattribs=WIRE)
    elif kind == "array":
        m.add_blockref("Terminal", (0, 0)).grid(size=(2, 2), spacing=(1, 1))
    else:
        doc.blocks.get("Terminal").block.dxf.flags |= 4
    result = check(doc, nets)
    assert not result["passed"]
    assert codes(result) & {"unsupported_wire", "unresolved_insert", "degenerate_wire"}


def test_reject_malformed_reference_and_nonfinite_measurements():
    doc, nets = cross()
    with pytest.raises(ValueError):
        check(doc, nets + [nets[0]])
    with pytest.raises(ValueError):
        check(doc, nets, junctions=[[1, float("nan")]])
    with pytest.raises(ValueError):
        check(doc, nets, tolerance=-1)


def test_pair_limit_bounds_examples_but_counts_all_false_pairs():
    doc = drawing()
    m = doc.modelspace()
    m.add_line((0, 0), (99, 0), dxfattribs=WIRE)
    truth = [[terminal(m, i, 0)] for i in range(100)]
    result = check(doc, truth)
    assert not result["passed"] and result["false_pair_count"] == 4950
    assert len(result["false_pairs"]) == result["pair_example_limit"]


def test_ocs_polyline_and_mirrored_insert_are_compared_in_wcs():
    doc = drawing()
    m = doc.modelspace()
    m.add_lwpolyline([(1, 3), (5, 3)], dxfattribs=WIRE | {"extrusion": (0, 0, -1), "elevation": -2})
    ref = m.add_blockref("Terminal", (0, 3, 2), dxfattribs={"xscale": -1})
    start = ref.dxf.handle + ":A"
    end = terminal(m, -5, 3, 2)
    result = check(doc, [[start, end]])
    assert result["passed"] and result["ports"][start] == pytest.approx([-1, 3, 2])


def test_zero_spacing_array_is_not_a_single_insert_and_bad_templates_are_rejected():
    doc, nets = cross()
    first = doc.modelspace().query("INSERT")[0]
    first.dxf.column_count = 2
    assert "unresolved_insert" in codes(check(doc, nets))
    invalid = PARAMS["block_ports"] | {"spare": {"pin": [float("inf"), 0]}}
    with pytest.raises(ValueError):
        check(doc, nets, block_ports=invalid)


def test_reference_tags_resolve_ids_across_renumbered_handles(tmp_path):
    for index in [0, 2]:
        doc = drawing()
        model = doc.modelspace()
        for n in range(index):
            model.add_point((n, 0))
        model.add_line((0, 0), (5, 0), dxfattribs=WIRE)
        for name, x in [("J1", 0), ("J2", 5)]:
            ref = model.add_blockref("Terminal", (x - 1, 0))
            ref.add_attrib("refdes", name, (x - 1, 0))
        out = tmp_path / f"{index}.dxf"
        doc.saveas(out)
        report = check(ezdxf.readfile(out), [["J1:A", "J2:A"]], reference_attribute="REFDES")
        assert report["passed"] and report["ports"]["J2:A"] == [5, 0, 0]
        if index == 0:
            first = report["reference_handles"]
        else:
            assert first["J1"] != report["reference_handles"]["J1"]


@pytest.mark.parametrize(
    "case", ["empty", "ambiguous", "duplicate", "wrong_case", "field", "missing"]
)
def test_reference_attribute_does_not_guess(case):
    doc = drawing()
    model = doc.modelspace()
    model.add_line((0, 0), (5, 0), dxfattribs=WIRE)
    first = model.add_blockref("Terminal", (-1, 0))
    second = model.add_blockref("Terminal", (4, 0))
    first.add_attrib("REF", "J1", (0, 0))
    if case != "missing":
        label = {"empty": "", "duplicate": "j1", "wrong_case": "j2", "field": "%<value>%"}.get(
            case, "J2"
        )
        second.add_attrib("REF", label, (5, 0))
    if case == "ambiguous":
        second.add_attrib("ref", "J2", (5, 0))
    report = check(doc, [["J1:A", "J2:A"]], reference_attribute="REF")
    assert not report["passed"]
    assert "missing_port" in codes(report)
    assert codes(report) & {"unresolved_reference", "duplicate_reference", "unlabelled_port"}
