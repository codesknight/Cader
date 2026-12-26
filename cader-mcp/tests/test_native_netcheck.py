"""Offline named pin lists and text revision checks. All coordinates are synthetic."""

import hashlib
import json

import pytest

from cader_mcp.native_netcheck import check_engineering_target, check_text_revision, terminal_groups

CSV = b"net,device,pin\nTOP,L1,A\nTOP,R1,A\nBOT,L1,B\nBOT,R1,B\n"


def signature(data):
    return hashlib.sha256(data).hexdigest()


def test_named_terminal_list_keeps_literal_unicode_and_leading_zeroes():
    data = 'net,device,pin\r\n"电源,正",X1,01\r\n"电源,正",Y2,2\r\nN2,X1,1\r\n'.encode("utf-8-sig")
    assert terminal_groups(data, expected_sha256=signature(data)) == [
        ["X1:01", "Y2:2"],
        ["X1:1"],
    ]
    with pytest.raises(ValueError, match="changed"):
        terminal_groups(data + b"X,ZZ,1\n", expected_sha256=signature(data))


@pytest.mark.parametrize(
    "invalid",
    [
        b"",
        b"device,pin,net\nL1,A,TOP",
        b"net,device,pin\n",
        CSV + b"TOP,L1,A\n",
        CSV + b"BOT,L1,A\n",
        CSV + b"BOT,L1,a\n",
        CSV + b"TOP,l1,C\n",
        CSV + b"top,L1,C\n",
        CSV + b"TOP,L1:,C\n",
        CSV + b"TOP,XX,B:C\n",
        CSV + b"TOP,XX, B\n",
        CSV + b"TOP,,1\n",
        CSV + b"TOP,ZZ,3,extra\n",
        CSV + b'TOP,ZZ,"1\n2"\n',
        CSV + b'TOP,ZZ,"1\n',
    ],
)
def test_reject_ambiguous_schema_and_identifier_collisions(invalid):
    with pytest.raises(ValueError):
        terminal_groups(invalid, expected_sha256=signature(invalid))


@pytest.fixture
def pair(tmp_path):
    ezdxf = pytest.importorskip("ezdxf")

    def build(path, *, after):
        doc = ezdxf.new("R2018")
        doc.layers.new("WIRE")
        doc.layers.new("NOTE")
        doc.blocks.new("SOURCE").add_line((0, 0), (0, 5))
        doc.blocks.new("OTHER").add_line((0, 0), (0, 5))
        ms = doc.modelspace()
        if after:
            # Writing a label first changes all subsequent handles.
            ms.add_text("L1", dxfattribs={"layer": "NOTE", "rotation": 90, "height": 0.1})
        for x, name in [(0, "L1"), (10, "R1")]:
            sym = ms.add_blockref("SOURCE", (x, 0))
            sym.add_attrib("REFDES", name, (x, 0))
        ms.add_line((0, 5), (10, 5), dxfattribs={"layer": "WIRE"})
        ms.add_lwpolyline([(0, 0), (3, 0), (10, 0)], dxfattribs={"layer": "WIRE"})
        doc.saveas(path)
        return ezdxf.readfile(path)

    return build(tmp_path / "a.dxf", after=False), build(tmp_path / "b.dxf", after=True)


def check(pair, **extra):
    pins = dict(A=[0, 5], B=[0, 0])
    opts = dict(
        terminal_csv=CSV,
        expected_sha256=signature(CSV),
        wire_layers=["Wire"],
        reference_attribute="REFDES",
        block_ports={"SOURCE": pins, "OTHER": pins},
    )
    result = check_text_revision(*pair, **(opts | extra))
    json.dumps(result, allow_nan=False)
    return result


def test_review_uses_named_ports_even_with_different_handles(pair):
    result = check(pair)
    assert result["passed"]
    assert result["before"]["reference_handles"] != result["after"]["reference_handles"]
    assert not result["wires_added"] and not result["wires_removed"]
    assert result["ports_unchanged"] and result["devices_unchanged"]
    with pytest.raises(ValueError, match="attribute"):
        check(pair, reference_attribute=None)
    with pytest.raises(ValueError, match="independently reopened"):
        check((pair[0], pair[0]))


def test_label_on_conductor_layer_stops_review(pair):
    label = next(iter(pair[1].modelspace().query("TEXT")))
    label.dxf.layer = "WIRE"
    result = check(pair)
    assert not result["passed"] and result["before"]["passed"]
    assert result["after"]["actual_nets"] == result["before"]["actual_nets"]
    assert "unsupported_wire" in {i["code"] for i in result["after"]["issues"]}


@pytest.mark.parametrize("index", [0, 1])
def test_both_before_and_after_must_pass(pair, index):
    ms = pair[index].modelspace()
    ms.add_line((4, 0), (4, 5), dxfattribs={"layer": "WIRE"})
    result = check(pair)
    assert not result["passed"]
    assert result["after" if index else "before"]["false_pair_count"] == 4
    assert result["before" if index else "after"]["passed"]


def test_failed_reference_cannot_be_replaced_by_a_matching_pair_of_drawings(pair):
    wrong = CSV.replace(b"BOT,L1,B", b"TOP,L1,B")
    result = check(pair, terminal_csv=wrong, expected_sha256=signature(wrong))
    assert not result["passed"]
    assert not result["before"]["passed"] and not result["after"]["passed"]


@pytest.mark.parametrize("mutation", ["vertex", "width", "duplicate", "device", "move"])
def test_electrical_equivalence_alone_is_insufficient_for_a_text_edit(pair, mutation):
    ms = pair[1].modelspace()
    if mutation == "vertex":
        next(iter(ms.query("LWPOLYLINE")))[1] = (3, -1)
    elif mutation == "width":
        next(iter(ms.query("LWPOLYLINE"))).dxf.const_width = 1
    elif mutation == "duplicate":
        ms.add_line((0, 5), (10, 5), dxfattribs={"layer": "WIRE"})
    elif mutation == "move":
        # The port is within contact tolerance but its exact position has drifted.
        next(iter(ms.query("INSERT"))).translate(1e-7, 0, 0)
    else:
        next(iter(ms.query("INSERT"))).dxf.name = "OTHER"
    result = check(pair)
    assert result["before"]["passed"] and result["after"]["passed"]
    assert not result["passed"]
    if mutation == "device":
        assert not result["devices_unchanged"]
    elif mutation == "move":
        assert not result["ports_unchanged"]
    else:
        assert result["wires_added"] == 1
        assert result["wires_removed"] == int(mutation != "duplicate")


def test_designator_typo_cannot_appear_as_a_safe_text_change(pair):
    next(iter(pair[1].modelspace().query("INSERT"))).get_attrib("REFDES").dxf.text = "LI"
    result = check(pair)
    assert not result["passed"] and result["before"]["passed"]
    assert {i["code"] for i in result["after"]["issues"]} == {
        "missing_port",
        "unlabelled_port",
    }


def evaluate_target(target, candidate, csv=CSV, **overrides):
    params = dict(
        target_sha256=signature(target.read_bytes()),
        terminal_csv=csv,
        expected_sha256=signature(csv),
        wire_layers=["WIRE"],
        reference_attribute="REFDES",
        block_ports={"SOURCE": {"A": [0, 5], "B": [0, 0]}},
    )
    result = check_engineering_target(target, candidate, **(params | overrides))
    json.dumps(result, allow_nan=False)
    return result


def test_joint_check_requires_two_files_and_independent_frozen_truth(tmp_path, pair):
    target = tmp_path / "b.dxf"
    candidate = tmp_path / "actual.dxf"
    pair[1].saveas(candidate)
    before = [p.read_bytes() for p in (target, candidate)]
    result = evaluate_target(target, candidate)
    assert result["passed"] and all(result["checks"].values())
    assert not result["engineering_verified"]
    assert result["candidate_sha256"] == signature(before[1])
    wrong = CSV.replace(b"BOT,L1,B", b"TOP,L1,B")
    result = evaluate_target(target, candidate, wrong)
    assert not result["passed"] and result["checks"]["native_fingerprint"]
    assert not result["checks"]["target_network"] and not result["checks"]["candidate_network"]
    with pytest.raises(ValueError, match="separate"):
        evaluate_target(target, target)
    with pytest.raises(ValueError, match="target changed"):
        evaluate_target(target, candidate, target_sha256="0" * 64)
    with pytest.raises(ValueError, match="terminal list changed"):
        evaluate_target(target, candidate, expected_sha256=signature(wrong))
    assert before == [p.read_bytes() for p in (target, candidate)]


@pytest.mark.parametrize(
    "mutation,failed",
    [
        ("label", "text"),
        ("symbol", "blocks"),
        ("detour", "geometry"),
        ("short", "candidate_network"),
        ("gap", "candidate_network"),
        ("extra", "entity_inventory"),
        ("layer", "native_fingerprint"),
    ],
)
def test_joint_check_blocks_single_faults_even_when_other_metrics_pass(
    tmp_path, pair, mutation, failed
):
    target = tmp_path / "b.dxf"
    candidate = tmp_path / "actual.dxf"
    doc = pair[1]
    ms = doc.modelspace()
    if mutation == "label":
        ms.query("TEXT").first.dxf.text = "L2"
    elif mutation == "symbol":
        doc.blocks.get("SOURCE").query("LINE").first.dxf.end = (0, 6)
    elif mutation == "detour":
        ms.query("LWPOLYLINE").first[1] = (3, -1)
    elif mutation == "short":
        ms.add_line((4, 0), (4, 5), dxfattribs={"layer": "WIRE"})
    elif mutation == "gap":
        ms.query("LINE").first.dxf.end = (9, 5)
    elif mutation == "extra":
        ms.add_circle((3, 8), 2)
    elif mutation == "layer":
        doc.layers.get("NOTE").off()
    doc.saveas(candidate)
    result = evaluate_target(target, candidate)
    checks = result["checks"]
    assert not result["passed"] and not checks[failed] and checks["target_network"]
    assert checks["text"] == (mutation != "label")
    assert checks["candidate_network"] == (mutation not in ("short", "gap"))
    if mutation == "short":
        assert result["network"]["after"]["false_pair_count"] == 4
    if mutation == "gap":
        assert result["network"]["after"]["missed_pair_count"] == 1
    if mutation == "detour":
        assert not checks["conductors"]
