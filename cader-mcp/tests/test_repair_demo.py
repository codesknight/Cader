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
        "multiple-in-net",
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
        wire.dxf.end = (244, 205)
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
        elif reason == "multiple-in-net":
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
