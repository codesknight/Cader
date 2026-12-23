"""Post-redraw P1 migration matrix for fixed reference IDs, not aggregate deltas."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from .corpus_benchmark import projected, verify
from .sheet_diagnostics import diagnose


def classifications(base, run, key, item):
    def load(path):
        return json.loads(path.read_bytes())

    cad = load(run / "final" / (key + ".cad.json"))
    ocr = load(run / "ocr" / (key + ".json"))
    if cad["source"] != item or ocr["source"] != item:
        raise ValueError("wrong input")
    rows = [t for t in cad["entities"] if t["type"] in ("TEXT", "MTEXT")]
    reference = load(base / "reference" / (key + ".json"))
    by_id = {}
    counts = diagnose(reference, rows, cad["label_targets"], ocr, assignments=by_id)
    if len(by_id) != len(reference["labels"]):
        raise ValueError("missing reference")
    return by_id, counts


def transition(before, after):
    if before.keys() != after.keys():
        raise ValueError("different reference cohort")
    counts = defaultdict(Counter)
    for i, (old, _) in before.items():
        counts[old][after[i][0]] += 1
    return counts


def review_windows(ink, ref, ocr, emitted):
    """Diagnostic only. Compare both readers, isolated raster trials and final output."""
    import cv2
    import numpy as np

    from .sheet_fonts import fit
    from .sheet_native import isolate, window_key

    summary = Counter()
    evidence = []
    empty = np.zeros_like(ink)
    for candidate in ocr["second"]:
        key = window_key(candidate)
        x, y, r, b, angle = key
        local = {t["text"] for t in ocr["labels"] + ocr["local"] if window_key(t) == key}
        if not local:
            raise ValueError("second read without matching local window")
        value = candidate["text"]
        summary["readable"] += 1
        summary["agree"] += int(value in local)
        isolated = isolate(ink, empty, [x, y, r + 1, b + 1])
        margins = []
        if isolated:
            image = np.rot90(isolated[1], -(angle // 90))
            for patch in (
                image,
                cv2.resize(image, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST),
            ):
                baseline = [f["score"] for s in local for f in fit(patch, s)]
                trial = fit(patch, value)
                if baseline and trial:
                    margins.append((trial[0]["score"], max(baseline)))
        better = len(margins) == 2 and all(t >= max(0.67, s + 0.045) for t, s in margins)
        summary["isolated"] += int(isolated is not None)
        summary["both_comparable"] += int(len(margins) == 2)
        summary["both_improved"] += int(better)
        anchors = []
        for i, label in enumerate(ref["labels"]):
            u, v = projected(label["anchor"], ref["transform"])
            if (
                x - 5 <= u <= r + 5
                and y - 5 <= v <= b + 5
                and round(label["rotation"]) % 360 == angle
            ):
                anchors.append(i)
        if len(anchors) != 1:
            continue
        i = anchors[0]
        expected = ref["labels"][i]["value"]
        summary["unique"] += 1
        summary["local_exact"] += int(expected in local)
        summary["second_exact"] += int(expected == value)
        if expected == value and expected not in local:
            summary["second_only"] += 1
            summary["second_only_both_improved"] += int(better)
            summary["second_only_strict"] += int(emitted[i][0] == "strict")
        evidence.append(dict(reference=i, margins=margins, outcome=emitted[i][0]))
    return summary, evidence


def compare(base, old, new):
    from .sheet_benchmark import load_sheet

    verify(base)
    summary = defaultdict(Counter)
    delta = Counter()
    details = {}
    trials = Counter()
    windows = {}
    for item in map(json.loads, (base / "inputs/manifest.jsonl").read_bytes().splitlines()):
        key = item["id"]
        before, a = classifications(base, old, key, item)
        after, b = classifications(base, new, key, item)
        table = transition(before, after)
        ocr = json.loads((new / "ocr" / (key + ".json")).read_bytes())
        if ocr.get("second"):
            ref = json.loads((base / "reference" / (key + ".json")).read_bytes())
            trial, windows[key] = review_windows(load_sheet(base / "inputs", item), ref, ocr, after)
            trials.update(trial)
        details[key] = table
        for state, counts in table.items():
            summary[state].update(counts)
        delta[
            "improved"
            if a["strict"] < b["strict"]
            else "equal"
            if a["strict"] == b["strict"]
            else "declined"
        ] += 1
    return dict(sheets=delta, totals=summary, details=details, trials=trials, windows=windows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ("benchmark", "before", "after"):
        ap.add_argument(key, type=Path)
    args = ap.parse_args()
    print(json.dumps(compare(args.benchmark, args.before, args.after), indent=2))
