"""Post-freeze paired P1 audit. Reference coordinates never enter the detector."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from .corpus_benchmark import projected, verify
from .sheet_diagnostics import diagnose
from .sheet_native import window_key


def hits(boxes, point):
    """Existing diagnostic tolerance, with exclusive right and bottom edges."""
    return np.flatnonzero(((point >= boxes[:, :2] - 5) & (point <= boxes[:, 2:] + 4)).all(axis=1))


def measure(reference, old, current, ocr):
    regions = np.asarray([s["box"] for s in ocr.get("detected", [])]).reshape(-1, 4)
    words = ocr.get("instances", [])
    boxes = np.asarray([window_key(t)[:4] for t in words]).reshape(-1, 4) + [0, 0, 1, 1]
    if old.keys() != current.keys() or len(old) != len(reference["labels"]):
        raise ValueError("reference set changed")
    report = Counter(
        detected=len(regions), transcribed=len(words), views=ocr.get("detector_views", 0)
    )
    region_hits = set()
    word_hits = set()
    for idx, label in enumerate(reference["labels"]):
        before = old[idx][0]
        after = current[idx][0]
        if before == "strict":
            report["retained" if after == "strict" else "lost"] += 1
        elif after == "strict":
            report["gained"] += 1
        if before != "unpaired_without_ocr_box":
            continue
        report["initially_missing"] += 1
        report["missing_to_" + after] += 1
        anchor = projected(label["anchor"], reference["transform"])
        raw = hits(regions, anchor)
        reads = hits(boxes, anchor)
        angle = round(label["rotation"]) % 360
        if len(raw):
            report.update(
                hit=1,
                vertical=int(angle in (90, 270)),
                under20=int(abs(label["height"] * reference["transform"][0]) < 20),
            )
            region_hits.update(raw.tolist())
        if len(reads):
            word_hits.update(reads.tolist())
            same = [words[i] for i in reads if words[i]["text"] == label["value"]]
            report.update(
                read=1, same=int(bool(same)), directed=int(any(t["angle"] == angle for t in same))
            )
    report.update(unique_regions=len(region_hits), unique_reads=len(word_hits))
    return report


def read(path):
    return json.loads(path.read_bytes())


def evaluate(bench, before, after):
    verify(bench)
    total = Counter()
    details = {}
    for item in map(json.loads, (bench / "inputs/manifest.jsonl").read_bytes().splitlines()):
        key = item["id"]
        name = key + ".json"
        ref = read(bench / "reference" / name)
        versions = []
        assignments = []
        audit = Counter()
        for root in (before, after):
            cad = read(root / "final" / (key + ".cad.json"))
            ocr = read(root / "ocr" / name)
            if cad["source"] != item or ocr["source"] != item:
                raise ValueError("wrong source")
            rows = [r for r in cad["entities"] if r["type"] in ("TEXT", "MTEXT")]
            versions.append(rows)
            by_id = {}
            diag = diagnose(ref, rows, cad["label_targets"], ocr, assignments=by_id)
            assignments.append(by_id)
            tag = "before_" if root == before else "after_"
            audit.update({tag + k: v for k, v in diag.items()})
        audit.update(measure(ref, *assignments, ocr))
        old, new = versions
        if len(new) < len(old):
            raise ValueError("unexpected label removal")
        audit["added"] = len(new) - len(old)
        for a, b in zip(old, new[: len(old)], strict=True):
            audit["changed_layout"] += int(a != b)
            if (a["value"], a.get("rotation", 0)) != (b["value"], b.get("rotation", 0)):
                raise ValueError("changed earlier reading")
        for state, j in assignments[1].values():
            if j is not None and j >= len(old):
                audit["added_" + state] += 1
        audit["added_extra"] = audit["added"] - sum(
            n for k, n in audit.items() if k.startswith("added_")
        )
        previous, latest = [
            read(root / "final" / (key + ".semantic.json"))["after"] for root in (before, after)
        ]
        for label in ("missing", "unexpected"):
            audit["before_" + label] = len(previous[label])
            audit["after_" + label] = len(latest[label])
            prior = {tuple(x) for x in previous[label]}
            audit["new_" + label] = sum(tuple(x) not in prior for x in latest[label])
        details[key] = audit
        total.update(audit)
    return dict(totals=total, details=details)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ("benchmark", "previous", "current"):
        ap.add_argument(arg, type=Path)
    args = ap.parse_args()
    print(json.dumps(evaluate(args.benchmark, args.previous, args.current), indent=2))
