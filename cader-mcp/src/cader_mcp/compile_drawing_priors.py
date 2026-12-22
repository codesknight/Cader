"""Build an optional, text-free numeric asset from verified local P2 layers."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from .corpus_benchmark import digest, load_rows
from .corpus_dataset import verify_exports
from .corpus_layers import audited
from .drawing_priors import ASSET, BINS, CATEGORIES, checked_model, features


def fit_table(pairs):
    fg = np.zeros(BINS, dtype=np.int64)
    lines = fg.copy()
    for text, geometry in pairs:
        ink = text | geometry
        idx = features(ink)
        fg += np.bincount(idx[ink], minlength=BINS)
        # Crossing pixels are ambiguous. Count them against removal.
        lines += np.bincount(idx[geometry & ~text], minlength=BINS)
    return np.rint(100 * lines / (fg + 64)).astype(int).tolist()


def build(index, cache, folder, expanded=False):
    allowed = audited(index, cache, folder)
    data = folder / "dataset"
    summary = json.loads((data / "summary.json").read_bytes())
    for path, field in [
        (data / "samples.jsonl", "samples"),
        (data / "symbols.jsonl", "symbols"),
        (cache / "benchmark" / "holdout.jsonl", "holdout"),
    ]:
        if digest(path) != summary[field + "_sha256"]:
            raise ValueError("P2 manifest changed")
    verify_exports(folder, {meta["id"]: meta["family"] for meta, _ in allowed})
    samples = load_rows(data / "samples.jsonl")

    def masks():
        for item in samples:
            with (
                Image.open(data / "text" / (item["id"] + ".png")) as text,
                Image.open(data / "geometry" / (item["id"] + ".png")) as geometry,
            ):
                yield np.asarray(text) > 0, np.asarray(geometry) > 0

    templates = []
    for item in load_rows(data / "symbols.jsonl"):
        registered = item["registered"] and any(
            (e["support"] or 0) >= 0.9 for e in item["examples"]
        )
        t = {"category": CATEGORIES[item["category"]], "edges": item["edges"]}
        if expanded:
            t["basis"] = "registered" if registered else "vector"
        if registered or expanded:
            templates.append(t)
    return checked_model(
        {"version": 2 if expanded else 1, "lines": fit_table(masks()), "templates": templates}
    )


def install(model):
    raw = json.dumps(checked_model(model), sort_keys=True, separators=(",", ":")).encode()
    checksum = hashlib.sha256(raw).hexdigest()
    path = ASSET.with_name("v2.json") if model["version"] == 2 else ASSET
    path.parent.mkdir(parents=True, exist_ok=True)
    content = checksum.encode() + b"\n" + raw
    if path.exists() and path.read_bytes() == content:
        return
    with path.open("xb") as out:
        out.write(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("index", "cache", "folder"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--expanded", action="store_true")
    args = parser.parse_args()
    model = build(args.index, args.cache, args.folder, args.expanded)
    install(model)
    print("templates", len(model["templates"]), "active bins", sum(v >= 88 for v in model["lines"]))
