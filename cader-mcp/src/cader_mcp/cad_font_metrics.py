"""Predict the visible ink of a supported CAD TEXT using private native print measurements."""

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path

from .cad_training import FONTS, digest

FILE = Path(".cader/skills/cad-font-metrics/metrics.json")
SHA256 = "7e25246120bb4c46f82c269350bc03c01f1ae214988a2f5a4ccd91ef502f0ac1"


def category(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 80:
        return
    han = ascii_part = False
    for c in value:
        if "\u3400" <= c <= "\u9fff":
            han = True
        elif c in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-.+":
            ascii_part = True
        else:
            return
    if han:
        return "mixed" if ascii_part else "han"
    return "digits" if value.isdigit() else "identifier"


@lru_cache(maxsize=4)
def _open(file, stamp):
    if stamp[1] > 300_000:
        return
    data = file.read_bytes()
    if hashlib.sha256(data).hexdigest() == SHA256:
        return json.loads(data)


def current():
    if not FILE.is_file():
        return
    from .font_pack import direct

    if not direct(FILE) or not FILE.resolve().is_relative_to(Path.cwd().resolve()):
        return
    st = FILE.stat()
    return _open(FILE.resolve(), (st.st_mtime_ns, st.st_size))


@lru_cache(maxsize=32)
def _sha(file, stamp):
    return digest(file)


def available(database, style):
    from .cad_training import _installation
    from .font_pack import current as fonts

    if os.name != "nt":
        return False
    name = FONTS[style]
    base = (
        _installation() / "Fonts" if name.endswith(".shx") else Path(os.environ["WINDIR"]) / "Fonts"
    )
    path = base / name
    if not path.is_file():
        return False
    stat = path.stat()
    if (
        stat.st_size > 64_000_000
        or _sha(path, (stat.st_mtime_ns, stat.st_size)) != database["styles"][style]["sha256"]
    ):
        return False
    if style == "CADER_HZ":
        pack = fonts()
        return pack is not None and pack.fallback == database["bigfont"]
    return True


@lru_cache(maxsize=800)
def template(style, value):
    """Upright unit-height geometry, before multiplying by width factor."""
    from .sheet_fonts import shape

    result = shape(style, value)
    if result is None:
        return
    mask, cap, descent = result
    h, w = mask.shape
    if not min(h, w, cap):
        return
    return w / cap, h / cap, (descent - h / 2) / cap


def infer(row, db, geometry):
    style = row.get("style", "CADER")
    key = category(row["value"])
    mode = row.get("align", "LEFT")
    turn = row.get("rotation", 0)
    size = row["height"]
    factor = row["factor"]
    group = db["buckets"].get(f"{style}/{mode}/{key}")
    if not group:
        return
    w, h, descent = geometry
    width = (w * group["scale_x"] + group["bearing_x"]) * size * factor + group["pen_x"]
    height = (h * group["scale_y"] + group["bearing_y"]) * size + group["pen_y"]
    if width <= 0 or height <= 0:
        return
    dx = (width / 2 if mode == "LEFT" else 0) + size * factor * group["dx"]
    dy = size * (group["dy"] + (0 if mode == "MIDDLE" else descent))
    baseline = size * group["baseline"]
    if turn:
        dx, dy = (dy, -dx) if turn == 90 else (-dy, dx)
        width, height = height, width
    return dict(w=width, h=height, dx=dx, dy=dy, baseline=baseline, samples=group["n"])


def predict(row):
    """Return width/height and centre offsets in image pixels, or None.

    dx points right and dy down relative to the placement point. Baseline is
    measured down in the upright local frame. Rotations retain that scalar.
    """
    if (
        not isinstance(row, dict)
        or row.get("type", "TEXT") != "TEXT"
        or row.get("rotation", 0) not in (0, 90, 270)
    ):
        return
    size = row.get("height")
    factor = row.get("factor")
    style = row.get("style", "CADER")
    key = category(row.get("value"))
    if not (
        key
        and type(size) in (int, float)
        and 8 <= size <= 180
        and type(factor) in (int, float)
        and 0.3 <= factor <= 1.6
        and isinstance(style, str)
        and style in FONTS
    ):
        return
    if row.get("align", "LEFT") not in ("LEFT", "CENTER", "MIDDLE", "MIDDLE_CENTER"):
        return
    if style == "CADER_TXT" and not row["value"].isalnum():
        return
    try:
        db = current()
        if (
            not db
            or f"{style}/{row.get('align', 'LEFT')}/{key}" not in db["buckets"]
            or not available(db, style)
        ):
            return
        glyph = template(style, row["value"])
    except (OSError, KeyError, ValueError):
        return
    return infer(row, db, glyph) if glyph else None
