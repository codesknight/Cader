"""Build an engineering replay from frozen pixel-only structure and OCR observations."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2

from .sheet_benchmark import load_sheet
from .sheet_parts import assemblies


def prepare(job):
    inputs, item, prior, out = job
    cv2.setNumThreads(1)
    name = item["id"] + ".json"
    ink = load_sheet(inputs, item)
    data = json.loads((prior / name).read_bytes())
    if data["source"] != item:
        raise ValueError("different scan input")
    additions = assemblies(ink, data["records"])
    data["records"].extend(r for r in additions if r["assembly"] != "frame")
    data["frames"] = [r["bounds"] for r in additions if r["assembly"] == "frame"]
    (out / name).write_text(json.dumps(data), encoding="utf8")
    return name, len(additions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("prior", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    items = [json.loads(s) for s in (args.inputs / "manifest.jsonl").read_text().splitlines()]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(prepare, [(args.inputs, t, args.prior, args.out) for t in items]):
            print(*result, flush=True)


if __name__ == "__main__":
    main()
