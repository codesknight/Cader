"""Frozen OCR proposals for full-resolution sheet redraw, independent of DXF answers."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

import cv2
import numpy as np

from .sheet_benchmark import load_sheet
from .source_index import tiles


@cache
def engine():
    from rapidocr import RapidOCR

    return RapidOCR(
        params={
            "EngineConfig.onnxruntime.intra_op_num_threads": 2,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        }
    )


def read(job):
    inputs, item, out = job
    cv2.setNumThreads(1)
    dest = out / (item["id"] + ".json")
    ink = load_sheet(inputs, item)
    h, w = ink.shape
    labels = []
    for tile in tiles(w, h, 1760, 144):
        x, y, r, b = tile["view"]
        left, top, right, bottom = tile["owner"]
        patch = ink[y:b, x:r]
        if patch.sum() < 64:
            continue
        view = cv2.resize(255 - patch * 255, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        result = engine()(view)
        if not result.txts:
            continue
        for poly, value, score in zip(result.boxes, result.txts, result.scores, strict=True):
            xy = np.rint(np.asarray(poly) * 2 + [x, y]).astype(int)
            cx, cy = xy.mean(0)
            if not (left <= cx < right and top <= cy < bottom):
                continue
            if score < 0.8 or not value.strip():
                continue
            labels.append(dict(text=value.strip(), score=float(score), quad=xy.tolist()))
    dest.write_text(json.dumps(dict(source=item, labels=labels)), encoding="utf8")
    return item["id"], len(labels)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    items = [json.loads(s) for s in (args.inputs / "manifest.jsonl").read_text().splitlines()]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(read, [(args.inputs, t, args.out) for t in items]):
            print(*result, flush=True)


if __name__ == "__main__":
    main()
