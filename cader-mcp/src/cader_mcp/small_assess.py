"""Reconcile frozen image-only proposals with a partial native answer key. No prediction code."""

import argparse
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from .corpus_benchmark import digest, projected, verify
from .sheet_diagnostics import diagnose


def _read(path):
    return json.loads(path.read_bytes())


def _cohorts(label):
    text = label["value"]
    yield "all"
    if round(label["rotation"]) % 360:
        yield "rotated"
    if len(text) == 1:
        yield "single"
    if re.search("[\u3400-\u9fff]", text):
        yield "han"
    elif text.isdigit():
        yield "digits"
    elif re.search("[a-zA-Z]", text) and re.search("[0-9]", text):
        yield "identifier"
    else:
        yield "other"


def pair(reference, candidates):
    """P3.22 one-to-one diagnostic: pair by geometry before comparing text."""
    used = set()
    for i, t in enumerate(reference["labels"]):
        if not 10 <= abs(t["height"] * reference["transform"][0]) < 15:
            continue
        angle = round(t["rotation"]) % 360
        x, y = projected(t["anchor"], reference["transform"])
        choices = []
        for j, entry in enumerate(candidates):
            if j in used or entry["rotation"] != angle:
                continue
            a, b, r, d = entry["box"]
            if a - 5 <= x <= r + 5 and b - 5 <= y <= d + 5:
                choices.append((math.dist((x, y), ((a + r) / 2, (b + d) / 2)), j))
        partner = None
        if choices:
            _, j = min(choices)
            used.add(j)
            partner = candidates[j]
        yield i, partner


def oriented_pairs(reference, candidates):
    """Additional geometry-only diagnostic on oblique text. Keep pair() unchanged.

    A label is eligible only inside its oriented rectangle plus the original
    five-pixel margin. Match by anchor position without consulting spellings.
    """
    import cv2
    import numpy as np

    proposals = {}
    for i, t in enumerate(reference["labels"]):
        angle = round(t["rotation"]) % 360
        if angle % 90 == 0 or not 10 <= abs(t["height"] * reference["transform"][0]) < 15:
            continue
        x, y = projected(t["anchor"], reference["transform"])
        options = []
        for j, e in enumerate(candidates):
            if e["rotation"] != angle or "polygon" not in e:
                continue
            poly = np.asarray(e["polygon"], dtype=np.float32)
            if poly.shape != (4, 2) or not np.isfinite(poly).all():
                raise ValueError("invalid polygon")
            if cv2.pointPolygonTest(poly, (x, y), True) < -5:
                continue
            origin = poly[3]
            if t.get("alignment") == "CENTER":
                origin = (poly[2] + poly[3]) / 2
            if t.get("alignment") == "RIGHT":
                origin = poly[2]
            options.append((math.dist((x, y), origin), j))
        proposals[i] = sorted(options)
    assigned = {}
    occupied = set()
    for _, i, j in sorted((cost, i, j) for i, opts in proposals.items() for cost, j in opts):
        if i not in assigned and j not in occupied:
            assigned[i] = candidates[j]
            occupied.add(j)
    for i in proposals:
        yield i, assigned.get(i)


def compare(reference, candidates, baseline, after=None):
    totals = defaultdict(Counter)
    for i, row in pair(reference, candidates):
        label = reference["labels"][i]
        status = baseline.get(i, ("unpaired", None))[0]
        events = Counter(reference=1)
        events[status] += 1
        if row is not None:
            value = label["value"]
            first, p = row["binary"]
            second, q = row["grayscale"]
            events.update(
                paired=1,
                binary=int(first == value),
                grayscale=int(second == value),
                both=int(first == value == second),
                either=int(value in (first, second)),
            )
            if first == second and min(p, q) >= 0.94:
                events.update(agree=1, agree_correct=int(first == value))
            if row.get("characters"):
                events["same_length"] += int(len(row["characters"]) == len(value))
        if after is not None:
            new = after.get(i, ("unpaired", None))[0]
            events["final_strict"] += int(new == "strict")
            events["new_strict"] += int(status != "strict" and new == "strict")
            events["lost_strict"] += int(status == "strict" and new != "strict")
            events["final_unpaired"] += int(new == "unpaired")
        for cohort in _cohorts(label):
            totals[cohort].update(events)
            if status == "unpaired":
                totals["unpaired_" + cohort].update(events)
    return totals


def _linked(cad, ref, item):
    if cad["source"] != item:
        raise ValueError("different drawing")
    rows = [e for e in cad["entities"] if e["type"] in ("TEXT", "MTEXT")]
    pairs = {}
    result = diagnose(ref, rows, cad["label_targets"], assignments=pairs)
    return rows, pairs, result


def evaluate(base, prior, predicted, model, previous=None, trial=None):
    verify(base)
    signature = digest(model)
    checks = _read(prior / "review.json")["details"]
    summary = defaultdict(Counter)
    original = defaultdict(Counter)
    details = {}
    count = Counter()
    for item in map(json.loads, (base / "inputs/manifest.jsonl").read_bytes().splitlines()):
        key = item["id"]
        filename = key + ".json"
        frozen = _read(predicted / filename)
        if frozen["source"] != item or frozen["model"] != signature:
            raise ValueError("unbound predictions or ranker")
        ref = _read(base / "reference" / filename)
        cad = _read(prior / (key + ".cad.json"))
        before, prior_links, prior_report = _linked(cad, ref, item)
        if prior_report["strict"] != checks[key]["oriented_matched"]:
            raise ValueError("drift in historical strict count")
        after = None
        if trial is not None:
            from .small_trial import verify_trial

            result, stats = verify_trial(trial, prior, predicted, item)
            count.update(stats)
            if result is None:
                after = prior_links
            else:
                final, after, release = _linked(result, ref, item)
                if final[: len(before)] != before:
                    raise ValueError("changed existing native text")
                additions = [s for s, j in after.values() if j >= len(before)]
                count["extra_unmatched"] += len(final) - len(before) - len(additions)
                count.update({"added_" + s: n for s, n in Counter(additions).items()})
                count["strict_change_full_page"] += release["strict"] - prior_report["strict"]
        if previous:
            old = _read(previous / filename)
            if old["source"] != item:
                raise ValueError("unbound earlier detection")
            for name, events in compare(ref, old["rows"], prior_links).items():
                original[name].update(events)
        measurement = compare(ref, frozen["rows"], prior_links, after)
        for name, events in measurement.items():
            summary[name].update(events)
        details[key] = measurement["all"]
        count.update(pages=1, windows=len(frozen["rows"]))
    return dict(pages=count, groups=summary, previous=original, details=details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "prior", "predicted", "model"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--trial", type=Path)
    print(json.dumps(evaluate(**vars(parser.parse_args())), indent=2))
