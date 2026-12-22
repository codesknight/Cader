"""P2 offline extraction from P0, excluding the entire frozen P1 holdout."""

import argparse
import gzip
import json
import logging
import math
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import ezdxf
from ezdxf.math import Vec3

from cader_mcp.corpus_benchmark import (
    checked,
    digest,
    load_rows,
    pool_for,
    save_line,
    verify,
)


def eligible(index, cache):
    benchmark = cache / "benchmark"
    cases = verify(benchmark)
    summary = json.loads((benchmark / "summary.json").read_bytes())
    if digest(index) != summary["index_sha256"]:
        raise ValueError("P0 index changed")
    rows, groups, _, aliases = pool_for(index, cache)
    by_key = {row["key"]: group for row, group in zip(rows, groups, strict=True)}
    reserved = {by_key[c["row"]["key"]] for c in cases}
    blocked = {row["group"] for row in rows if by_key[row["key"]] in reserved}
    expected = {r["key"] for r in rows + aliases if r["group"] in blocked}
    recorded = {r["key"] for r in load_rows(benchmark / "holdout.jsonl")}
    if expected != recorded or len(blocked) != summary["excluded_candidates"]:
        raise ValueError("holdout membership changed")
    return [(r, by_key[r["key"]]) for r in rows if r["key"] not in recorded]


def edges(entity):
    kind = entity.dxftype()
    if kind == "LINE":
        points = [entity.dxf.start, entity.dxf.end]
    elif kind in ("CIRCLE", "ARC"):
        start = entity.dxf.get("start_angle", 0) if kind == "ARC" else 0
        sweep = ((entity.dxf.end_angle - start) % 360 or 360) if kind == "ARC" else 360
        n = max(2, math.ceil(sweep / 10))
        points = list(entity.vertices(start + sweep * i / n for i in range(n + 1)))
    elif kind in ("POLYLINE", "LWPOLYLINE"):
        for e in entity.virtual_entities():
            yield from edges(e)
        return
    else:
        return
    for a, b in zip(points[:-1], points[1:], strict=True):
        if a.x != b.x or a.y != b.y:
            yield [[a.x, a.y], [b.x, b.y]]


def extract(doc):
    if any(len(layout) for layout in doc.layouts if layout.name != "Model"):
        raise ValueError("paper_space")
    if any(b.block.is_xref for b in doc.blocks):
        raise ValueError("external_reference")
    layers = {
        layer.dxf.name.casefold() for layer in doc.layers if layer.is_on() and not layer.is_frozen()
    }

    def visible(e):
        return e.dxf.layer.casefold() in layers and not e.dxf.get("invisible", 0)

    def expand(insert, depth, omitted):
        if depth > 8 or insert.mcount != 1 or insert.block() is None:
            raise ValueError("unsupported_insert")

        def skipped(e, reason):
            omitted[e.dxftype()] += 1

        for part in insert.virtual_entities(skipped_entity_callback=skipped):
            if not visible(part):
                continue
            if part.dxftype() == "INSERT":
                yield from expand(part, depth + 1, omitted)
            else:
                if part.dxftype() not in ("LINE", "CIRCLE", "ARC", "POLYLINE", "LWPOLYLINE"):
                    omitted[part.dxftype()] += 1
                yield from edges(part)

    lines, labels, blocks = [], [], []
    omitted = Counter()
    for entity in doc.modelspace():
        if not visible(entity):
            continue
        d = entity.dxf
        kind = entity.dxftype()
        if kind == "INSERT":
            start = len(lines)
            losses = Counter()
            for line in expand(entity, 1, losses):
                lines.append(line)
                if len(lines) > 150000:
                    raise ValueError("geometry_limit")
            blocks.append(
                {
                    "handle": d.handle,
                    "name": d.name,
                    "layer": d.layer,
                    "range": [start, len(lines)],
                    "matrix": list(entity.matrix44()),
                    "rotation": d.rotation,
                    "scale": [d.xscale, d.yscale],
                    "omitted": dict(losses),
                }
            )
            omitted.update(losses)
        elif kind == "TEXT":
            mode, anchor, _ = entity.get_placement()
            if (
                d.extrusion != Vec3(0, 0, 1)
                or d.text_generation_flag
                or d.oblique
                or mode.name in ("ALIGNED", "FIT")
                or not d.text.strip()
            ):
                omitted["TEXT"] += 1
                continue
            labels.append(
                {
                    "handle": d.handle,
                    "value": entity.plain_text(),
                    "raw": d.text,
                    "height": d.height,
                    "width": d.width,
                    "align": mode.name,
                    "anchor": [anchor.x, anchor.y],
                    "rotation": d.rotation,
                    "layer": d.layer,
                    "style": d.style,
                }
            )
        elif kind in ("LINE", "CIRCLE", "ARC", "LWPOLYLINE", "POLYLINE"):
            lines.extend(edges(entity))
        else:
            omitted[kind] += 1
    return {"lines": lines, "labels": labels, "blocks": blocks, "omitted": dict(omitted)}


def process(args):
    root, row, group, folder = args
    logging.disable(logging.CRITICAL)
    name = row["dxf_sha256"]
    meta = {"id": name, "family": group, "key": row["key"]}
    if row["entity_count"] > 12000:
        return {**meta, "status": "entity_limit"}
    if not (row["types"].get("INSERT") or row["types"].get("TEXT")):
        return {**meta, "status": "no_targets"}
    checked(root, row, "dxf")
    data = json.loads(checked(root, row, "json"))
    try:
        doc = ezdxf.readfile(root / row["paths"]["dxf"][0])
        if Counter(e.dxftype() for e in doc.modelspace()) != Counter(row["types"]):
            return {**meta, "status": "types_changed"}
        if Counter(e.dxf.text for e in doc.modelspace().query("TEXT")) != Counter(
            e["content"] for e in data["entities"] if e["type"] == "TEXT"
        ):
            return {**meta, "status": "text_changed"}
        result = extract(doc)
        raw = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
    except (
        ezdxf.DXFError,
        ValueError,
        ArithmeticError,
        IndexError,
        KeyError,
        RecursionError,
    ) as error:
        reason = (
            str(error)
            if str(error)
            in {"geometry_limit", "unsupported_insert", "paper_space", "external_reference"}
            else type(error).__name__
        )
        return {**meta, "status": reason}
    path = folder / (name + ".json.gz")
    with gzip.open(path, "xb", compresslevel=2) as f:
        f.write(raw)
    return {**meta, "status": "ok", "sha256": digest(path)}


def prepare(root, index, cache, output):
    root = root.resolve(strict=True)
    if output.resolve().is_relative_to(root):
        raise ValueError("output inside dataset")
    pool = eligible(index, cache)
    folder = output / "vectors"
    folder.mkdir(parents=True, exist_ok=False)
    counts = Counter()
    with (
        (output / "inventory.jsonl").open("x", encoding="utf-8") as f,
        ProcessPoolExecutor(max_workers=3) as executor,
    ):
        for row in executor.map(process, ((root, r, g, folder) for r, g in pool)):
            counts[row["status"]] += 1
            save_line(f, row)
            f.flush()
            if counts.total() % 100 == 0:
                print(counts.total(), counts, flush=True)
    print(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["root", "index", "cache", "output"]:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    prepare(args.root, args.index, args.cache, args.output)
