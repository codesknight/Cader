"""Binary DWG transaction fixtures. No AutoCAD, model, proprietary drawings or API key."""

import json
import shutil
from pathlib import Path

import pytest

from cader_mcp import engineering
from cader_mcp import native_dwg as bridge
from cader_mcp import native_dwg_edit as direct

ezdxf = pytest.importorskip("ezdxf")


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bridge, "console_path", lambda: Path("console.exe"))
    root = Path(".cader/runs")
    root.mkdir(parents=True)
    original = Path("source.dwg")
    original.write_bytes(b"AC1032" + b"fixture" * 20)
    doc = ezdxf.new("R2018")
    model = doc.modelspace()
    block = doc.blocks.new("TERMINAL")
    block.add_circle((0, 0), 1)
    insert = model.add_blockref("TERMINAL", (5, 5))
    insert.add_attrib("CODE", "A01", (6, 7))
    line = model.add_line((0, 0), (5, 5))
    path = model.add_lwpolyline([(0, 0), (2, 1), (6, 3)], dxfattribs={"const_width": 0.75})
    text = model.add_text("PUMP", dxfattribs={"height": 3, "insert": (3, 7)})
    model.add_mtext("CONTROL")
    model.add_circle((4, 9), 1)
    dxf = Path("snapshot.dxf")
    doc.saveas(dxf)
    edits = [
        dict(handle=text.dxf.handle, expected="PUMP", text='(princ "Q7")'),
        dict(handle=line.dxf.handle, expected=[[0, 0], [5, 5]], endpoint={"end": [7, 6]}),
        dict(handle=path.dxf.handle, expected=[[0, 0], [6, 3]], endpoint={"start": [2, 0]}),
        dict(handle=insert.dxf.handle, expected=[5, 5], move=[2, 1]),
    ]
    patch = Path("edits.json")
    patch.write_text(json.dumps(dict(sha256=bridge.digest(original), edits=edits)))
    return root, original, dxf, patch


def fake(monkeypatch, snapshot, corrupt=None):
    calls = []

    def execute(console, work, staged, script):
        calls.append(work.name)
        assert staged.name == "source.dwg"
        if work.name == "dwg-save":
            assert "_.DXFOUT" not in script
            assert "_.SAVEAS" in str(script)
            assert "entmod" in str(script) and "DWGPREFIX" in str(script)
            assert "Q7" not in str(script)
            if corrupt in {"upgrade", "preserve"}:
                assert '"_2000"' in str(script)
            else:
                assert '"_2018"' in str(script)
                assert "Q7" in (work / "edits.dat").read_text(encoding="utf8")
            if corrupt == "source":
                staged.write_bytes(b"other")
            if corrupt == "unknown":
                raise TimeoutError("unconfirmed")
            (work / "result.dwg").write_bytes(staged.read_bytes() + b"revision")
            if corrupt == "upgrade":
                (work / "result.dwg").write_bytes(b"AC1032" + staged.read_bytes()[6:])
            (work / "created.txt").write_text("wrong.dwg" if corrupt == "target" else "result.dwg")
            return
        assert "_.DXFOUT" in script
        out = work / "database.dxf"
        if work.parent.name == "dwg-save":
            shutil.copyfile(work.parent.parent / "drawing.dxf", out)
            if corrupt in (
                "other",
                "text",
                "layer",
                "omitted",
                "renamed",
                "family",
                "case",
                "omitted_layer",
            ):
                doc = ezdxf.readfile(out)
                style = doc.styles.get("Standard")
                if corrupt in ("omitted", "omitted_layer", "family"):
                    style.dxf.font = ""
                if corrupt == "family":
                    style.set_extended_font_data("Other")
                if corrupt == "case":
                    style.dxf.font = "TEST.TTF"
                if corrupt == "renamed":
                    style.dxf.font = "other.ttf"
                if corrupt == "other":
                    doc.modelspace().query("CIRCLE").first.dxf.radius = 3
                if corrupt == "text":
                    doc.modelspace().query("TEXT").first.dxf.text = "WRONG"
                if corrupt in ("layer", "omitted_layer"):
                    doc.layers.get("0").dxf.color = 12
                doc.saveas(out)
        else:
            shutil.copyfile(snapshot, out)
        doc = bridge._database(out)
        handles = [f"{e.dxf.handle}:{e.dxftype()}" for e in doc.modelspace()]
        (work / "native.txt").write_text("\n".join(["source.dwg", *handles, "END", ""]))

    monkeypatch.setattr(bridge, "_command", execute)
    return calls


def build(folder, source, patch):
    folder.mkdir()
    return engineering.build(source, folder, bridge.digest(source), edits=patch, autocad=True)


@pytest.mark.parametrize(
    "change", ["omitted", "case", "renamed", "family", "omitted_layer", "missing_family"]
)
def test_reexport_bound_to_verified_style_and_scope(project, monkeypatch, change):
    root, source, dxf, edits = project
    doc = ezdxf.readfile(dxf)
    style = doc.styles.get("Standard")
    style.dxf.font = "test.ttf"
    if change != "missing_family":
        style.set_extended_font_data("Fixture")
    doc.saveas(dxf)
    fake(monkeypatch, dxf, "omitted" if change == "missing_family" else change)
    folder = root / "font"
    if change not in ("case", "omitted"):
        with pytest.raises(ValueError, match="font|mismatch"):
            build(folder, source, edits)
        assert not (folder / "sheet-1/dwg-save/rollback.json").exists()
        return
    build(folder, source, edits)
    save = folder / "sheet-1/dwg-save"
    receipt = json.loads((save / "receipt.json").read_bytes())
    assert receipt["revision"]["reexported_font_names"] == 1
    fake(monkeypatch, save / "dwg-read/database.dxf")
    build(root / "undo", save / "result.dwg", save / "rollback.json")
    restored = json.loads((root / "undo/sheet-1/dwg-save/receipt.json").read_bytes())
    assert restored["revision"]["after"] == receipt["revision"]["before"]


def test_reopen_and_undo_direct_edit_in_distinct_working_copies(project, monkeypatch):
    root, source, dxf, edits = project
    original = source.read_bytes()
    calls = fake(monkeypatch, dxf)
    result = build(root / "a", source, edits)
    assert calls == ["dwg-read", "dwg-save", "dwg-read"]
    folder = root / "a/sheet-1"
    dwg = folder / "dwg-save/result.dwg"
    inverse = folder / "dwg-save/rollback.json"
    edited = dwg.read_bytes()
    audit = json.loads((folder / "model.json").read_bytes())["verification"]
    journal = audit["dwg_revision"]
    assert journal["inverse_checked"] and not journal["rollback_verified"]
    assert journal["scoped_entities"] == 5 and journal["unchanged_entities"] == 3
    assert journal["rollback"]["sha256"] == bridge.digest(inverse)
    assert json.loads(inverse.read_bytes())["sha256"] == result["sheets"][0]["dwg_sha256"]
    assert json.loads((folder / "rollback.json").read_bytes())["sha256"] == bridge.digest(
        folder / "drawing.dxf"
    )
    calls = fake(monkeypatch, folder / "dwg-save/dwg-read/database.dxf")
    with pytest.raises(ValueError, match="edits must bind"):
        build(root / "b", source, inverse)
    assert not calls
    build(root / "c", dwg, inverse)
    restored = json.loads((root / "c/sheet-1/model.json").read_bytes())["verification"][
        "dwg_revision"
    ]
    assert restored["after"] == journal["before"] and restored["rollback_verified"]
    assert calls == ["dwg-read", "dwg-save", "dwg-read"]
    assert source.read_bytes() == original and dwg.read_bytes() == edited


@pytest.mark.parametrize("fault", ["source", "other", "text", "target", "layer", "unknown"])
def test_incomplete_or_changed_native_copy_is_never_promoted(project, monkeypatch, fault):
    root, source, dxf, edits = project
    calls = fake(monkeypatch, dxf, fault)
    old = bridge.digest(source)
    with pytest.raises((TimeoutError, ValueError)):
        build(root / "reject", source, edits)
    assert not (root / "reject/manifest.json").exists()
    assert not (root / "reject/sheet-1/dwg-save/receipt.json").exists()
    assert not (root / "reject/sheet-1/dwg-save/rollback.json").exists()
    assert calls.count("dwg-save") == 1 and old == bridge.digest(source)


def test_invalid_restore_is_rejected_before_any_write(project, monkeypatch):
    root, source, dxf, patch = project
    calls = fake(monkeypatch, dxf)
    plan = json.loads(patch.read_bytes())
    plan.update(restore="2" * 64)
    patch.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="restore mismatch"):
        build(root / "bad", source, patch)
    assert calls == ["dwg-read"]


def test_generated_layer_handle_is_distinguished_from_real_metadata(project):
    _, _, dxf, _ = project
    assert not direct._implicit_layer(dxf)
    doc = bridge._database(dxf)
    before = direct._seal(doc, set(), True)
    actual = direct._seal(doc, set())
    assert actual != before
    doc.layers.get("Defpoints").dxf.color = 45
    assert direct._seal(doc, set(), True) != before


def test_only_selected_justified_text_has_derived_first_point(project):
    _, _, dxf, _ = project
    doc = bridge._database(dxf)
    text = doc.modelspace().query("TEXT").first
    text.dxf.halign = 1
    text.dxf.align_point = (2, 6)
    baseline = direct._seal(doc, set())
    selected = direct._seal(doc, {text.dxf.handle})
    text.dxf.insert = (44, 55)
    assert direct._seal(doc, set()) != baseline
    assert direct._seal(doc, {text.dxf.handle}) == selected
    text.dxf.align_point = (2, 7)
    assert direct._seal(doc, {text.dxf.handle}) != selected


@pytest.mark.parametrize("coordinate", [float("nan"), float("inf"), 1e16])
def test_invalid_coordinate_rejected(coordinate):
    with pytest.raises(ValueError, match="native coordinate"):
        direct._number(coordinate)


@pytest.mark.parametrize("coordinate", [0.0, 1 / 3, -1 / 7, 1e-28, 1e14, -1e14, 1234.5678901234567])
def test_native_numeric_transport_exact(coordinate):
    hi, lo, power = map(int, direct._number(coordinate).splitlines())
    assert all(-(2**31) <= n < 2**31 for n in (hi, lo, power))
    assert (hi * 67108864.0 + lo) * (2.0**power) == coordinate


def test_real_or_synthesized_defpoints_comes_from_source_tags(tmp_path):
    path = tmp_path / "raw.dxf"
    path.write_bytes(b"  0\nLAYER\n  2\nOTHER\n  0\nBLOCK\n  2\nDefpoints\n")
    assert direct._implicit_layer(path)
    path.write_bytes(b"  0\nLAYER\n  2\nDEFpoints\n  0\nBLOCK\n")
    assert not direct._implicit_layer(path)


def test_binary_database_preserves_float_coordinates(project, tmp_path):
    _, _, dxf, _ = project
    doc = bridge._database(dxf)
    doc.modelspace().query("LINE").first.dxf.end = (1 / 7, 1 / 3, -1 / 9)
    target = tmp_path / "binary.dxf"
    doc.saveas(target, fmt="bin")
    assert bridge._export(tmp_path)[-1] == "_Binary"
    assert target.read_bytes().startswith(b"AutoCAD Binary DXF")
    assert not direct._implicit_layer(target)
    loaded = bridge._database(target)
    assert loaded.modelspace().query("LINE").first.dxf.end == (1 / 7, 1 / 3, -1 / 9)


def test_endpoint_payload_does_not_roundtrip_intermediate_vertices(project):
    _, _, dxf, _ = project
    doc = bridge._database(dxf)
    e = doc.modelspace().query("LWPOLYLINE").first
    count, commands = direct._commands(
        doc, [dict(handle=e.dxf.handle, expected=[], endpoint={"end": [6, 3]})]
    )
    lines = commands.splitlines()
    assert count == 1 and lines[2] == "tail" and len(lines) == 9


def test_no_chunked_mtext_or_control_characters_in_data(project):
    _, _, dxf, _ = project
    doc = bridge._database(dxf)
    e = doc.modelspace().query("MTEXT").first
    for old in ["\nOTHER", "测" * 84]:
        with pytest.raises(ValueError, match="native text"):
            direct._commands(doc, [dict(handle=e.dxf.handle, expected=old, text=e.dxf.text)])


@pytest.mark.parametrize("mode", ["preserve", "upgrade", "mixed"])
def test_legacy_version_only_for_endpoint_plans(project, monkeypatch, mode):
    root, original, dxf, patch = project
    original.write_bytes(b"AC1015" + original.read_bytes()[6:])
    data = json.loads(patch.read_text())
    data["sha256"] = bridge.digest(original)
    if mode != "mixed":
        data["edits"] = data["edits"][1:3]
    patch.write_text(json.dumps(data))
    fake(monkeypatch, dxf, mode)
    if mode == "upgrade":
        with pytest.raises(ValueError, match="changed DWG version"):
            build(root / mode, original, patch)
    else:
        build(root / mode, original, patch)
    assert bridge.digest(original) == data["sha256"]
