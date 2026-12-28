"""Anonymous bank references, contact geometry and copy-only repair."""

import copy
import importlib
from pathlib import Path

import pytest

from cader_mcp.terminal_review import review

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return tuple(
        importlib.import_module("terminal_" + n) for n in ("leads", "bank_routes", "cores")
    )


def test_device_paths_count_repeated_claims_not_devices(api):
    _, _, cores = api
    d = ezdxf.new()
    d.blocks.new("MOTOR")
    box = d.blocks.new("BOX")
    unit = box.add_blockref("MOTOR", (0, 0))
    a = unit.add_attrib("A", "M1")
    m = d.modelspace()
    for x in (0, 20):
        m.add_blockref("BOX", (x, 0))
    assert not cores.device_candidates(d)["claims"]
    claims = cores.device_candidates(d, tags=["A"])["claims"]
    assert len({c["path"] for c in claims}) == 2
    assert {c["occurrences"] for c in claims} == {2}
    a.dxf.flags = 1
    assert cores.device_candidates(d, tags=["A"])["rejected"] == 2


def test_reciprocal_requires_unique_incoming_and_independent_label(api):
    _, routes, _ = api
    d = ezdxf.new()
    m = d.modelspace()

    def label(t, x, y):
        return m.add_text(t, dxfattribs=dict(insert=(x, y), height=1, rotation=90))

    for n, x in enumerate([0, 60], 1):
        label(f"XT{n}", x - 5, 0)
        for j in range(5):
            p = x + j * 5
            m.add_mtext(str(j + 1), dxfattribs=dict(insert=(p - 1, 1), char_height=2))
            for sign in (1, -1):
                m.add_circle((p, 7 * sign), 1)
                m.add_line((p, 8 * sign), (p, 12 * sign))
        label(f"XT{3 - n}-1", x, -17)
    label("U1-I0.1", 0, 15)
    label("XT1-1", 110, 50)
    pin = label("I0.1", 109.4, 43.5)
    result = routes.review_routes(d)
    assert len(result["ports"]) == 10
    assert [v["status"] for v in result["references"]] == ["reciprocal"] * 2
    assert result["pin_claims"][0]["status"] == "pin_agrees"
    (path,) = result["annotation_paths"]
    assert path["peer"] == ("XT2", "1") and path["core"] is None
    report = review(d, "a" * 64, "b" * 64)
    assert report["annotation_paths"] == [path] and report["summary"]["annotation_paths"] == 1
    assert not report["routes"]["core_connectivity_verified"]
    duplicate = label("U1-I0.1", 65, 15)
    assert not routes.review_routes(d)["annotation_paths"]
    m.delete_entity(duplicate)
    assert not result["core_connectivity_verified"]
    label("XT2-1", 5, -17)
    pin.dxf.text = "I0.2"
    r = routes.review_routes(d)
    assert r["pin_claims"][0]["status"] == "pin_conflict"
    assert not r["annotation_paths"]
    assert {v["status"] for v in r["references"]} == {"ambiguous"}
    report = review(d, "a" * 64, "b" * 64)
    assert {"pin_conflict", "reference_ambiguous"} <= {q["reason"] for q in report["unresolved"]}
    label("XT2", 56, 1)
    assert len(routes.review_routes(d)["ports"]) == 5


def test_arc_wrap_negative_extrusion_bulge_and_interior(api):
    leads, _, _ = api
    d = ezdxf.new()
    m = d.modelspace()
    arc = m.add_arc((0, 0), 1, 315, 45)
    neg = m.add_arc((0, 0), 1, 315, 45, dxfattribs={"extrusion": (0, 0, -1)})
    curve = m.add_lwpolyline([(-1, 0, 1), (1, 0, 0)], format="xyb")
    poly = m.add_polyline2d([(0, 1), (0, 0), (1, 0)])
    circle = m.add_circle((0, 0), 1)
    high = m.add_line((0, 0, 1), (1, 0, 1))

    def hits(p):
        r = leads.incidence(d, p)
        assert r["unsupported"] == [high.dxf.handle]
        assert not r["electrical_verified"]
        return {(t["handle"], t["kind"]) for t in r["hits"]}

    assert (arc.dxf.handle, "arc") in hits((1, 0))
    assert (arc.dxf.handle, "arc") not in hits((-1, 0))
    assert (neg.dxf.handle, "arc") in hits((-1, 0))
    assert (curve.dxf.handle, "arc") in hits((0, -1))
    assert (curve.dxf.handle, "arc") not in hits((0, 1))
    assert (poly.dxf.handle, "interior") in hits((0.5, 0))
    assert (circle.dxf.handle, "rim") in hits((0, 1))
    assert not hits((0, -1.001))
    assert not leads.incidence(
        d, (1, 0), ignore=[arc.dxf.handle, curve.dxf.handle, poly.dxf.handle, circle.dxf.handle]
    )["hits"]
    with pytest.raises(ValueError):
        leads.incidence(d, (0, float("nan")))


def test_lead_plan_recovers_only_reference_and_rejects_drift(api):
    leads, _, _ = api
    d = ezdxf.new()
    m = d.modelspace()
    for i in range(5):
        x = i * 5
        m.add_circle((x, 0), 1)
        m.add_text(str(i + 1), dxfattribs=dict(insert=(x, 0), height=1.5))
        m.add_line((x, 1), (x, 8))
    other = copy.deepcopy(d)
    lines = other.modelspace().query("LINE")
    lines[0].dxf.start = (0, 2)
    lines[1].dxf.start = (15, 0)
    plan = leads.plan_lead_repair(d, other)
    assert {v["fault"] for v in plan["matches"]} == {"shortened", "displaced"}
    assert not plan["write_authorized"] and lines[0].dxf.start.y == 2
    lines[0].dxf.start = (0.00001, 2)
    with pytest.raises(ValueError):
        leads.plan_lead_repair(d, other)
    lines[0].dxf.start = (0, 2)
    lines[1].dxf.invisible = 1
    with pytest.raises(ValueError):
        leads.plan_lead_repair(d, other)
    lines[1].dxf.invisible = 0
    lines[-1].dxf.color = 1
    with pytest.raises(ValueError):
        leads.plan_lead_repair(d, other)
