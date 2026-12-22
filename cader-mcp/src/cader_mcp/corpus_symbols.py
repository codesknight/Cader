"""Shape-normalized, traceable block prototypes for local review."""

import hashlib
import json
from collections import defaultdict

import numpy as np
from PIL import Image, ImageDraw

from cader_mcp.corpus_benchmark import save_line
from cader_mcp.corpus_layers import vectors


def canonical(lines):
    """Translation, uniform scale and quarter-turn normalization. Keep reflections."""
    xy = np.asarray(lines, dtype=float)
    if not len(xy):
        return None
    low = xy.min(axis=(0, 1))
    high = xy.max(axis=(0, 1))
    size = high - low
    if max(size) <= 0 or min(size) < max(size) / 12:
        return None
    center = (low + high) / 2
    unit = (xy - center) / max(size)
    variants = []
    for _ in range(4):
        quantized = np.rint(1000 * unit).astype(int).tolist()
        edges = sorted({tuple(sorted((tuple(a), tuple(b)))) for a, b in quantized if a != b})
        variants.append(edges)
        unit = unit[..., ::-1] * [-1, 1]
    edges = min(variants)
    if len(edges) < 2:
        return None
    key = hashlib.sha256(json.dumps(edges, separators=(",", ":")).encode()).hexdigest()[:24]
    return key, edges, center.tolist(), float(max(size)), variants.index(edges)


def preview(edges, side):
    image = Image.new("L", (side, side), 255)
    draw = ImageDraw.Draw(image)
    for line in np.array(edges) * (side - 16) / 1000 * [1, -1] + side / 2:
        draw.line(line.round().astype(int).ravel().tolist(), 0, width=max(1, side // 110))
    return image


def contact(folder, items):
    for page, start in enumerate(range(0, len(items), 100)):
        image = Image.new("L", (1000, 1100), 245)
        draw = ImageDraw.Draw(image)
        for i, entry in enumerate(items[start : start + 100]):
            x, y = (i % 10) * 100, (i // 10) * 110
            image.paste(preview(entry["edges"], 92), (x, y))
            draw.text((x + 2, y + 93), str(start + i), fill=0)
        image.save(folder / f"page-{page:02}.png")


def library(folder, inventory, sheets):
    results = defaultdict(list)
    shapes = {}
    supported = {s["id"]: dict(s.get("supported_blocks", [])) for s in sheets}
    for entry in inventory:
        if entry["status"] != "ok":
            continue
        data = vectors(folder, entry)
        for block in data["blocks"]:
            start, end = block["range"]
            if not 2 <= end - start <= 400 or set(block["omitted"]) - {
                "TEXT",
                "MTEXT",
                "ATTDEF",
                "POINT",
            }:
                continue
            result = canonical(data["lines"][start:end])
            if not result:
                continue
            key, edges, center, size, turn = result
            shapes[key] = edges
            results[key].append(
                {
                    "source": entry["id"],
                    "block": block,
                    "turns": turn,
                    "center": center,
                    "size": size,
                    "support": supported[entry["id"]].get(block["handle"]),
                }
            )
    items = []
    for key, instances in results.items():
        items.append(
            {
                "id": key,
                "edges": shapes[key],
                "instances": len(instances),
                "registered": sum(i["support"] is not None for i in instances),
                "drawings": len({i["source"] for i in instances}),
            }
        )
    items.sort(key=lambda i: (-i["registered"], -i["instances"], i["id"]))
    output = folder / "symbols"
    output.mkdir(exist_ok=False)
    with (
        (output / "shapes.jsonl").open("x", encoding="utf-8") as stream,
        (output / "instances.jsonl").open("x", encoding="utf-8") as links,
    ):
        for item in items:
            save_line(stream, item)
            for instance in results[item["id"]]:
                save_line(links, {"shape": item["id"], **instance})
    contact(output, items)
    return items
