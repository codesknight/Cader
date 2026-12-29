"""Additional TEXT displacement check using a separately pinned, local TXT SHX.

Only the known AC1032 exports, Standard/txt and an independently supplied
trusted font file apply. The end correction is empirical. This can detect
a common displacement error in two panels even when they agree with each
other. It cannot identify the font the host selected, verify ink bounds,
or certify that either drawing is correct. No file or font search here.
"""

from hashlib import sha256
from struct import unpack_from

import eagle_native_chain as chain
import eagle_native_text as legacy
import eagle_panel_text as panels
from cader_mcp.native_dimstyle import _require
from ezdxf.fonts.shapefile import ShapeRenderer, shx_load
from ezdxf.path import Path

# Six design units per cap height. After normalizing alignment, the 102
# calibration labels each used two units less than total pen advance. Fix
# this once, never fit a constant or a width table to the record under test.
_END_CORRECTION = 2
_UNIFONT = b"AutoCAD-86 unifont 1.0\r\n\x1a"


def _bound(data, expected, limit):
    _require(type(data) is bytes and 0 < len(data) <= limit)
    _require(type(expected) is str and sha256(data).hexdigest() == expected)


def _advances(data, expected):
    _bound(data, expected, 1024 * 1024)
    _require(data.startswith(_UNIFONT))
    count, first, size = unpack_from("<HHH", data, len(_UNIFONT))
    pos = len(_UNIFONT) + 6
    _require(first == 0 and 96 <= count <= 4096)
    _require(pos + size == data.index(0, pos) + 7 and data[pos + size - 1] == 0)
    pos += size
    # The decoder can otherwise hide a repeated glyph in its dictionary.
    seen = set()
    for _ in range(count - 1):
        number, length = unpack_from("<HH", data, pos)
        pos += 4
        _require(number and number not in seen and 2 <= length <= 4096)
        seen.add(number)
        _require(data.index(0, pos, pos + length) < pos + length - 1)
        pos += length
        _require(data[pos - 1] == 0)
    _require(pos == len(data))
    font = shx_load(data)
    _require(seen == font.shapes.keys())
    _require(
        (font.above, font.below, int(font.mode), int(font.encoding)) == (6, 2, 2, 0)
    )
    advances = {}
    for code in range(32, 127):
        # Render one declared symbol at a time. High-level text helpers may
        # substitute a box or skip an unsupported symbol, including a subshape.
        _require(code in seen)
        renderer = ShapeRenderer(Path(), font.get_codes)
        renderer.render(code)
        x, y = renderer.current_location
        _require(y == 0 and 0 < x <= 128 and x.is_integer())
        advances[chr(code)] = int(x)
    return advances


def _compare(row, advances):
    d = legacy._fields(row)
    horizontal, vertical = d.get(72, 0), d.get(73, 0)
    if not horizontal:
        return False
    literal = d[1]
    _require(literal and "%%" not in literal and "\\" not in literal)
    steps = sum(advances[c] for c in literal) - _END_CORRECTION
    _require(steps > 0)
    dx, dy = panels._rotate(d[10] - d[11], d[20] - d[21], -d.get(50, 0))
    flags = d.get(71, 0)
    width = dx * (-1 if flags & 2 else 1) / d[40] / d[41]
    rise = dy * (-1 if flags & 4 else 1) / d[40]
    _require(abs(width + steps * horizontal / 12) <= 1e-12)
    _require(abs(rise + vertical / 4) <= 1e-12)
    return True


def inspect(
    source: bytes,
    native: bytes,
    *,
    source_sha256: str,
    native_sha256: str,
    font: bytes,
    font_sha256: str,
    roles: dict[str, str] | None = None,
) -> dict:
    """Apply to one pre-bound historical pair or one role-bound panel.

    Roles come from the registered source. Check both panels independently
    in addition to panels.compare(). No accuracy claim for zero horizontal
    alignment, for which the anchor does not reveal character advance.
    """
    try:
        _bound(source, source_sha256, chain.base._LIMIT)
        _bound(native, native_sha256, chain.base._LIMIT)
        if roles is None:
            report = legacy.inspect(source, native)
            n = report["text_records"]
        else:
            report = panels.inspect(
                source,
                native,
                source_sha256=source_sha256,
                native_sha256=native_sha256,
                roles=roles,
            )
            n = report["texts"]
        advances = _advances(font, font_sha256)
        sections = chain._binary_sections(native, native_sha256)
        measured = sum(
            _compare(row, advances)
            for name in ("BLOCKS", "ENTITIES")
            for row in sections[name]
            if row[0][1] == "TEXT"
        )
        _require(0 <= measured <= n)
        if roles is not None:
            _require(measured == report["derived_keys"])
        return {
            "text_records": n,
            "checked_displacements": measured,
            "without_horizontal_shift": n - measured,
            "host_font_verified": False,
            "glyph_width_verified": False,
            "engineering_verified": False,
            "write_authorized": False,
        }
    except Exception:  # noqa: BLE001 - parser errors may disclose text or font data
        raise ValueError("unverified TEXT advance") from None
