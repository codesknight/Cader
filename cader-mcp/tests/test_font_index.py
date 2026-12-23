"""Index only synthetic, isolated bundles. All outline glyphs are deliberately empty."""

import io
import json
import sqlite3
import struct
from contextlib import closing
from zipfile import ZipFile

import pytest

from cader_mcp import font_index as idx
from cader_mcp.font_pack import Pack, kind, sha

pytest.importorskip("fontTools")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")


def _bigfont():
    # A known GBK key whose stroke payload is intentionally empty.
    header = b"AutoCAD-86 bigfont 1.0\r\n\x1a" + struct.pack("<HHHHH", 8, 2, 1, 0xB0, 0xF7)
    data = b"demo\0\x64\x00\x02\x00"
    start = len(header) + 16
    key = int.from_bytes("一".encode("gbk"), "big")
    records = struct.pack("<HHIHHI", 0, len(data), start, key, 2, start + len(data))
    return header + records + data + b"\0\0"


def _shapes(height):
    header = b"AutoCAD-86 shapes 1.0\r\n\x1a"
    metrics = b"demo\0" + bytes([height, 2, 0, 0])
    glyph = b"\0\x12\0"
    if not height:
        return header + struct.pack("<5H", 65, 65, 1, 65, len(glyph)) + glyph + b"EOF"
    records = struct.pack("<7H", 0, 65, 2, 0, len(metrics), 65, len(glyph))
    return header + records + metrics + glyph + b"EOF"


def _unifont():
    header = b"AutoCAD-86 unifont 1.0\r\n\x1a"
    metrics = b"demo\0" + bytes([10, 2, 0, 0, 0, 0])
    glyph = b"\0\x12\0"
    return (
        header
        + struct.pack("<3H", 2, 0, len(metrics))
        + metrics
        + struct.pack("<HH", ord("字"), len(glyph))
        + glyph
    )


def _outline(chars):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    font = FontBuilder(1000, isTTF=True)
    glyphs = [".notdef", "mark"]
    font.setupGlyphOrder(glyphs)
    font.setupCharacterMap({ord(c): "mark" for c in chars})
    font.setupGlyf({n: TTGlyphPen(None).glyph() for n in glyphs})
    font.setupHorizontalMetrics({n: (500, 0) for n in glyphs})
    font.setupHorizontalHeader(ascent=800, descent=-200)
    font.setupNameTable({"familyName": "Demo", "styleName": "Regular"})
    font.setupOS2()
    font.setupPost()
    font.setupMaxp()
    return font.font


def _collection():
    from fontTools.ttLib import TTCollection

    collection = TTCollection()
    collection.fonts = [_outline("AC"), _outline("BC")]
    stream = io.BytesIO()
    collection.save(stream)
    return stream.getvalue()


def _pack(path, *objects):
    data = _bigfont()
    rows = []
    with ZipFile(path, "x") as bundle:
        for i, raw in enumerate((data, *objects)):
            digest = sha(raw)
            rows.append(dict(path=f"library/{i}.shx", sha256=digest, kind=kind(raw), size=len(raw)))
            bundle.writestr("objects/" + digest, raw)
        metadata = dict(version=1, fallback=sha(data), files=rows)
        bundle.writestr("index.json", json.dumps(metadata))
    return Pack(path)


def test_shx_archive_and_malformed_object(tmp_path, monkeypatch):
    archive = b"opaque resource"
    bad = b"AutoCAD-86 shapes 1.0"
    oversized = b"ttcf" + struct.pack(">II", 0x00010000, idx.MAX_FACES + 1)
    with closing(
        _pack(tmp_path / "fonts.zip", _shapes(10), _shapes(0), _unifont(), bad, archive, oversized)
    ) as pack:
        touched = []
        read = pack.raw

        def tracked(digest):
            touched.append(digest)
            return read(digest)

        monkeypatch.setattr(pack, "raw", tracked)
        summary = idx.scan(pack)
        assert summary["objects"] == 7 and summary["indexed_objects"] == 3
        assert summary["status"] == dict(
            indexed=3, invalid_face=1, invalid_object=1, no_unicode=1, archive=1
        )
        assert not summary["verified_glyphs"]
        assert sha(archive) not in touched
        assert idx.search(pack, "A") == [sha(_shapes(10))]
        assert idx.search(pack, "字") == [sha(_unifont())]
        assert idx.search(pack, "一") == [pack.fallback]
        assert pack.mask(pack.fallback, "一") is None
        assert idx.search(pack, "b") == []


def test_collection_faces_must_not_pool_codepoints(tmp_path):
    ttc = _collection()
    stream = io.BytesIO()
    _outline("C𠮷").save(stream)
    ttf = stream.getvalue()
    with closing(_pack(tmp_path / "fonts.zip", ttc, ttf)) as pack:
        report = idx.scan(pack)
        assert report["by_kind"]["ttc"] == dict(indexed=2)
        assert idx.search(pack, "AB") == []
        assert idx.search_faces(pack, "BC") == [dict(digest=sha(ttc), kind="ttc", face=1)]
        assert idx.search_faces(pack, "A") == [dict(digest=sha(ttc), kind="ttc", face=0)]
        assert idx.search(pack, "𠮷") == [sha(ttf)]
        assert len(idx.search_faces(pack, "C")) == 3
        assert set(idx.search(pack, "C", 2)) == {sha(ttf), sha(ttc)}
        assert len(idx.search(pack, "C", 1)) == 1


def test_bad_face_does_not_suppress_sibling(tmp_path):
    ttc = bytearray(_collection())
    struct.pack_into(">I", ttc, 12, 0xFFFFFFFF)
    with closing(_pack(tmp_path / "fonts.zip", bytes(ttc))) as pack:
        report = idx.scan(pack)
        assert report["by_kind"]["ttc"] == dict(indexed=1, invalid_face=1)
        assert idx.search(pack, "A") == []
        assert idx.search_faces(pack, "B")[0]["face"] == 1


def test_reject_stale_index_and_preserve_existing_file(tmp_path):
    path = tmp_path / "demo #1.zip"
    index = path.with_suffix(".index.sqlite")
    with closing(_pack(path)) as pack:
        idx.scan(pack)
        assert idx.search(pack, "A") == []
    path.rename(tmp_path / "original.zip")
    with closing(_pack(path, _shapes(10))) as pack:
        with pytest.raises(ValueError, match="stale"):
            idx.search(pack, "A")
        idx.scan(pack)
        assert idx.search(pack, "A")
        index.write_bytes(b"unrelated")
        with pytest.raises((ValueError, sqlite3.DatabaseError)):
            idx.scan(pack)
        assert index.read_bytes() == b"unrelated"


@pytest.mark.parametrize(
    "text,limit",
    [("", 1), ("\n", 1), (" " * 2, 1), ("A" * 129, 1), ("A", 0), ("a", 257), ("A", True)],
)
def test_bounded_query(text, limit):
    with pytest.raises(ValueError):
        idx.search(None, text, limit)


@pytest.mark.parametrize(
    "groups", [[(0, 200000)], [(5, 7), (6, 8)], [(1, 0)], [(0x110000, 0x110000)]]
)
def test_limit_cmap_expansion(groups):
    with pytest.raises(ValueError):
        idx._check_groups(groups)
