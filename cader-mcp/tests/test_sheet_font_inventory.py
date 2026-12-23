import pytest

from cader_mcp.sheet_font_inventory import candidates, compare, declaration_coverage, inventory


def test_inventory_filters_extensions_and_keeps_name_collisions(tmp_path):
    lib = tmp_path / "library"
    lib.mkdir()
    (lib / "meta.exe").write_bytes(b"ignore")
    (lib / "A.shx").write_bytes(b"AutoCAD-86 bigfont 1.0")
    (lib / "B.SHX").write_bytes(b"AutoCAD-86 bigfont 1.0")
    (lib / "C.ttf").write_bytes(b"test only")
    system = tmp_path / "system"
    system.mkdir()
    (system / "A.shx").write_bytes(b"other version")
    (system / "c.ttf").write_bytes(b"test only")
    rows = list(inventory(lib))
    report = compare(rows, list(inventory(system)))
    assert report["library"]["files"] == 3
    assert report["library"]["distinct"] == 2
    assert report["library"]["types"] == {"bigfont": 2, "ttf": 1}
    assert report["extra_distinct"] == 1
    assert report["overlaps"] == {"different_bytes": 1, "same_bytes": 1}


def test_declarations_are_not_per_text_and_not_name_substitutions():
    library = [dict(name="abc.shx"), dict(name="song.ttc")]
    system = [dict(name="def.shx")]
    groups = [["", r"C:\FONTS\abc.SHX", "ABC", "def", "song.ttf"], ["DEF.SHX", "ABC"]]
    report = declaration_coverage(groups, library, system)
    assert report["blank"] == 1 and report["sheets"] == 2
    assert report["declared"] == 5
    assert report["unresolved"] == 1
    assert report["extra"] == report["extra_sheets"] == 2
    assert report["resolved_sheets"] == 1


def test_shortlist_rejects_changed_or_outside_files(tmp_path):
    pytest.importorskip("cv2")
    root = tmp_path / "lib"
    root.mkdir()
    file = root / "fixture.shx"
    file.write_bytes(b"AutoCAD-86 shapes 1.0")
    rows = list(inventory(root))
    file.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="changed"):
        candidates(root, rows, [])
    (tmp_path / "other.shx").write_bytes(b"other")
    with pytest.raises(ValueError, match="outside"):
        candidates(root, [dict(rows[0], path="../other.shx")], [])


def test_sampling_is_order_independent_and_skips_installed_bytes(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    from cader_mcp import sheet_font_inventory as review

    for i in range(1, 5):
        (tmp_path / f"{i}.ttf").write_bytes(bytes([i]))
    (tmp_path / "ignored.shx").write_bytes(b"AutoCAD-86 bigfont 1.0")
    rows = list(inventory(tmp_path))
    installed = [row for row in rows if row["name"] == "1.ttf"]

    def fake(data, kind):
        assert kind == "ttf" and data[0] != 1
        return lambda text: np.full((10, 10), data[0], np.uint8)

    monkeypatch.setattr(review, "renderer", fake)
    first, fonts = candidates(tmp_path, rows, installed, limit=1)
    second, other = candidates(tmp_path, reversed(rows), installed, limit=1)
    assert first == second == {"sfnt": 1, "cjk": 1}
    assert [f("QF")[0, 0] for _, f in fonts] == [f("QF")[0, 0] for _, f in other]
