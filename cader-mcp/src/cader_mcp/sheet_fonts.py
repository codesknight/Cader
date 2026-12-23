"""Compare rendered glyphs against isolated source ink; no reference styles or text."""

import os
from functools import cache, lru_cache
from pathlib import Path

import cv2
import numpy as np

STYLES = {
    "CADER": "simhei.ttf",
    "CADER_SONG": "simsun.ttc",
    "CADER_ISO": "isocp___.ttf",
    "CADER_SIMPLEX": "simplex.shx",
}
# TXT is opt-in for corroborated thin-stroke identifiers only.
OUTPUT_STYLES = {**STYLES, "CADER_TXT": "txt.shx"}


def installed_txt():
    """Bind the CAD installation to the same verified object used for trial layout."""
    if os.name != "nt":
        return
    import winreg

    from .font_pack import current, direct, sha

    pack = current()
    if not pack:
        return
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Autodesk\AutoCAD\R25.1\ACAD-9101:804"
        ) as key:
            path = Path(winreg.QueryValueEx(key, "AcadLocation")[0]) / "Fonts" / "txt.shx"
        if not direct(path) or path.stat().st_size > 256 * 1024:
            return
        raw = path.read_bytes()
        digest = sha(raw)
        if digest in pack.matches("txt.shx") and raw == pack.raw(digest):
            return path.resolve(strict=True), digest, raw
    except OSError:
        return


@lru_cache(maxsize=2)
def _txt_cache(raw):
    from ezdxf.fonts import shapefile

    font = shapefile.shx_load(raw)
    return shapefile.GlyphCache(font), set(font.shapes)


@cache
def shx():
    if os.name != "nt":
        return
    import winreg

    from ezdxf.fonts import shapefile

    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Autodesk\AutoCAD\R25.1\ACAD-9101:804"
        ) as key:
            path = Path(winreg.QueryValueEx(key, "AcadLocation")[0]) / "Fonts" / "simplex.shx"
        return shapefile.GlyphCache(shapefile.readfile(str(path)))
    except (OSError, shapefile.ShapeFileException):
        return


@cache
def face_for(style):
    from PIL import ImageFont

    try:
        return ImageFont.truetype(STYLES[style], 100)
    except OSError:
        return


@lru_cache(maxsize=384)
def shape(style, value):
    if style == "CADER_HZ":
        from .font_pack import current

        pack = current()
        if pack:
            mask = pack.mask(pack.fallback, value)
            if mask is not None:
                return mask, 100, 0
        return None
    if style in ("CADER_SIMPLEX", "CADER_TXT"):
        if style == "CADER_TXT":
            bound = installed_txt()
            if not bound or not value.isascii() or not value.isalnum():
                return
            font, codes = _txt_cache(bound[2])
            if any(ord(c) not in codes for c in value):
                return
            # Single-stroke TXT previews use a fine pen for thin CAD lettering.
            radius = 1
        else:
            font = shx()
            radius = 3
        if not font:
            return
        strokes = []
        for glyph in font.get_text_glyph_paths(value, 100):
            for path in glyph.sub_paths():
                pts = np.asarray([(v.x, -v.y) for v in path.flattening(0.5)])
                if len(pts) > 1:
                    strokes.append(np.rint(pts).astype(np.int32))
        if not strokes:
            return
        x, y, w, h = cv2.boundingRect(np.vstack(strokes))
        mask = np.zeros((h + 2 * radius, w + 2 * radius), np.uint8)
        for p in strokes:
            cv2.polylines(mask, [p - [x - radius, y - radius]], False, 255, 2 * radius)
        return mask, 100, y + h
    font = face_for(style)
    if not font:
        return
    raw = font.getmask(value, mode="L")
    if not min(raw.size):
        return
    mask = np.asarray(raw, dtype=np.uint8).reshape(raw.size[::-1])
    x, y, w, h = cv2.boundingRect(mask)
    if not w or not h:
        return
    cap = font.getbbox("H", anchor="ls")
    return (
        mask[y : y + h, x : x + w].copy(),
        cap[3] - cap[1],
        font.getbbox(value, anchor="ls")[1] + y + h,
    )


def raster(style, value, w, h):
    mask, _, _ = shape(style, value)
    return (cv2.resize(mask, (w, h), interpolation=cv2.INTER_AREA) > 100).astype(np.uint8)


def similarity(glyph, sample):
    k = np.ones((3, 3), np.uint8)
    denom = max(1, int(glyph.sum() + sample.sum()))
    exact = 2 * int((glyph & sample).sum()) / denom
    relaxed = (
        int((glyph & cv2.dilate(sample, k)).sum() + (sample & cv2.dilate(glyph, k)).sum()) / denom
    )
    return round((exact + relaxed) / 2, 5)


def fit(glyph, value, *, styles=None):
    h, w = glyph.shape
    if not w or not h or not glyph.any():
        return []
    result = []
    for style in STYLES if styles is None else styles:
        if style in ("CADER_ISO", "CADER_SIMPLEX") and not (
            value.isascii() and value.isprintable()
        ):
            continue
        parts = shape(style, value)
        if not parts:
            continue
        mask, cap, descent = parts
        rows, cols = mask.shape
        factor = w * rows / (h * cols)
        if not 0.31 <= factor <= 1.75:
            continue
        sample = raster(style, value, w, h)
        result.append(
            dict(
                style=style,
                score=similarity(glyph, sample),
                factor=round(factor, 5),
                height=round(cap * h / rows, 4),
                descent=round(descent * h / rows, 2),
                ink_ratio=round(float(sample.sum() / max(1, glyph.sum())), 3),
            )
        )
    return sorted(result, key=lambda t: -t["score"])


def fit_hz(glyph, value):
    if not value or any(not "\u4e00" <= c <= "\u9fff" for c in value):
        return None
    choices = fit(glyph, value, styles=("CADER_HZ",))
    return choices[0] if choices else None


def apply_bigfont(ink, rows, targets):
    """Promote only the user-selected Chinese SHX when the original ink supports it."""
    from .font_pack import current

    if current() is None:
        return []
    evidence = []
    for i, (row, box) in enumerate(zip(rows, targets, strict=True)):
        if row["type"] != "TEXT" or len(row["value"]) > 40 or row.get("style") == "CADER_HZ":
            continue
        x, y, r, b = box
        glyph = np.rot90(ink[y:b, x:r], -(row.get("rotation", 0) // 90))
        best = fit_hz(glyph, row["value"])
        if not best or not 0.65 < best["ink_ratio"] < 1.5:
            continue
        baseline = fit(glyph, row["value"])
        if not baseline or best["score"] < max(0.72, baseline[0]["score"] + 0.045):
            continue
        row.update({k: best[k] for k in ("style", "factor", "height")})
        evidence.append(dict(index=i, **best, base=baseline[0]["score"]))
    return evidence


def choose(glyph, value):
    ranked = fit(glyph, value)
    if not ranked:
        return
    best = ranked[0]
    base = next((t["score"] for t in ranked if t["style"] == "CADER"), 0.0)
    if best["score"] < 0.66 or best["score"] < base + 0.045 or not 0.62 < best["ink_ratio"] < 1.5:
        return
    return dict(best, base=base)


def apply_fonts(ink, rows, targets):
    """Keep the insertion point stable. Only adopt a font with compatible baseline."""
    evidence = []
    for i, (row, box) in enumerate(zip(rows, targets, strict=True)):
        if row["type"] != "TEXT" or len(row["value"]) > 40:
            continue
        x, y, r, b = box
        glyph = np.rot90(ink[y:b, x:r], -(row.get("rotation", 0) // 90))
        best = choose(glyph, row["value"])
        if best and abs(best["descent"]) <= max(2, glyph.shape[0] * 0.16):
            row.update({k: best[k] for k in ("style", "factor", "height")})
            evidence.append(dict(index=i, **best))
    return evidence
