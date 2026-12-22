"""P1 local-crop experiment. Predictions use only PNGs and the compiled P2 asset."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np

from .drawing_priors import Matcher, load_prior


def windows(ink):
    """Select two disjoint 448px tiles near 6% ink density using no annotations."""
    options = []
    for y in range(0, ink.shape[0] - 447, 448):
        for x in range(0, ink.shape[1] - 447, 448):
            density = ink[y : y + 448, x : x + 448].mean()
            if 0.005 < density < 0.25:
                options.append((abs(density - 0.06), x, y))
    return [(x, y) for _, x, y in sorted(options)[:2]]


def predict(inputs, output, reuse=None):
    import cv2
    from rapidocr import RapidOCR

    from .source_geometry_observations import source_axis_observations
    from .source_label_locations import inspect_payload

    cv2.setNumThreads(1)
    prior = load_prior()
    if not prior:
        raise ValueError("compile P2 first")
    matcher = Matcher(prior[0])
    engine = (
        None
        if reuse
        else RapidOCR(
            params={
                "EngineConfig.onnxruntime.intra_op_num_threads": 2,
                "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            }
        )
    )
    output.mkdir(parents=True, exist_ok=False)
    for number, entry in enumerate((inputs / "manifest.jsonl").read_text().splitlines(), 1):
        item = json.loads(entry)
        file = inputs / (item["id"] + ".png")
        raw = file.read_bytes()
        if hashlib.sha256(raw).hexdigest() != item["sha256"]:
            raise ValueError("input changed")
        gray = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
        ink = (gray < 160 if gray[0, 0] >= 128 else gray > 95).astype(np.uint8)
        background = float(np.median(gray[np.ix_([0, -1], [0, -1])]))
        dark = background < 128
        if dark:
            background = 255 - background
        result = {
            "tiles": [],
            "queries": [],
            "asset": prior[1],
            "input": item["sha256"],
            "ocr_gate": "near-component-v1",
        }
        if reuse:
            previous = json.loads((reuse / (item["id"] + ".json")).read_bytes())
            if (
                previous["asset"] != prior[1]
                or previous.get("ocr_gate") != result["ocr_gate"]
                or previous["input"] != item["sha256"]
                or ([tuple(t["xy"]) for t in previous["tiles"]] != windows(ink))
            ):
                raise ValueError("different cached OCR inputs")
        for ti, (x, y) in enumerate(windows(ink)):
            view = gray[y : y + 448, x : x + 448]
            contrast = background - (255 - view if dark else view).astype(float)
            roi = (contrast >= 0.35 * background).astype(np.uint8)
            axis_ink = (contrast >= 32).astype(np.uint8) * 255
            if reuse:
                result["tiles"].append(previous["tiles"][ti])
            else:
                temp = output / "crop.png"
                temp.write_bytes(cv2.imencode(".png", view)[1].tobytes())
                calls = []

                def timed(pixels, log=calls):
                    start = perf_counter()
                    value = engine(pixels)
                    log.append(perf_counter() - start)
                    return value

                r = inspect_payload(
                    {
                        "source_path": str(temp),
                        "source_sha256": hashlib.sha256(temp.read_bytes()).hexdigest(),
                        "crop": [0, 0, 448, 448],
                    },
                    timed,
                )
                if r.get("separated_ocr", {}).get("asset_sha256", prior[1]) != prior[1]:
                    raise ValueError("asset changed")
                result["tiles"].append(
                    {
                        "xy": [x, y],
                        "raw": r["candidates"],
                        "calls": calls,
                        "extra": r.get("separated_ocr", {}).get("alternatives", []),
                    }
                )
            result["tiles"][-1]["region_symbol"] = matcher.match(roi, (x, y))
            _, _, stats, _ = cv2.connectedComponentsWithStats(roi)
            boxes = sorted(
                [tuple(map(int, b)) for b in stats[1:] if min(b[2:4]) >= 12 and max(b[2:4]) <= 220],
                key=lambda b: -b[4],
            )
            for a, b, w, h, _ in boxes[:32]:
                left, top = max(a - 3, 0), max(b - 3, 0)
                local = roi[top : b + h + 3, left : a + w + 3]
                origin = (x + left, y + top)
                lines = source_axis_observations(
                    axis_ink[top : b + h + 3, left : a + w + 3], *origin
                )["runs"]
                hint = matcher.match(local, origin)
                result["queries"].append(
                    {"axis": [[line["start"], line["end"]] for line in lines], "symbol": hint}
                )
        (output / (item["id"] + ".json")).write_text(json.dumps(result), encoding="utf-8")
        if number % 5 == 0:
            print(number, flush=True)


def evaluate(bench, output):
    from .corpus_benchmark import projected, verify
    from .corpus_score import match

    total = Counter(symbol_hints=0, extra_hit=0, region_hints=0, region_copies=0, copies=0)
    errors = {"raw": [], "extra": []}
    assets = set()
    for c in verify(bench):
        name = c["id"] + ".json"
        result = json.loads((output / name).read_bytes())
        if result["input"] != c["row"]["png_sha256"]:
            raise ValueError("case mismatch")
        assets.add(result["asset"])
        if len(assets) != 1:
            raise ValueError("mixed assets")
        ref = json.loads((bench / "reference" / name).read_bytes())
        total["sheets"] += 1
        labels = [
            (r["value"].strip(), projected(r["anchor"], ref["transform"])) for r in ref["labels"]
        ]
        before = total["extra_hit"]
        for tile in result["tiles"]:
            if tile.get("region_symbol"):
                total["region_hints"] += 1
                total["region_copies"] += len(tile["region_symbol"].get("copies", []))
            x, y = tile["xy"]
            relevant = [
                (s, u - x, v - y) for s, (u, v) in labels if x <= u < x + 448 and y <= v < y + 448
            ]
            total["tiles"] += 1
            total["anchors"] += len(relevant)
            total["raw_seconds"] += sum(tile["calls"][:2])
            total["extra_seconds"] += sum(tile["calls"][2:])
            total["extra_calls"] += len(tile["calls"][2:])
            used = set()
            for kind in ["raw", "extra"]:
                for pred in tile[kind]:
                    total[kind] += 1
                    a, b, d, e = pred["bounds"]
                    for i, (s, u, v) in enumerate(relevant):
                        if (
                            i not in used
                            and s == pred["text_hypothesis"]
                            and a - 5 <= u <= d + 5
                            and b - 5 <= v <= e + 5
                        ):
                            used.add(i)
                            total[kind + "_hit"] += 1
                            errors[kind].append(float(max(0, a - u, u - d, b - v, v - e)))
                            break
        total["sheets_with_extra_hit"] += int(total["extra_hit"] > before)
        segments = [(None, projected(s, ref["transform"]).tolist()) for s in ref["segments"]]
        axis = []
        extra = []
        for q in result["queries"]:
            total["geometry_queries"] += 1
            axis.extend((None, s) for s in q["axis"])
            if q["symbol"]:
                total["symbol_hints"] += 1
                copies = q["symbol"].get("copies", [])
                total["copies"] += len(copies)
                for line in q["symbol"].get("lead_shapes", []):
                    extra.append((None, [line["start"], line["end"]]))
                    total["lead_lines"] += 1
                for prediction in [q["symbol"], *copies]:
                    for s in prediction["shapes"]:
                        if s["kind"] == "line":
                            extra.append((None, [s["start"], s["end"]]))
                        else:
                            total["unscored_circles"] += 1
        total["axis_lines"] += len(axis)
        total["extra_lines"] += len(extra)
        hits = match(segments, axis)
        total["axis_hits"] += len(hits)
        total["extra_line_hits"] += len(
            match([s for i, s in enumerate(segments) if i not in hits], extra)
        )
    for name, distances in [("raw", errors["raw"]), ("combined", errors["raw"] + errors["extra"])]:
        if distances:
            total[name + "_anchor_box_gap_p95_px"] = round(float(np.percentile(distances, 95)), 3)
    return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["predict", "evaluate"])
    parser.add_argument("path", type=Path)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--reuse-ocr", type=Path)
    args = parser.parse_args()
    if args.mode == "predict":
        predict(args.path, args.predictions, args.reuse_ocr)
    else:
        print(json.dumps(evaluate(args.path, args.predictions), indent=2))
