"""Bounded, read-only stroke extraction for BIGFONT and indexed legacy SHX."""

from __future__ import annotations

import math
import re
import struct
from collections import Counter, OrderedDict
from threading import Lock

import cv2
import numpy as np

MAGIC = b"AutoCAD-86 bigfont 1.0\r\n\x1a"
HEADER = struct.Struct("<HHH")
ENTRY = struct.Struct("<HHI")
MAX_BYTES = 32 * 1024**2
MAX_CODES = 4096
MAX_GLYPHS = 64
MAX_PIXELS = 4_000_000


ENCODINGS = ("gbk", "big5", "cp932", "cp949")
LEGACY_MAGIC = b"AutoCAD-86 bigfont 1.2\r\n\x1a"
LEGACY_FOOTER = re.compile(
    rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}[0-9a-f]{2}(?:\.[0-9a-f]{2}){3}\0"
)


class _StrokeFont:
    def __init__(self, raw, records):
        self._raw = raw
        self._records = records
        # Per-instance bounded cache. Shared pack readers may serve concurrent requests.
        self._lock = Lock()
        self._cache = OrderedDict()

    def _glyph(self, number):
        with self._lock:
            if number not in self._cache:
                if len(self._cache) >= 128:
                    self._cache.popitem(last=False)
                self._cache[number] = self._decode(number)
            self._cache.move_to_end(number)
            return self._cache[number]

    def _payload(self, number):
        if number not in self._records:
            raise ValueError("missing shape")
        a, b = self._records[number]
        pos = self._raw.find(b"\0", a, min(b, a + 128))
        if pos < 0 or pos + 1 >= b or b - pos > MAX_CODES + 1:
            raise ValueError("invalid BIGFONT shape")
        return self._raw[pos + 1 : b]

    def _decode(self, number):
        from ezdxf.fonts.shapefile import (
            DataReader,
            ShapeFileException,
            ShapeRenderer,
            parse_shape_codes,
        )
        from ezdxf.path import Path

        budget = MAX_CODES
        calls = 0
        scale_cost = 1

        def codes(key):
            nonlocal budget, calls, scale_cost
            calls += 1
            # Also bounds cyclic subshape references and repeated expansion.
            if not key or calls > 32:
                raise ValueError("unsupported subshape")
            raw = self._payload(key)
            budget -= len(raw)
            if budget < 0:
                raise ValueError("oversize shape")
            reader = DataReader(raw)
            result = parse_shape_codes(reader)
            if reader.has_data or not result or result[-1] != 0:
                raise ValueError("unterminated shape")
            # Bound total possible magnification even when a glyph chains subshapes.
            # Ignore variable-length operand bytes: 8-bit displacements are not opcodes.
            i = 0
            while i < len(result):
                op = result[i]
                i += 1
                if op in (3, 4):
                    factor = result[i]
                    if op == 4:
                        scale_cost *= factor
                    if not factor or scale_cost.bit_length() > 512:
                        raise ValueError("invalid scale")
                    i += 1
                elif op == 7:
                    if not result[i]:
                        raise ValueError("extended BIGFONT unsupported")
                    i += 1
                elif op in (9, 13):
                    while result[i] or result[i + 1]:
                        i += 2 if op == 9 else 3
                    i += 2
                elif op == 15:
                    raise ValueError("reserved shape code")
                else:
                    i += {8: 2, 10: 2, 11: 5, 12: 3}.get(op, 0)
            return result

        path = Path()
        ctx = ShapeRenderer(path, codes)
        try:
            ctx.render(number)
            advance = ctx.current_location.x
            if not (0 < advance <= self.height * 4) or abs(ctx.current_location.y) > 0.1:
                return
            if not path.has_lines and not path.has_curves:
                return
            limit = 4 * self.height
            if not all(abs(p.x) <= limit and abs(p.y) <= limit for p in path.control_vertices()):
                return
            scale = 100 / self.height
            strokes = []
            vertices = 0
            for sub in path.sub_paths():
                line = []
                for p in sub.flattening(0.5 / scale):
                    vertices += 1
                    if vertices > MAX_CODES or not math.isfinite(p.x + p.y):
                        return
                    line.append((p.x * scale, -p.y * scale))
                if len(line) > 1 and any(p != line[0] for p in line[1:]):
                    strokes.append(np.asarray(line, dtype=np.float32))
            if strokes:
                return strokes, advance * scale
        except (
            ArithmeticError,
            ValueError,
            LookupError,
            AssertionError,
            RuntimeError,
            ShapeFileException,
        ):
            return

    def _read(self, text):
        if not isinstance(text, str) or not 1 <= len(text) <= MAX_GLYPHS:
            return
        glyphs = []
        for ch in text:
            key = self._number(ch)
            if not key:
                return
            glyph = self._glyph(key)
            if not glyph:
                return
            glyphs.append(glyph)
        return glyphs

    def supports(self, text: str) -> bool:
        return self._layout(text) is not None

    def _layout(self, text):
        glyphs = self._read(text)
        if not glyphs:
            return None
        x = 0.0
        strokes = []
        for lines, advance in glyphs:
            strokes.extend(np.rint(p + [x, 0]).astype(np.int32) for p in lines)
            x += advance
        a, b, w, h = cv2.boundingRect(np.vstack(strokes))
        if (h + 8) * (w + 8) > MAX_PIXELS:
            return None
        for stroke in strokes:
            stroke += [4 - a, 4 - b]
        return strokes, (h + 8, w + 8)

    def mask(self, text: str) -> np.ndarray | None:
        result = self._layout(text)
        if result is None:
            return None
        strokes, shape = result
        image = np.zeros(shape, np.uint8)
        cv2.polylines(image, strokes, False, 255, 4, lineType=cv2.LINE_AA)
        x, y, w, h = cv2.boundingRect(image)
        return image[y : y + h, x : x + w].copy() if w and h else None


class BigFont(_StrokeFont):
    """Use the selected two-byte mapping as a hypothesis, never infer it by filename."""

    def __init__(self, raw: bytes, *, legacy=False, encoding=None):
        if encoding is not None and encoding not in ENCODINGS:
            raise ValueError("unsupported BIGFONT encoding")
        if (
            not isinstance(raw, bytes)
            or not len(MAGIC) + HEADER.size <= len(raw) <= MAX_BYTES
            or not (raw.startswith(MAGIC) or legacy and raw.startswith(LEGACY_MAGIC))
        ):
            raise ValueError("expected bounded BIGFONT")
        self.encoding = encoding or "gbk"
        stride, count, nranges = HEADER.unpack_from(raw, len(MAGIC))
        start = len(MAGIC) + HEADER.size
        index = start + nranges * 4
        end = index + count * ENTRY.size
        if (
            stride != ENTRY.size
            and not (legacy and stride == 0)
            or not count
            or not 1 <= nranges <= 64
            or end >= len(raw)
        ):
            raise ValueError("invalid BIGFONT table")
        self.ranges = tuple(struct.iter_unpack("<HH", raw[start:index]))
        if not all(0 <= lo <= hi <= 255 for lo, hi in self.ranges):
            raise ValueError("invalid lead-byte interval")
        records = {}
        for number, length, offset in ENTRY.iter_unpack(raw[index:end]):
            # Some old tables reserve explicit character numbers with no payload.
            if not (length or offset) and (not number or legacy):
                continue
            if number in records or length < 2 or offset < end or offset + length > len(raw):
                raise ValueError("invalid BIGFONT index entry")
            records[number] = (offset, offset + length)
        # A zero stride alone proves nothing. Require a complete contiguous 8-byte layout.
        contiguous = not stride or raw.startswith(LEGACY_MAGIC)
        last = end
        for a, b in sorted(records.values()):
            if a < last or contiguous and a != last:
                raise ValueError("overlapping or discontinuous BIGFONT records")
            last = b
        if (
            contiguous
            and last != len(raw)
            and not (stride == 0 and len(raw) - last == 48 and LEGACY_FOOTER.fullmatch(raw, last))
        ):
            raise ValueError("unexpected BIGFONT tail")
        super().__init__(raw, records)
        metrics = self._payload(0)
        if not metrics[0] or metrics[-1] != 0:
            raise ValueError("unsupported BIGFONT metrics")
        if legacy and len(metrics) == 5:
            # Two observed orders for the extra byte. Horizontal advance still comes
            # from the stroke program, never from this field or an inferred width.
            if metrics[2] not in (0, 1, 2) and metrics[3] not in (0, 1, 2):
                raise ValueError("unsupported BIGFONT mode")
        elif not stride or len(metrics) != 4 or metrics[2] not in (0, 1, 2):
            raise ValueError("unsupported BIGFONT metrics")
        self.height = metrics[0]
        self._mapping = None
        if legacy and encoding is None and self.ranges in (((7, 35),), ((33, 128),)):
            self._legacy_mapping()

    def _legacy_mapping(self):
        # Two observed non-standard layouts. Never generalise to arbitrary lead-byte
        # intervals, map ambiguous trailing bytes or treat a probe as proof of encoding.
        keys = {key for key in self._records if key >= 256}
        if self.ranges == ((7, 35),):
            if len(keys) != 6768:
                return
            pairs = {}
            for i in range(6768):
                key = ((7 + i // 235) << 8) + (i % 235) + 1
                if key not in keys:
                    return
                pairs[key] = bytes([0xB0 + i // 94, 0xA1 + i % 94])
            codec = "gb2312"
        else:
            if len(keys) < 5000 or any(not 0x21 <= key >> 8 <= 0x77 for key in keys):
                return
            # Only unchanged Big5 trail slots. The slots at 21..3f remain unknown.
            pairs = {
                key: (key + 0x8000).to_bytes(2, "big")
                for key in keys
                if 0x40 <= key % 256 <= 0x7E
                or 0xA1 <= key % 256 <= 0xB3
                or 0xD3 <= key % 256 <= 0xFE
            }
            codec = "big5"
        mapping = {}
        for key, pair in pairs.items():
            try:
                ch = pair.decode(codec)
                if len(ch) == 1 and ch.encode(codec) == pair:
                    mapping[ch] = key
            except UnicodeError:
                continue
        for expected, ch in enumerate("一二三", 1):
            glyph = self._glyph(mapping.get(ch, 0))
            if not glyph:
                return
            bands = []
            for line in glyph[0]:
                w, h = np.ptp(line, axis=0)
                if h > 18:
                    return
                if w >= 30:
                    y = line[:, 1].mean()
                    if all(abs(y - prior) > 10 for prior in bands):
                        bands.append(y)
            if len(bands) != expected:
                return
        self.encoding = codec
        self._mapping = mapping

    def _number(self, ch):
        if self._mapping is not None:
            return self._mapping.get(ch)
        try:
            key = ch.encode(self.encoding)
            if (
                len(key) == 2
                and any(lo <= key[0] <= hi for lo, hi in self.ranges)
                and key.decode(self.encoding) == ch
            ):
                return int.from_bytes(key, "big")
        except UnicodeError:
            return None

    def characters(self, encoding=None):
        """Yield single, round-tripping Unicode candidates from an explicit code page."""
        if self._mapping is not None and encoding is None:
            yield from self._mapping
            return
        encoding = self.encoding if encoding is None else encoding
        if encoding not in ENCODINGS:
            raise ValueError("unsupported BIGFONT encoding")
        for code in self._records:
            if code < 0x8100 or not any(lo <= code >> 8 <= hi for lo, hi in self.ranges):
                continue
            pair = code.to_bytes(2, "big")
            try:
                ch = pair.decode(encoding)
                if len(ch) == 1 and ch.encode(encoding) == pair:
                    yield ch
            except UnicodeError:
                continue

    def coverage(self):
        """Aggregate single-character coverage without publishing any font data."""
        counts = Counter(records=len(self._records))
        counts["undecodable"] = sum(code >= 256 for code in self._records)
        for ch in self.characters():
            counts["undecodable"] -= 1
            group = "han" if "\u4e00" <= ch <= "\u9fff" else "other"
            counts[group] += 1
            counts[group + "_rendered"] += int(self.mask(ch) is not None)
        return counts


class LegacyShapes(_StrokeFont):
    """Read a legacy SHX text font where shape zero is metadata, not a stroke program."""

    def __init__(self, raw: bytes):
        headers = (b"AutoCAD-86 shapes 1.0\r\n\x1a", b"AutoCAD-86 shapes 1.1\r\n\x1a")
        if (
            not isinstance(raw, bytes)
            or not 30 <= len(raw) <= 2 * 1024**2
            or not raw.startswith(headers)
        ):
            raise ValueError("unsupported SHX header")
        first, last, count = struct.unpack_from("<HHH", raw, 24)
        start = 30 + count * 4
        if first != 0 or not 2 <= count <= 4096 or start >= len(raw):
            raise ValueError("invalid SHX table")
        records = {}
        previous = -1
        for code, length in struct.iter_unpack("<HH", raw[30:start]):
            end = start + length
            if code <= previous or not 2 <= length <= MAX_CODES + 128 or end > len(raw):
                raise ValueError("invalid SHX entry")
            if raw[end - 1] or raw.find(b"\0", start, min(end - 1, start + 128)) < 0:
                raise ValueError("invalid SHX record")
            records[code] = (start, end)
            previous = code
            start = end
        if (
            previous != last
            or raw[start : start + 3] != b"EOF"
            or not 0 <= len(raw) - start - 3 <= 127
            or raw[start + 3 :].strip(b"\x1a")
        ):
            raise ValueError("invalid SHX trailer")
        super().__init__(raw, records)
        metrics = self._payload(0)
        if len(metrics) != 4 or not metrics[0] or metrics[2] not in (0, 2) or metrics[-1]:
            raise ValueError("invalid SHX metrics")
        self.height = metrics[0]

    def characters(self):
        return (chr(code) for code in self._records if 32 <= code < 127)

    @staticmethod
    def _number(ch):
        return ord(ch) if 32 <= ord(ch) < 127 else None
