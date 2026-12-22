"""Score projected pixel predictions against P1's partial DXF reference."""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

from cader_mcp.corpus_benchmark import projected, verify

RADIUS = 5


def point(value):
    if (
        not isinstance(value, list)
        or len(value) != 2
        or any(type(x) not in (int, float) or not math.isfinite(x) for x in value)
    ):
        raise ValueError("expected a finite pixel coordinate pair")
    return tuple(value)


def match(expected, predicted):
    """Nearest available match in reference order. Segment direction does not matter."""
    cells = defaultdict(list)
    for i, (name, points) in enumerate(predicted):
        for x, y in points:
            cells[name, x // RADIUS, y // RADIUS].append(i)
    used = set()
    matched = set()
    for j, (name, points) in enumerate(expected):
        x, y = points[0]
        best = None
        for u in (-1, 0, 1):
            for v in (-1, 0, 1):
                for i in cells.get((name, x // RADIUS + u, y // RADIUS + v), ()):
                    if i in used:
                        continue
                    other = predicted[i][1]
                    error = min(
                        max(math.dist(a, b) for a, b in zip(points, order, strict=True))
                        for order in (other, other[::-1])
                    )
                    if error <= RADIUS and (best is None or (error, i) < best):
                        best = (error, i)
        if best is not None:
            used.add(best[1])
            matched.add(j)
    return matched


def score(ref, prediction):
    def project(p):
        return tuple(projected(p, ref["transform"]))

    segments = [(None, [project(p) for p in s]) for s in ref["segments"]]
    texts = [(t["value"], [project(t["anchor"])]) for t in ref["labels"]]
    lines = []
    for a, b in prediction["segments"]:
        lines.append((None, [point(a), point(b)]))
    labels = []
    for item in prediction["labels"]:
        if not isinstance(item["value"], str):
            raise ValueError("expected text")
        labels.append((item["value"], [point(item["anchor"])]))
    hits = match(segments, lines)
    correct = match(texts, labels)
    instances = [member for group in ref["symbol_groups"] for member in group]
    return {
        "segments": len(segments),
        "matched_segments": len(hits),
        "labels": len(texts),
        "matched_labels": len(correct),
        "unmatched_predictions": len(lines) + len(labels) - len(hits) - len(correct),
        "instances": len(instances),
        "covered_instances": sum(set(ids).issubset(hits) for ids in instances),
    }


def evaluate(benchmark, predictions):
    from collections import Counter

    results = {}
    totals = defaultdict(Counter)
    for case in verify(benchmark):
        name = case["id"] + ".json"
        path = predictions / name
        # Missing cases contribute zero hits, never a smaller denominator.
        prediction = (
            json.loads(path.read_bytes()) if path.is_file() else {"segments": [], "labels": []}
        )
        result = score(json.loads((benchmark / "reference" / name).read_bytes()), prediction)
        result["missing"] = int(not path.is_file())
        results[case["id"]] = result
        totals[case["category"]].update(result)
        totals["all"].update(result)
    return {"radius_px": RADIUS, "totals": totals, "cases": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("predictions", type=Path)
    args = parser.parse_args()
    if not args.predictions.is_dir():
        parser.error("missing prediction directory")
    print(json.dumps(evaluate(args.benchmark, args.predictions), sort_keys=True))
