"""Calibrate small native TEXT from frozen DWG proofs. No native benchmark labels."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import fmean, median

import cv2
import numpy as np

from .sheet_layout_audit import receipt
from .sheet_series import manifest
from .sheet_spotter import isolate_rules
from .small_compensate import VERSION, features

PAD = 4


def component(ink):
    """Remove disconnected neighbors, but keep strokes crossing the target boundary."""
    _, labels, _, _ = cv2.connectedComponentsWithStats(ink)
    touching = np.unique(labels[PAD:-PAD, PAD:-PAD])
    return ink & np.isin(labels, touching).astype(np.uint8)


def measure(row, box, source, printed):
    """Signed center displacement and dimension errors in an upright isolated crop."""
    inputs = features(row, box)
    if not inputs:
        return
    name, w, h, left, descent = inputs
    if cv2.boundingRect(source) != (PAD, PAD, w, h):
        return
    x, y, width, height = cv2.boundingRect(printed)
    if (
        min(x, y, printed.shape[1] - x - width, printed.shape[0] - y - height) < 1
        or min(width, height) == 0
        or abs(width - w) > 3
        or abs(height - h) > 3
    ):
        return
    dx, dy = x - PAD + (width - w) / 2, y - PAD + (height - h) / 2
    if max(abs(dx - left), abs(dy - descent)) <= 4:
        return dict(
            profile=name,
            error=[dx, dy, width - w, height - h],
            offsets=[dx - left, dy - descent, width - w, height - h],
            row=row,
            box=box,
            source=source,
            printed=printed,
        )


def profiles(rows):
    grouped = defaultdict(list)
    for record in rows:
        grouped[record["profile"]].append(record["offsets"])
    result = {}
    for name, samples in grouped.items():
        dx, dy, dw, dh = zip(*samples, strict=True)

        def size_bias(values):
            # Spread subpixel quantization over repeated samples, cap each vote at 1 px.
            return fmean(max(-1, min(1, v)) for v in values)

        offsets = [median(dx), median(dy), size_bias(dw), size_bias(dh)]
        result[name] = dict(n=len(samples), offsets=[round(v, 6) for v in offsets])
    return result


def extract(ink, plot, plan, start):
    clean, proof = isolate_rules(ink), isolate_rules(plot)
    boxes = plan["label_targets"]
    for i in range(start, len(boxes)):
        row, box = plan["entities"][i], boxes[i]
        x, y, r, b = box
        if min(x, y, ink.shape[0] - b, ink.shape[1] - r) < PAD:
            continue
        area = np.s_[y - PAD : b + PAD, x - PAD : r + PAD]
        quarter = -int(row.get("rotation", 0) // 90)
        ref = component(np.rot90(clean[area], quarter))
        trial = component(np.rot90(proof[area], quarter))
        sample = measure(row, box, ref, trial)
        if sample:
            yield sample


def calibrate(root):
    sheets, samples = {}, {}
    baseline = manifest((root / "before" / "inputs").resolve())
    aligned = manifest((root / "aligned" / "inputs").resolve())
    if any(item not in baseline for item in aligned):
        raise ValueError("unbound trial sheet")
    for item in baseline:
        key, sha = item["id"], item["sha256"]
        source, _, prior, first = receipt(root / "before", key)
        stage = "aligned" if item in aligned else "trial"
        ink, plot, plan, last = receipt(root / stage, key)
        n = len(prior["label_targets"])
        if (
            prior["source"] != item
            or plan["source"] != item
            or not np.array_equal(source, ink)
            or prior["label_targets"] != plan["label_targets"][:n]
            or any(
                a["value"] != b["value"]
                for a, b in zip(prior["entities"][:n], plan["entities"][:n], strict=True)
            )
        ):
            raise ValueError("different baseline or text")
        rows = list(extract(ink, plot, plan, n))
        sheets[sha] = dict(
            stage=stage,
            before=first["proof"],
            proof=last["proof"],
            batch=last["batch"],
            total=len(plan["label_targets"]) - n,
            measured=len(rows),
            profiles=profiles(rows),
        )
        samples[sha] = rows
    return dict(schema=VERSION, sheets=sheets), samples


def run(root, dest, check_reprints=False):
    from .small_compensate_eval import evaluate, repeats

    data, samples = calibrate(root)
    audit = evaluate(data, samples)
    audit["scale_trial"] = evaluate(data, samples, allow_scale=True)
    if check_reprints:
        audit["guard"] = repeats(root, "trial", "guard")
        audit["validated"] = repeats(root, "aligned", "validated")
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / "model.json").open("x") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    with (dest / "holdout.json").open("x") as f:
        json.dump(audit, f, indent=2, sort_keys=True)
    print(audit["all"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--check-reprints", action="store_true")
    run(**vars(parser.parse_args()))
