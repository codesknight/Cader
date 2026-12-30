"""Private working copies, native identity and reopen invariants. No AutoCAD process."""

import json
import shutil
from pathlib import Path

import pytest

from cader_mcp import native_dwg as bridge

ezdxf = pytest.importorskip("ezdxf")


@pytest.mark.parametrize("initial,reopened", [(-30, 330), (417, 57), (0, 360), (180, -180)])
def test_only_insert_rotation_is_periodic(tmp_path, initial, reopened):
    src = tmp_path / "turn.dxf"
    drawing = ezdxf.new("R2018")
    drawing.blocks.new("PIN").add_line((0, 0), (3, 0))
    ref = drawing.modelspace().add_blockref("PIN", (2, 3), dxfattribs={"rotation": initial})
    drawing.saveas(src)
    before = ezdxf.readfile(src)
    after = ezdxf.readfile(src)
    other = after.entitydb[ref.dxf.handle]
    other.dxf.rotation = reopened
    bridge._verify(before, after)
    other.dxf.rotation = reopened + 0.01
    with pytest.raises(ValueError, match="changed rotation"):
        bridge._verify(before, after)
    other.dxf.rotation = reopened
    other.dxf.insert = (362, 3, 0)
    with pytest.raises(ValueError, match="changed insert"):
        bridge._verify(before, after)


@pytest.mark.parametrize("kind", ["SOLID", "TRACE", "3DFACE"])
@pytest.mark.parametrize("space", ["model", "paper", "block"])
@pytest.mark.parametrize("triangle", [False, True])
def test_face_slots_are_preserved_in_reopened_layouts(tmp_path, kind, space, triangle):
    src = tmp_path / "faces.dxf"
    doc = ezdxf.new("R2018")
    block = doc.blocks.new("FACE")
    doc.modelspace().add_blockref("FACE", (1, 1))
    target = {"model": doc.modelspace(), "paper": doc.layouts.get("Layout1"), "block": block}[space]
    points = [(1, 1, 2), (5, 1, 2), (1, 4, 2)]
    if not triangle:
        points.append((5, 4, 2))
    entity = getattr(target, "add_" + kind.lower())(points)
    doc.saveas(src)
    before, after = (ezdxf.readfile(src) for _ in range(2))
    twin = after.entitydb[entity.dxf.handle]
    assert (twin.dxf.vtx2 == twin.dxf.vtx3) is triangle
    bridge._verify(before, after)
    for field in ("vtx0", "vtx1", "vtx2", "vtx3"):
        point = twin.dxf.get(field)
        for axis in range(3):
            changed = list(point)
            changed[axis] += 0.125
            setattr(twin.dxf, field, changed)
            with pytest.raises(ValueError, match=f"changed {field}"):
                bridge._verify(before, after)
        setattr(twin.dxf, field, point)
    field = "invisible_edges" if kind == "3DFACE" else "thickness"
    setattr(twin.dxf, field, 1)
    with pytest.raises(ValueError, match=f"changed {field}"):
        bridge._verify(before, after)
    setattr(twin.dxf, field, 0)
    bridge._verify(before, after)


@pytest.mark.parametrize("kind", ["SOLID", "TRACE", "3DFACE"])
def test_face_identity_is_ordered_and_follows_existing_tolerance(kind):
    doc = ezdxf.new("R2018")
    face = getattr(doc.modelspace(), "add_" + kind.lower())(
        [(1, 2, 0), (3, 2, 0), (1, 4, 0), (3, 4, 0)]
    )
    original = bridge._fields(face)
    face.dxf.vtx3 = (3, 4, 1e-8)
    assert bridge._equal(original["vtx3"], bridge._fields(face)["vtx3"])
    face.dxf.vtx3, face.dxf.vtx2 = original["vtx2"], original["vtx3"]
    assert not bridge._equal(original["vtx3"], bridge._fields(face)["vtx3"])
    face.dxf.vtx2 = (float("inf"), 4, 0)
    with pytest.raises(ValueError, match="invalid face vertex"):
        bridge._fields(face)


@pytest.mark.parametrize("kind", ["SOLID", "TRACE", "3DFACE"])
@pytest.mark.parametrize("field", ["vtx0", "vtx1", "vtx2", "vtx3"])
def test_missing_persisted_face_vertex_cannot_match_origin(kind, field):
    doc = ezdxf.new("R2018")
    entity = getattr(doc.modelspace(), "add_" + kind.lower())(
        [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)]
    )
    entity.dxf.discard(field)
    with pytest.raises(ValueError, match="invalid face vertex"):
        bridge._fields(entity)


@pytest.mark.parametrize("kind", ["SOLID", "TRACE"])
def test_nonfinite_face_thickness_rejected(kind):
    doc = ezdxf.new("R2018")
    face = getattr(doc.modelspace(), "add_" + kind.lower())(
        [(1, 1, 0), (2, 1, 0), (1, 2, 0), (2, 2, 0)]
    )
    face.dxf.thickness = float("inf")
    with pytest.raises(ValueError, match="invalid face thickness"):
        bridge._fields(face)


@pytest.mark.parametrize("changed", [False, True])
def test_face_verification_precedes_save_receipt(workspace, monkeypatch, changed):
    _, parent, src = workspace
    doc = ezdxf.readfile(src)
    face = doc.blocks.get("test-block").add_solid([(1, 1, 0), (5, 1, 0), (1, 2, 0), (5, 2, 0)])
    doc.saveas(src)
    original = bridge.digest(src)
    if changed:
        face.dxf.vtx3 = (5, 2.125, 0)
    returned = parent / "reexport.dxf"
    doc.saveas(returned)
    monkeypatch.setattr(bridge, "_command", command(returned))
    work = parent / "dwg-save"
    if changed:
        with pytest.raises(ValueError, match="changed vtx3"):
            bridge.save_copy(src, parent)
        assert (work / "dispatch.json").is_file()
        assert (work / "result.dwg").is_file()
        assert not (work / "receipt.json").exists()
        with pytest.raises(FileExistsError):
            bridge.save_copy(src, parent)
    else:
        assert bridge.save_copy(src, parent).resolve() == (work / "result.dwg").resolve()
        assert json.loads((work / "receipt.json").read_bytes())["reopened"]
    assert bridge.digest(src) == original


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bridge, "console_path", lambda: Path("fake.exe"))
    parent = Path(".cader/runs/local")
    parent.mkdir(parents=True)
    origin = Path("input.dwg")
    origin.write_bytes(b"AC1032" + b" " * 200)
    doc = ezdxf.new("R2018")
    doc.layers.new("LABELS")
    model = doc.modelspace()
    model.add_line((1, 2, 3), (4, 5, 6))
    model.add_text("TEST", dxfattribs={"layer": "LABELS"})
    piece = doc.blocks.new("test-block")
    piece.add_attdef("R", (4, 0))
    piece.add_circle((0, 0), 3)
    ref = model.add_blockref("test-block", (30, 31))
    ref.add_attrib("R", "AB")
    doc.layouts.get("Layout1").add_mtext("接线")
    dxf = parent / "edited.dxf"
    doc.saveas(dxf)
    return origin, parent, dxf


def command(dxf):
    def mock(console, folder, staged, lines):
        assert staged.is_relative_to(folder)
        assert (folder / "dispatch.json").exists()
        assert all(line.count("(") == line.count(")") for line in lines)
        assert "接线" not in str(lines)
        if staged.suffix == ".dwg":
            assert "_.DXFOUT" in lines
            shutil.copyfile(dxf, folder / "database.dxf")
            m = bridge._database(dxf)
            rows = [
                f"{e.dxf.handle}:{e.dxftype()}"
                for layout in m.layouts
                for e in layout
                if e.dxftype() in bridge.CORE
            ]
            (folder / "native.txt").write_text("\n".join(["source.dwg", *rows, "END", ""]))
        else:
            assert "_.SAVEAS" in str(lines)
            (folder / "result.dwg").write_bytes(b"AC1032" + b" " * 200)
            (folder / "created.txt").write_text("result.dwg\n")

    return mock


def test_private_snapshot_and_reopen(workspace, monkeypatch):
    origin, parent, dxf = workspace
    monkeypatch.setattr(bridge, "_command", command(dxf))
    prior = bridge.digest(origin)
    target = bridge.extract(origin, parent)
    data = json.loads((target.parent / "receipt.json").read_bytes())
    assert data["source"] == prior == bridge.digest(origin)
    assert data["native_top_level"] == {"LINE": 1, "TEXT": 1, "INSERT": 1, "MTEXT": 1}
    assert data["database"]["types"]["MTEXT"] == 1
    assert data["database"]["labels"] == 4
    assert data["database"]["layouts"] == 2
    assert data["dxf"] == bridge.digest(target)
    with pytest.raises(FileExistsError):
        bridge.extract(origin, parent)
    saved = bridge.save_copy(dxf, parent)
    checked = json.loads((saved.parent / "receipt.json").read_bytes())
    assert saved != origin and checked["reopened"] and checked["labels"] == 4
    assert checked["source"] == bridge.digest(dxf)
    assert checked["dwg"] == bridge.digest(saved)


@pytest.mark.parametrize(
    "item", ["TEXT", "ATTRIB", "LINE", "MTEXT", "INSERT", "CIRCLE", "STYLE", "WIDTH"]
)
def test_reopened_change_detected(workspace, item):
    path = workspace[2]
    old = bridge._database(path)
    new = bridge._database(path)
    if item == "STYLE":
        new.styles.get("Standard").dxf.font = "fake.shx"
    elif item == "WIDTH":
        new.modelspace().query("TEXT").first.dxf.width = 0.5
    else:
        e = next(t for t in bridge._rows(new) if t.dxftype() == item)
        if item in bridge.LABELS:
            e.dxf.text = "Different"
        elif item == "LINE":
            e.dxf.end = (4, 5, 7)
        elif item == "CIRCLE":
            e.dxf.radius += 1
        else:
            e.dxf.rotation = 45
    with pytest.raises(ValueError):
        bridge._verify(old, new)


def test_only_explicitly_identified_ttf_may_omit_filename(workspace):
    before, after = (bridge._database(workspace[2]) for _ in range(2))
    a, b = (d.styles.get("Standard") for d in (before, after))
    a.dxf.font = "example.ttf"
    b.dxf.font = ""
    with pytest.raises(ValueError, match="font"):
        bridge._verify(before, after)
    for style in (a, b):
        style.set_extended_font_data("Example", italic=True)
    assert bridge._verify(before, after)["omitted_ttf_files"] == 1
    b.dxf.font = "another.ttf"
    with pytest.raises(ValueError, match="font"):
        bridge._verify(before, after)
    b.dxf.font = ""
    b.set_extended_font_data("Example", italic=False)
    with pytest.raises(ValueError, match="font"):
        bridge._verify(before, after)
    b.set_extended_font_data("Example", italic=True)
    a.dxf.font = "example.shx"
    with pytest.raises(ValueError, match="font"):
        bridge._verify(before, after)


@pytest.mark.parametrize(
    "mode", ["wrong", "missing", "short", "paper", "repeat", "trailing", "mutate"]
)
def test_invalid_survey_or_mutation(workspace, monkeypatch, mode):
    origin, parent, dxf = workspace

    def wrong(console, folder, staged, lines):
        command(dxf)(console, folder, staged, lines)
        p = folder / "native.txt"
        rows = p.read_text().splitlines()
        if mode == "wrong":
            rows[0] = "other.dwg"
        elif mode == "missing":
            rows.pop()
        elif mode == "short":
            rows.pop(1)
        elif mode == "paper":
            rows.remove(next(row for row in rows if row.endswith(":MTEXT")))
        elif mode == "repeat":
            rows.insert(1, rows[1])
        elif mode == "trailing":
            rows.append("extra")
        else:
            staged.write_bytes(b"changed")
        p.write_text("\n".join(rows))

    monkeypatch.setattr(bridge, "_command", wrong)
    with pytest.raises(ValueError):
        bridge.extract(origin, parent)
    assert not (parent / "dwg-read/receipt.json").exists()


@pytest.mark.parametrize(
    "path,flags",
    [(r"\\example.invalid\share", 0), ("https://example.invalid", 0), ("x.dwg", 4), ("x.dwg", 8)],
)
def test_dependency_rejected_before_saving(workspace, monkeypatch, path, flags):
    _, parent, dxf = workspace
    doc = bridge._database(dxf)
    b = doc.blocks.get("test-block").block
    b.dxf.xref_path = path
    b.dxf.flags = flags
    doc.saveas(dxf)
    monkeypatch.setattr(bridge, "_command", lambda *_: pytest.fail("unexpected dispatch"))
    with pytest.raises(ValueError, match="external"):
        bridge.save_copy(dxf, parent)


def test_invalid_paths_and_untrusted_dxf(workspace):
    origin, parent, dxf = workspace
    with pytest.raises(ValueError):
        bridge._local(Path("//example.invalid/data"))
    with pytest.raises(ValueError):
        bridge.extract(origin, Path("."))
    with pytest.raises(ValueError):
        bridge.extract(origin, parent / "..")
    with pytest.raises(ValueError):
        bridge.save_copy(shutil.copyfile(dxf, Path("other.dxf")), parent)
    origin.write_bytes(b"bad" * 100)
    with pytest.raises(ValueError, match="version"):
        bridge.extract(origin, parent)


def test_remote_style_rejected(workspace):
    _, parent, dxf = workspace
    doc = bridge._database(dxf)
    doc.styles.get("Standard").dxf.bigfont = r"\\example.invalid\remote.shx"
    doc.saveas(dxf)
    with pytest.raises(ValueError, match="external"):
        bridge.save_copy(dxf, parent)


def test_nonzero_dispatch_frozen(workspace, monkeypatch):
    origin, parent, _ = workspace

    def error(*_):
        raise OSError("incomplete")

    monkeypatch.setattr(bridge, "_command", error)
    with pytest.raises(OSError):
        bridge.extract(origin, parent)
    assert (parent / "dwg-read/dispatch.json").exists()
    with pytest.raises(FileExistsError):
        bridge.extract(origin, parent)


def test_restrict_process_environment(workspace, monkeypatch):
    origin, parent, _ = workspace
    monkeypatch.setenv("EXAMPLE_API_KEY", "dummy")

    def fake(args, **kwargs):
        assert "EXAMPLE_API_KEY" not in kwargs["env"]
        assert kwargs["check"] and kwargs["cwd"] == parent
        assert args[2] == str(origin)
        assert not kwargs.get("shell")

    monkeypatch.setattr(bridge.subprocess, "run", fake)
    bridge._command(Path("fake"), parent, origin, bridge._export(parent))


@pytest.mark.parametrize(
    "bounds",
    [
        "",
        None,
        "0,0,1",
        "1,2,1,5",
        "0,1,1,0",
        "0,0,NaN,2",
        "0,0,1000000001,2",
        "0,0,1,2\n",
        "0,0,1,0.0000001",
        '0,0,1,1")',
        "0,0,1,1e4",
    ],
)
def test_invalid_windows_stop_before_dispatch(bounds):
    from cader_mcp.native_proof import commands

    with pytest.raises(ValueError):
        commands(bounds)


def test_proof_window_binds_snapshot_and_runs_on_separate_copy(workspace, monkeypatch):
    from PIL import Image

    from cader_mcp.engineering import build

    pytest.importorskip("pypdfium2")
    origin, parent, dxf = workspace
    calls = []
    sha = bridge.digest(origin)

    def plot(console, folder, staged, lines):
        calls.append(folder.name)
        if folder.name == "dwg-read":
            assert "PLOT" not in str(lines)
            return command(dxf)(console, folder, staged, lines)
        assert (parent / "dwg-read/receipt.json").is_file()
        assert (parent / "sheet-1/model.json").is_file()
        assert staged == folder / "source.dwg" and bridge.digest(staged) == sha
        assert '"-2.500000,0.000000" "417.500000,297.000000"' in lines[-1]
        assert '"_Landscape"' in lines[-1] and "proof.pdf" in lines[-1]
        assert "SAVE" not in str(lines)
        Image.new("RGB", (1191, 842), "gray").save(folder / "proof.pdf", resolution=72)

    monkeypatch.setattr(bridge, "_command", plot)
    out = build(origin, parent, sha, autocad=True, proof_window="-2.5,0,417.5,297")
    assert calls == ["dwg-read", "dwg-proof"]
    assert out["plot"] == {
        "window": [-2.5, 0, 417.5, 297],
        "paper_mm": [420, 297],
        "source_sha256": sha,
        "sha256": bridge.digest(parent / "dwg-proof/proof.pdf"),
        "file": "dwg-proof/proof.pdf",
        "review_only": True,
        "monochrome": False,
    }
    assert not out["engineering_verified"] and not out["edits"]
    assert sha == bridge.digest(origin)


@pytest.mark.parametrize("option", ["save_dwg", "edits", "repair_terminal", "repair_branch"])
def test_cannot_combine_plot_with_edits(workspace, monkeypatch, option):
    from cader_mcp.engineering import build

    origin, parent, dxf = workspace
    monkeypatch.setattr(bridge, "_command", lambda *_: pytest.fail("unexpected CAD"))
    with pytest.raises(ValueError, match="unedited"):
        build(
            origin,
            parent,
            bridge.digest(origin),
            autocad=True,
            proof_window="0,0,1,1",
            **{option: True},
        )
    with pytest.raises(ValueError, match="unedited"):
        build(dxf, parent, bridge.digest(dxf), proof_window="0,0,1,1")


def test_unbound_or_changed_snapshot_stops_plot(workspace, monkeypatch):
    from cader_mcp.native_proof import plot_snapshot

    origin, parent, _ = workspace
    monkeypatch.setattr(bridge, "_command", lambda *_: pytest.fail("unexpected CAD"))
    with pytest.raises(ValueError, match="unbound"):
        plot_snapshot(origin, parent, "0" * 64, "0,0,420,297")
    assert not (parent / "dwg-proof/dispatch.json").exists()


def test_monochrome_needs_ctb_and_window(workspace, monkeypatch):
    from cader_mcp.engineering import build

    origin, parent, dxf = workspace
    doc = ezdxf.readfile(dxf)
    doc.header["$PSTYLEMODE"] = 0
    doc.saveas(dxf)
    monkeypatch.setattr(bridge, "_command", command(dxf))
    kwargs = dict(autocad=True, proof_monochrome=True)
    with pytest.raises(ValueError, match="window"):
        build(origin, parent, bridge.digest(origin), **kwargs)
    with pytest.raises(ValueError, match="CTB"):
        build(origin, parent, bridge.digest(origin), proof_window="0,0,420,297", **kwargs)
    assert not (parent / "dwg-proof").exists()


def test_monochrome_rejects_color_pdf(tmp_path):
    from PIL import Image

    from cader_mcp.native_proof import check_plot, commands

    pytest.importorskip("pypdfium2")
    path = tmp_path / "proof.pdf"
    bounds = "0,0,420,297"
    assert '"monochrome.ctb" "_Yes"' in commands(bounds, True)[-1]
    assert '"_No" "." "_Yes"' in commands(bounds)[-1]
    Image.new("RGB", (1191, 842), "cyan").save(path, resolution=72)
    assert not check_plot(path, bounds, "a" * 64)["monochrome"]
    with pytest.raises(ValueError, match="color"):
        check_plot(path, bounds, "a" * 64, True)


def test_failed_network_prevents_plot(workspace, monkeypatch):
    from cader_mcp.engineering import build

    origin, parent, dxf = workspace
    monkeypatch.setattr(bridge, "_command", command(dxf))
    bad = parent / "net.json"
    bad.write_text("{}")
    with pytest.raises(ValueError):
        build(
            origin, parent, bridge.digest(origin), autocad=True, network=bad, proof_window="0,0,1,1"
        )
    assert (parent / "dwg-read/receipt.json").is_file()
    assert not (parent / "dwg-proof").exists()


@pytest.mark.parametrize("failure", ["blank", "size", "pages"])
def test_invalid_plot_evidence_rejected(tmp_path, failure):
    from PIL import Image

    from cader_mcp.native_proof import check_plot, commands

    pytest.importorskip("pypdfium2")
    paper = tmp_path / "proof.pdf"
    bounds = "0,0,297,420"
    assert '"_Portrait"' in commands(bounds)[-1]
    size = (842, 1191) if failure != "size" else (1191, 842)
    page = Image.new("RGB", size, "white" if failure == "blank" else "gray")
    page.save(
        paper, resolution=72, save_all=True, append_images=[page] if failure == "pages" else []
    )
    with pytest.raises(
        ValueError, match={"blank": "blank", "size": "dimensions", "pages": "one plot"}[failure]
    ):
        check_plot(paper, bounds, "f" * 64)
