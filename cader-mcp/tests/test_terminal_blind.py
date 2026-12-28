"""Damage-only diagnostics, external placement hints and isolated observations."""

import importlib
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return tuple(importlib.import_module("terminal_" + name) for name in ("blind", "semantics"))


def bank(d, y=0, *, pitch=5, reverse=False):
    m = d.modelspace()
    lines = []
    for j in range(6):
        x = pitch * j
        m.add_circle((x, y), 1)
        m.add_text(str(j + 1), dxfattribs=dict(insert=(x, y), height=1.5))
        p, q = (x, y + 1), (x, y + 8)
        lines.append(m.add_line(q, p) if reverse else m.add_line(p, q))
    return lines


@pytest.mark.parametrize("reverse", [False, True])
def test_damaged_only_gap_and_crossed_stem_no_phantom_wire(api, reverse):
    blind, _ = api
    d = ezdxf.new()
    lines = bank(d, reverse=reverse)
    assert not blind.diagnose(d)["edits"]
    key = "end" if reverse else "start"
    setattr(lines[0].dxf, key, (0, 3))
    setattr(lines[2].dxf, key, (15, 0))
    d.modelspace().delete_entity(lines[-1])
    r = blind.diagnose(d)
    assert r["status"] == "review"
    assert {p["fault"] for p in r["proposals"]} == {"gap", "other_marker"}
    assert {v["handle"]: v["endpoint"][key] for v in r["edits"]} == {
        lines[j].dxf.handle: [5 * j, 1, 0] for j in (0, 2)
    }
    assert not r["write_authorized"] and getattr(lines[0].dxf, key).y == 3
    d.layers.get("0").lock()
    assert blind.diagnose(d)["status"] == "blocked"


def test_competing_candidates_or_shared_bus_do_not_grant_an_edit(api):
    blind, _ = api
    d = ezdxf.new()
    lines = bank(d)
    m = d.modelspace()
    lines[0].dxf.start = (0, 4)
    extra = m.add_line((0, 5), (0, 8))
    r = blind.diagnose(d)
    assert r["status"] == "ambiguous" and not r["edits"]
    m.delete_entity(extra)
    m.add_line((-1, 8), (26, 8))
    r = blind.diagnose(d)
    assert not r["edits"] and r["excluded"][0]["reason"] == "shared_bus"


@pytest.mark.parametrize("pitch", [5, 6])
def test_two_sparse_rows_require_matching_physical_pattern(api, pitch):
    blind, _ = api
    d = ezdxf.new()
    rows = [bank(d), bank(d, 40, pitch=pitch)]
    for j, row in enumerate(rows):
        for k, line in enumerate(row[1:], 1):
            line.dxf.start = (line.dxf.start.x, 40 * j + 3) if k == 1 else line.dxf.start
            if k > 1:
                d.modelspace().delete_entity(line)
    result = blind.diagnose(d)
    assert len(result["edits"]) == (2 if pitch == 5 else 0)
    rows[1][0].dxf.start = (0, 43)
    assert not blind.diagnose(d)["edits"]


def test_nested_world_placement_and_nonunique_identity(api):
    _, sem = api
    d = ezdxf.new()
    d.blocks.new("FUSE")
    panel = d.blocks.new("PANEL", base_point=(2, 2))
    leaf = panel.add_blockref("FUSE", (6, 2))
    leaf.add_attrib("TAG1", "F1")
    for x in (10, 30):
        d.modelspace().add_blockref("PANEL", (x, 10), dxfattribs=dict(rotation=90, xscale=2))
    register = {"north": ("FUSE", "F1", (10, 18)), "south": ("FUSE", "F1", (30, 18))}
    r = sem.locate(d, tags=["TAG1"], register=register)
    assert {c["identity"] for c in r["claims"]} == set(register)
    assert len({c["label"] for c in r["claims"]}) == 1 and not r["device_identity_verified"]
    register["duplicate"] = register["north"]
    register["wrong"] = ("SWITCH", "F1", (30, 18))
    r = sem.locate(d, tags=["TAG1"], register=register)
    assert r["unseen"] == ["wrong"] and r["claims"][0]["status"] == "ambiguous"
    d.modelspace().add_blockref("PANEL", (30, 10), dxfattribs=dict(rotation=90, xscale=2))
    assert all(
        c["status"] == "ambiguous"
        for c in sem.locate(d, tags=["TAG1"], register=register)["claims"]
    )


def test_crossing_needs_a_local_observation_even_on_one_net(api):
    _, sem = api
    d = ezdxf.new()
    m = d.modelspace()
    a = m.add_lwpolyline([(-1, 0), (3, 0)]).dxf.handle
    b = m.add_arc((0, -2), 2, 30, 130).dxf.handle
    rim = m.add_circle((1, 0), 1).dxf.handle
    assert sem.junction(d, (0, 0))["status"] == "unclassified"

    def check(net, local=None):
        return sem.junction(d, (0, 0), conductors={a: "A", b: net}, excluded=[rim], local=local)

    assert check("A")["status"] == "local_evidence_required"
    assert check("B")["status"] == "different_nets"
    assert check("A", ("isolate", (0, 0), [a, b]))["status"] == "isolated"
    assert check("B", ("join", (0, 0), [a, b]))["status"] == "net_conflict"
    assert check("A", ("join", (0, 0), [a, rim]))["status"] == "scope_mismatch"
    assert check("A", ("join", (1, 0), [a, b]))["status"] == "scope_mismatch"
    result = check("A", ("join", (0, 0), [a, b]))
    assert result["status"] == "joint_consistent" and not result["electrical_verified"]
    with pytest.raises(ValueError):
        check("A", ("join", (0, 0), [a, a]))


def test_empty_row_needs_three_independent_aligned_far_tips(api):
    blind, _ = api
    d = ezdxf.new()
    donor = bank(d)
    lost = bank(d, 40, reverse=True)
    for j, e in enumerate(lost):
        e.dxf.end = (5 * j, 43)
    result = blind.diagnose(d)
    assert result["status"] == "review"
    assert len(result["edits"]) == 6
    assert all(len(t["aligned"]) == 12 for t in result["proposals"])
    assert {t["handle"]: t["endpoint"]["end"] for t in result["edits"]} == {
        e.dxf.handle: [j * 5, 41, 0] for j, e in enumerate(lost)
    }
    lost[1].dxf.start = (5, 48.01)
    assert not blind.diagnose(d)["edits"]
    lost[1].dxf.start = (5, 48)
    for j, e in enumerate(donor):
        e.dxf.start = (j * 5, 3)
    assert not blind.diagnose(d)["edits"]


def test_multiple_donors_must_not_select_by_iteration_order(api):
    blind, _ = api
    d = ezdxf.new()
    bank(d)
    bank(d, 40)
    for j, e in enumerate(bank(d, 80)):
        e.dxf.start = (5 * j, 84)
    assert not blind.diagnose(d)["edits"]


def test_sparse_whole_row_and_single_peer(api):
    blind, _ = api
    d = ezdxf.new()
    for y in (0, 40):
        for j, e in enumerate(bank(d, y)):
            if j > 2:
                d.modelspace().delete_entity(e)
            elif j or y == 0:
                e.dxf.start = (j * 5, y + 3)
    result = blind.diagnose(d)
    assert len(result["edits"]) == 5
    assert all(len(t["support"]) == 1 for t in result["proposals"])


def test_prepare_binds_native_receipt_and_checks_inverse(api, tmp_path):
    import json
    from hashlib import sha256

    workflow = importlib.import_module("terminal_workflow")
    d = ezdxf.new()
    lead = bank(d)[1]
    lead.dxf.start = (5, 4)
    dwg = tmp_path / "source.dwg"
    dwg.write_bytes(b"AC1032fixture")
    dxf = tmp_path / "readback.dxf"
    d.saveas(dxf)
    digest = sha256(dwg.read_bytes()).hexdigest()
    view = sha256(dxf.read_bytes()).hexdigest()
    (tmp_path / "receipt.json").write_text(
        json.dumps(dict(source=digest, dxf=view, original_unchanged=True))
    )
    result = workflow.prepare(dwg, dxf, scratch=tmp_path)
    assert result["plan"]["sha256"] == digest and result["readback"] == view
    assert result["plan"]["edits"][0]["handle"] == lead.dxf.handle
    assert not result["write_authorized"] and result["native_scope"]["scoped_entities"] == 1
    assert result["native_scope"]["before"] != result["native_scope"]["after"]
    assert sha256(dxf.read_bytes()).hexdigest() == view
    dwg.write_bytes(b"AC1032changed")
    with pytest.raises(ValueError, match="inconsistent"):
        workflow.prepare(dwg, dxf, scratch=tmp_path)


def test_portrait_is_explicit_and_requires_matching_receipt(api, tmp_path):
    import json
    from hashlib import sha256

    mod = importlib.import_module("terminal_acceptance")
    f = tmp_path / "source.dwg"
    pdf = tmp_path / "dwg-proof/proof.pdf"
    dxf = tmp_path / "dwg-read/database.dxf"
    for p in (f, pdf, dxf):
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(p.name.encode())

    def sha(p):
        return sha256(p.read_bytes()).hexdigest()

    (dxf.parent / "receipt.json").write_text(
        json.dumps(dict(original_unchanged=True, source=sha(f), dxf=sha(dxf)))
    )
    r = dict(
        ok=True,
        original_unchanged=True,
        edits=0,
        source=dict(format="dwg", sha256=sha(f)),
        plot=dict(monochrome=True, source_sha256=sha(f), sha256=sha(pdf), paper_mm=[297, 420]),
    )
    assert mod._proof_files(tmp_path, r, portrait=True)[1] == pdf
    with pytest.raises(ValueError):
        mod._proof_files(tmp_path, r)
    r["plot"]["paper_mm"] = [420, 297]
    with pytest.raises(ValueError):
        mod._proof_files(tmp_path, r, portrait=True)


def test_double_loss_needs_independent_facing_rims_and_matching_far_tips(api):
    blind, _ = api
    doc = ezdxf.new()
    for y in (0, 50):
        lower = bank(doc, y, pitch=3)
        for i, line in enumerate(lower):
            line.dxf.start = (3 * i, y - 1)
            line.dxf.end = (3 * i, y - 8)
        upper = bank(doc, y + 6, pitch=3)
        for i, line in enumerate(upper):
            if i >= 3:
                doc.modelspace().delete_entity(line)
            else:
                line.dxf.start = (3 * i, y + 9)
        if y == 0:
            assert not blind.diagnose(doc)["edits"]
    outcome = blind.diagnose(doc)
    assert len(outcome["edits"]) == 6
    assert all(t["reflected"] for t in outcome["proposals"])
    assert {e["endpoint"]["start"][1] for e in outcome["edits"]} == {7, 57}
    upper[0].dxf.end = (0, 64.1)
    assert not blind.diagnose(doc)["edits"]
    upper[0].dxf.end = (0, 64)
    for i, line in enumerate(lower):
        line.dxf.start = (3 * i, 50)
    assert not blind.diagnose(doc)["edits"]
