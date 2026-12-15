"""WMF validation and Windows GDI fixtures; never AutoCAD execution evidence."""

import hashlib
import os
import struct
from pathlib import Path

import pytest

from cader_mcp.native_entity_render import placeable_bounds, render


def wmf(drawing=True):
    def record(function, *words):
        return struct.pack("<IH", 3 + len(words), function) + struct.pack(
            "<" + "H" * len(words), *words
        )

    records = [record(0x020B, 0, 0), record(0x020C, 1000, 1000)]
    if drawing:
        records += [
            record(0x02FC, 0, 0, 0, 0),
            record(0x012D, 0),
            record(0x041B, 900, 900, 100, 100),
        ]
    records += [record(0)]
    body = b"".join(records)
    header = struct.pack("<HHHIHIH", 1, 9, 0x300, (18 + len(body)) // 2, 1, 7, 0)
    placeable = struct.pack("<IHhhhhHI", 0x9AC6CDD7, 0, 0, 0, 1000, 1000, 1440, 0)
    checksum = 0
    for word in struct.unpack("<10H", placeable):
        checksum ^= word
    return placeable + struct.pack("<H", checksum) + header + body


def request(tmp_path, data=None):
    source = tmp_path / "native.wmf"
    source.write_bytes(wmf() if data is None else data)
    return {
        "source_path": str(source),
        "output_path": str(tmp_path / "result.png"),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "min_long_edge": 512,
    }


@pytest.mark.parametrize("data", [b"", b"PNG-not-WMF", b"\0" * 40])
def test_wrong_file_never_reaches_native_decoder(data):
    with pytest.raises(ValueError, match="WMF_HEADER_INVALID"):
        placeable_bounds(data)


def test_changed_or_corrupt_wmf_refuses_output(tmp_path):
    r = request(tmp_path)
    r["source_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="WMF_CHANGED"):
        render(r)
    assert not Path(r["output_path"]).exists()
    raw = bytearray(wmf())
    raw[20] ^= 1
    with pytest.raises(ValueError, match="CHECKSUM_INVALID"):
        placeable_bounds(raw)


def test_existing_output_and_outside_directory_never_overwrite(tmp_path):
    r = request(tmp_path)
    Path(r["output_path"]).write_bytes(b"protected")
    with pytest.raises(ValueError, match="REQUEST_INVALID"):
        render(r)
    assert Path(r["output_path"]).read_bytes() == b"protected"
    r["output_path"] = str(tmp_path.parent / "outside.png")
    with pytest.raises(ValueError, match="REQUEST_INVALID"):
        render(r)


@pytest.mark.skipif(os.name != "nt", reason="Actual Windows GDI WMF decoder, not emulated")
def test_windows_native_vector_rasterization_and_strict_negative_empty_evidence(tmp_path):
    r = request(tmp_path)
    before = Path(r["source_path"]).read_bytes()
    result = render(r)
    assert max(result["width"], result["height"]) >= 512
    assert result["source_sha256"] == hashlib.sha256(before).hexdigest()
    assert Path(r["source_path"]).read_bytes() == before
    assert result["foreground_bounds"] is not None and not result["quality_accepted"]
    assert result["cad_verified_by_renderer"] is False
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    r = request(empty_dir, wmf(False))
    negative = render(r)
    assert negative["negative_only"] is True
    assert negative["negative_reason"] == "no-native-wmf-paint-records"
    assert negative["foreground_bounds"] is None
    assert negative["quality_accepted"] is False
    assert negative["cad_verified_by_renderer"] is False
    assert Path(r["output_path"]).exists()


def test_no_paint_classifier_rejects_geometry_unknown_records_and_truncation():
    from cader_mcp.native_entity_render import has_no_paint_records

    assert has_no_paint_records(wmf(False))
    assert not has_no_paint_records(wmf(True))
    assert not has_no_paint_records(wmf(False)[:-1])
    escape = bytearray(wmf(False))
    struct.pack_into("<H", escape, 44, 0x0626)
    assert not has_no_paint_records(bytes(escape))
