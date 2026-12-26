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
