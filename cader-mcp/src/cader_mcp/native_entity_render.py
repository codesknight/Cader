"""Rasterize actual native WMF bytes; no CAD, provider, or geometry generation."""

import hashlib
import io
import json
import math
import os
import struct
import sys
from pathlib import Path

MAX_BYTES = 64 * 1024 * 1024
MAX_PIXELS = 40_000_000


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def placeable_bounds(data: bytes) -> tuple[int, int, int, int, int]:
    if len(data) < 40 or len(data) > MAX_BYTES or struct.unpack_from("<I", data)[0] != 0x9AC6CDD7:
        raise ValueError("NATIVE_ENTITY_WMF_HEADER_INVALID")
    words = struct.unpack_from("<11H", data)
    checksum = 0
    for word in words[:10]:
        checksum ^= word
    if checksum != words[10]:
        raise ValueError("NATIVE_ENTITY_WMF_CHECKSUM_INVALID")
    left, top, right, bottom, inch = struct.unpack_from("<hhhhH", data, 6)
    if left >= right or top >= bottom or not inch:
        raise ValueError("NATIVE_ENTITY_WMF_BOUNDS_INVALID")
    return left, top, right, bottom, inch


def has_no_paint_records(data: bytes) -> bool:
    """Recognize ONLY a complete palette/window-only WMF, never an unknown escape.

    This proves no painting operations were exported, not entity absence or pass.
    """
    placeable_bounds(data)
    if struct.unpack_from("<H", data, 24)[0] != 9:
        return False
    if 22 + struct.unpack_from("<I", data, 28)[0] * 2 != len(data):
        return False
    allowed = {0x0103, 0x020B, 0x020C, 0x00F7, 0x0234, 0x0035}
    offset = 40
    while offset + 6 <= len(data):
        words, function = struct.unpack_from("<IH", data, offset)
        if words < 3 or offset + words * 2 > len(data):
            return False
        offset += words * 2
        if function == 0:
            return words == 3 and offset == len(data)
        if function not in allowed:
            return False
    return False


def render(request: dict) -> dict:
    source, output = Path(request["source_path"]), Path(request["output_path"])
    expected, edge = request["source_sha256"], request["min_long_edge"]
    if (
        type(edge) is not int
        or not 512 <= edge <= 4096
        or source.suffix.lower() != ".wmf"
        or output.suffix.lower() != ".png"
        or source.resolve() == output.resolve()
        or source.parent.resolve() != output.parent.resolve()
        or output.exists()
        or source.is_symlink()
        or output.is_symlink()
    ):
        raise ValueError("NATIVE_ENTITY_RENDER_REQUEST_INVALID")
    if source.stat().st_size > MAX_BYTES:
        raise ValueError("NATIVE_ENTITY_WMF_TOO_LARGE")
    raw = source.read_bytes()
    if not isinstance(expected, str) or digest(raw) != expected:
        raise ValueError("NATIVE_ENTITY_WMF_CHANGED")
    left, top, right, bottom, inch = placeable_bounds(raw)
    if os.name != "nt":
        raise RuntimeError("NATIVE_ENTITY_RENDER_WINDOWS_REQUIRED")
    from PIL import Image, ImageChops

    if not hasattr(Image.core, "drawwmf"):
        raise RuntimeError("NATIVE_ENTITY_RENDER_GDI_UNAVAILABLE")
    dpi = max(1, math.ceil(edge * inch / max(right - left, bottom - top)))
    predicted = (math.ceil((right - left) * dpi / inch), math.ceil((bottom - top) * dpi / inch))
    if max(predicted) > 8192 or predicted[0] * predicted[1] > MAX_PIXELS:
        raise ValueError("NATIVE_ENTITY_RENDER_PIXELS_EXCEEDED")
    with Image.open(io.BytesIO(raw)) as metafile:
        if metafile.format != "WMF":
            raise ValueError("NATIVE_ENTITY_WMF_FORMAT_INVALID")
        metafile.load(dpi=dpi)
        if max(metafile.size) < edge or metafile.width * metafile.height > MAX_PIXELS:
            raise ValueError("NATIVE_ENTITY_RENDER_RESOLUTION_INVALID")
        image = metafile.convert("RGB")
    mask = image.convert("L").point(lambda value: 255 if value < 250 else 0)
    ink_bounds = mask.getbbox()
    negative_only = ink_bounds is None and has_no_paint_records(raw)
    if ink_bounds is None and not negative_only:
        raise ValueError("NATIVE_ENTITY_RENDER_EMPTY")
    # This artifact locates selected entities. Raw CAD imagery still owns visual
    # fidelity; cropped pen edges in WMF may touch this diagnostic's boundary.
    white = Image.new("RGB", image.size, "white")
    if ImageChops.difference(image, white).getbbox() is None and not negative_only:
        raise ValueError("NATIVE_ENTITY_RENDER_EMPTY")
    with output.open("xb") as stream:
        image.save(stream, format="PNG")
    if digest(source.read_bytes()) != expected:
        raise ValueError("NATIVE_ENTITY_WMF_CHANGED_DURING_RENDER")
    return {
        "contract": "cader-native-entity-raster/1",
        "source_sha256": expected,
        "png_sha256": digest(output.read_bytes()),
        "width": image.width,
        "height": image.height,
        "source_format": "placeable-WMF",
        "format": "PNG",
        "renderer": "Windows GDI via Pillow WMF",
        "dpi": dpi,
        "wmf_bounds": [left, top, right, bottom],
        "wmf_units_per_inch": inch,
        "foreground_bounds": list(ink_bounds) if ink_bounds else None,
        "negative_only": negative_only,
        "negative_reason": "no-native-wmf-paint-records" if negative_only else None,
        "border_ink": bool(ink_bounds)
        and (
            ink_bounds[0] == 0
            or ink_bounds[1] == 0
            or ink_bounds[2] == image.width
            or ink_bounds[3] == image.height
        ),
        "authority": "Native selection identity aid; not raw CAD screenshot or visual acceptance",
        "interpolated_source_image": False,
        "pixel_to_cad": None,
        "cad_verified_by_renderer": False,
        "quality_accepted": False,
    }


def main() -> None:
    request_path, report_path = map(Path, sys.argv[1:])
    request = json.loads(request_path.read_text(encoding="utf-8"))
    result = render(request)
    with report_path.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
