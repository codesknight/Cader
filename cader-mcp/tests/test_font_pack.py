"""Local synthetic assets only. No installed CAD or user fonts required."""

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from cader_mcp import font_delivery, font_pack


@pytest.fixture
def archive(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    from cader_mcp.sheet_bigfont import BigFont

    monkeypatch.chdir(tmp_path)
    skill = Path("configs/skills/cad-fonts")
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("font role")
    root = tmp_path / "library"
    root.mkdir()
    prefix = b"AutoCAD-86 bigfont 1.0\r\n\x1a"
    for number in (1, 2):
        folder = root / str(number)
        folder.mkdir()
        (folder / "same.SHX").write_bytes(prefix + bytes([number]))
    (root / "extra.pfm").write_bytes(b"legacy")
    (root / "ignored.lsp").write_bytes(b"not a font")
    (root / "ignored.exe").write_bytes(b"not a font")
    fallback = tmp_path / "default.shx"
    fallback.write_bytes(prefix + b"\x01")
    monkeypatch.setattr(BigFont, "__init__", lambda self, raw, *, legacy=False: None)
    monkeypatch.setattr(BigFont, "supports", lambda self, s: True)
    monkeypatch.setattr(BigFont, "mask", lambda self, s: None if "坏" in s else b"ok")
    report = font_pack.build(root, fallback)
    assert report["unique"] == 3 and report["files"] == 4 and report["conflicts"] == 1
    pack = font_pack.Pack(font_pack.PACK)
    yield pack
    pack.close()


def test_named_selection_and_substitution(archive):
    versions = archive.matches(r"c:\whatever\SAME")
    assert len(versions) == 2
    assert archive.resolve("same", "电气", versions[1])["digest"] == versions[1]
    assert archive.resolve("same", "电气")["conflict_review"]
    assert not archive.resolve("same", "坏", versions[1])["digest"]
    assert archive.resolve("other.shx", "电")["substitute"]
    assert not archive.resolve("other.shx", "坏")["digest"]
    with pytest.raises(ValueError):
        archive.resolve("other", "电", versions[0])
    with zipfile.ZipFile(archive.path) as z:
        assert set(z.namelist()) == {
            "index.json",
            "SKILL.md",
            *("objects/" + x for x in archive.objects),
        }
        assert all(
            not r["path"].endswith((".lsp", ".exe"))
            for r in json.loads(z.read("index.json"))["files"]
        )


def test_check_corrupt_object_and_dwg_binding(archive, monkeypatch, tmp_path):
    from cader_mcp.sheet_live import drawing_script

    monkeypatch.setattr(font_delivery, "current", lambda: archive)
    folder = tmp_path / "work"
    folder.mkdir()
    rows = [dict(style="CADER_HZ", value="电气")]
    with pytest.raises(ValueError, match="binding"):
        font_delivery.native_style(folder, rows, {}, [])
    name = font_delivery.alias(archive.fallback)
    fonts = {name: archive.fallback}
    cmd = drawing_script({"TEXT": 1})
    checks = font_delivery.native_style(folder, rows, fonts, cmd)
    assert name in cmd[2] and "findfile" in "".join(checks)
    assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == archive.fallback
    (folder / "font-check.txt").write_text(str(folder / name))
    font_delivery.check_native(folder, fonts)
    (folder / name).write_bytes(b"changed")
    with pytest.raises(ValueError, match="companion"):
        font_delivery.bind(archive, rows, folder)
    with pytest.raises(ValueError, match="wrong native"):
        font_delivery.check_native(folder, fonts)
    with pytest.raises(ValueError, match="glyph"):
        font_delivery.bind(archive, [dict(style="CADER_HZ", value="坏")], folder)


def test_prepare_copy_keeps_text_and_reports_missing_glyph(archive, monkeypatch, tmp_path):
    ezdxf = pytest.importorskip("ezdxf")
    monkeypatch.setattr(font_delivery, "current", lambda: archive)
    doc = ezdxf.new("R2010")
    doc.styles.add("demo", font="nonexistent-latin.shx")
    doc.styles.add("other", font="absent.shx")
    doc.modelspace().add_text("电气QF1", dxfattribs={"style": "demo"})
    doc.modelspace().add_mtext("坏", dxfattribs={"style": "other"})
    path = tmp_path / "a.dxf"
    doc.saveas(path)
    prior = path.read_bytes()
    receipt = font_delivery.prepare(path)
    assert path.read_bytes() == prior and receipt["strings_preserved"]
    assert receipt["counts"]["bigfont_fallback"] == 1
    assert receipt["counts"]["unresolved"] == 1
    after = ezdxf.readfile(receipt["path"])
    assert after.styles.get("demo").dxf.bigfont in receipt["fonts"]
    assert after.styles.get("demo").dxf.font == "simplex.shx"
    assert after.modelspace()[0].dxf.text == "电气QF1"


def test_existing_declared_paths_are_not_followed():
    assert font_delivery.leaf(r"\\server\share\project.shx") == "project.shx"
    assert font_delivery.leaf("fonts/abc.shx") == "abc.shx"
    with pytest.raises(ValueError):
        font_delivery.leaf("font.shx:stream")


def test_reject_forged_manifest(tmp_path):
    path = tmp_path / "forged.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "index.json",
            json.dumps(dict(version=1, fallback="../escape", files=[dict(sha256="../escape")])),
        )
    with pytest.raises(ValueError):
        font_pack.Pack(path)


def test_refuse_missing_archive(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert font_pack.current() is None
    with pytest.raises(ValueError):
        font_delivery.prepare(tmp_path / "source.dxf")
