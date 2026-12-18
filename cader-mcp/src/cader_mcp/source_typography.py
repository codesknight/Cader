"""Read-only source ink bounds, not OCR text, CAD authority or acceptance."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def _cut_ink_diagnostic(components, ink, inside, cut, origin, bounds):
    """Numeric contacts of already rejected components, never a label or new box."""
    import numpy as np

    left, top = origin
    x, y, a, b = bounds
    mask = np.isin(components, list(cut)) & inside & (ink > 127)
    crop = mask[y - top : b - top, x - left : a - left]
    contacts = []
    for side, offsets in [
        ("top", np.flatnonzero(crop[0, :])),
        ("right", np.flatnonzero(crop[:, -1])),
        ("bottom", np.flatnonzero(crop[-1, :])),
        ("left", np.flatnonzero(crop[:, 0])),
    ]:
        count = int(offsets.size)
        if side in ["top", "bottom"]:
            samples = [[x + int(n), y if side == "top" else b - 1] for n in offsets[:16]]
        else:
            samples = [[x if side == "left" else a - 1, y + int(n)] for n in offsets[:16]]
        contacts.append({"side": side, "count": count, "samples": samples, "truncated": count > 16})
    return {
        "contract": "source-cut-ink-boundary/1",
        "coordinate_system": "original-source-pixels",
        "connectivity": 8,
        "max_halo_pixels": 3,
        "cut_component_count": len(cut),
        "cut_foreground_pixels": int(np.count_nonzero(mask)),
        "sample_limit": 16,
        "boundary_contacts": contacts,
        "source_approved": False,
        "quality_accepted": False,
    }


def inspect_text_ink(image, item):
    import cv2
    import numpy as np

    x, y, a, b = item["bounds"]
    height, width = image.shape
    if (
        any(type(v) is not int for v in [x, y, a, b])
        or not (0 <= x < a <= width and 0 <= y < b <= height)
        or item["rotation"] not in [0, 90, 180, 270]
    ):
        raise ValueError("SOURCE_TEXT_INK_FRAME_INVALID")
    left, top, right, bottom = max(0, x - 3), max(0, y - 3), min(width, a + 3), min(height, b + 3)
    patch = image[top:bottom, left:right]
    _, ink = cv2.threshold(patch, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    _, components = cv2.connectedComponents((ink > 127).astype(np.uint8), 8)
    inside = np.zeros_like(ink, dtype=bool)
    inside[y - top : b - top, x - left : a - left] = True
    cut = (
        set(np.unique(components[inside & (ink > 127)]))
        & set(np.unique(components[~inside & (ink > 127)]))
    ) - {0}
    yy, xx = np.where((ink > 127) & inside)
    bounds = (
        [
            int(xx.min()) + left,
            int(yy.min()) + top,
            int(xx.max()) + left + 1,
            int(yy.max()) + top + 1,
        ]
        if len(xx)
        else None
    )
    clear = not cut and len(xx) >= 3 and bounds[2] > bounds[0] and bounds[3] > bounds[1]
    result = {
        "id": item["id"],
        "original_bounds": item["bounds"],
        "ink_bounds": bounds if clear else None,
        "rotation": item["rotation"],
        "status": "clear" if clear else "uncertain",
        "reason": "ISOLATED_SOURCE_INK" if clear else "CUT_CONNECTED_INK_OR_EMPTY",
        "rectangle_sha256": hashlib.sha256(image[y:b, x:a].tobytes()).hexdigest(),
        "foreground_pixels": len(xx),
    }
    if cut:
        result["cut_ink_diagnostic"] = _cut_ink_diagnostic(
            components, ink, inside, cut, (left, top), (x, y, a, b)
        )
    return result


def inspect_payload(payload):
    import cv2
    import numpy as np

    data = Path(payload["source_path"]).read_bytes()
    source = hashlib.sha256(data).hexdigest()
    if source != payload["source_sha256"]:
        raise ValueError("SOURCE_TEXT_INK_IMAGE_CHANGED")
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None or not 0 < image.size <= 50_000_000:
        raise ValueError("SOURCE_TEXT_INK_IMAGE_INVALID")
    items = payload["items"]
    if not items or len(items) > 256 or len({i["id"] for i in items}) != len(items):
        raise ValueError("SOURCE_TEXT_INK_ITEMS_INVALID")
    return {
        "contract": "cader-source-typography/1",
        "source_sha256": source,
        "method": "isolated-ocr-ink-bounds/1",
        "items": [inspect_text_ink(image, i) for i in items],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    result = inspect_payload(json.loads(Path(args.input).read_text(encoding="utf-8")))
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
