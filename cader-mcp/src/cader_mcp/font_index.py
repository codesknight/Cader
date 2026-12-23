"""Local structure audit and Unicode prefilter. Hits are candidates, not verified glyphs."""

from __future__ import annotations

import hashlib
import io
import os
import sqlite3
import struct
import tempfile
from array import array
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from .font_pack import OUTLINE, SHX, direct

APPLICATION_ID = 0x43414649
VERSION = 1
MAX_BUNDLE_OBJECTS = 16384
MAX_FACES = 64
MAX_RANGES = 65536
MAX_INDEX = 256 * 1024**2


def _binding(pack):
    if len(pack.objects) > MAX_BUNDLE_OBJECTS:
        raise ValueError("too many font objects")
    stat = pack.path.stat()
    if not os.path.samestat(stat, os.fstat(pack.zip.fp.fileno())):
        raise ValueError("reopen changed font pack")
    h = hashlib.sha256(pack.zip.read("index.json"))
    h.update(str((stat.st_size, stat.st_mtime_ns)).encode())
    return h.hexdigest()


def _shx(raw, kind):
    if kind == "bigfont":
        from .sheet_bigfont import BigFont

        font = BigFont(raw)
        result = set()
        for key in font._records:
            if key < 0x8100 or not any(lo <= key >> 8 <= hi for lo, hi in font.ranges):
                continue
            try:
                result.add(ord(key.to_bytes(2, "big").decode("gbk")))
            except UnicodeDecodeError:
                continue
        return result
    from ezdxf.fonts.shapefile import FontEncoding, shx_load

    if len(raw) > 2 * 1024**2:
        raise ValueError("oversize SHX")
    font = shx_load(raw)
    if (
        not font.is_font
        or not font.above
        or (kind == "unifont" and font.encoding != FontEncoding.UNICODE)
    ):
        # Drawing shape libraries share this container without defining text metrics.
        return set()
    # Ordinary byte-coded SHX files are only portable for printable ASCII.
    limit = 127 if kind == "shapes" else 65536
    return {key for key in font.shapes if 32 <= key < limit}


def _cmap(raw, face):
    """Read only the selected Unicode subtable with bounded expansion."""
    from fontTools.ttLib import TTFont
    from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

    with TTFont(io.BytesIO(raw), fontNumber=face, lazy=True) as font:
        data = font.reader["cmap"]
        version, n = struct.unpack_from(">HH", data)
        if version != 0 or n > 256 or len(data) > 4 * 1024**2:
            raise ValueError("invalid cmap")
        tables = {}
        for i in range(n):
            platform, encoding, offset = struct.unpack_from(">HHI", data, 4 + i * 8)
            tables.setdefault((platform, encoding), offset)
        order = ((3, 10), (0, 6), (0, 4), (3, 1), (0, 3), (0, 2), (0, 1), (0, 0))
        key = next((k for k in order if k in tables), None)
        if key is None:
            return set()
        offset = tables[key]
        fmt, short = struct.unpack_from(">HH", data, offset)
        if fmt not in (0, 4, 6, 12, 13):
            raise ValueError("unsupported cmap")
        size = struct.unpack_from(">I", data, offset + 4)[0] if fmt >= 12 else short
        if not 6 <= size <= len(data) - offset:
            raise ValueError("invalid cmap size")
        sub = data[offset : offset + size]
        if fmt == 4:
            seg2 = struct.unpack_from(">H", sub, 6)[0]
            if not seg2 or seg2 % 2 or 16 + 4 * seg2 > size:
                raise ValueError("invalid segment array")
            lo = struct.iter_unpack(">H", sub[16 + seg2 : 16 + 2 * seg2])
            hi = struct.iter_unpack(">H", sub[14 : 14 + seg2])
            _check_groups((a[0], b[0]) for a, b in zip(lo, hi, strict=True))
        elif fmt >= 12:
            count = struct.unpack_from(">I", sub, 12)[0]
            if count > MAX_RANGES or 16 + count * 12 != size:
                raise ValueError("invalid group array")
            _check_groups((a, b) for a, b, _ in struct.iter_unpack(">III", sub[16:]))
        # Supply neutral names so decompilation never needs other, unchecked cmaps or post.
        count = struct.unpack_from(">H", font.reader["maxp"], 4)[0]
        if not count:
            raise ValueError("missing glyphs")
        names = [f"slot{i}" for i in range(count)]
        font.setGlyphOrder(names)
        table = CmapSubtable.newSubtable(fmt)
        table.platformID, table.platEncID = key
        table.decompile(sub, font)
        allowed = set(names[1:])
        return {code for code, name in table.cmap.items() if name in allowed}


def _check_groups(groups):
    last = -1
    total = 0
    for start, end in groups:
        total += end - start + 1
        # Some legacy format-4 fonts reuse the previous segment's last character.
        if not last <= start <= end <= 0x10FFFF or total > 200000:
            raise ValueError("invalid cmap expansion")
        last = end


def _ranges(codes):
    # Exclusive ends allow exact binary searches without expanding ranges at query time.
    edges = array("I")
    for code in sorted(codes):
        if not 32 <= code <= 0x10FFFF or 0xD800 <= code <= 0xDFFF:
            continue
        if edges and edges[-1] == code:
            edges[-1] += 1
        else:
            if len(edges) >= MAX_RANGES * 2:
                raise ValueError("too many ranges")
            edges.extend((code, code + 1))
    return edges.tobytes()


def _faces(pack, digest, kind):
    if kind == "archive":
        # The bundle retains opaque objects. Do not open, interpret or execute them.
        yield -1, "archive", b""
        return
    try:
        raw = pack.raw(digest)
        if kind in SHX:
            size = 1
        elif kind in OUTLINE:
            size = struct.unpack_from(">I", raw, 8)[0] if kind == "ttc" else 1
            if not 1 <= size <= MAX_FACES or len(raw) > 32 * 1024**2:
                raise ValueError("unsupported face count or size")
        else:
            raise ValueError("unknown format")
    except (ImportError, MemoryError):
        raise
    except Exception:
        yield -1, "invalid_object", b""
        return
    for face in range(size):
        try:
            codes = _shx(raw, kind) if kind in SHX else _cmap(raw, face)
            data = _ranges(codes)
        except (ImportError, MemoryError):
            raise
        except Exception:
            # Keep failures local to a single face. No exception strings or font names in output.
            yield face, "invalid_face", b""
        else:
            yield face, "indexed" if data else "no_unicode", data


def _read(path):
    if not direct(path) or not path.is_file() or path.stat().st_size > MAX_INDEX:
        raise ValueError("invalid font index")
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_RANGES * 8 + 1024)
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
            raise ValueError("not a Cader font index")
    except Exception:
        db.close()
        raise
    return db


def scan(pack):
    """Atomically build a private sibling index. Never replace an unrelated file."""
    path = pack.path.with_suffix(".index.sqlite")
    bound = _binding(pack)
    if path.exists() or path.is_symlink():
        _read(path).close()
    fd, name = tempfile.mkstemp(dir=path.parent, suffix=".sqlite")
    os.close(fd)
    tmp = Path(name)
    status = Counter()
    stats = defaultdict(Counter)
    unique = 0
    try:
        with closing(sqlite3.connect(tmp)) as db:
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            db.execute(f"PRAGMA max_page_count={MAX_INDEX // 4096}")
            db.execute("CREATE TABLE bundle(identity TEXT, version INTEGER)")
            db.execute("INSERT INTO bundle VALUES(?,?)", (bound, VERSION))
            db.execute(
                "CREATE TABLE faces(digest TEXT, kind TEXT, face INTEGER,status TEXT,"
                "ranges BLOB,PRIMARY KEY(digest,face)) WITHOUT ROWID"
            )
            for digest, row in sorted(pack.objects.items()):
                kind = row["kind"]
                usable = False
                for face, state, data in _faces(pack, digest, kind):
                    status[state] += 1
                    stats[kind][state] += 1
                    usable |= state == "indexed"
                    db.execute(
                        "INSERT INTO faces VALUES(?,?,?,?,?)", (digest, kind, face, state, data)
                    )
                unique += int(usable)
            db.commit()
        if _binding(pack) != bound or tmp.stat().st_size > MAX_INDEX:
            raise ValueError("pack changed or index too large")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return dict(
        objects=len(pack.objects),
        indexed_objects=unique,
        status=status,
        by_kind=dict(stats),
        bytes=path.stat().st_size,
        verified_glyphs=False,
    )


def _search(pack, text, limit, unique):
    """Give each face its own coverage. Never pool TTC entries to manufacture a match."""
    if (
        not isinstance(text, str)
        or not 1 <= len(text) <= 128
        or not text.isprintable()
        or not text.strip()
    ):
        raise ValueError("invalid font query")
    if type(limit) is not int or not 1 <= limit <= 256:
        raise ValueError("invalid limit")
    codes = sorted(set(map(ord, text)))
    path = pack.path.with_suffix(".index.sqlite")
    with closing(_read(path)) as db:
        if db.execute("SELECT identity,version FROM bundle").fetchone() != (
            _binding(pack),
            VERSION,
        ):
            raise ValueError("stale font index")
        # Visit the fallback first, then stream by primary key without sorting the blobs.
        rows = db.execute(
            "SELECT digest,kind,face,ranges FROM faces WHERE status='indexed' AND digest=? "
            "UNION ALL SELECT digest,kind,face,ranges FROM faces "
            "WHERE status='indexed' AND digest<>?",
            (pack.fallback, pack.fallback),
        )
        result = []
        seen = set()
        for digest, kind, face, data in rows:
            if (
                digest not in pack.objects
                or kind != pack.objects[digest]["kind"]
                or kind == "archive"
                or type(face) is not int
                or not 0 <= face < (MAX_FACES if kind == "ttc" else 1)
                or not isinstance(data, bytes)
                or not 8 <= len(data) <= 8 * MAX_RANGES
                or len(data) % 8
            ):
                raise ValueError("invalid indexed object")
            if unique and digest in seen:
                continue
            edges = memoryview(data).cast("I")
            if all(bisect_right(edges, code) % 2 for code in codes):
                result.append(dict(digest=digest, face=face, kind=kind))
                seen.add(digest)
                if len(result) >= limit:
                    break
        return result


def search_faces(pack, text, limit=20):
    """Return candidate face indices without combining glyphs from different faces."""
    return _search(pack, text, limit, False)


def search(pack, text, limit=20):
    """Return unique content IDs only. Verify the actual glyphs before using any candidate."""
    return [r["digest"] for r in _search(pack, text, limit, True)]
