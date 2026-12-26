"""One local A3 model-space plot for visual review of a specific DWG snapshot."""

import re

from .sheet_font_inventory import direct
from .sheet_live import _a3_plot


def window(value):
    fields = value.split(",") if isinstance(value, str) else []
    if len(fields) != 4 or any(
        not re.fullmatch(r"-?[0-9]{1,10}(?:\.[0-9]{1,6})?", part) for part in fields
    ):
        raise ValueError("invalid proof window")
    x, y, right, top = bounds = tuple(map(float, fields))
    if max(map(abs, bounds)) > 1e9 or right <= x or top <= y:
        raise ValueError("invalid proof bounds")
    return bounds


def commands(value, monochrome=False):
    # Never interpolate a caller-supplied string. Only change the disposable plot copy.
    x, y, right, top = window(value)
    corners = f'"{x:.6f},{y:.6f}" "{right:.6f},{top:.6f}"'
    return [
        '(setvar "TILEMODE" 1)',
        '(command "_.UCS" "_World")',
        '(command "_.PLAN" "_World")',
        *_a3_plot(right - x >= top - y, corners, weights=True, monochrome=monochrome),
    ]


def check_plot(file, value, source, monochrome=False):
    import numpy as np
    import pypdfium2 as pdfium

    from .native_dwg import digest

    x, y, right, top = bounds = window(value)
    if not direct(file) or not file.is_file() or not 64 <= file.stat().st_size <= 128 * 1024**2:
        raise ValueError("invalid plot file")
    sha = digest(file)
    with pdfium.PdfDocument(file) as doc:
        if len(doc) != 1:
            raise ValueError("expected one plot")
        page = doc[0]
        size = (420, 297) if right - x >= top - y else (297, 420)
        if any(abs(pt * 25.4 / 72 - mm) > 1 for pt, mm in zip(page.get_size(), size, strict=True)):
            raise ValueError("unexpected plot dimensions")
        raster = page.render(scale=1)
        try:
            pixels = raster.to_pil().convert("RGB")
            if all(low >= 250 for low, _ in pixels.getextrema()):
                raise ValueError("blank plot")
            if monochrome and np.ptp(np.asarray(pixels), axis=-1).max() > 2:
                raise ValueError("color in monochrome plot")
        finally:
            raster.close()
    if digest(file) != sha:
        raise ValueError("plot changed during review")
    return {
        "file": "dwg-proof/proof.pdf",
        "sha256": sha,
        "source_sha256": source,
        "window": list(bounds),
        "paper_mm": list(size),
        "review_only": True,
        "monochrome": monochrome,
    }


def plot_snapshot(source, folder, expected, value, monochrome=False):
    """Dispatch only after the native read and any requested network check succeeded."""
    from .native_dwg import _command, _record, _stage, _unchanged, console_path

    lines = commands(value, monochrome)
    source, work, staged, sha = _stage(source, folder, ".dwg", plotting=True)
    if sha != expected:
        raise ValueError("unbound plot")
    console = console_path()
    _record(
        work / "dispatch.json",
        dict(source=sha, operation="PLOT", window=window(value), monochrome=monochrome),
    )
    _command(console, work, staged, lines)
    _unchanged(source, staged, sha)
    return check_plot(work / "proof.pdf", value, sha, monochrome)
