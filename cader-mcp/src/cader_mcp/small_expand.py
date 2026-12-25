"""Build a separate training run with checked extra model-space registrations."""

import argparse
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .corpus_audit import digest
from .corpus_benchmark import checked, raster
from .native_text_catalog import records
from .native_text_catalog_split import plan, rows
from .small_expand_align import calibrate, segments
from .small_transfer import _annotation, _page, train


def register(origin, row):
    """Use matching direct model primitives even on sheets with a paper space."""
    entities = json.loads(checked(origin, row, "json"))["entities"]
    parts = segments(entities, row["types"])
    picture = raster(checked(origin, row, "png"))
    if tuple(row["pixels"]) != picture.size or picture.width * picture.height > 64000000:
        raise ValueError("unexpected training image")
    profile = calibrate(parts, (np.asarray(picture) > 100).astype(np.uint8))
    return profile


def validate(source, item, meta, catalog):
    key = item["id"]
    if (
        item["split"] != "train"
        or item["read_only"]
        or item["exclusions"]
        or not item["family"]
        or item["png_sha256"] != source["png_sha256"]
        or source["dxf_sha256"] != key
        or not meta["ok"]
        or meta["split"] != "train"
        or meta["id"] != key
        or digest(catalog / "sheets" / (key + ".jsonl.gz")) != meta["sha256"]
    ):
        raise ValueError("unverified training source")
    eligible = {}
    for row in records(catalog, key):
        if row["eligible"]:
            if row["split"] != "train" or row["scope"] != "model" or row["handle"] in eligible:
                raise ValueError("unverified native label")
            eligible[row["handle"]] = row
    return eligible


def sample(origin, source, item, native, registration, folder):
    if not registration:
        return Counter(failed_alignment=1)
    sheet = dict(registration, id=item["id"], family=item["family"])
    if not any(_annotation(v, sheet["transform"], 1.0) for v in native.values()):
        if not any(
            v["type"] == "TEXT" and v["height"] * sheet["transform"][0] >= 5
            for v in native.values()
        ):
            return Counter(no_usable_height=1)
    return _page(origin, source, sheet, native, folder)


def generate(origin, p0, p1, p2, measurements, catalog, dest):
    cv2.setNumThreads(1)
    sources, expected = plan(p0, p1, p2, measurements)
    if rows(catalog / "plan.jsonl") != expected:
        raise ValueError("partition drift")
    metadata = {m["id"]: m for m in rows(catalog / "index.jsonl")}
    previous = {d["id"]: d for d in rows(p2 / "layers/sheets.jsonl") if d["status"] == "registered"}
    dest.mkdir()
    counts = Counter()
    with (dest / "registrations.jsonl").open("x") as ledger:
        for index, (source, item) in enumerate(zip(sources, expected, strict=True)):
            if item["split"] != "train":
                continue
            key = item["id"]
            native = validate(source, item, metadata[key], catalog)
            if not native:
                counts["empty"] += 1
                continue
            new = key not in previous
            fit = register(origin, source) if new else previous[key]
            if not new and fit["family"] != item["family"]:
                raise ValueError("wrong training family")
            stats = sample(origin, source, item, native, fit, dest)
            counts.update(stats)
            if fit:
                counts["registered"] += 1
                if new:
                    counts["extra_registered"] += 1
                    counts["extra_pairs"] += stats["pairs"]
            entry = dict(id=key, family=item["family"], new=new, fit=fit, counts=stats)
            if stats["pages"]:
                entry["sha256"] = digest(dest / (key + ".jsonl.gz"))
            ledger.write(json.dumps(entry, allow_nan=False) + "\n")
            ledger.flush()
            print(index, stats["pairs"], flush=True)
    result = dict(counts=counts, cross_family=train(dest))
    with (dest / "summary.json").open("x") as stream:
        json.dump(result, stream, indent=2)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("origin", "p0", "p1", "p2", "measurements", "catalog", "dest"):
        parser.add_argument(arg, type=Path)
    print(generate(**vars(parser.parse_args())))
