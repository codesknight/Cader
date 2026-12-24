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


def load_gray(inputs, item):
    key = item["id"]
    if key != "B" + item["sha256"][:12] or len(key) != 13 or not key[1:].isalnum():
        raise ValueError("invalid sheet id")
    raw = (inputs / (key + ".png")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != item["sha256"]:
        raise ValueError("input changed")
    gray = cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
    if np.median(gray[np.ix_([0, -1], [0, -1])]) < 128:
        gray = 255 - gray
    return gray


def load_sheet(inputs, item):
    return (load_gray(inputs, item) < 224).astype(np.uint8)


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
        ("nonframe", [it["bounds"] for it in rows if it.get("assembly") != "frame"]),
        ("frame", data.get("frames", [])),
        ("contacts", [it["bounds"] for it in rows if it.get("assembly") == "open_contact"]),
        ("split", [it["bounds"] for it in rows if it.get("assembly") == "split_body"]),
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

    from .corpus_score import match
    from .corpus_score import score as score_vectors
    from .sheet_wires import continuous, junction

    out, key, ref = job
    doc = ezdxf.readfile(out / (key + ".dxf"))
    graph_file = out / (key + ".graph.json")
    canvas = np.zeros(ref["pixels"][::-1], np.uint8) if graph_file.exists() else None
    segments = []
    labels = []
    from .sheet_dxf import flattened

    for entity in flattened(doc.modelspace()):
        if entity.dxftype() in ("TEXT", "MTEXT"):
            x, y, _ = entity.get_placement()[1] if entity.dxftype() == "TEXT" else entity.dxf.insert
            labels.append(dict(value=entity.dxf.text, anchor=[x, -y]))
            continue
        points = [[float(x), -float(y)] for x, y in entity.get_points("xy")]
        if canvas is not None:
            cv2.polylines(
                canvas,
                [np.rint(points).astype(np.int32)],
                entity.closed,
                1,
                max(1, round(entity.dxf.const_width)),
            )
        if entity.closed:
            points.append(points[0])
        segments.extend(zip(points, points[1:], strict=False))
    scores = score_vectors(ref, dict(segments=segments, labels=labels))
    scale, x, y = ref["transform"]
    lines = np.asarray(ref["segments"]) * [scale, -scale] + [x, y]
    long = [
        (None, s) for s in lines if np.max(abs(s[1] - s[0])) >= 100 and np.min(abs(s[1] - s[0])) < 1
    ]
    predicted = [(None, s) for s in segments if max(abs(s[1][i] - s[0][i]) for i in (0, 1)) >= 90]
    scores.update(long_axes=len(long), long_hits=len(match(long, predicted)))
    if canvas is not None:
        graph = json.loads(graph_file.read_bytes())
        for kind in ("tee", "dot", "crossing_unknown"):
            points = [node["at"] for node in graph["nodes"] if node["kind"] == kind]
            scores[kind] = len(points)
            scores[kind + "_retained"] = sum(junction(canvas, *p) == kind for p in points)
        scores["breaks"] = len(graph["breaks"])
        scores["breaks_retained"] = sum(not continuous(canvas, a, b) for a, b in graph["breaks"])
        for field in ("merged", "extended", "straightened"):
            scores[field] = graph[field]
    return key, scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["predict", "score", "redraw", "verify"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--ids", nargs="+")
    parser.add_argument("--ocr", type=Path)
    parser.add_argument("--semantic", action="store_true")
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
            for value in pool.map(
                redraw, [(inputs, item, out, args.ocr, args.semantic) for item in items]
            ):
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
