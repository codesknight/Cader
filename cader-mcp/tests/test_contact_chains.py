"""Native cross-net traces must follow observed contact points, never proximity."""

import json
import runpy
from pathlib import Path

import pytest

from cader_mcp.engineering import build, digest
from cader_mcp.native_connections import verify_connections

ezdxf = pytest.importorskip("ezdxf")


def _sheet(paths, end=10):
    doc = ezdxf.new()
    doc.blocks.new("P")
    ms = doc.modelspace()
    for ref, x in (("A", 0), ("B", 100)):
        ms.add_blockref("P", (x, -10)).add_attrib("REF", ref)
        ms.add_line((x, -10), (x, end), dxfattribs={"layer": "W"})
    handles = [ms.add_line(a, b, dxfattribs={"layer": "W"}).dxf.handle for a, b in paths]
    return doc, handles


def _check(doc, groups=None, junctions=None):
    return verify_connections(
        doc,
        wire_layers=["W"],
        reference_attribute="REF",
        block_ports={"P": {"p": [0, 0]}},
        expected_nets=groups or [["A:p"], ["B:p"]],
        junctions=junctions,
    )


def test_two_independent_chains_and_wrong_contact_block_entire_copy(tmp_path):
    demo = runpy.run_path(
        str(Path(__file__).resolve().parents[2] / "benchmark/make_repair_demo.py")
    )
    source = tmp_path / "chains.dxf"
    demo["drawing"]("chains").saveas(source)
    reference = tmp_path / "chains.json"
    reference.write_text(json.dumps(demo["reference"](source)), encoding="utf8")
    original = digest(source)
    run = tmp_path / "run"
    run.mkdir()
    with pytest.raises(ValueError):
        build(source, run, original, network=reference, repair_multiple=7)
    assert digest(source) == original and not (run / "sheet-1").exists()
    proof = json.loads((run / "network-diagnostic.json").read_bytes())
    assert (proof["false_pair_count"], proof["missed_pair_count"]) == (7, 6)
    a, b = [g for g in proof["fault_groups"] if g["code"] == "merged_nets"]
    found = sorted(a["contact_evidence"], key=lambda e: len(e["wires"]))
    assert [e["kind"] for e in found] == ["chain", "chain"]
    assert [len(e["wires"]) for e in found] == [2, 3]
    assert found[0]["via"] == [[80, 160, 0]]
    assert found[1]["via"] == [[135, 171, 0], [135, 137, 0]]
    assert b["contact_evidence"][0]["kind"] == "contact"


@pytest.mark.parametrize("count", [2, 3, 9, 1050])
@pytest.mark.parametrize("reverse", [True, False])
def test_trace_order_is_independent_of_entity_order(count, reverse):
    points = [(100 * i / count, 0) for i in range(count + 1)]
    seq = list(zip(points, points[1:], strict=False))
    doc, handles = _sheet([(b, a) for a, b in reversed(seq)] if reverse else seq, end=0)
    verdict = _check(doc)
    assert verdict["false_pair_count"] == 1 and not verdict["passed"]
    (entry,) = verdict["fault_groups"][0]["contact_evidence"]
    assert entry == dict(
        kind="chain",
        wires=handles[::-1] if reverse else handles,
        via=[[*p, 0] for p in points[1:-1]],
        contacts=[dict(point=[0, 0, 0], net=0), dict(point=[100, 0, 0], net=1)],
    )
    healthy = _check(doc, [["A:p", "B:p"]])
    assert healthy["passed"] and not healthy["fault_groups"]


def test_no_path_inference_across_a_gap_or_unmarked_crossover():
    doc, _ = _sheet([((0, 0), (50, 0)), ((50.01, 0), (100, 0))])
    assert _check(doc)["false_pair_count"] == 0
    doc, _ = _sheet([((0, 0), (60, 0)), ((50, -5), (50, 5)), ((50, 5), (100, 5))])
    assert _check(doc)["false_pair_count"] == 0
    (entry,) = _check(doc, junctions=[[50, 0]])["fault_groups"][0]["contact_evidence"]
    assert entry["via"] == [[50, 0, 0], [50, 5, 0]]


@pytest.mark.parametrize(
    "extra",
    [
        [((50, 0), (50, 5))],
        [((30, 0), (30, 6))],
        [((30, 0), (30, 6)), ((30, 6), (50, 6)), ((50, 6), (50, 0))],
        [((0, 3), (50, 0))],
    ],
)
def test_branched_and_cyclic_paths_are_not_unique(extra):
    doc, _ = _sheet([((0, 0), (50, 0)), ((50, 0), (100, 0)), *extra])
    verdict = _check(doc)
    assert verdict["false_pair_count"] == 1
    assert not verdict["fault_groups"][0]["contact_evidence"]
