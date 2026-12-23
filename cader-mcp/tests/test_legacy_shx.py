"""Synthetic SHX stroke, layout and pack tests. No installed fonts required."""

import json
import sqlite3
import struct
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from zipfile import ZipFile

import pytest

from cader_mcp.font_index import scan, search
from cader_mcp.font_pack import Pack, kind, sha

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
reader = pytest.importorskip("cader_mcp.sheet_bigfont")
audit = pytest.importorskip("cader_mcp.font_legacy_audit")
ONE = int.from_bytes("一".encode("gbk"), "big")


def _glyph(n=1, height=100):
    program = [0]
    for line in range(n):
        program.extend([5, 2, 8, 1, 1 + (line + 1) * height // 4, 1, 8, height - 2, 0, 6])
    return bytes([*program, 2, 8, height, 0, 0])


def _big(rows=None, *, stride=8, metrics=(100, 0, 2, 100, 0), interval=(0xA1, 0xFE)):
    if rows is None:
        rows = {ONE: _glyph()}
    records = {0: b"synthetic\0" + bytes(metrics), **rows}
    header = reader.MAGIC + struct.pack("<5H", stride, len(records), 1, *interval)
    offset = len(header) + len(records) * 8
    index = bytearray()
    payload = bytearray()
    for code, entry in records.items():
        index.extend(struct.pack("<HHI", code, len(entry), offset + len(payload) if entry else 0))
        payload.extend(entry)
    return header + index + payload


def _shapes(height=14):
    header = b"AutoCAD-86 shapes 1.0\r\n\x1a"
    metrics = b"test\0" + bytes([height, 0, 0, 0])
    glyph = _glyph(height=height)
    entries = struct.pack("<7H", 0, 65, 2, 0, len(metrics), 65, len(glyph))
    return header + entries + metrics + glyph + b"EOF"


def _pack(path):
    fallback = _big(metrics=(100, 0, 2, 0))
    objects = [fallback, _big(stride=0), _shapes()]
    rows = []
    with ZipFile(path, "x") as stream:
        for i, raw in enumerate(objects):
            digest = sha(raw)
            rows.append(dict(path=f"{i}.shx", size=len(raw), kind=kind(raw), sha256=digest))
            stream.writestr("objects/" + digest, raw)
        stream.writestr(
            "index.json", json.dumps(dict(version=1, files=rows, fallback=sha(fallback)))
        )
    return Pack(path)


@pytest.mark.parametrize(
    "raw",
    [
        _big(stride=0),
        _big(metrics=(100, 0, 100, 2, 0)),
        _big().replace(b"1.0", b"1.2", 1),
        _big({ONE: _glyph(), ONE + 1: b""}),
        _big(stride=0) + b"aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa00.01.02.03\0",
    ],
)
def test_legacy_layout_requires_explicit_opt_in(raw):
    with pytest.raises(ValueError):
        reader.BigFont(raw)
    font = reader.BigFont(raw, legacy=True)
    assert font.supports("一")
    assert not font.supports("二")
    assert set(font.characters()) == {"一"}


@pytest.mark.parametrize(
    "raw",
    [
        _big(stride=0) + b"x" * 48,
        _big(stride=0)[:-1],
        _big(stride=0, metrics=(100, 0, 2, 0)),
        _big(stride=1),
        _big(metrics=(100, 0, 4, 4, 0)),
        _big(metrics=(0, 10, 2, 0)),
        _big().replace(b"1.0", b"1.3", 1),
        _big(interval=(0xB0, 0x100)),
    ],
)
def test_bad_layout_still_rejected(raw):
    with pytest.raises(ValueError):
        reader.BigFont(raw, legacy=True)


def test_explicit_codepage_is_not_inferred_from_valid_bytes():
    raw = _big({0xA440: _glyph()})
    assert not reader.BigFont(raw, legacy=True).supports("一")
    alternate = reader.BigFont(raw, legacy=True, encoding="big5")
    assert alternate.supports("一")
    assert set(alternate.characters()) == {"一"}
    with pytest.raises(ValueError):
        reader.BigFont(raw, legacy=True, encoding="utf8")


@pytest.mark.parametrize("layout", ["gb2312", "big5"])
def test_packed_table_requires_layout_and_stroke_evidence(layout):
    if layout == "gb2312":
        interval = (7, 35)
        rows = {((7 + i // 235) << 8) + i % 235 + 1: b"\0\0" for i in range(6768)}

        def encode(ch):
            a, b = ch.encode("gb2312")
            i = (a - 0xB0) * 94 + b - 0xA1
            return ((7 + i // 235) << 8) + i % 235 + 1
    else:
        interval = (33, 128)
        rows = {hi * 256 + lo: b"\0\0" for hi in range(0x21, 0x47) for lo in range(0x40, 0xFF)}

        def encode(ch):
            return int.from_bytes(ch.encode("big5"), "big") - 0x8000

    for n, ch in enumerate("一二三", 1):
        rows[encode(ch)] = _glyph(n)
    font = reader.BigFont(_big(rows, interval=interval), legacy=True)
    assert font.encoding == layout
    assert font.supports("一二三")
    assert font.coverage()["han_rendered"] == 3
    if layout == "big5":
        assert not any(0xB4 <= ch.encode("big5")[1] <= 0xD2 for ch in font.characters())
    rows[encode("三")] = _glyph()
    rejected = reader.BigFont(_big(rows, interval=interval), legacy=True)
    assert not rejected.supports("一")
    assert not list(rejected.characters())


def test_legacy_shapes_header_metrics_and_limits():
    raw = _shapes()
    for suffix in (b"", b"\x1a" * 64):
        font = reader.LegacyShapes(raw + suffix)
        assert font.supports("A")
        assert not font.supports("AA缺")
        assert not font.supports("A" * 65)
    for data in (
        raw + b"other",
        raw[:-3],
        raw + b"\x1a" * 128,
        raw[:36] + b"\xff\xff" + raw[38:],
        raw.replace(b"1.0", b"1.3", 1),
    ):
        with pytest.raises(ValueError):
            reader.LegacyShapes(data)


def test_concurrent_pack_mask_and_read_only_audit(tmp_path):
    with closing(_pack(tmp_path / "fonts.zip")) as pack:
        scan(pack)
        cases = [(sha(_shapes()), "A"), (sha(_big(stride=0)), "一")]
        for digest, text in cases:
            assert digest in search(pack, text)
            assert pack.mask(digest, text) is not None

        def render(item):
            return pack.mask(*item)

        refs = [render(item) for item in cases]
        with ThreadPoolExecutor(max_workers=8) as pool:
            for i, result in enumerate(pool.map(render, cases * 32)):
                assert np.array_equal(result, refs[i % 2])
                result.fill(0)
        assert all(np.array_equal(render(item), ref) for item, ref in zip(cases, refs, strict=True))
        active = pack.path.with_suffix(".index.sqlite")
        baseline = tmp_path / "old.sqlite"
        before = active.read_bytes()
        baseline.write_bytes(before)
        with closing(sqlite3.connect(baseline)) as db:
            db.execute(
                "UPDATE faces SET status='invalid_face',ranges=X'' WHERE digest<>?",
                (pack.fallback,),
            )
            db.commit()
        report = audit.compare(pack, baseline)
        assert report["counts"] == dict(
            entries=3, prior_indexed=1, prior_changed=0, parallel_checks=8, parallel_differences=0
        )
        # These two fonts cover A and 一 only. Neither can draw the fixed audit probes.
        assert report["by_kind"] == {
            "shapes": {"added": 1, "rendered": 0},
            "bigfont": {"added": 1, "rendered": 0},
        }
        assert report["missed"] == {"shapes": {"no_key": 1}, "bigfont": {"no_key": 1}}
        assert active.read_bytes() == before
