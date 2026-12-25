"""Compare two verified AutoCAD plots without reading any benchmark labels."""

import argparse
import json
from pathlib import Path

import numpy as np

from .corpus_audit import digest
from .sheet_fidelity import similarity
from .sheet_layout_audit import receipt
from .sheet_spotter import isolate_rules
from .small_replay import read


def compare_window(ink, before, after, axes, box):
    """A decline on either exact or one-pixel overlap vetoes the local edit."""
    x, y, r, b = box
    if not (3 <= x < r <= ink.shape[1] - 3 and 3 <= y < b <= ink.shape[0] - 3):
        raise ValueError("invalid text cell")
    area = np.s_[y - 2 : b + 2, x - 2 : r + 2]
    ref = ink[area]
    original, trial = before[area], after[area]
    if not ref.any() or not original.any() or not trial.any():
        return dict(keep=False, reason="blank")
    a, c = similarity(ref, original)
    d, e = similarity(ref, trial)
    lost = int((axes[area] & original & (1 - trial)).sum())
    changed = int(np.count_nonzero(original != trial))
    reason = "retain"
    if lost:
        reason = "line"
    elif d < a or e < c:
        reason = "regression"
    elif d < 0.90 or e < 0.58 or d + e <= a + c + 0.003 or not changed:
        reason = "weak"
    return dict(keep=reason == "retain", reason=reason, before=[a, c], after=[d, e], lost=lost)


def review(before, trial, experiments, item):
    from .sheet_benchmark import load_gray

    load_gray(before / "inputs", item)
    key = item["id"]
    first = receipt(before, key)
    second = receipt(trial, key)
    return compare_receipts(first, second, experiments, item)


def compare_receipts(first, second, experiments, item):
    key = item["id"]
    ink, original, prior, old_hash = first
    other, after, current, new_hash = second
    trace = read(experiments / (key + ".receipt.json"))
    if (
        not np.array_equal(ink, other)
        or prior["source"] != item
        or current["source"] != item
        or trace["source"] != item
        or old_hash["batch"] != trace["prior"][".cad.json"]
        or new_hash.get("frozen", old_hash) != old_hash
        or new_hash["batch"] != trace["files"][".cad.json"]
        or digest(experiments / (key + ".text.json")) != trace["files"][".text.json"]
    ):
        raise ValueError("run not bound to trial")
    old = prior["label_targets"]
    count = len(old)
    candidates = read(experiments / (key + ".text.json"))["recovery"]["coexist"]["accepted"]
    if old + [t["box"] for t in candidates] != current["label_targets"]:
        raise ValueError("changed label targets")
    for i, row in enumerate(prior["entities"][:count]):
        if row["value"] != current["entities"][i]["value"]:
            raise ValueError("existing text changed")
    axes = ink - isolate_rules(ink)
    rows = []
    for j, t in enumerate(candidates, count):
        entity = current["entities"][j]
        if (
            t["index"] != j
            or entity["value"] != t["label"]["value"]
            or entity.get("rotation", 0) != t["label"].get("rotation", 0)
        ):
            raise ValueError("unverified trial content")
        local = compare_window(ink, original, after, axes, t["box"])
        rows.append(dict(window=t["window"], index=j, **local))
    return dict(
        source=item,
        before=old_hash,
        after=new_hash,
        observations=trace["observations"],
        before_score=similarity(ink, original),
        after_score=similarity(ink, after),
        rows=rows,
    )


def rerun(before, trial, experiments, item, prior, predictions, ocr, model_path, out):
    """Run a new, independent experiment containing only the proposed winning windows."""
    from .small_replay import replay

    decision = review(before, trial, experiments, item)
    path = out / "selection"
    path.mkdir(exist_ok=True)
    key = item["id"]
    with (path / (key + ".json")).open("x") as f:
        json.dump(decision, f)
    allow = {t["window"] for t in decision["rows"] if t["keep"]}
    if not allow:
        return (0, 0)
    if decision["observations"] != digest(predictions / (key + ".json")):
        raise ValueError("different OCR evidence")
    return replay(before / "inputs", prior, predictions, ocr, model_path, out, item, allow=allow)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "trial", "experiments", "prior", "predictions", "ocr", "model", "dest"):
        parser.add_argument(name, type=Path)
    options = parser.parse_args()
    options.dest.mkdir()
    for source in map(
        json.loads, (options.before / "inputs/manifest.jsonl").read_bytes().splitlines()
    ):
        result = rerun(
            options.before,
            options.trial,
            options.experiments,
            source,
            options.prior,
            options.predictions,
            options.ocr,
            options.model,
            options.dest,
        )
        print(*result, flush=True)
