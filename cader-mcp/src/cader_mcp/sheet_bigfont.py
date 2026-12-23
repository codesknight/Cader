"""Local fixed-index BIGFONT 1.0 stroke reader for known simplified Chinese SHX data."""

from __future__ import annotations

import math
import struct
from collections import Counter, OrderedDict

import cv2
import numpy as np

MAGIC = b"AutoCAD-86 bigfont 1.0\r\n\x1a"
HEADER = struct.Struct("<HHH")
ENTRY = struct.Struct("<HHI")
MAX_BYTES = 32 * 1024**2
MAX_CODES = 4096
MAX_GLYPHS = 64
MAX_PIXELS = 4_000_000


class BigFont:
    """Decode GBK two-byte glyph IDs from a bounded, read-only SHX byte string.

    The index itself carries no Unicode code page. Supply only fonts independently
    known to use the Simplified Chinese mapping. A missing character rejects the run.
    """

    def __init__(self, raw: bytes):
        if (
            not isinstance(raw, bytes)
            or not raw.startswith(MAGIC)
            or not len(MAGIC) + HEADER.size <= len(raw) <= MAX_BYTES
        ):
            raise ValueError("expected bounded BIGFONT 1.0")
        stride, count, nranges = HEADER.unpack_from(raw, len(MAGIC))
        start = len(MAGIC) + HEADER.size
        index = start + nranges * 4
        end = index + count * ENTRY.size
        if stride != ENTRY.size or not count or not 1 <= nranges <= 64 or end >= len(raw):
            raise ValueError("invalid BIGFONT table")
        self.ranges = tuple(struct.iter_unpack("<HH", raw[start:index]))
        if not all(0 <= lo <= hi <= 255 for lo, hi in self.ranges):
            raise ValueError("invalid lead-byte interval")
        records = {}
        for number, length, offset in ENTRY.iter_unpack(raw[index:end]):
            if not (number or length or offset):
                continue
            if number in records or length < 2 or offset < end or offset + length > len(raw):
                raise ValueError("invalid BIGFONT index entry")
            records[number] = (offset, offset + length)
        last = end
        for a, b in sorted(records.values()):
            if a < last:
                raise ValueError("overlapping BIGFONT records")
            last = b
        self._raw = raw
        self._records = records
        metrics = self._payload(0)
        if len(metrics) != 4 or not metrics[0] or metrics[-1] != 0 or metrics[2] not in (0, 1, 2):
            raise ValueError("unsupported BIGFONT metrics")
        self.height = metrics[0]
        self._cache = OrderedDict()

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
            try:
                key = ch.encode("gbk")
            except UnicodeEncodeError:
                return
            if len(key) != 2 or not any(lo <= key[0] <= hi for lo, hi in self.ranges):
                return
            number = int.from_bytes(key, "big")
            if number not in self._cache:
                if len(self._cache) >= 128:
                    self._cache.popitem(last=False)
                self._cache[number] = self._decode(number)
            self._cache.move_to_end(number)
            glyph = self._cache[number]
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

    def coverage(self):
        """Aggregate single-character coverage without publishing any font data."""
        counts = Counter(records=len(self._records))
        for code in self._records:
            if code < 256:
                continue
            try:
                ch = code.to_bytes(2, "big").decode("gbk")
            except UnicodeDecodeError:
                counts["undecodable"] += 1
                continue
            group = "han" if "\u4e00" <= ch <= "\u9fff" else "other"
            counts[group] += 1
            counts[group + "_rendered"] += int(self.mask(ch) is not None)
        return counts
