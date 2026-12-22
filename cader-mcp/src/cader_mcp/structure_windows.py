"""Unlabelled local discovery on the same P1 windows. Input PNGs only."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .prior_benchmark import windows
from .source_geometry_fidelity import geometry_fidelity
from .source_geometry_support import geometry_support
from .source_structure import discover, reconstruct
from .structure_benchmark import compile_observations


def replay_tile(tile, path):
    if np.median(tile[np.ix_([0, -1], [0, -1])]) < 128:
        tile = 255 - tile
    raw = cv2.imencode(".png", np.pad(tile, 16, constant_values=255))[1].tobytes()
    path.write_bytes(raw)
    h, w = tile.shape
    source = dict(sha256=hashlib.sha256(raw).hexdigest(), width=w + 32, height=h + 32)
    contrast = 255 - tile.astype(np.float32)
    regions = discover(contrast, (16, 16))
    keys = []
    batch = []
    for group in regions:
        for box in group:
            left, t, r, b = box
            hint = reconstruct(contrast[t - 16 : b - 16, left - 16 : r - 16], keys)
            if not hint:
                continue
            keys.append(hint["key"])
            req = dict(
                source=source, bounds=box, ports=[], outside=[], items=[], observations_only=True
            )
            report = geometry_support(path, req)
            report.update(geometry_supported=False, structure_hypothesis=hint)
            batch.append(dict(request=req, report=report))
    results = []
    if batch:
        for job, plan in zip(batch, compile_observations(batch), strict=True):
            req = job["request"]
            del req["observations_only"]
            ok = False
            if plan:
                req["items"] = plan["items"]
                ok = geometry_fidelity(path, req)["geometry_supported"]
            results.append(dict(request=req, reused=bool(plan and plan["reused"]), supported=ok))
    return results


def evaluate(inputs, out):
    out.mkdir(parents=True, exist_ok=False)
    totals = Counter()
    for entry in (inputs / "manifest.jsonl").read_text().splitlines():
        item = json.loads(entry)
        raw = (inputs / (item["id"] + ".png")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != item["sha256"]:
            raise ValueError("input changed")
        gray = cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
        ink = gray < 160 if gray[0, 0] >= 128 else gray > 95
        totals["sheets"] += 1
        for x, y in windows(ink):
            idx = totals["windows"]
            records = replay_tile(gray[y : y + 448, x : x + 448], out / f"{idx}.png")
            totals["windows"] += 1
            totals["with_candidates"] += bool(records)
            for r in records:
                totals["queries"] += 1
                totals["supported"] += r["supported"]
                totals["reused"] += r["reused"]
                totals["reused_supported"] += r["reused"] and r["supported"]
            (out / f"{idx}.json").write_text(
                json.dumps(dict(sheet=item["id"], xy=[x, y], records=records)), encoding="utf-8"
            )
    (out / "summary.json").write_text(json.dumps(totals), encoding="utf-8")
    print(json.dumps(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    evaluate(args.inputs, args.out)
