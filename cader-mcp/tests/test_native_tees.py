"""A branch on one conductor. No model access, application, or private drawing."""

import json
import math

import pytest

from cader_mcp.corpus_audit import digest
from cader_mcp.native_spans import DeviceSpans
from cader_mcp.native_tees import TeeIndex
from cader_mcp.span_benchmark import run_trial

ezdxf = pytest.importorskip("ezdxf")
WIRE = {"layer": "CONDUCTOR"}


def bank(*, count=4, poly=False, version="R2018"):
    doc = ezdxf.new(version)
    doc.layers.new("CONDUCTOR")
    doc.blocks.new("DEVICE").add_line((0, 0), (0, -1))
    ms = doc.modelspace()
    host = ms.add_line((-5, 10), (count * 10, 10), dxfattribs=WIRE)
    wires, refs = [], []
    for j in range(count):
        x = j * 10
        ref = ms.add_blockref("DEVICE", (x, 0))
        ref.add_attrib("ID", f"K{j}", (x, 0))
        if poly:
            wire = ms.add_lwpolyline([(x, 10), (x, 0)], dxfattribs=WIRE)
        else:
            wire = ms.add_line((x, 0), (x, 10), dxfattribs=WIRE)
        refs.append(ref)
        wires.append(wire)
    return doc, host, wires, refs


def view(doc):
    return TeeIndex(DeviceSpans(doc, wire_layers=["CONDUCTOR"]))


@pytest.mark.parametrize("poly", [True, False])
@pytest.mark.parametrize("version", ["R2000", "R2018"])
def test_complete_file_tee_recovery_preserves_other_branches(tmp_path, poly, version):
    doc, host, wires, _ = bank(poly=poly, version=version)
    key = wires[1].dxf.handle
    side = 0 if poly else 1
    assert view(doc).branches()[key, side][1] == host.dxf.handle
    source = tmp_path / "t.dxf"
    doc.saveas(source)
    out = tmp_path / "trial"
    result = run_trial(
        source,
        out,
        sha256=digest(source),
        wire_layer="CONDUCTOR",
        handle=key,
        side=side,
        max_gap=1,
        tee=True,
    )
    assert result["status"] == "trial" and result["same_ports"] and result["same_handle"]
    assert result["exact_native"] and result["undo_reopened"]
    assert result["missing_before"] == 1 and result["added_before"] == 0
    assert result["missing_after"] == result["added_after"] == 0
    assert not result["electrical_verified"] and not result["engineering_verified"]
    assert digest(source) == result["source_sha256"]


def test_repeated_openings_and_unique_unwitnessed_gap_are_review_only():
    doc, _, wires, _ = bank(count=5)
    wires[0].dxf.end = (0, 9.5)
    wires[1].dxf.end = (10, 9.5)
    index = view(doc)
    assert [o["status"] for o in index.inspect(max_gap=1)] == ["repeated_open"] * 2
    assert not index.proposals(max_gap=1)
    assert not any("edit" in x for x in index.inspect(max_gap=1))
    wires[2].dxf.end = (20, 9.25)
    result = view(doc).proposals(max_gap=1)
    assert len(result) == 1 and result[0]["edit"]["handle"] == wires[2].dxf.handle
    wires[3].dxf.end = (30, 9.55)
    assert all("edit" not in item for item in view(doc).inspect(max_gap=1))
    assert any(item["status"] == "unconfirmed" for item in view(doc).inspect(max_gap=1))


def test_opposite_fixed_anchor_is_preserved_but_not_a_second_branch():
    doc, host, wires, refs = bank()
    ms = doc.modelspace()
    wires[1].dxf.end = (10, 9.75)
    opposite = ms.add_line((10, -3), (10, 0), dxfattribs=WIRE)
    result = view(doc).proposals(max_gap=0.5)
    assert len(result) == 1
    assert result[0]["edit"]["endpoint"] == {"end": [10, 10, 0]}
    assert result[0]["target"] == host.dxf.handle
    assert sorted(result[0]["witnesses"]) == sorted(refs[j].dxf.handle for j in (0, 2, 3))
    json.dumps(result, allow_nan=False)
    opposite.dxf.start = (10, 2)
    assert not view(doc).proposals(max_gap=0.5)
    opposite.dxf.start = (8, 0)
    assert not view(doc).proposals(max_gap=0.5)


@pytest.mark.parametrize(
    "change",
    [
        "nearer",
        "vertex",
        "contact",
        "crossing",
        "occupied",
        "open_at_other_elevation",
        "arc",
        "no_witness",
        "too_far",
        "ambiguous_pin",
        "self_crossing",
    ],
)
def test_invalid_extensions_are_blocked(change):
    doc, host, wires, _ = bank()
    ms = doc.modelspace()
    wires[1].dxf.end = (10, 9.5)
    if change == "nearer":
        ms.add_line((8, 9.75), (12, 9.75), dxfattribs=WIRE)
    elif change == "vertex":
        ms.delete_entity(host)
        ms.add_lwpolyline([(-5, 10), (10, 10), (40, 10)], dxfattribs=WIRE)
    elif change == "contact":
        ms.add_line((10, 9.8), (12, 9.9), dxfattribs=WIRE)
    elif change == "crossing":
        ms.add_line((9, 9.55), (11, 9.9), dxfattribs=WIRE)
    elif change == "occupied":
        ms.add_blockref("DEVICE", (10, 10))
    elif change == "open_at_other_elevation":
        wires[1].dxf.end = (10, 9.5, 1)
    elif change == "arc":
        ms.add_arc((5, 10), 5, 10, 90, dxfattribs=WIRE)
    elif change == "no_witness":
        wires[0].dxf.end = (1, 10)
        wires[2].dxf.end = (21, 10)
    elif change == "too_far":
        wires[1].dxf.end = (10, 6)
    elif change == "ambiguous_pin":
        ms.add_blockref("DEVICE", (10, 0))
    else:
        ms.delete_entity(host)
        ms.add_lwpolyline([(-5, 10), (40, 10), (11, 11), (9, 8.6)], dxfattribs=WIRE)
    assert not view(doc).proposals(max_gap=5)


def test_explicit_ports_on_a_rotated_branch_do_not_authorize_a_join():
    from ezdxf.math import Matrix44

    doc, host, wires, _ = bank(count=1)
    wires[0].dxf.end = (0, 9)
    angle = Matrix44.z_rotate(math.pi / 5)
    for entity in [host, *wires]:
        entity.transform(angle)
    spans = DeviceSpans(doc, wire_layers=["CONDUCTOR"])
    assert not TeeIndex(spans).proposals(max_gap=2)
    index = TeeIndex(spans, explicit_ports={"A:p": [0, 0]})
    result = index.proposals(max_gap=2)
    assert result[0]["status"] == "needs_net_check"
    assert result[0]["edit"]["endpoint"]["end"] == pytest.approx(list(angle.transform((0, 10))))
    with pytest.raises(ValueError):
        index.proposals(max_gap=float("nan"))
    with pytest.raises(ValueError):
        TeeIndex(spans, explicit_ports={})
