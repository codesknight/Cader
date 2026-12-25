"""PDF page space is a printed sheet, never an inferred model-space scale."""

import math

from .engineering import raster_dxf, write

MM = 25.4 / 72


def _valid(c):
    return c["text"].isprintable() and not c["text"].startswith(("(cid:", "\ufffd"))


def _labels(page, doc, unit):
    fonts = {}
    boxes = []
    model = doc.modelspace()
    for word in page.extract_words(
        return_chars=True, extra_attrs=["fontname"], x_tolerance_ratio=0.24, expand_ligatures=False
    ):
        chars = word["chars"]
        if not all(map(_valid, chars)):
            continue
        a, b, *_ = chars[0]["matrix"]
        length = math.hypot(a, b)
        if not length:
            continue
        # Rotated vertical labels can arrive sorted top-to-bottom. Use the PDF baseline.
        chars = sorted(chars, key=lambda c: a * c["matrix"][4] + b * c["matrix"][5])
        text = "".join(c["text"] for c in chars)
        if not text.strip() or "%<" in text or "%%" in text or "\\U+" in text:
            continue
        first = chars[0]
        x, y = first["matrix"][4:]
        height = max(0.01, first["height"] if abs(a) >= abs(b) else first["width"])
        font = first["fontname"]
        if font not in fonts:
            name = f"PDF_{len(fonts) + 1}"
            fonts[font] = name
            doc.styles.add(
                name, font="simhei.ttf" if any(ord(c) > 255 for c in text) else "arial.ttf"
            )
        advance = sum(abs(c["adv"]) for c in chars) * length
        width = sum(1 if ord(c) > 255 else 0.6 for c in text)
        model.add_text(
            text,
            dxfattribs=dict(
                layer="PDF_TEXT",
                style=fonts[font],
                insert=(x * unit, y * unit),
                rotation=math.degrees(math.atan2(b, a)) % 360,
                width=max(0.1, min(5.0, advance / (height * width))),
                height=height * unit * 0.72,
            ),
        )
        boxes.append([word[key] for key in ("x0", "top", "x1", "bottom")])
    return boxes, fonts


def _paths(page, doc, unit):
    model = doc.modelspace()
    x0, top = page.mediabox[:2]

    def point(p):
        return (p[0] - x0) * unit, (page.height + top - p[1]) * unit

    dropped = 0
    for item in (*page.lines, *page.rects, *page.curves):
        attrs = dict(layer="PDF_LINES" if item.get("stroke") else "PDF_BOUNDARY")
        start = last = None
        for cmd, *points in item.get("path", ()):
            end = point(points[-1]) if points else start
            if cmd == "m":
                start = end
            elif cmd in ("l", "h") and last and end:
                if last != end:
                    model.add_line(last, end, dxfattribs=attrs)
            elif cmd in ("c", "v", "y") and last and end:
                controls = [point(p) for p in points[:-1]]
                if cmd == "v":
                    controls.insert(0, last)
                if cmd == "y":
                    controls.append(end)
                model.add_open_spline([last, *controls, end], degree=3, dxfattribs=attrs)
            else:
                dropped += 1
            last = end
    return dropped


def _render(page, folder):
    scale = min(3.0, math.sqrt(14_000_000 / (page.width * page.height)))
    if max(page.width, page.height) * scale > 32000:
        raise ValueError("extreme PDF aspect ratio")
    image = page.to_image(resolution=72 * scale, force_mediabox=True, antialias=True).original
    image.save(folder / "page.png")
    return image, scale


def _mixed(page, doc, unit, folder, boxes):
    """Rasterize only for embedded images. Subtract already decoded labels."""
    import ezdxf
    from ezdxf import xref
    from ezdxf.math import Matrix44
    from PIL import Image, ImageDraw

    rendered, scale = _render(page, folder)
    ox, oy = page.mediabox[:2]
    mask = Image.new("L", rendered.size, 0)
    draw = ImageDraw.Draw(mask)
    for i in page.images:
        draw.rectangle(
            (
                (i["x0"] - ox) * scale,
                (i["top"] - oy) * scale,
                (i["x1"] - ox) * scale,
                (i["bottom"] - oy) * scale,
            ),
            fill=255,
        )
    for x, y, r, b in boxes:
        draw.rectangle(
            (
                (x - ox) * scale - 2,
                (y - oy) * scale - 2,
                (r - ox) * scale + 2,
                (b - oy) * scale + 2,
            ),
            fill=0,
        )
    pixels = Image.new("RGB", rendered.size, "white")
    pixels.paste(rendered, mask=mask)
    if pixels.convert("L").getextrema()[0] >= 224:
        return False
    image = folder / "regions.png"
    pixels.save(image)
    source = ezdxf.readfile(raster_dxf(image, folder / "raster"))
    transform = Matrix44.chain(
        Matrix44.scale(unit / scale), Matrix44.translate(0, page.height * unit, 0)
    )
    for entity in source.modelspace():
        entity.transform(transform)
    xref.load_modelspace(source, doc, conflict_policy=xref.ConflictPolicy.XREF_PREFIX)
    return True


def _page(page, folder):
    import ezdxf

    unit = MM * float(page.page_obj.attrs.get("UserUnit", 1))
    if not math.isfinite(unit) or not 0 < unit <= 75000 * MM or min(page.width, page.height) <= 0:
        raise ValueError("invalid PDF page size")
    doc = ezdxf.new("R2010", units=4)
    for name in ("PDF_TEXT", "PDF_LINES", "PDF_BOUNDARY"):
        doc.layers.add(name)
    boxes, fonts = _labels(page, doc, unit)
    lost = _paths(page, doc, unit)
    warnings = ["paper_space_scale", "font_substitution_and_outline_fills"]
    route = dict(
        strategy="pdf-vector",
        ocr=False,
        review=True,
        units="mm",
        paper_mm=[page.width * unit, page.height * unit],
        page=page.page_number,
        coordinates="bottom-left, x right, y up",
        warnings=warnings,
    )
    if not boxes and not len(doc.modelspace()) and not page.images and not page.chars:
        raise ValueError("blank or unsupported PDF page")
    if not boxes and not len(doc.modelspace()) and (page.images or page.chars):
        image, scale = _render(page, folder)
        route.update(
            strategy="pdf-raster",
            ocr=True,
            units="pixel",
            image_size=list(image.size),
            mm_per_pixel=unit / scale,
            coordinates="top-left, x right, y up",
        )
        warnings.append("raster_page_inferred_geometry")
        return raster_dxf(folder / "page.png", folder / "raster"), route
    if page.images:
        route["strategy"] = "pdf-mixed"
        route["ocr"] = _mixed(page, doc, unit, folder, boxes)
        warnings.append("check_embedded_image_overlaps")
    if (not boxes and not route["ocr"]) or any(
        not _valid(c) and not c["text"].isspace() for c in page.chars
    ):
        # Preserve authoritative vectors even where lettering has become outlines.
        # Keep uncertain OCR as proposals; never write duplicate lettering over paths.
        import shutil

        from .engineering import digest
        from .sheet_ocr import read

        if not (folder / "page.png").exists():
            _render(page, folder)
        sha = digest(folder / "page.png")
        key = "B" + sha[:12]
        shutil.copyfile(folder / "page.png", folder / (key + ".png"))
        read((folder, dict(id=key, sha256=sha), folder))
        route["proposals"] = key + ".json"
        route["ocr"] = True
        warnings.append("outline_ocr_proposals_only")
    if lost:
        warnings.append("unsupported_path_operators")
    path = folder / "vectors.dxf"
    write(folder / "fonts.json", fonts)
    doc.saveas(path)
    return path, route


def convert(source, folder, page_number):
    import pdfplumber

    with pdfplumber.open(source) as pdf:
        pages = pdf.pages
        if page_number is None and len(pages) > 50:
            raise ValueError("select one page of a large PDF")
        if page_number is not None and not 1 <= page_number <= len(pages):
            raise ValueError("page outside document")
        for page in [pages[page_number - 1]] if page_number else pages:
            private = folder / f"pdf-{page.page_number}"
            private.mkdir()
            try:
                yield page.page_number, *_page(page, private)
            finally:
                page.close()
