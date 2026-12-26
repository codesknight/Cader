"""Check A3 monochrome plots of the synthetic repair demo only, at 216 dpi."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium

# Fixed from the test design in millimetres. Never fit the mask to the observed edit.
GAPS = {"branch": (176, 205, 176, 211), "terminal": (360, 93, 366, 93)}


def render(file):
    with pdfium.PdfDocument(file) as doc:
        if len(doc) != 1:
            raise ValueError("expected one plot")
        page = doc[0]
        width, height = page.get_size()
        if abs(width * 25.4 / 72 - 420) > 1 or abs(height * 25.4 / 72 - 297) > 1:
            raise ValueError("expected landscape A3")
        image = page.render(scale=3)
        try:
            pixels = np.asarray(image.to_pil().convert("RGB"))
            if np.ptp(pixels, axis=-1).max() > 2:
                raise ValueError("expected monochrome")
            return pixels.copy()
        finally:
            image.close()


def compare(name, before, fixed, restored):
    if before.shape != fixed.shape or before.shape != restored.shape:
        raise ValueError("different raster sizes")
    if not np.array_equal(before, restored):
        raise ValueError("rollback changed printed output")
    left, bottom, right, top = GAPS[name]
    height, width = before.shape[:2]
    x = (np.arange(width) + 0.5) * 420 / width
    y = 297 - (np.arange(height) + 0.5) * 297 / height
    changed = np.any(before != fixed, axis=-1)
    rows, cols = np.nonzero(changed)
    if not len(rows):
        raise ValueError("no printed change")
    if (
        x[cols].min() < left - 0.75
        or x[cols].max() > right + 0.75
        or y[rows].min() < bottom - 0.75
        or y[rows].max() > top + 0.75
    ):
        raise ValueError("printed change outside expected gap")

    # Allow for the printed node and line caps. Inspect every internal scan line.
    vertical = left == right
    across = abs(x - left) <= 0.5 if vertical else abs(y - bottom) <= 0.5
    along = (
        (y > bottom + 1.5) & (y < top - 1.5)
        if vertical
        else (x > left + 1.5) & (x < right - 1.5)
    )
    if not np.any(along) or not np.any(across):
        raise ValueError("insufficient raster resolution")

    def ink(pixels, section):
        strip = pixels[section][:, across] if vertical else pixels[across][:, section]
        return (strip.min(axis=2) < 128).any(axis=1 if vertical else 0)

    span = (y > bottom) & (y < top) if vertical else (x > left) & (x < right)
    if ink(before, along).any() or not ink(fixed, span).all():
        raise ValueError("gap not visibly restored")
    return {
        "changed_pixels": len(rows),
        "outside_pixels": 0,
        "rollback_pixels": 0,
        "repaired_slices": int(span.sum()),
        "size": [width, height],
    }


def report(directory):
    results = {}
    reference = None
    for case in GAPS:
        paths = [directory / f"{case}-{s}.pdf" for s in ("before", "fixed", "restored")]
        before, fixed, restored = map(render, paths)
        results[case] = compare(case, before, fixed, restored)
        results[case]["pdf_sha256"] = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths
        }
        if reference is not None and not np.array_equal(fixed, reference):
            raise ValueError("repairs differ on paper")
        reference = fixed
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(report(parser.parse_args().directory), indent=2))
