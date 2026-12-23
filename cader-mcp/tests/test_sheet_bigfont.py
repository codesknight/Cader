"""Synthetic SHX byte strings only. No installed CAD or external fonts."""

import struct

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("ezdxf")
module = pytest.importorskip("cader_mcp.sheet_bigfont")
BigFont = module.BigFont

ONE = int.from_bytes("一".encode("gbk"), "big")
TWO = int.from_bytes("二".encode("gbk"), "big")
STROKE = bytes([7, 1, 8, 10, 40, 1, 8, 80, 0, 7, 2, 0])
DOUBLE = bytes([7, 1, 8, 10, 40, 1, 9, 70, 0, 0, 0, 2, 8, -70 & 255, 30, 1, 8, 70, 0, 7, 2, 0])


def fixture(one=STROKE, two=DOUBLE, *, width=8):
    groups = [
        (0, b"demo\0" + bytes([100, 0, 2, 0])),
        (1, b"\0" + bytes([5, 2, 0])),
        (2, b"\0" + bytes([6, 2, 8, 100, 0, 0])),
        (ONE, b"x\0" + one),
        (TWO, b"\0" + two),
    ]
    header = module.MAGIC + struct.pack("<HHHHH", width, len(groups) + 1, 1, 0xB0, 0xF7)
    index = bytes(8)  # unused hash slot
    start = len(header) + (len(groups) + 1) * 8
    payload = b""
    for code, data in groups:
        index += struct.pack("<HHI", code, len(data), start + len(payload))
        payload += data
    return header + index + payload


def test_decode_render_and_no_substitution():
    font = BigFont(fixture())
    assert font.supports("一二")
    a = font.mask("一")
    b = font.mask("二")
    pair = font.mask("一二")
    assert pair.ndim == 2 and pair.dtype == np.uint8 and pair.max() == 255
    assert a.shape[0] < b.shape[0] and pair.shape[1] > a.shape[1] + b.shape[1]
    assert all(v.any() for v in (pair[0], pair[-1], pair[:, 0], pair[:, -1]))
    assert font.coverage()["han_rendered"] == 2
    pair.fill(0)
    assert font.mask("一二").any()
    for value in ("", "QF1", "一A", "回", "🍎", "一" * 65):
        assert not font.supports(value)
        assert font.mask(value) is None


@pytest.mark.parametrize(
    "data",
    [
        b"",
        module.MAGIC,
        fixture()[:-1],
        fixture(width=0),
        fixture(width=9),
        fixture().replace(b"1.0", b"1.2", 1),
    ],
)
def test_reject_incompatible_header_and_truncation(data):
    with pytest.raises(ValueError):
        BigFont(data)


@pytest.mark.parametrize("mode", ["duplicate", "overlap", "outside", "small", "range"])
def test_validate_index_bounds(mode):
    raw = bytearray(fixture())
    start = len(module.MAGIC) + 10 + 8
    if mode == "duplicate":
        struct.pack_into("<H", raw, start + 8, 0)
    elif mode == "overlap":
        raw[start + 12 : start + 16] = raw[start + 4 : start + 8]
    elif mode == "outside":
        struct.pack_into("<I", raw, start + 4, 0xFFFFFFFF)
    elif mode == "small":
        struct.pack_into("<I", raw, start + 4, 1)
    else:
        struct.pack_into("<H", raw, len(module.MAGIC) + 6, 256)
    with pytest.raises(ValueError):
        BigFont(bytes(raw))


@pytest.mark.parametrize(
    "program",
    [
        b"\x06\0",
        b"\x08\x7f",
        b"\x07\0\0",
        b"\x03\0\0",
        b"\x04\xff" * 90 + b"\0",
        b"\x0f" + STROKE,
        STROKE + b"\x20",
        b"\x07\xff\0",
        b"\x09\x01\x02\0",
        b"\x08" * 4098,
    ],
)
def test_broken_glyph_does_not_poison_others(program):
    font = BigFont(fixture(program))
    assert not font.supports("一")
    assert font.supports("二")


def test_recursive_reference_is_bounded():
    raw = fixture().replace(bytes([5, 2, 0]), bytes([7, 1, 0]), 1)
    assert BigFont(raw).mask("一") is None
