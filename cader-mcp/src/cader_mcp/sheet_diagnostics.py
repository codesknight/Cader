"""Independent post-redraw attribution. No reference values enter the drawing path."""

import argparse
import json
import math
from collections import Counter
from pathlib import Path

from .corpus_benchmark import projected, verify
from .corpus_score import RADIUS


def diagnose(ref, rows, targets, proposals=None, *, assignments=None):
    # Reproduce corpus_score.match's ordered nearest strict matching before relaxing it.
    predicted = [
        (e["value"], round(e.get("rotation", 0)) % 360, (e["at"][0], -e["at"][1])) for e in rows
    ]
    report = Counter(reference=len(ref["labels"]), drawn=len(rows))
    report["content_bag"] = sum(
        (Counter(t["value"] for t in ref["labels"]) & Counter(e["value"] for e in rows)).values()
    )
    nearby = []
    for t in ref["labels"]:
        x, y = projected(t["anchor"], ref["transform"])
        limit = min(80, max(12, abs(t["height"] * ref["transform"][0]) * 1.5))
        choices = []
        for j, (text, angle, at) in enumerate(predicted):
            d = math.dist((x, y), at)
            if d <= limit:
                choices.append((d, j, text == t["value"], angle == round(t["rotation"]) % 360))
        nearby.append(sorted(choices))
    chosen = set()
    for opts in nearby:
        for d, j, _, _ in opts:
            if d <= RADIUS and j not in chosen:
                chosen.add(j)
                break
    report["position_only"] = len(chosen)
    rules = [
        ("strict", lambda d, s, a: d <= RADIUS and s and a),
        ("same_text_shifted", lambda d, s, a: s and a),
        ("same_text_rotated", lambda d, s, a: s and not a),
        ("different_text_close", lambda d, s, a: d <= RADIUS and not s and a),
        ("multiple_differences", lambda d, s, a: True),
    ]
    used = set()
    linked = {}
    for key, test in rules:
        report[key] = 0
        for i, opts in enumerate(nearby):
            if i in linked:
                continue
            for d, j, s, a in opts:
                if j not in used and test(d, s, a):
                    report[key] += 1
                    used.add(j)
                    linked[i] = j
                    if assignments is not None:
                        assignments[i] = (key, j)
                    break
    report["unpaired"] = len(nearby) - len(linked)
    report["extra"] = len(rows) - len(used)
    if proposals is not None:
        import numpy as np

        # Measure the presence of upstream OCR evidence separately from native output.
        labels = proposals["labels"] + proposals.get("local", []) + proposals.get("discovery", [])
        labels += proposals.get("rereads", [])
        # Unread detector regions do not count as OCR coverage.
        labels += proposals.get("instances", [])
        q = np.asarray([label["quad"] for label in labels]).reshape(-1, 4, 2)
        lo, hi = q.min(axis=1), q.max(axis=1)
        for i, t in enumerate(ref["labels"]):
            if i in linked:
                continue
            anchor = projected(t["anchor"], ref["transform"])
            hits = np.flatnonzero(((lo - 5 <= anchor) & (anchor <= hi + 5)).all(axis=1))
            if not len(hits):
                category = "unpaired_without_ocr_box"
            elif any(labels[j]["text"] == t["value"] for j in hits):
                category = "unpaired_with_exact_reading"
            else:
                category = "unpaired_with_other_reading"
            report[category] += 1
            if assignments is not None:
                assignments[i] = (category, None)
    if targets:
        if len(targets) != len(rows):
            raise ValueError("target count")
        for i, t in enumerate(ref["labels"]):
            if i not in linked:
                x, y = projected(t["anchor"], ref["transform"])
                if any(left - 5 <= x < r + 5 and u - 5 <= y < b + 5 for left, u, r, b in targets):
                    report["unpaired_inside_text_area"] += 1
    return report


def evaluate(base, out, ocr=None):
    verify(base)
    total = Counter()
    details = {}
    scores = json.loads((out / "review.json").read_bytes())["details"]
    for item in map(json.loads, (base / "inputs/manifest.jsonl").read_bytes().splitlines()):
        k = item["id"]
        cad = json.loads((out / (k + ".cad.json")).read_bytes())
        if cad["source"] != item:
            raise ValueError("unbound result")
        ref = json.loads((base / "reference" / (k + ".json")).read_bytes())
        rows = [r for r in cad["entities"] if r["type"] in ("TEXT", "MTEXT")]
        proposals = json.loads((ocr / (k + ".json")).read_bytes()) if ocr else None
        if proposals is not None and proposals["source"] != item:
            raise ValueError("unbound proposals")
        counts = diagnose(ref, rows, cad["label_targets"], proposals)
        if counts["strict"] != scores[k]["oriented_matched"]:
            raise ValueError("strict metric drift")
        details[k] = counts
        total.update(counts)
    return dict(totals=total, details=details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("exports", type=Path)
    parser.add_argument("--ocr", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.benchmark, args.exports, args.ocr), indent=2))
