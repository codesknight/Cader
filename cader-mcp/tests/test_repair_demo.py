"""End-to-end DXF regression on a common sheet with independent design intent."""

import json
import runpy
from pathlib import Path

import pytest

from cader_mcp.engineering import build, check_network, digest

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture(scope="module")
def samples(tmp_path_factory):
    script = Path(__file__).resolve().parents[2] / "benchmark" / "make_repair_demo.py"
    generate = runpy.run_path(str(script))["generate"]
    folder = tmp_path_factory.mktemp("demo") / "new"
    generate(folder)
    with pytest.raises(FileExistsError):
        generate(folder)
    return folder


def inspect(source, network):
    doc = ezdxf.readfile(source)
    entities = doc.modelspace()
    assert len(entities.query("INSERT")) == 10
    assert len(entities.query('CIRCLE[layer=="NODE"]')) == 4
    return check_network(doc, network, digest(source))


@pytest.mark.parametrize(
    ("mode", "missing", "side", "point"),
    [("branch", 5, "end", [176, 211, 0]), ("terminal", 1, "start", [366, 93, 0])],
)
def test_recover_one_wire_with_other_networks_unchanged(
    samples, tmp_path, mode, missing, side, point
):
    source = samples / f"{mode}.dxf"
    network = source.with_suffix(".json")
    original = digest(source)
    before = inspect(source, network)
    assert (before["missed_pair_count"], before["false_pair_count"]) == (missing, 0)
    result = build(source, tmp_path, original, network=network, **{"repair_" + mode: 7})
    assert result["edits"] == 1 and not result["engineering_verified"]
    assert result["sheets"][0]["network_passed"]
    folder = tmp_path / "sheet-1"
    proof = json.loads((folder / f"{mode}-repair.json").read_bytes())
    assert proof["gap"] == 6
    assert proof["edits"][0]["endpoint"] == {side: point}
    fixed = folder / "drawing.dxf"
    reference = json.loads(network.read_bytes())
    reference["sha256"] = digest(fixed)
    revised = tmp_path / "revised.json"
    revised.write_text(json.dumps(reference))
    verdict = inspect(fixed, revised)
    assert verdict["passed"] and verdict["wire_count"] == 7
    assert sorted(verdict["actual_nets"]) == [
        [f"X{i:02}:p" for i in range(1, 7)],
        ["Y01:p", "Y02:p"],
        ["Y03:p", "Y04:p"],
    ]
    undo = tmp_path / "undo"
    undo.mkdir()
    build(fixed, undo, digest(fixed), edits=folder / "rollback.json")
    restored = undo / "sheet-1/drawing.dxf"
    reference["sha256"] = digest(restored)
    revised.write_text(json.dumps(reference))
    assert inspect(restored, revised) == before
    assert digest(source) == original


@pytest.mark.parametrize(
    ("name", "missing", "extra"), [("nominal", 0, 0), ("multiple", 6, 0), ("short", 0, 4)]
)
@pytest.mark.parametrize("mode", ["branch", "terminal"])
def test_reject_non_single_fault_cases(samples, tmp_path, name, missing, extra, mode):
    source = samples / f"{name}.dxf"
    network = source.with_suffix(".json")
    original = digest(source)
    verdict = inspect(source, network)
    assert verdict["passed"] == (name == "nominal")
    assert (verdict["missed_pair_count"], verdict["false_pair_count"]) == (missing, extra)
    with pytest.raises(ValueError):
        build(source, tmp_path, original, network=network, **{"repair_" + mode: 7})
    assert digest(source) == original and not (tmp_path / "sheet-1/drawing.dxf").exists()


@pytest.mark.parametrize("mode", ["branch", "terminal"])
def test_unrelated_reference_or_wrong_mode_never_applied(samples, tmp_path, mode):
    source = samples / f"{mode}.dxf"
    original = digest(source)
    other = "terminal" if mode == "branch" else "branch"
    for net, rule in [("nominal", mode), (mode, other)]:
        with pytest.raises(ValueError):
            build(
                source, tmp_path, original, network=samples / f"{net}.json", **{"repair_" + rule: 7}
            )
        assert digest(source) == original and not (tmp_path / "sheet-1/drawing.dxf").exists()


@pytest.mark.parametrize("case", ["branch", "terminal"])
def test_demo_print_change_must_fill_only_the_gap(case):
    np = pytest.importorskip("numpy")
    pytest.importorskip("pypdfium2")
    script = Path(__file__).resolve().parents[2] / "benchmark" / "check_repair_plots.py"
    compare = runpy.run_path(str(script))["compare"]
    before = np.full((1188, 1680, 3), 255, dtype=np.uint8)
    fixed = before.copy()
    if case == "branch":
        fixed[344:368, 703:705] = 0
    else:
        fixed[815:817, 1440:1464] = 0
    assert compare(case, before, fixed, before)["changed_pixels"] == 48
    with pytest.raises(ValueError, match="rollback"):
        compare(case, before, fixed, fixed)
    with pytest.raises(ValueError, match="no printed"):
        compare(case, before, before, before)
    broken = fixed.copy()
    broken[356, 703:705] = 255
    broken[815:817, 1452] = 255
    with pytest.raises(ValueError, match="not visibly"):
        compare(case, before, broken, before)
    fixed[0, 0] = 0
    with pytest.raises(ValueError, match="outside"):
        compare(case, before, fixed, before)


def test_independent_catalog_and_two_faults_roundtrip(samples, tmp_path):
    source = samples / "multiple.dxf"
    network = samples / "multiple-equipment.json"
    sha = digest(source)
    before = inspect(source, network)
    assert len(before["equipment"]) == 10
    assert all(r["status"] == "suggested" for r in before["equipment"].values())
    assert [f["net"] for f in before["fault_groups"]] == [0, 1]
    assert before["missed_pair_count"] == 6 and not before["false_pair_count"]
    result = build(source, tmp_path, sha, network=network, repair_multiple=7)
    assert result["edits"] == 2 and not result["engineering_verified"]
    folder = tmp_path / "sheet-1"
    proof = json.loads((folder / "multiple-repair.json").read_bytes())
    assert proof["before"] == before
    assert [v["kind"] for v in proof["resolutions"]] == ["branch", "terminal"]
    assert proof["simulated"]["passed"] and proof["simulated"]["fault_groups"] == []
    assert proof["simulated"]["equipment"] == before["equipment"]
    assert proof["simulated"]["actual_nets"] == sorted(
        json.loads(network.read_bytes())["expected_nets"]
    )
    undo = tmp_path / "restore"
    undo.mkdir()
    fixed = folder / "drawing.dxf"
    build(fixed, undo, digest(fixed), edits=folder / "rollback.json")
    restored = undo / "sheet-1/drawing.dxf"
    net = json.loads(network.read_bytes())
    net["sha256"] = digest(restored)
    reference = undo / "rebound.json"
    reference.write_text(json.dumps(net))
    assert inspect(restored, reference) == before and digest(source) == sha


@pytest.mark.parametrize(
    "reason",
    [
        "same-family",
        "wrong-type",
        "conflict",
        "missing",
        "unknown",
        "bad-nets",
        "low-limit",
        "mixed-mode",
        "one-gap-too-large",
        "null",
    ],
)
def test_no_partial_edits_when_one_fault_is_blocked(samples, tmp_path, reason):
    source = samples / "multiple.dxf"
    binding = json.loads((samples / "multiple-equipment.json").read_bytes())
    eq = binding["equipment"]
    opts = {"repair_multiple": 7}
    if reason == "same-family":
        eq["family"] = "REFERENCE-a"
    elif reason == "wrong-type":
        eq["expected"]["Y02"] = "contact"
    elif reason == "conflict":
        eq["prototypes"].append({**eq["prototypes"][0], "category": "other", "family": "Z"})
    elif reason == "missing":
        eq["expected"].pop("Y04")
    elif reason == "unknown":
        eq["expected"]["Z01"] = "contact"
    elif reason == "bad-nets":
        binding["expected_nets"][1:] = [["Y01:p", "Y04:p"], ["Y02:p", "Y03:p"]]
    elif reason == "low-limit":
        opts["repair_multiple"] = 5
    elif reason == "mixed-mode":
        opts["repair_terminal"] = 7
    elif reason == "null":
        binding["equipment"] = None
    else:
        doc = ezdxf.readfile(source)
        wire = next(
            w for w in doc.modelspace().query('LINE[layer=="WIRE"]') if w.dxf.start.x == 244
        )
        wire.dxf.end = (244, 200)
        source = tmp_path / "third.dxf"
        doc.saveas(source)
        binding["sha256"] = digest(source)
    net = tmp_path / "independent.json"
    net.write_text(json.dumps(binding))
    with pytest.raises(ValueError):
        build(source, tmp_path, digest(source), network=net, **opts)
    assert not (tmp_path / "sheet-1").exists() and digest(source) == binding["sha256"]
    if reason not in ("mixed-mode", "null"):
        info = json.loads((tmp_path / "network-diagnostic.json").read_bytes())
        assert not info["passed"]
        if reason == "bad-nets":
            assert any(f["code"] == "merged_nets" for f in info["fault_groups"])
        elif reason == "one-gap-too-large":
            assert len(info["fault_groups"][0]["groups"]) == 3
        elif reason != "low-limit":
            assert any("equipment" in row["code"] for row in info["issues"])


@pytest.mark.parametrize("state", ["nominal", "terminal", "branch", "short"])
def test_batch_is_explicit_and_does_not_modify_single_or_short(samples, tmp_path, state):
    source = samples / f"{state}.dxf"
    with pytest.raises(ValueError):
        build(
            source, tmp_path, digest(source), network=source.with_suffix(".json"), repair_multiple=7
        )
    assert not (tmp_path / "sheet-1").exists()
    verdict = json.loads((tmp_path / "network-diagnostic.json").read_bytes())
    if state == "short":
        assert verdict["fault_groups"][0]["nets"] == [1, 2]


@pytest.mark.parametrize("count", [2, 4, 8, 9])
def test_independent_terminal_batch_limit(tmp_path, count):
    doc = ezdxf.new("R2018")
    doc.layers.new("WIRE")
    block = doc.blocks.new("PIN")
    block.add_line((-2, 0), (0, 0))
    block.add_circle((-3, 0), 1)
    ms = doc.modelspace()
    nets = []
    for n in range(count):
        for x, turn, prefix in [(0, 0, "A"), (20, 180, "B")]:
            ms.add_blockref("PIN", (x, 10 * n), dxfattribs={"rotation": turn}).add_attrib(
                "REF", prefix + str(n), (x, 10 * n + 2)
            )
        ms.add_line((0, n * 10), (19, n * 10), dxfattribs={"layer": "WIRE"})
        nets.append([f"A{n}:p", f"B{n}:p"])
    source = tmp_path / "many.dxf"
    doc.saveas(source)
    net = tmp_path / "many.json"
    net.write_text(
        json.dumps(
            dict(
                sha256=digest(source),
                wire_layers=["WIRE"],
                reference_attribute="REF",
                block_ports={"PIN": {"p": [0, 0]}},
                expected_nets=nets,
            )
        )
    )
    if count > 8:
        with pytest.raises(ValueError):
            build(source, tmp_path, digest(source), network=net, repair_multiple=2)
        assert not (tmp_path / "sheet-1").exists()
    else:
        result = build(source, tmp_path, digest(source), network=net, repair_multiple=2)
        assert result["edits"] == count and result["sheets"][0]["network_passed"]


def test_batch_rejects_new_crossings_and_touching_extensions():
    from ezdxf.math import Vec3

    from cader_mcp.native_multiple_repair import _separate

    a, b = Vec3(0, 0), Vec3(10, 0)
    for p, q in [((5, 1), (5, -1)), ((5, 0), (5, -1)), ((3, 0), (12, 0)), ((10, 0), (12, 0))]:
        assert not _separate(a, b, Vec3(p), Vec3(q), 1e-6)
    assert _separate(a, b, Vec3(11, 0), Vec3(12, 0), 1e-6)


def test_catalog_refuses_stale_library_and_bad_labels(samples):
    builder = Path(__file__).resolve().parents[2] / "benchmark/build_equipment_catalog.py"
    compile_catalog = runpy.run_path(str(builder))["compile_catalog"]
    labels = json.loads((samples / "labels.json").read_bytes())
    for bad in [
        {"sha256": "f" * 64},
        {"blocks": {"bad": "X"}},
        {"blocks": {"A01": "X", "a01": "Y"}},
    ]:
        with pytest.raises(ValueError):
            compile_catalog(samples / "library.dxf", {**labels, **bad})


def test_review_only_template_never_confirms_equipment(samples, tmp_path):
    from cader_mcp.native_equipment import EquipmentIndex, Prototype

    query = EquipmentIndex([Prototype("A", "one", "a" * 64), Prototype("B", "two", "b" * 64)])
    assert query.identify_pair("a" * 64, "b" * 64, family="C")["status"] == "conflict"
    assert query.identify_pair("c" * 64, "b" * 64, family="C")["status"] == "definition_only"
    assert query.identify_pair(None, "a" * 64, family="C")["status"] == "unsupported"
    source = samples / "multiple.dxf"
    doc = ezdxf.readfile(source)
    insert = next(e for e in doc.modelspace().query("INSERT") if e.get_attrib_text("REF") == "X03")
    insert.dxf.xscale = -1
    mirrored = tmp_path / "mirrored.dxf"
    doc.saveas(mirrored)
    bound = json.loads((samples / "multiple-equipment.json").read_bytes())
    bound["sha256"] = digest(mirrored)
    net = tmp_path / "ref.json"
    net.write_text(json.dumps(bound))
    verdict = inspect(mirrored, net)
    assert verdict["equipment"]["X03"]["status"] == "definition_only"
    with pytest.raises(ValueError):
        build(mirrored, tmp_path, digest(mirrored), network=net, repair_multiple=7)
    assert not (tmp_path / "sheet-1").exists()


@pytest.mark.parametrize(("branches", "terminal"), [(2, False), (2, True), (3, False), (4, False)])
def test_same_net_branches_count_lost_pairs_once(samples, tmp_path, branches, terminal):
    doc = ezdxf.readfile(samples / ("terminal.dxf" if terminal else "nominal.dxf"))
    for line in doc.modelspace().query('LINE[layer=="WIRE"]'):
        if line.dxf.start.x in [108, 176, 244, 312][:branches]:
            line.dxf.end = (line.dxf.start.x, 205)
    source = tmp_path / "same.dxf"
    doc.saveas(source)
    reference = json.loads((samples / "same-net-equipment.json").read_bytes())
    reference["sha256"] = digest(source)
    net = tmp_path / "same.json"
    net.write_text(json.dumps(reference))
    before = inspect(source, net)
    assert len(before["fault_groups"][0]["groups"]) == branches + 1
    missing = branches * (6 - branches) + branches * (branches - 1) // 2 + int(terminal)
    assert before["missed_pair_count"] == missing
    result = build(source, tmp_path, digest(source), network=net, repair_multiple=7)
    assert result["edits"] == branches + int(terminal)
    assert result["multiple_repair"]["missed_pairs"] == missing
    folder = tmp_path / "sheet-1"
    proof = json.loads((folder / "multiple-repair.json").read_bytes())
    fixes = [r for r in proof["resolutions"] if r["net"] == 0]
    assert len({r["host"] for r in fixes}) == 1 and len(fixes) == branches
    assert proof["simulated"]["passed"] and proof["simulated"]["equipment"] == before["equipment"]
    undo = tmp_path / "undo"
    undo.mkdir()
    revised = folder / "drawing.dxf"
    build(revised, undo, digest(revised), edits=folder / "rollback.json")
    original = undo / "sheet-1/drawing.dxf"
    reference["sha256"] = digest(original)
    net.write_text(json.dumps(reference))
    assert inspect(original, net) == before


@pytest.mark.parametrize("case", ["different-hosts", "duplicate-source", "cross-net"])
def test_reject_dependent_branch_extensions(case):
    from types import SimpleNamespace

    from cader_mcp.native_multiple_repair import _branches

    doc = ezdxf.new("R2018")

    def candidate(handle, host, anchor):
        return dict(
            edit=dict(handle=handle, expected=[[0, 0, 0], [5, 0, 0]], endpoint={"end": [6, 0, 0]}),
            anchor=anchor,
            target=host,
            gap=1,
        )

    fault = {"groups": [["a"], ["b"], ["c"]]}
    components = {k: {"ports": [k]} for k in "abcd"}
    choices = [candidate("a", "c", "a"), candidate("b", "c", "b")]
    if case == "different-hosts":
        choices[1]["target"] = "a"
    elif case == "duplicate-source":
        choices[1] = choices[0]
    else:
        choices[0]["target"] = "d"
    with pytest.raises(ValueError):
        _branches(doc, SimpleNamespace(tol=1e-6), choices, components, fault)


def test_walrus_geometric_solver_uses_junctions_and_checks_entire_group():
    from decimal import Decimal as D

    check = runpy.run_path(str(Path(__file__).resolve().parents[2] / "benchmark/walrus_sheet.py"))
    wire = [
        ((0, 0), (2, 0)),
        ((2, 0), (5, 0)),
        ((5, 0), (8, 0)),
        ((2, 4), (2, D(".4"))),
        ((5, 4), (5, D(".3"))),
    ]
    marks = {(2, 0), (5, 0)}
    pins = {(2, 4), (5, 4), (8, 0)}
    indices = list(range(5))
    segment = ("bus", indices, {}, {(0, 0)}, marks)
    status = {"faults": [{"segment": 0}], "unexpected": []}
    snapshot = status, wire, [segment], pins
    plan = check["plan"](snapshot, D(".6"))
    assert plan == {3: ("y2", "0.4", "0"), 4: ("y2", "0.3", "0")}
    with pytest.raises(ValueError):
        check["plan"](snapshot, D(".35"))
    wire.append(((1, D(".2")), (3, D(".2"))))
    with pytest.raises(ValueError):
        check["plan"](snapshot, D(".6"))
    with pytest.raises(ValueError):
        check["plan"](({**status, "unexpected": [("a", "b")]}, wire, [segment], pins), D(".6"))


def test_project_reference_pinned_before_parsing(tmp_path):
    check = runpy.run_path(str(Path(__file__).resolve().parents[2] / "benchmark/walrus_sheet.py"))
    for ext in (".brd", "_BOM.csv"):
        (tmp_path / (check["PREFIX"] + ext)).write_bytes(b"changed")
    with pytest.raises(ValueError, match="revision"):
        check["reference"](tmp_path)


def test_only_same_segment_different_arms_can_meet_at_an_anchored_junction():
    check = runpy.run_path(str(Path(__file__).resolve().parents[2] / "benchmark/walrus_sheet.py"))
    compatible = check["compatible"]
    prior = [(0, (4, 0), (0, 0))]
    assert compatible(0, (0, 4), (0, 0), prior)
    assert compatible(0, (-4, 0), (0, 0), prior)
    assert not compatible(1, (0, 4), (0, 0), prior)
    assert not compatible(0, (2, 0), (0, 0), prior)
    assert not compatible(0, (2, 1), (2, -1), prior)


def test_joint_requires_two_independent_wire_tips_and_matching_mark(samples, tmp_path):
    source = samples / "joint.dxf"
    network = source.with_suffix(".json")
    before = check_network(ezdxf.readfile(source), network, digest(source))
    assert before["missed_pair_count"] == 3 and before["false_pair_count"] == 0
    assert sorted(i["code"] for i in before["issues"]) == [
        "open_port",
        "open_wire_end",
        "open_wire_end",
        "unresolved_junction",
    ]
    result = build(source, tmp_path, digest(source), network=network, repair_multiple=7)
    assert result["edits"] == 2 and result["sheets"][0]["network_passed"]
    proof = json.loads((tmp_path / "sheet-1/multiple-repair.json").read_bytes())
    assert {r["kind"] for r in proof["resolutions"]} == {"joint"}
    assert {r["terminal"] for r in proof["resolutions"]} == {"Y02:p"}
    assert sorted(r["gap"] for r in proof["resolutions"]) == [4, 6]
    assert proof["simulated"]["passed"]


@pytest.mark.parametrize(
    "change", ["no_mark", "moved", "limit", "obstruction", "missing_pin", "swap"]
)
def test_joint_refuses_uncertain_evidence(samples, tmp_path, change):
    from cader_mcp.native_multiple_repair import plan_multiple

    src = samples / "joint.dxf"
    params = json.loads(src.with_suffix(".json").read_bytes())
    del params["sha256"]
    if change == "no_mark":
        params["junctions"] = []
    if change == "moved":
        params["junctions"] = [[151, 93, 0]]
    if change == "swap":
        a, b = params["expected_nets"][1:]
        a[1], b[0] = b[0], a[1]
    if change in {"obstruction", "missing_pin"}:
        doc = ezdxf.readfile(src)
        if change == "obstruction":
            doc.modelspace().add_line((147, 88), (147, 100), dxfattribs={"layer": "WIRE"})
        else:
            block = doc.blocks["ROUND"]
            block.delete_entity(block.query("LINE").first)
        src = tmp_path / "bad.dxf"
        doc.saveas(src)
    with pytest.raises(ValueError):
        plan_multiple(src, params, max_gap=5 if change == "limit" else 7)


def test_mixed_fault_separates_two_bridges_from_a_wrong_terminal(samples, tmp_path):
    source = samples / "mixed.dxf"
    original = digest(source)
    with pytest.raises(ValueError):
        build(source, tmp_path, original, network=source.with_suffix(".json"), repair_multiple=7)
    assert not (tmp_path / "sheet-1").exists() and digest(source) == original
    result = json.loads((tmp_path / "network-diagnostic.json").read_bytes())
    assert (result["missed_pair_count"], result["false_pair_count"]) == (6, 7)
    faults = result["fault_groups"]
    assert [f["net"] for f in faults if f["code"] == "split_net"] == [0, 1]
    bridges, wrong = [f for f in faults if f["code"] == "merged_nets"]
    assert bridges["split_members"] == [0, 1] and wrong["split_members"] == [1]
    found = bridges["contact_evidence"]
    assert len(found) == 2 and {e["kind"] for e in found} == {"bridge"}
    assert {e["contacts"][0]["point"][0] for e in found} == {80, 135}
    assert all([c["net"] for c in e["contacts"]] == [1, 0] for e in found)
    (site,) = wrong["contact_evidence"]
    assert site["kind"] == "contact" and site["point"] == [210, 86, 0] and site["nets"] == [1, 2]


def test_three_isolated_leads_require_marker_and_independent_ports(samples, tmp_path):
    source = samples / "three-arm.dxf"
    design = source.with_suffix(".json")
    original = digest(source)
    result = build(source, tmp_path, original, network=design, repair_multiple=7)
    assert result["edits"] == 3 and result["sheets"][0]["network_passed"]
    proof = json.loads((tmp_path / "sheet-1/multiple-repair.json").read_bytes())
    assert proof["missed_pairs"] == 3 and proof["gap"] == 6
    assert [r["gap"] for r in proof["resolutions"]] == [6, 5, 4]
    assert len({r["marker"] for r in proof["resolutions"]}) == 1
    assert all(r["kind"] == "junction" and r["point"] == [150, 93, 0] for r in proof["resolutions"])
    assert digest(source) == original


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "hidden",
        "duplicate",
        "nearby",
        "missing_layer",
        "off_layer",
        "short",
        "large",
        "shifted",
        "spurious",
        "crossing",
        "no_ref",
        "ref_shift",
        "budget",
    ],
)
def test_three_arm_tee_refuses_guesses(samples, tmp_path, case):
    from cader_mcp.native_multiple_repair import plan_multiple

    source = samples / "three-arm.dxf"
    params = json.loads(source.with_suffix(".json").read_bytes())
    del params["sha256"]
    doc = ezdxf.readfile(source)
    ms = doc.modelspace()
    (circle,) = [e for e in ms.query("CIRCLE") if tuple(e.dxf.center) == (150, 93, 0)]
    if case == "missing":
        ms.delete_entity(circle)
    if case == "hidden":
        circle.dxf.invisible = 1
    if case == "duplicate":
        ms.add_circle((150, 93), 1)
    if case == "nearby":
        ms.add_circle((150 + params["tolerance"] / 2, 93), 1)
    if case == "missing_layer":
        circle.dxf.layer = "MISSING"
    if case == "off_layer":
        doc.layers.get(circle.dxf.layer).off()
    if case == "short":
        ms.add_line((80, 93), (80, 211), dxfattribs={"layer": "WIRE"})
    if case == "large":
        circle.dxf.radius = 10
    if case == "shifted":
        circle.dxf.center = (149.5, 93)
    if case == "spurious":
        params["junctions"].append([280, 141])
    if case == "crossing":
        ms.add_line((152, 90), (152, 97), dxfattribs={"layer": "WIRE"})
    if case == "no_ref":
        del params["junctions"]
    if case == "ref_shift":
        params["junctions"] = [[151, 93]]
    doc.saveas(tmp_path / "case.dxf")
    with pytest.raises(ValueError):
        plan_multiple(tmp_path / "case.dxf", params, max_gap=5 if case == "budget" else 7)


def test_trace_routed_tee_through_reversed_segments(samples, tmp_path):
    source = samples / "routed.dxf"
    original = digest(source)
    result = build(
        source, tmp_path, original, network=source.with_suffix(".json"), repair_multiple=7
    )
    assert result["edits"] == 3 and result["sheets"][0]["network_passed"]
    proof = json.loads((tmp_path / "sheet-1/multiple-repair.json").read_bytes())
    (routed,) = [r for r in proof["resolutions"] if "arm_handles" in r]
    trace = routed["arm_handles"]
    assert len(set(trace)) == len(trace) == 5 and trace[-1] == routed["handle"]
    assert set(trace[:-1]).isdisjoint(r["handle"] for r in proof["resolutions"])
    assert digest(source) == original


@pytest.mark.parametrize(
    "points",
    [[(0, 0), (2, 0), (1, 0)], [(0, 0), (2, 2)], [(0, 0), (2, 0), (2, 2), (1, 2), (1, -1)]],
)
def test_routed_joint_rejects_backtracking_slants_and_loops(points):
    from types import SimpleNamespace

    from ezdxf.math import Vec3

    from cader_mcp.native_multiple_repair import _trace_arm

    nodes = list(map(Vec3, points))
    edges = dict(enumerate(zip(nodes[:-1], nodes[1:], strict=True)))
    view = SimpleNamespace(lines=edges, wires=edges, tol=1e-6)
    with pytest.raises(ValueError):
        _trace_arm(view, edges, nodes[0], {nodes[-1]})


def test_three_nets_routed_terminal_and_tee(samples, tmp_path):
    source = samples / "routed-mixed.dxf"
    result = build(
        source, tmp_path, digest(source), network=source.with_suffix(".json"), repair_multiple=7
    )
    assert result["edits"] == 6 and result["sheets"][0]["network_passed"]
    proof = json.loads((tmp_path / "sheet-1/multiple-repair.json").read_bytes())
    assert proof["missed_pairs"] == 13
    traced = [r for r in proof["resolutions"] if "arm_handles" in r]
    assert [r["kind"] for r in traced] == ["junction", "terminal"]
    assert all(len(r["arm_handles"]) == 5 and r["arm_handles"][-1] == r["handle"] for r in traced)


@pytest.mark.parametrize("fault", ["backward", "break", "fork", "obstruction"])
def test_routed_terminal_blocks_entire_batch(samples, fault, tmp_path):
    from cader_mcp.native_multiple_repair import plan_multiple

    source = samples / "routed-mixed.dxf"
    params = json.loads(source.with_suffix(".json").read_bytes())
    del params["sha256"]
    doc = ezdxf.readfile(source)
    ms = doc.modelspace()
    (lead,) = [e for e in ms.query('LINE[layer=="WIRE"]') if e.dxf.start == (210, 77, 0)]
    if fault == "break":
        lead.dxf.end = (210, 97)
    elif fault == "fork":
        ms.add_line((222, 104), (228, 104), dxfattribs={"layer": "WIRE"})
    elif fault == "backward":
        lead.dxf.start = (210, 103)
    else:
        ms.add_line((206, 75), (214, 75), dxfattribs={"layer": "WIRE"})
    doc.saveas(tmp_path / "route.dxf")
    with pytest.raises(ValueError):
        plan_multiple(tmp_path / "route.dxf", params, max_gap=7)
