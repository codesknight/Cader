"""Anonymous horizontal terminal layouts, copy-only repair and independent proof checks."""

import importlib
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "benchmark"))
    return tuple(
        importlib.import_module("terminal_" + name)
        for name in ("strip", "revision", "copy", "acceptance")
    )


def test_mtext_pair_and_hidden_attributes(api):
    ts, *_ = api
    doc = ezdxf.new()
    m = doc.modelspace()
    doc.blocks.new("MARK").add_circle((0, 0), 1)
    for i in range(5):
        x = 5 * i
        m.add_circle((x, 7), 1)
        m.add_circle((x, -7), 1)
        m.add_mtext(str(i + 1), dxfattribs={"insert": (x - 1, 1), "char_height": 2})
        ref = m.add_blockref("MARK", (x, 30))
        ref.add_attrib("ID", f"T{i}", (x, 30), dxfattribs={"height": 2, "flags": 1})
    report = ts.analyze(doc)
    assert not report["edges"]
    (bank,) = report["banks"]["rows"]
    assert bank["kind"] == "paired" and len(bank["contacts"]) == 5
    assert len(report["banks"]["attributes"]) == 5
    assert all(a["hidden"] and "value" not in a for a in report["banks"]["attributes"])
    m.add_mtext("3", dxfattribs={"insert": (9, 1), "char_height": 2})
    assert not ts.analyze(doc)["banks"]["rows"]


def test_attribute_uses_instance_placement_not_definition(api):
    ts, *_ = api
    doc = ezdxf.new()
    doc.blocks.new("TAG")
    m = doc.modelspace()
    for i in range(6):
        pt = (i * 5, 0)
        m.add_circle(pt, 1)
        inst = m.add_blockref("TAG", pt)
        inst.add_attrib("N", str(i + 1), pt, dxfattribs={"height": 1.5})
    (row,) = ts.analyze(doc)["banks"]["rows"]
    assert len({v["insert"] for v in row["contacts"]}) == 6
    inst.dxf.invisible = 1
    assert not ts.analyze(doc)["banks"]["rows"]


def test_no_bundle_inference_from_shared_network(api):
    ts, *_ = api
    report = dict(
        ports=[dict(strip="X", terminal="1", issues=["unlabelled"])],
        nets=[[["strip", "X", "1"], ["strip", "X", "2"], ["pin", "D", "1"]]],
        bundle_candidates=[dict(local=["X", "2"], code="C")],
    )
    (row,) = ts.indirect_paths(report)
    assert row["core"] is None and row["peer_bundles"][0]["code"] == "C"
    assert row["pins"] == [["D", "1"]]


def fixture_model():
    doc = ezdxf.new()
    m = doc.modelspace()
    for j in range(2):
        a = 90 * j
        for x in range(0, 61, 10):
            m.add_line((x + a, 0), (x + a, 56))
        for y in (20, 28, 36):
            m.add_line((a, y), (a + 60, y))
        m.add_text(f"X{j + 1}", dxfattribs={"insert": (a - 5, 23), "rotation": 90})
        for v in range(6):
            x = a + 5 + 10 * v
            m.add_circle((x, 24), 1)
            m.add_text(str(v + 1), dxfattribs={"insert": (x, 30), "rotation": 90})
        for i in (0, 1, 2, 4):
            m.add_line((a + 6 + i * 10, 24), (a + 14 + i * 10, 24))
    m.add_text("P1/X1/1->P2/X2/1", dxfattribs={"insert": (0, 80)})
    return doc


def test_copy_only_changed_and_added_jumper_and_page(api):
    ts, _, copy, accept = api
    reference = fixture_model()
    current = fixture_model()
    links = [v["pair"] for v in ts.analyze(reference)["hits"]]
    m = current.modelspace()
    m.query("TEXT")[-1].dxf.text = "P1/X1/1->P2/X2/4"
    wires = [e for e in m.query("LINE") if e.dxf.start.y == 24]
    wires[0].dxf.end = (24, 24)
    wires[2].dxf.start = (26.2, 24)
    m.add_line((36, 24), (44, 24))
    initial = copy.signature(current)
    page_map = {"X1": "P1", "X2": "P2"}
    restored, result = copy.simulate_copy(reference, current, links, page_map)
    assert result["line_edits"] == 2 and result["removed_bridges"] == result["page_edits"] == 1
    assert not result["write_authorized"] and initial == copy.signature(current)
    assert accept._geometry(reference, restored) == (True, 0.0)
    assert not accept._geometry(reference, current)[0]
    m.add_circle((22, 70), 2)
    with pytest.raises(ValueError, match="model differs"):
        copy.simulate_copy(reference, current, links, page_map)


def test_absent_anchor_and_duplicate_explanations_never_choose_by_handle(api):
    _, revision, *_ = api
    marks = [
        dict(strip="X", terminal=str(i), issues=[], marker=dict(x=i * 10, y=0, r=1, handle=str(i)))
        for i in range(5)
    ]
    p = [("X", str(i)) for i in range(5)]
    declared = dict(pairs=[[p[0], p[1]], [p[3], p[4]]], isolated=[p[2]])
    a = [(1, 0, 9, 0, "a", "0"), (31, 0, 39, 0, "b", "0")]
    b = [(19, 0, 1, 0, "7", "0"), (31, 0, 39, 0, "8", "0"), (1, 0, 29, 0, "9", "0")]
    for lines in (b, b[::-1]):
        res = revision.reconcile(marks, a, lines, declared)
        assert res["status"] == "ambiguous" and not res["remove"]
        assert res["consensus"] == dict(
            explanations=2,
            max_disputed_tip_delta=0.0,
            disputed_overlaps=[],
            fixed_matches=[],
            disputed_matches=[dict(original=(p[0], p[1]), candidates=["7", "9"])],
            fixed_extras=[],
            disputed_extras=["7", "9"],
        )
        plan = res["evidence_plan"]
        assert plan["minimum_addition_checks"] == plan["minimum_lineage_checks"] == [["7"], ["9"]]
        assert plan["distinct_added_sets"] == 2
        assert plan["worst_remaining_with_all_additions"] == 1
        assert not plan["write_authorized"]
        for q, other in zip(plan["questions"], (2, 3), strict=True):
            assert q["observed_pair"] == (p[0], p[other])
            assert q["if_added"] == q["if_preexisting"] == 1
            assert q["by_original"] == [dict(pair=(p[0], p[1]), explanations=1)]
        prior = [(1, 0, 19, 0, "old", "0"), a[1]]
        digest = revision.snapshot_digest(prior)
        case = revision.reconcile(marks, a, lines, declared, before_append=(prior, digest))
        assert case["status"] == "simulated" and case["remove"][0]["handle"] == "9"
        assert "evidence_plan" not in case
        assert not case["write_authorized"]
        for checkpoint in ((a, digest), (a, revision.snapshot_digest(a))):
            bad = revision.reconcile(marks, a, lines, declared, before_append=checkpoint)
            assert not bad["edits"] and not bad["remove"]
    b[-1] = (1, 0.01, 29, 0.01, "9", "0")
    assert not revision.reconcile(marks, a, b, declared)["remove"]
    rim = (1 - 0.01**2) ** 0.5
    b[-1] = (rim, 0.01, 30 - rim, 0.01, "9", "0")
    res = revision.reconcile(marks, a, b, declared)
    assert res["status"] == "simulated" and res["remove"][0]["handle"] == "9"
    b.append((12, 3, 16, 3, "outside", "0"))
    assert not revision.reconcile(marks, a, b, declared)["edits"]


def ambiguous_set():
    pts = [("X", str(i)) for i in range(9)]
    ports = [
        dict(strip=s, terminal=t, issues=[], marker=dict(x=int(t) * 10, y=0, r=1, handle=t))
        for s, t in pts
    ]
    declared = dict(pairs=[pts[:2], pts[5:7]], isolated=pts[2:5] + pts[7:])
    before = [(1, 0, 9, 0, "orig1", "0"), (51, 0, 59, 0, "orig2", "0")]
    after = [
        (1, 0, 19, 0, "a", "0"),
        (1, 0, 29, 0, "b", "0"),
        (39, 0, 1, 0, "c", "0"),
        (51.2, 0, 59, 0, "d", "0"),
        (71, 0, 79, 0, "e", "0"),
    ]
    return pts, ports, declared, before, after


def test_consensus_requires_every_assignment_and_keeps_edits_empty(api):
    _, revision, *_ = api
    pts, ports, declared, before, after = ambiguous_set()
    for lines in [after, after[::-1]]:
        res = revision.reconcile(ports, before, lines, declared)
        assert res["status"] == "ambiguous" and not res["write_authorized"]
        assert not res["matches"] and not res["edits"] and not res["remove"]
        assert res["consensus"] == dict(
            explanations=3,
            max_disputed_tip_delta=0.0,
            disputed_overlaps=[],
            fixed_matches=[dict(original=tuple(pts[5:7]), current="d")],
            disputed_matches=[dict(original=tuple(pts[:2]), candidates=["a", "b", "c"])],
            fixed_extras=["e"],
            disputed_extras=["a", "b", "c"],
        )
        assert not revision.reconcile(ports, before, lines, declared["pairs"]).get("consensus")


def test_fixed_open_can_be_covered_by_both_disputed_lines(api):
    _, revision, *_ = api
    pts, ports, _, before, after = ambiguous_set()
    declared = dict(pairs=[pts[:2], pts[2:4]], isolated=pts[4:])
    before[1] = (21, 0, 29, 0, "orig2", "0")
    after = [after[2], (1, 0, 49, 0, "b", "0"), (29, 0, 21.2, 0, "d", "0")]
    res = revision.reconcile(ports, before, after, declared)
    assert res["status"] == "ambiguous" and not res["edits"] and not res["remove"]
    assert res["consensus"]["disputed_overlaps"] == [
        dict(fixed="d", disputed=h) for h in ("b", "c")
    ]


def test_disputed_anchor_roundoff_does_not_resolve_identity(api):
    _, revision, *_ = api
    _, ports, declared, before, after = ambiguous_set()
    after[2] = (39, 0, 1.0000001, 0, "c", "0")
    res = revision.reconcile(ports, before, after, declared)
    assert res["status"] == "ambiguous" and not res["edits"] and not res["remove"]
    assert res["consensus"]["explanations"] == 3
    assert res["consensus"]["max_disputed_tip_delta"] == pytest.approx(1e-7)
    plan = res["evidence_plan"]
    assert plan["minimum_addition_checks"] == [["a", "b"], ["a", "c"], ["b", "c"]]
    assert plan["minimum_lineage_checks"] == plan["minimum_addition_checks"]
    assert [q["current"] for q in plan["questions"]] == ["a", "b", "c"]
    assert all(q["if_added"] == 2 and q["if_preexisting"] == 1 for q in plan["questions"])


@pytest.mark.parametrize("n", [2, 3])
def test_append_history_cannot_identify_a_permutation_of_original_lines(api, n):
    _, revision, *_ = api
    pts, ports, _, _, _ = ambiguous_set()
    before = [(1, 0, 9, 0, "orig1", "0"), (1, 0, 19, 0, "orig2", "0")]
    declared = dict(pairs=[[pts[0], pts[j]] for j in (1, 2)], isolated=pts[3:])
    after = [(1, 0, 29 + j * 10, 0, str(j), "0") for j in range(n)]
    result = revision.reconcile(ports, before, after, declared)
    assert result["status"] == "ambiguous"
    assert not result["matches"] and not result["remove"] and not result["edits"]
    assert not result["write_authorized"]
    plan = result["evidence_plan"]
    assert plan == revision.reconcile(ports, before[::-1], after[::-1], declared)["evidence_plan"]
    assert not plan["minimum_addition_checks"]
    assert plan["distinct_added_sets"] == (1 if n == 2 else 3)
    assert plan["worst_remaining_with_all_additions"] == 2
    assert plan["minimum_lineage_checks"] == (
        [["0"], ["1"]] if n == 2 else [["0", "1"], ["0", "2"], ["1", "2"]]
    )
    assert len(plan["questions"]) == n
    for q in plan["questions"]:
        assert q["if_added"] == (0 if n == 2 else 2)
        assert q["if_preexisting"] == 2 * (n - 1)
        assert q["by_original"] == [dict(pair=(pts[0], pts[j]), explanations=n - 1) for j in (1, 2)]
    if n == 3:
        prior = after[:2]
        check = revision.reconcile(
            ports, before, after, declared, before_append=(prior, revision.snapshot_digest(prior))
        )
        assert check["status"] == "ambiguous" and check["consensus"]["fixed_extras"] == ["2"]
        reduced = check["evidence_plan"]
        assert not reduced["minimum_addition_checks"]
        assert reduced["minimum_lineage_checks"] == [["0"], ["1"]]
        assert not check["remove"] and not check["edits"]


def test_exact_anchor_allows_opposite_histories_even_when_geometry_restores(api):
    _, revision, *_ = api
    _, ports, declared, before, after = ambiguous_set()
    current = [after[i] for i in (0, 1, 3)]
    for added in ("a", "b"):
        prior = [t for t in current if t[4] != added]
        result = revision.reconcile(
            ports, before, current, declared, before_append=(prior, revision.snapshot_digest(prior))
        )
        assert result["status"] == "simulated"
        assert [m["handle"] for m in result["remove"]] == [added]
        assert not result["write_authorized"]
    result = revision.reconcile(ports, before, current, declared)
    assert result["status"] == "ambiguous"
    assert result["evidence_plan"]["minimum_addition_checks"] == [["a"], ["b"]]
    assert not result["edits"] and not result["remove"]


def test_minimum_checks_require_evidence_for_each_independent_ambiguity(api):
    _, revision, *_ = api
    _, ports, declared, before, after = ambiguous_set()
    current = [after[0], after[1], (51, 0, 69, 0, "p", "0"), (51, 0, 79, 0, "q", "0")]
    result = revision.reconcile(ports, before, current, declared)
    assert result["consensus"]["explanations"] == 4
    plan = result["evidence_plan"]
    assert plan["distinct_added_sets"] == 4
    assert plan["minimum_addition_checks"] == [[x, y] for x in "ab" for y in "pq"]
    assert plan["minimum_lineage_checks"] == plan["minimum_addition_checks"]
    assert all(q["if_added"] == q["if_preexisting"] == 2 for q in plan["questions"])
    assert not result["edits"] and not result["remove"]


@pytest.mark.parametrize("change", ["layer", "outside", "near", "multiplicity"])
def test_consensus_never_uses_shape_as_tie_breaker(api, change):
    _, revision, *_ = api
    _, ports, declared, before, after = ambiguous_set()
    if change == "layer":
        after[2] = (*after[2][:5], "different")
    elif change == "near":
        after[3] = (51.2, 0, 59.0000001, 0, "d", "0")
    else:
        after.append((3, 8, 5, 8, "f", "0"))
        if change == "multiplicity":
            before.append((3, 8, 5, 8, "g", "0"))
            after.append((3, 8, 5, 8, "h", "0"))
    res = revision.reconcile(ports, before, after, declared)
    assert res["status"] == "ambiguous" and "consensus" not in res
    assert "evidence_plan" not in res
    assert not res["edits"] and not res["remove"]


def test_page_aliases_do_not_resolve_swaps(api):
    _, revision, *_ = api
    a, b, c, d = [(k, "X", n) for k in ("P1", "P2") for n in ("1", "2")]
    expected = [(a, c), (b, d)]
    assert revision.page_links(expected, [(a, d), (b, c)])["status"] == "review"
    with pytest.raises(ValueError):
        revision.page_links(expected, [(a, c), (a, d)])
    assert revision.page_links(expected, [(a, c), (b, ("P3", "X", "2"))])["status"] == "review"


def test_clipped_window_and_changed_proof_rejected(api, tmp_path):
    import json

    *_, gate = api
    doc = fixture_model()
    assert gate._covers_model(doc, [-30, -30, 200, 120])
    assert not gate._covers_model(doc, [0, 0, 200, 120])
    (tmp_path / "dwg-read").mkdir()
    (tmp_path / "dwg-proof").mkdir()
    doc.saveas(tmp_path / "dwg-read/database.dxf")
    (tmp_path / "source.dwg").write_bytes(b"fixture")
    pdf = tmp_path / "dwg-proof/proof.pdf"
    pdf.write_bytes(b"first")
    digest = gate._digest(tmp_path / "source.dwg")
    receipt = dict(
        source=digest, dxf=gate._digest(tmp_path / "dwg-read/database.dxf"), original_unchanged=True
    )
    (tmp_path / "dwg-read/receipt.json").write_text(json.dumps(receipt))
    record = dict(
        ok=True,
        original_unchanged=True,
        edits=0,
        source=dict(format="dwg", sha256=digest),
        plot=dict(
            sha256=gate._digest(pdf), source_sha256=digest, monochrome=True, paper_mm=[420, 297]
        ),
    )
    pdf.write_bytes(b"other")
    with pytest.raises(ValueError, match="inconsistent native proof"):
        gate._load(tmp_path, record)


def test_model_plan_simulates_only_endpoint_repairs(api):
    ts, _, copy, _ = api
    a, b = fixture_model(), fixture_model()
    declared = [v["pair"] for v in ts.analyze(a)["hits"]]
    wire = next(e for e in b.modelspace().query("LINE") if e.dxf.start.y == 24)
    wire.dxf.end = (13.8, 24)
    before = copy.signature(b)
    result = copy.plan_model_repair(a, b, declared)
    assert result["edits"][0]["handle"] == wire.dxf.handle and not result["write_authorized"]
    assert before == copy.signature(b)
    b.modelspace().add_text("unrelated", dxfattribs={"insert": (300, 300)})
    with pytest.raises(ValueError, match="differs"):
        copy.plan_model_repair(a, b, declared)


def test_bind_complete_print_set_to_frame_windows(api, tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    gate = api[-1]
    doc = ezdxf.new()
    panel = doc.blocks.new("SHEET")
    for a, b in [(0, 0), (12, 12)]:
        panel.add_lwpolyline([(a, b), (420 - a, b), (420 - a, 297 - b), (a, 297 - b)], close=True)
    m = doc.modelspace()
    h = m.add_blockref("SHEET", (0, 0)).dxf.handle
    m.add_line((50, 60), (80, 60))
    image = np.full((297, 420), 255, dtype=np.uint8)
    image[[12, 285], 12:409] = 0
    image[12:286, [12, 408]] = 0
    image[60, 50:80] = 0

    def proof(name, digest):
        return tmp_path / name, dict(source=dict(sha256=digest), plot=dict(window=[0, 0, 420, 297]))

    a, b = proof("initial", "a"), proof("fixed", "b")
    pair = [proof("left", "a"), proof("right", "b")]
    monkeypatch.setattr(gate, "_load", lambda *_: (doc, None, None))
    monkeypatch.setattr(gate, "_proof_files", lambda f, r: (None, f, None))
    monkeypatch.setattr(gate, "_render", lambda *_: image)
    with pytest.raises(ValueError, match="incomplete"):
        gate.assess_print_set(a, b, {}, 1)
    with pytest.raises(ValueError, match="misplaced"):
        gate.assess_print_set(a, b, {h: pair[::-1]}, 1)
    result = gate.assess_print_set(a, b, {h: pair}, 1)
    assert result["scoped_print_match"] and not result["engineering_verified"]
    assert result["proof_kind"] == "exact_window"
    assert result["edge_review_pages"] == [h]
    assert result["pages"][h]["window_isolated"]
    touch = m.add_line((0, 100), (-5, 100))
    contact = gate.assess_print_set(a, b, {h: pair}, 1)
    assert not contact["pages"][h]["window_isolated"]
    assert not contact["scoped_print_match"] and contact["exterior"]["same_exterior"]
    m.delete_entity(touch)
    with pytest.raises(ValueError, match="misplaced"):
        gate.assess_print_set(a, b, {h: pair}, 1, guarded=True)
    image[8, 50] = 0
    assert not gate.assess_print_set(a, b, {h: pair}, 1)["scoped_print_match"]
    image[8, 50] = 255
    image[12, 50] = 255
    check = gate.assess_print_set(a, b, {h: pair}, 1)
    assert check["pages"][h]["checks"]["4"][0]["missing"] == ["top"]
    pair[0][1]["plot"]["window"][0] = 1
    with pytest.raises(ValueError, match="misplaced"):
        gate.assess_print_set(a, b, {h: pair}, 1)


def _contact_models(api, reverse):
    import copy
    from math import sqrt

    from terminal_observation import links

    ts = api[0]
    doc = fixture_model()
    wires = [e for e in doc.modelspace().query("LINE") if e.dxf.start.y == 24]
    for j, e in enumerate(wires[:2]):
        e.dxf.end = (15 + 10 * j - sqrt(1 - 0.02**2), 24.02)
        if reverse:
            e.dxf.start, e.dxf.end = e.dxf.end, e.dxf.start
    ports = ts.analyze(doc)["ports"]
    declared = [v["pair"] for v in links(ports, ts.primitives(doc)[1]) if not v["review"]]
    assert len(declared) == 8
    return doc, copy.deepcopy(doc), declared, [v.dxf.handle for v in wires]


@pytest.mark.parametrize("reverse", [True, False])
def test_contact_plan_strict_tilt_and_horizontal_together(api, reverse):
    from terminal_contact_repair import plan_contact_repair

    doc, damaged, declared, wires = _contact_models(api, reverse)
    first, second, third = (damaged.entitydb[h] for h in wires[:3])
    setattr(first.dxf, "start" if reverse else "end", (13.8, 24.02))
    setattr(second.dxf, "end" if reverse else "start", (6, 24))
    third.dxf.end = (33.9, 24)
    previous = api[2].signature(damaged)
    plan = plan_contact_repair(doc, damaged, declared[::-1])
    assert previous == api[2].signature(damaged)
    assert plan["status"] == "simulated" and not plan["remove"]
    assert not plan["write_authorized"] and not plan["signoff_verified"]
    assert {m["current"]: m["fault"] for m in plan["matches"]} == {
        wires[0]: "open",
        wires[1]: "wrong_terminal",
        wires[2]: "open",
    }
    for cmd in plan["edits"]:
        field, point = next(iter(cmd["endpoint"].items()))
        assert point == list(getattr(doc.entitydb[cmd["handle"]].dxf, field))


def test_changed_line_handle_is_local_only(api):
    from terminal_contact_repair import plan_contact_repair

    doc, damaged, declared, wires = _contact_models(api, False)
    m = damaged.modelspace()
    m.delete_entity(damaged.entitydb[wires[0]])
    current = m.add_line((6.2, 24), doc.entitydb[wires[0]].dxf.end)
    plan = plan_contact_repair(doc, damaged, declared)
    assert plan["edits"][0]["handle"] == current.dxf.handle != wires[0]


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "duplicate",
        "unknown",
        "invalid",
        "empty",
        "reflexive",
        "penetration",
        "both",
        "no_anchor",
        "off_rim",
        "wrong_strip",
        "changed_text",
        "extra",
        "locked",
        "xdata",
        "reactor",
        "extension",
        "thickness",
        "unchanged",
        "old_review",
        "layer",
        "color",
    ],
)
def test_contact_plan_rejects_uncertain_or_protected_changes(api, case):
    from terminal_contact_repair import plan_contact_repair

    doc, damaged, declared, wires = _contact_models(api, False)
    e = damaged.entitydb[wires[0]]
    e.dxf.start = (6.2, 24)
    if case == "missing":
        declared.pop()
    elif case == "duplicate":
        declared.append(declared[0][::-1])
    elif case == "unknown":
        declared[0] = (("X1", "1"), ("X9", "2"))
    elif case == "invalid":
        declared[0] = "12"
    elif case == "empty":
        declared = []
    elif case == "reflexive":
        declared[0] = (("X1", "1"), ("X1", "1"))
    elif case == "penetration":
        e.dxf.start = (5.9, 24)
    elif case == "both":
        e.dxf.end = (13.9, 24.02)
    elif case == "no_anchor":
        e.dxf.end = e.dxf.end + (1e-7, 0, 0)
    elif case == "off_rim":
        e.dxf.start = (7, 24)
    elif case == "wrong_strip":
        e.dxf.start = (94, 24)
    elif case == "changed_text":
        damaged.modelspace().add_text("extra")
    elif case == "extra":
        damaged.modelspace().add_line((36, 24), (44, 24))
    elif case == "locked":
        damaged.layers.get("0").lock()
    elif case == "xdata":
        e.set_xdata("TEST", [(1000, "data")])
    elif case == "reactor":
        e.set_reactors([wires[2]])
    elif case == "extension":
        e.new_extension_dict()
    elif case == "thickness":
        e.dxf.thickness = 1
    elif case == "unchanged":
        e.dxf.start = (6, 24)
    elif case == "old_review":
        doc.entitydb[wires[0]].dxf.start = (5.9, 24)
        declared.pop(0)
    elif case == "layer":
        damaged.layers.add("OTHER")
        e.dxf.layer = "OTHER"
    else:
        e.dxf.color = 5
    with pytest.raises(ValueError):
        plan_contact_repair(doc, damaged, declared)


@pytest.mark.parametrize("case", ["open", "wrong", "changed_review", "protected", "equal"])
def test_same_strip_contacts_veto_horizontal_false_match(api, case):
    from math import sqrt

    ts, _, _, gate = api
    doc, damaged, _, wires = _contact_models(api, False)
    line = damaged.entitydb[wires[0]]
    if case == "open":
        line.dxf.start = (6.2, 24)
    elif case == "wrong":
        line.dxf.end = (25 - sqrt(1 - 0.02**2), 24.02)
    elif case == "changed_review":
        doc.entitydb[wires[0]].dxf.start = (5.9, 24)
        line.dxf.start = (6.2, 24)
    elif case == "protected":
        line.new_extension_dict()
    declared = [hit["pair"] for hit in ts.analyze(doc)["hits"] if hit["exact"]]
    a, b = (ts.analyze(d, declared) for d in (doc, damaged))
    assert a["diagnosis"]["status"] == b["diagnosis"]["status"] == "declared_pairs_match"
    assert a["nets"] == b["nets"]
    report = gate.compare_contacts(doc, damaged, a, b)
    assert report["match"] == (case in {"equal", "protected"})
    assert report["missing"] == int(case in {"open", "wrong"})
    assert report["protected"] == int(case == "protected")
    if case == "changed_review":
        assert report["review"] == [1, 1] and not report["review_unchanged"]


def test_reference_locked_even_if_copy_unlocked(api):
    from terminal_contact_repair import plan_contact_repair

    doc, damaged, declared, wires = _contact_models(api, False)
    doc.layers.get("0").lock()
    damaged.entitydb[wires[1]].dxf.start = (16.2, 24)
    with pytest.raises(ValueError, match="protected"):
        plan_contact_repair(doc, damaged, declared)


def test_contact_edits_reject_ninth_change_and_unresolved_destination(api):
    from terminal_contact_repair import contact_edits

    ports = [
        dict(strip="X", terminal=str(i), issues=[], marker=dict(x=i * 10, y=0, r=1, handle=f"m{i}"))
        for i in range(11)
    ]
    pairs = [(("X", str(i)), ("X", str(i + 1))) for i in range(9)]
    lines = [(10 * i + 1, 0, 10 * i + 9, 0, f"h{i}", "0") for i in range(9)]
    changed = [(x + 0.2, *rest) for x, *rest in lines]
    with pytest.raises(ValueError, match="outside strict"):
        contact_edits(ports, lines, changed, pairs)
    edits, _ = contact_edits(ports, lines, changed[:8] + lines[8:], pairs)
    assert len(edits) == 8
    ports[-1]["issues"] = ["conflicting_reference"]
    wrong = lines[:-1] + [(81, 0, 99, 0, "replacement", "0")]
    with pytest.raises(ValueError, match="unresolved"):
        contact_edits(ports, lines, wrong, pairs)


@pytest.mark.parametrize(
    "case",
    ["added_first", "no_cut", "text", "color", "lock", "hidden", "stale", "late", "extension"],
)
def test_ordered_dxf_history_is_read_only(api, tmp_path, case, monkeypatch):
    from hashlib import sha256

    from terminal_history import review_dxf_history

    ts = api[0]
    declared = [v["pair"] for v in ts.analyze(fixture_model())["hits"]]
    files = []
    for phase in range(3):
        doc = fixture_model()
        m = doc.modelspace()
        if phase:
            extra = m.add_line((6, 24), (54, 24))
            if phase == 1:
                if case == "text":
                    m.add_text("unrelated")
                elif case == "color":
                    extra.dxf.color = 2
                elif case == "lock":
                    doc.layers.get("0").lock()
                elif case == "hidden":
                    extra.dxf.invisible = 1
                elif case == "extension":
                    extra.new_extension_dict()
            else:
                original = next(e for e in m.query("LINE") if tuple(e.dxf.start) == (6, 24, 0))
                m.delete_entity(original)
                moved = m.add_line((44, 24), (6, 24))
                assert moved.dxf.handle != extra.dxf.handle
        path = tmp_path / f"{phase}.dxf"
        doc.saveas(path, fmt="bin")
        files.append((path, sha256(path.read_bytes()).hexdigest()))
    if case == "no_cut":
        assert review_dxf_history(declared, files[::2])["remaining"] == 2
    elif case == "added_first":
        result = review_dxf_history(declared, files)
        assert result["source_digests"] == [k for _, k in files]
        assert result["status"] == "conditional_unique" and not result["history_verified"]
        assert not result["edits"] and not result["remove"] and not result["write_authorized"]
        assert all(sha256(p.read_bytes()).hexdigest() == v for p, v in files)
    else:
        if case == "stale":
            files[1] = (files[1][0], "0" * 64)
        elif case == "late":
            reader = ezdxf.readfile

            def tamper(path):
                doc = reader(path)
                if path == files[-1][0]:
                    files[0][0].write_bytes(b"stale")
                return doc

            monkeypatch.setattr(ezdxf, "readfile", tamper)
        with pytest.raises(ValueError):
            review_dxf_history(declared, files)


def _collapsed(api, offset):
    import copy
    from math import sqrt

    from terminal_observation import links

    ts = api[0]
    ref = fixture_model()
    ports = ts.analyze(ref)["ports"]
    lines = ts.primitives(ref)[1]
    declared = [h["pair"] for h in links(ports, lines) if h["review"] is None]
    doc = copy.deepcopy(ref)
    e, f = [v for v in doc.modelspace().query("LINE") if v.dxf.start.y == 24][:2]
    rim = sqrt(1 - offset**2)
    e.dxf.end = (25 - rim, 24 + offset)
    f.dxf.start = (5 + rim, 24 - offset)
    return ref, doc, ports, declared, e, f


@pytest.mark.parametrize("offset,counts", [(0, [2, 2, 2]), (5e-7, [1, 2, 2]), (0.01, [1, 1, 2])])
def test_adjacent_competing_anchors_remain_read_only(api, offset, counts):
    from terminal_adjacent import review_adjacent, review_models
    from terminal_contact_repair import plan_contact_repair

    ref, doc, ports, declared, e, f = _collapsed(api, offset)
    signature = api[2].signature(doc)
    report = review_models(ref, doc, declared, tolerances=[0.02, 0, 0.02])
    assert report["shared"] == ("X1", "2")
    assert report["observed_pair"] == (("X1", "1"), ("X1", "3"))
    assert report["coincident"] == (offset == 0)
    assert [v["compatible"] for v in report["profile"]] == counts
    assert report["status"] == "review" and not report["write_authorized"]
    assert not report["edits"] and not report["remove"] and not report["signoff_verified"]
    assert api[2].signature(doc) == signature
    check = api[3].compare_contacts(ref, doc, api[0].analyze(ref), api[0].analyze(doc))
    assert not check["match"] and check["missing"] == 2
    assert check["adjacent_review"]["basis"] == "reference_observation"
    assert check["adjacent_review"]["profile"] == report["profile"][:2]
    if offset:
        (exact,) = [t for t in report["alternatives"] if not t["required_tolerance"]]
        assert exact["current_by_original"] == [e.dxf.handle, f.dxf.handle]
    with pytest.raises(ValueError):
        plan_contact_repair(ref, doc, declared)
    ts = api[0]
    old = ts.primitives(ref)[1]
    flipped = [
        (u, v, x, y, str(i), layer)
        for i, (x, y, u, v, h, layer) in enumerate(reversed(ts.primitives(doc)[1]))
    ]
    again = review_adjacent(ports, old[::-1], flipped, declared[::-1], tolerances=[0.02])
    assert again["profile"] == report["profile"]
    assert sorted(a["required_tolerance"] for a in again["alternatives"]) == sorted(
        a["required_tolerance"] for a in report["alternatives"]
    )


@pytest.mark.parametrize(
    "case",
    [
        "color",
        "lock",
        "outside",
        "label",
        "hidden",
        "third",
        "gap",
        "layer",
        "unrelated",
        "incomplete",
        "other_middle",
        "duplicate",
        "nan",
        "infinity",
        "negative",
        "bool",
    ],
)
def test_adjacent_review_rejects_inconsistent_context(api, case):
    from terminal_adjacent import review_adjacent, review_models

    ref, doc, ports, declared, e, f = _collapsed(api, 0.01)
    m = doc.modelspace()
    widths = []
    if case == "color":
        e.dxf.color = 2
        check = api[3].compare_contacts(ref, doc, api[0].analyze(ref), api[0].analyze(doc))
        assert not check["match"] and check["adjacent_review"] is None
    elif case == "lock":
        doc.layers.get("0").lock()
    elif case == "outside":
        m.add_text("unrelated")
    elif case == "label":
        m.query("TEXT")[1].dxf.text = "88"
    elif case == "hidden":
        f.dxf.invisible = 1
    elif case == "third":
        m.add_line((6, 24), (24, 24))
    elif case == "gap":
        f.dxf.start = (6.2, 24)
    elif case == "layer":
        doc.layers.add("OTHER")
        e.dxf.layer = "OTHER"
    elif case == "unrelated":
        m.query("LINE")[0].dxf.end = (0, 54)
    elif case == "incomplete":
        declared.pop()
    elif case in ("other_middle", "duplicate"):
        if case == "other_middle":
            ports.append(
                dict(
                    strip="Y",
                    terminal="1",
                    issues=[],
                    marker=dict(x=11, y=24, r=0.5, handle="additional"),
                )
            )
        else:
            ports[1]["marker"]["handle"] = ports[0]["marker"]["handle"]
        ts = api[0]
        with pytest.raises(ValueError):
            review_adjacent(ports, ts.primitives(ref)[1], ts.primitives(doc)[1], declared)
        return
    else:
        widths = [
            {"nan": float("nan"), "infinity": float("inf"), "negative": -0.01, "bool": True}[case]
        ]
    with pytest.raises(ValueError):
        review_models(ref, doc, declared, tolerances=widths)


def test_stem_midsegment_incidence_never_creates_network_edges(api):
    ts, *_ = api
    doc = ezdxf.new()
    m = doc.modelspace()
    ends = []
    for i in range(4):
        x = i * 10
        m.add_circle((x, 0), 1)
        m.add_text(str(i + 1), dxfattribs={"insert": (x, 0), "height": 1.5})
        ends.append(m.add_line((x, 1), (x, 7)) if i % 2 else m.add_line((x, 7), (x, 1)))
        m.add_line((x - 2, 1), (x + 2, 1))
    baseline = ts.analyze(doc)
    assert not baseline["banks"]["shared_transverse"]
    bar = m.add_line((35, 7), (-5, 7))
    after = ts.analyze(doc)
    (match,) = after["banks"]["shared_transverse"]
    assert match["line"] == bar.dxf.handle
    assert [v["stem"] for v in match["incidences"]] == [e.dxf.handle for e in ends]
    assert after["nets"] == baseline["nets"] and after["ports"] == baseline["ports"]
    assert not after["edges"] and not after["banks"]["signoff_verified"]
    bar.dxf.end = (10, 7)
    (pair,) = ts.analyze(doc)["banks"]["shared_transverse"]
    assert len(pair["incidences"]) == 2
    extra = m.add_line((19, 7), (21, 7))
    assert not ts.analyze(doc)["banks"]["shared_transverse"]
    extra.dxf.invisible = 1
    bar.dxf.end = (10, 7.1)
    assert not ts.analyze(doc)["banks"]["shared_transverse"]


@pytest.mark.parametrize(
    "mode", ["registered", "stale", "unsupported", "unregistered", "wrong_source"]
)
def test_joint_directional_swap_and_independent_append(api, mode):
    ts, rev, copy, _ = api
    joint = importlib.import_module("terminal_joint")
    ref = fixture_model()
    d = fixture_model()
    for model in (ref, d):
        model.modelspace().add_text("P1/X1/2->P2/X2/2", dxfattribs={"insert": (3, 86)})
    declared = [v["pair"] for v in ts.analyze(ref)["hits"]]
    expected = [(("P1", "X1", k), ("P2", "X2", k)) for k in ("1", "2")]
    m = d.modelspace()
    for j, e in enumerate(m.query("TEXT")[-2:]):
        e.dxf.text = e.dxf.text[:-1] + str(2 - j)
    if mode == "wrong_source":
        m.query("TEXT")[-1].dxf.text = "P1/X1/5->P2/X2/1"
    wires = [e for e in m.query("LINE") if e.dxf.start.y == 24]
    wires[0].dxf.end = (24, 24)
    wires[2].dxf.start = (26.2, 24)
    digest = rev.snapshot_digest(ts.primitives(d)[1])
    extra = m.add_line((36, 24), (44, 24))
    if mode == "unsupported":
        extra.dxf.thickness = 2
    if mode == "stale":
        m.add_line((200, 200), (203, 200))
    if mode == "unregistered":
        digest = None
    before = copy.signature(d)
    opts = dict(
        declared=declared,
        expected=expected,
        sheet_map={"X1": "P1", "X2": "P2"},
        before_append=digest,
    )
    if mode == "registered":
        out, result = joint.simulate(d, **opts)
        assert copy.signature(out) == copy.signature(ref)
        assert result["removed"] == extra.dxf.handle
        assert len(result["links"]) == len(result["leads"]) == 2
        assert not result["write_authorized"]
    else:
        with pytest.raises(ValueError):
            joint.simulate(d, **opts)
    assert copy.signature(d) == before
