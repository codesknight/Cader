"""Run PNG-only discovery and separately score against partial P1 projections."""

import argparse
import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from .sheet_structure import scan


def load_sheet(inputs, item):
    key = item["id"]
    if key != "B" + item["sha256"][:12] or len(key) != 13 or not key[1:].isalnum():
        raise ValueError("invalid sheet id")
    raw = (inputs / (key + ".png")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != item["sha256"]:
        raise ValueError("input changed")
    gray = cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
    if np.median(gray[np.ix_([0, -1], [0, -1])]) < 128:
        gray = 255 - gray
    return (gray < 224).astype(np.uint8)


def predict(job):
    inputs, item, out = job
    cv2.setNumThreads(1)
    ink = load_sheet(inputs, item)
    records, rejected = scan(ink)
    key = item["id"]
    data = dict(source=item, records=records, rejected=rejected)
    (out / (key + ".json")).write_text(json.dumps(data))
    return key, len(records), len(rejected)


def score(data, ref):
    scale, ox, oy = ref["transform"]
    segments = np.asarray(ref["segments"]) * [scale, -scale] + [ox, oy]
    texts = np.array([v["anchor"] for v in ref["labels"]]) * [scale, -scale] + [ox, oy]
    truth = []
    for group in ref["symbol_groups"]:
        for ids in group:
            xy = segments[ids].reshape(-1, 2)
            truth.append([*xy.min(0), *xy.max(0)])
    rows = data["records"]
    out = Counter(sheets=1, instances=len(truth), found_sheets=int(bool(rows)), boxes=len(rows))
    out["ports"] = sum(len(it["ports"]) for it in rows)
    out["branches"] = sum(p["stop"] == "branch" for it in rows for p in it["ports"])
    out["links"] = sum("peer" in p for it in rows for p in it["ports"]) // 2
    for name, boxes in [
        ("selected", [it["bounds"] for it in rows]),
        ("fitted", [it["bounds"] for it in rows if "shapes" in it]),
        ("reused", [it["bounds"] for it in rows if "prototype" in it]),
        ("rejected", data["rejected"]),
    ]:
        out[name] = len(boxes)
        out[name + "_anchor"] = sum(
            int(np.any(((texts >= [x, y]) & (texts < [r, b])).all(1))) for x, y, r, b in boxes
        )
        # One-to-one greedy IoU, disallow matching several symbols to a large box.
        options = []
        if truth:
            t = np.asarray(truth)
            areas = np.prod(t[:, 2:] - t[:, :2], 1)
            for i, (x, y, r, b) in enumerate(boxes):
                inter = np.maximum(
                    0, np.minimum(t[:, 2:], [r, b]) - np.maximum(t[:, :2], [x, y])
                ).prod(1)
                ratios = inter / (areas + (r - x) * (b - y) - inter)
                options.extend((-ratios[j], i, j) for j in np.flatnonzero(ratios >= 0.5))
        used = set()
        hits = set()
        for _, i, j in sorted(options):
            if i not in used and j not in hits:
                used.add(i)
                hits.add(j)
        out[name + "_iou50"] = len(hits)
    for it in rows:
        if "prototype" in it:
            out["rotated"] += int(it["rotation"] != 0)
            a, b = it["bounds"], rows[it["prototype"]]["bounds"]
            out["resized"] += int(
                abs((a[2] - a[0]) * (a[3] - a[1]) / ((b[2] - b[0]) * (b[3] - b[1])) - 1) > 0.1
            )
    return out


def verify_vectors(job):
    import ezdxf

    from .corpus_score import score as score_vectors

    out, key, ref = job
    doc = ezdxf.readfile(out / (key + ".dxf"))
    segments = []
    for entity in doc.modelspace():
        points = [[float(x), -float(y)] for x, y in entity.get_points("xy")]
        if entity.closed:
            points.append(points[0])
        segments.extend(zip(points, points[1:], strict=False))
    # Text outlines are not native labels. Do not credit them as OCR.
    return key, score_vectors(ref, dict(segments=segments, labels=[]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["predict", "score", "redraw", "verify"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--ids", nargs="+")
    args = parser.parse_args()
    base, out = args.folder, args.out
    inputs = base / "inputs"
    items = [json.loads(line) for line in (inputs / "manifest.jsonl").read_text().splitlines()]
    if args.ids:
        items = [v for v in items if v["id"] in args.ids]
        if len(items) != len(args.ids):
            raise ValueError("invalid sheet selection")
    if args.mode == "predict":
        out.mkdir(parents=True, exist_ok=False)
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for value in pool.map(predict, [(inputs, item, out) for item in items]):
                print(*value, flush=True)
        return
    if args.mode == "redraw":
        from .sheet_dxf import redraw

        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for value in pool.map(redraw, [(inputs, item, out) for item in items]):
                print(value, flush=True)
        return
    totals = Counter()
    details = {}
    expected = {
        v["id"]: v for v in map(json.loads, (base / "cases.jsonl").read_bytes().splitlines())
    }
    jobs = []
    for item in items:
        key = item["id"]
        ref = (base / "reference" / (key + ".json")).read_bytes()
        data = json.loads((out / (key + ".json")).read_bytes())
        if (
            data["source"] != item
            or hashlib.sha256(ref).hexdigest() != expected[key]["answer_sha256"]
        ):
            raise ValueError("mismatched predictions or reference")
        if args.mode == "verify":
            jobs.append((out, key, json.loads(ref)))
        else:
            details[key] = score(data, json.loads(ref))
            totals.update(details[key])
    if args.mode == "verify":
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for key, result in pool.map(verify_vectors, jobs):
                metrics = json.loads((out / (key + ".metrics.json")).read_bytes())
                if metrics.pop("id") != key:
                    raise ValueError("mismatched drawing")
                layers = metrics.pop("layers")
                details[key] = {**metrics, **result, **layers}
                totals.update(details[key])
    print(totals)
    (out / (args.mode + ".json")).write_text(
        json.dumps(dict(totals=totals, details=details), indent=2)
    )


if __name__ == "__main__":
    main()
