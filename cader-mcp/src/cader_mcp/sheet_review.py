"""Score an already verified sheet replay. Never import the answer key during redraw."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np

from .corpus_benchmark import projected, verify
from .corpus_score import match
from .sheet_semantics import designator


def labels(reference, entities, frames):
    expected = [
        (t["value"], [tuple(projected(t["anchor"], reference["transform"]))])
        for t in reference["labels"]
    ]
    predicted = [(e["value"], [(e["at"][0], -e["at"][1])]) for e in entities]

    # Compare contents, position and orientation jointly. Do not count a label twice.
    def rotated(rows, data):
        return [
            ((text, round(meta.get("rotation", 0)) % 360), points)
            for (text, points), meta in zip(rows, data, strict=True)
        ]

    hits = match(rotated(expected, reference["labels"]), rotated(predicted, entities))
    counts = Counter()
    boxes = np.asarray(frames).reshape(-1, 4)
    for i, ((text, [(x, y)]), meta) in enumerate(zip(expected, reference["labels"], strict=True)):
        categories = ["oriented"]
        if 0 < meta.get("height", 0) * abs(reference["transform"][0]) <= 20:
            categories.append("small")
        if len(text) == 1 and "\u3400" <= text <= "\u9fff":
            categories.append("single_chinese")
        if re.search(r"[\u3400-\u9fff]", text):
            categories.append("chinese")
        if designator(text):
            categories.append("designator")
        if round(meta["rotation"]) % 360 in (90, 270):
            categories.append("vertical")
        if len(boxes) and (((boxes[:, :2] <= [x, y]) & ([x, y] < boxes[:, 2:])).all(1)).any():
            categories.append("frame_anchor")
        for key in categories:
            counts[key] += 1
            counts[key + "_matched"] += int(i in hits)
    counts["rotated_rows"] = sum(e.get("rotation", 0) != 0 for e in entities)
    return counts


def review(base, out):
    verify(base)
    scores = json.loads((out / "verify.json").read_bytes())["details"]
    totals = Counter()
    details = {}
    for item in map(json.loads, (base / "inputs/manifest.jsonl").read_bytes().splitlines()):
        key = item["id"]

        def read(suffix, key=key):
            return json.loads((out / (key + suffix)).read_bytes())

        sheet = read(".json")
        native = read(".cad.json")
        if sheet["source"] != item or native["source"] != item or key not in scores:
            raise ValueError("wrong source or not verified")
        reference = json.loads((base / "reference" / (key + ".json")).read_bytes())
        rows = [e for e in native["entities"] if e["type"] in ("TEXT", "MTEXT")]
        counts = labels(reference, rows, sheet.get("frames", []))
        if (out / (key + ".semantic.json")).exists():
            report = read(".semantic.json")
            if report["source"] != item:
                raise ValueError("wrong graph")
            names = Counter(d["block"] for d in report["devices"] if "block" in d)
            counts.update(definitions=len(names), copies=sum(names.values()) - len(names))
            counts.update(
                "tag_" + d["hypothesis"]["kind"]
                for d in report["devices"]
                if d["hypothesis"] and "block" in d
            )
            net = report["source_network"]
            counts.update(
                nets=len(net["nets"]),
                ports=sum(len(n["ports"]) for n in net["nets"]),
                multi_port=sum(len(n["ports"]) > 1 for n in net["nets"]),
            )
            for phase in ["before", "after"]:
                for name, events in report[phase].items():
                    counts[phase + "_" + name] = len(events)
            counts.update("fix_" + edit["kind"] for edit in report["edits"])
        totals.update(counts)
        details[key] = counts
    return dict(totals=totals, details=details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = review(args.benchmark, args.output)
    print(result["totals"])
    (args.output / "review.json").write_text(json.dumps(result, indent=2))
