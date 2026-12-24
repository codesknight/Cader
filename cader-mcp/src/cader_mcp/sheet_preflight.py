"""Source-only warnings before OCR and native writing. No attempt to guess missing text."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def _rings(ink):
    # Overlapping tiles bound the memory used by contour trees on dense sheets.
    height, width = ink.shape
    for top in range(0, height, 1024):
        for left in range(0, width, 1024):
            v, u = max(0, top - 68), max(0, left - 68)
            tile = ink[v : top + 1092, u : left + 1092]
            contours, tree = cv2.findContours(tile, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
            if tree is None:
                continue
            for i, (_, _, child, parent) in enumerate(tree[0].tolist()):
                if parent >= 0 or child < 0 or tree[0, child, 0] >= 0:
                    continue
                x, y, w, h = cv2.boundingRect(contours[i])
                if not (
                    left <= u + x < left + 1024
                    and top <= v + y < top + 1024
                    and 6 <= min(w, h) <= max(w, h) <= 64
                    and min(w, h) >= 0.37 * max(w, h)
                ):
                    continue
                # Distinguish rectangular missing glyphs from round holes in digits.
                if cv2.contourArea(contours[i]) < 0.90 * (w - 1) * (h - 1):
                    continue
                a, b, d, e = cv2.boundingRect(contours[child])
                if d < 4 or e < 4 or cv2.contourArea(contours[child]) < 0.86 * (d - 1) * (e - 1):
                    continue
                if abs(2 * (a - x) + d - w) > 2 or abs(2 * (b - y) + e - h) > 2:
                    continue
                if ink[b + 1 : b + e - 1, a + 1 : a + d - 1].any():
                    continue
                yield x + u, y + v, w, h


def repeated_boxes(ink):
    """Require three or more similar aligned rectangular rings with regular spacing."""
    rings = []
    for ring in _rings(ink):
        if len(rings) >= 20000:
            return [], True
        rings.append(ring)
    boxes = []
    for vertical in (False, True):
        parts = [(y, x, h, w) if vertical else (x, y, w, h) for x, y, w, h in rings]
        bands = {}
        for x, y, w, h in sorted(parts):
            if w > 1.18 * h:
                continue
            key = (2 * y + h) // 6
            best = None
            for band in range(key - 1, key + 2):
                for chain in bands.get(band, [])[-16:]:
                    a, b, d, e = chain[-1]
                    if (
                        0 < x - a - d <= max(5, 0.86 * w)
                        and abs(b - y) <= 2
                        and abs(w - d) <= 2
                        and abs(h - e) <= 2
                        and (len(chain) == 1 or abs(x - 2 * a + chain[-2][0]) <= 2)
                    ):
                        best = chain
                        break
                if best:
                    break
            if best is None:
                best = []
                bands.setdefault(key, []).append(best)
            best.append((x, y, w, h))
        for group in bands.values():
            for chain in group:
                if len(chain) < 3:
                    continue
                x, y, w, h = chain[0]
                a, b, d, e = chain[-1]
                box = [x, min(y, b), a + d, max(y + h, b + e)]
                if vertical:
                    box = [box[1], box[0], box[3], box[2]]
                boxes.append(dict(box=box, count=len(chain), vertical=vertical))
    return sorted(boxes, key=lambda c: -c["count"]), False


def preflight(ink, labels=()):
    if ink.ndim != 2 or ink.size > 64_000_000 or not ink.size:
        raise ValueError("invalid preflight input")
    rings, truncated = repeated_boxes(ink)
    heights = []
    invalid = 0
    for label in labels:
        invalid += int(any(ch in label["text"] for ch in "\ufffd\u25a1\u25af"))
        x, y = zip(*label["quad"], strict=True)
        size = min(max(x) - min(x) + 1, max(y) - min(y) + 1)
        if 0 < size <= 256:
            heights.append(int(size))
    warnings = []
    # Small counts can be real circuit symbols or a run of printed zeros.
    if len(rings) >= 4 and sum(r["count"] for r in rings) >= 24:
        warnings.append("possible_placeholder_runs")
    if invalid:
        warnings.append("invalid_or_box_characters")
    if truncated:
        warnings.append("contour_limit")
    if not heights:
        warnings.append("no_text_size_evidence")
    elif sum(h < 14 for h in heights) >= max(1, 0.2 * len(heights)):
        warnings.append("small_text")
    return dict(
        warnings=warnings,
        possible_runs=len(rings),
        runs=rings[:256],
        ring_glyphs=sum(t["count"] for t in rings),
        invalid_lines=invalid,
        measured=len(heights),
        under_14px=sum(h < 14 for h in heights),
        median_short_edge=float(np.median(heights)) if heights else None,
        scope="raster_risk_only",
    )


def intersects(label, report):
    # OCR vertices are inclusive. Contour boxes have exclusive right/bottom.
    xs, ys = zip(*label["quad"], strict=True)
    x, y, r, b = min(xs), min(ys), max(xs) + 1, max(ys) + 1
    for record in report["runs"]:
        a, c, d, e = record["box"]
        if max(0, min(d, r) - max(a, x)) * max(0, min(e, b) - max(c, y)) >= 0.4 * (r - x) * (b - y):
            return True
    return False


def dxf_preflight(doc):
    """Check native TEXT including block definitions, counting definitions only once."""
    from ezdxf.addons.drawing import RenderContext
    from ezdxf.fonts import fonts

    from .corpus_render_audit import glyph_audit

    ctx = RenderContext(doc)
    unavailable = set()
    styles = set()
    for style in doc.styles:
        name = style.dxf.name.casefold()
        styles.add(name)
        for property_name in ("font", "bigfont"):
            filename = style.dxf.get(property_name, "")
            if filename and not fonts.font_manager.has_font(
                filename.replace("\\", "/").rsplit("/", 1)[-1]
            ):
                unavailable.add(name)
    fallback = 0
    unresolved = 0
    records = []
    for block in doc.blocks:
        for entity in block.query("TEXT"):
            style_name = entity.dxf.get("style", "Standard").casefold()
            fallback += int(style_name not in styles or style_name in unavailable)
            face = ctx.resolve_font(entity)
            if face is None:
                unresolved += 1
            else:
                records.append((style_name, face, entity.dxf.text))
    report, _ = glyph_audit(records)
    return dict(
        report,
        unresolved_font=unresolved,
        unavailable_style_or_font=fallback,
        scope="local_renderer_text_definitions",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--ocr", action="store_true", help="Measure PNG text sizes with RapidOCR")
    args = parser.parse_args()
    path = args.source
    if path.suffix.lower() == ".dxf":
        import ezdxf

        result = dxf_preflight(ezdxf.readfile(path))
    else:
        import hashlib
        import tempfile

        from .sheet_benchmark import load_sheet
        from .sheet_ocr import read

        if path.suffix.lower() != ".png" or path.stat().st_size > 64 * 1024**2:
            parser.error("PNG or DXF required")
        raw = path.read_bytes()
        if (
            raw[:8] != b"\x89PNG\r\n\x1a\n"
            or int.from_bytes(raw[16:20], "big") * int.from_bytes(raw[20:24], "big") > 64_000_000
        ):
            parser.error("invalid image")
        digest = hashlib.sha256(raw).hexdigest()
        item = dict(id="B" + digest[:12], sha256=digest)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / (item["id"] + ".png")).write_bytes(raw)
            ink = load_sheet(root, item)
            labels = []
            if args.ocr:
                read((root, item, root))
                labels = json.loads((root / (item["id"] + ".json")).read_bytes())["labels"]
            result = preflight(ink, labels)
    print(json.dumps(result))
