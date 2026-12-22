"""P2 paired synthetic masks and registered source crops, local only."""

import gzip
import hashlib
import json
import math
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageChops, ImageDraw, ImageFont
from PIL.ImageFilter import MaxFilter

from cader_mcp.corpus_benchmark import (
    align,
    checked,
    digest,
    load_rows,
    projected,
    raster,
    save_line,
)
from cader_mcp.corpus_extract import eligible


def vectors(folder, meta):
    path = folder / "vectors" / (meta["id"] + ".json.gz")
    if digest(path) != meta["sha256"]:
        raise ValueError("changed vectors")
    return json.loads(gzip.decompress(path.read_bytes()))


def audited(index, cache, folder):
    allowed = {r["key"]: (r, group) for r, group in eligible(index, cache)}
    inventory = load_rows(folder / "inventory.jsonl")
    if len(inventory) != len(allowed) or {x["key"] for x in inventory} != set(allowed):
        raise ValueError("incomplete inventory")
    result = []
    for entry in inventory:
        row, group = allowed[entry["key"]]
        if entry["id"] != row["dxf_sha256"] or group != entry["family"]:
            raise ValueError("source changed")
        if entry["status"] == "ok":
            result.append((entry, row))
    return result


@lru_cache(maxsize=128)
def font_at(path, size):
    return ImageFont.truetype(str(path), size)


@lru_cache(maxsize=2)
def charset(path):
    with TTFont(str(path), fontNumber=0) as font:
        return set(font.getBestCmap())


def glyph(label, transform, font):
    text = label["value"].strip()
    angle = label["rotation"] % 360
    h = round(label["height"] * transform[0])
    factor = label["width"]
    if (
        not 15 <= h <= 90
        or not 1 <= len(text) <= 20
        or not 0.4 <= factor <= 2
        or not text.isprintable()
        or any(ord(c) not in charset(font) for c in text)
        or abs(angle - round(angle / 90) * 90) > 0.001
    ):
        return None
    face = font_at(font, h)
    x0, y0, x1, y1 = face.getbbox(text)
    if x1 <= x0 or y1 <= y0:
        return None
    w = round((x1 - x0) * h / (y1 - y0) * factor)
    if not 4 <= w <= 480:
        return None
    shape = Image.new("L", (x1 - x0, y1 - y0))
    ImageDraw.Draw(shape).text((-x0, -y0), text, fill=255, font=face)
    shape = shape.resize((w, h), Image.Resampling.LANCZOS).point(lambda v: 255 if v >= 128 else 0)
    align_name = label["align"]
    dx = (
        w
        if "RIGHT" in align_name
        else w / 2
        if "CENTER" in align_name or align_name == "MIDDLE"
        else 0
    )
    dy = 0 if "TOP" in align_name else h / 2 if "MIDDLE" in align_name else h
    a = math.radians(angle)
    center = projected(label["anchor"], transform) + [
        math.cos(a) * (w / 2 - dx) + math.sin(a) * (h / 2 - dy),
        -math.sin(a) * (w / 2 - dx) + math.cos(a) * (h / 2 - dy),
    ]
    shape = shape.rotate(round(angle / 90) * 90, expand=True)
    return shape, tuple(round(c - s / 2) for c, s in zip(center, shape.size, strict=True))


def masks(ink, shape, origin, h, segments, bounds):
    x, y = origin
    pad = max(20, round(h * 1.25))
    box = (x - pad, y - pad, x + shape.width + pad, y + shape.height + pad)
    x0, y0, x1, y1 = box
    if x0 < 0 or y0 < 0 or x1 > ink.width or y1 > ink.height:
        return None
    left, top, right, bottom = bounds
    which = (left < x1) & (right >= x0) & (top < y1) & (bottom >= y0)
    if not which.any():
        return None
    geometry = Image.new("L", (x1 - x0, y1 - y0))
    draw = ImageDraw.Draw(geometry)
    for segment in segments[which] - [x0, y0]:
        draw.line(
            segment.round().astype(int).ravel().tolist(), fill=255, width=max(1, round(h / 14))
        )
    if not geometry.getbbox() or not shape.getbbox():
        return None
    source = ink.crop(box)
    if not source.crop((pad, pad, pad + shape.width, pad + shape.height)).getbbox():
        return None
    text = Image.new("L", geometry.size)
    text.paste(shape, (pad, pad))
    return source, geometry, text, box


def relation(geometry, text):
    intersection = ImageChops.darker(geometry, text)
    if intersection.getbbox():
        return "overlap"
    if ImageChops.darker(geometry, text.filter(MAX_FILTER)).getbbox():
        return "near"
    return "separate"


MAX_FILTER = MaxFilter(7)


def paired(source, geometry, text):
    mixed = ImageChops.lighter(geometry, text)
    return Image.merge("RGB", (text, geometry, mixed)), source


def build_sheet(args):
    root, folder, output, font, meta, row = args
    doc = vectors(folder, meta)
    key = meta["id"]
    result = {"id": key, "family": meta["family"]}
    if len(doc["lines"]) < 80:
        return {**result, "status": "few_segments"}
    ink = raster(checked(root, row, "png"))
    try:
        t, support, n, _ = align(doc["lines"], ink)
    except ValueError as exc:
        if str(exc) not in {"no_frame", "few_segments", "registration", "degenerate_frame"}:
            raise
        return {**result, "status": str(exc)}
    # Use all projected strokes, including short curved elements excluded from fit scoring.
    segments = projected(doc["lines"], t)
    bounds = (*segments.min(axis=1).T, *segments.max(axis=1).T)
    result.update(status="registered", transform=t, support=support, probes=n)
    instances = []
    for block in doc["blocks"]:
        start, end = block["range"]
        if end - start < 2 or end - start > 400:
            continue
        part = segments[start:end]
        extent = np.ptp(part.reshape(-1, 2), axis=0)
        if min(extent) < 8 or max(extent) > 640:
            continue
        samples = part[:, :1] + np.diff(part, axis=1) * np.linspace(0.1, 0.9, 5)[None, :, None]
        a, b = np.floor(samples.min(axis=(0, 1))).astype(int) - 3
        c, d = np.ceil(samples.max(axis=(0, 1))).astype(int) + 4
        if a < 0 or b < 0 or c > ink.width or d > ink.height:
            continue
        local = np.asarray(ink.crop((int(a), int(b), int(c), int(d))).filter(MAX_FILTER))
        x, y = np.rint(samples.reshape(-1, 2)).astype(int).T
        score = float(np.mean(local[y - b, x - a] > 100))
        if score >= 0.9:
            instances.append([block["handle"], score])
    result["supported_blocks"] = instances
    quota = Counter()
    samples = []
    dest = output / key
    labels = sorted(
        doc["labels"], key=lambda item: hashlib.sha256(item["handle"].encode()).digest()
    )
    for label in labels:
        if len(samples) >= 36:
            break
        rendered = glyph(label, t, font)
        if rendered is None:
            continue
        shape, at = rendered
        h = round(label["height"] * t[0])
        item = masks(ink, shape, at, h, segments, bounds)
        if item is None:
            continue
        source, geometry, text, box = item
        kind = relation(geometry, text)
        if quota[kind] >= ({"overlap": 16, "near": 10, "separate": 12}[kind]):
            continue
        if any(s["label"]["value"] == label["value"] for s in samples):
            continue
        rgb, real = paired(source, geometry, text)
        path = dest / f"{len(samples):03}.png"
        dest.mkdir(exist_ok=True)
        # RGBA is intentionally avoided: the source is not an alpha channel.
        packed = Image.new("L", (rgb.width * 4, rgb.height))
        for i, tile in enumerate((real, *rgb.split())):
            packed.paste(tile, (i * rgb.width, 0))
        packed.save(path)
        samples.append(
            {
                "file": path.relative_to(output).as_posix(),
                "sha256": digest(path),
                "label": label,
                "box": box,
                "relation": kind,
            }
        )
        quota[kind] += 1
    result["samples"] = samples
    return result


def build(root, index, cache, folder, font):
    root = root.resolve(strict=True)
    pool = audited(index, cache, folder)
    if folder.resolve().is_relative_to(root):
        raise ValueError("output inside dataset")
    output = folder / "layers"
    output.mkdir(exist_ok=False)
    with (
        (output / "sheets.jsonl").open("x", encoding="utf-8") as stream,
        ProcessPoolExecutor(max_workers=2) as executor,
    ):
        statuses = Counter()
        for item in executor.map(
            build_sheet, ((root, folder, output, font, m, r) for m, r in pool)
        ):
            save_line(stream, item)
            statuses[item["status"]] += 1
            if statuses.total() % 50 == 0:
                stream.flush()
                print(statuses.total(), statuses, flush=True)
    print(statuses)
