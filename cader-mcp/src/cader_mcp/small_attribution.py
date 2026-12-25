"""Attribute frozen P3.24 trial outcomes after prediction. This code makes no drawing decisions."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

from . import cad_ocr
from .corpus_benchmark import digest, projected, verify
from .corpus_score import RADIUS
from .sheet_benchmark import load_sheet
from .sheet_fonts import fit
from .sheet_spot_read import permitted
from .small_assess import _linked, pair
from .small_regions import upright, without_rules
from .small_replay import SINGLE, read
from .small_review import PINNED


def uncertain(row):
    text, p = row["binary"]
    other, q = row["grayscale"]
    if text != other:
        return "disagree"
    if row["ambiguity"]:
        return "ambiguity"
    if not 0.982 <= min(p, q) <= max(p, q) <= 1:
        return "confidence"
    if not 0.42 <= row["detector"] <= 1:
        return "detector"
    if not (permitted(text) and len(text) <= 20 and all(c.isalnum() or c in ".+-_/" for c in text)):
        return "character_set"
    if row["rotation"] not in (0, 90, 270):
        return "direction"
    return "other_uncertain"


def cohort(ink, clean_image, entry):
    """Recreate the historic two-pixel ring and old single-character model diagnostics."""
    x, y, r, b = entry["box"]
    value = entry["binary"][0]
    angle = entry["rotation"]
    if uncertain(entry) != "other_uncertain" or not (
        3 <= x < r <= ink.shape[1] - 3 and 3 <= y < b <= ink.shape[0] - 3
    ):
        return ()
    line = upright(ink, entry["box"], angle)
    if ink[y - 2 : b + 2, x - 2 : r + 2].sum() != line.sum():
        if not angle:
            return ()
        clean = clean_image()
        result = ["rotated_ring"]
        if (
            np.array_equal(clean[y:b, x:r], ink[y:b, x:r])
            and clean[y - 2 : b + 2, x - 2 : r + 2].sum() == line.sum()
        ):
            fits = fit(line, value)
            if (
                fits
                and fits[0]["score"] >= 0.825
                and 0.6 <= fits[0]["ink_ratio"] <= 1.6
                and 0.36 <= fits[0]["factor"] <= 1.52
            ):
                result.append("rotated_fit")
        return result
    h, w = line.shape
    if len(value) != 1 or not (
        7 <= h <= 19 and 0.24 * h <= w <= 1.7 * h and 0.07 <= line.mean() <= 0.72
    ):
        return ()
    vote = cad_ocr.read_line(line)
    return () if vote and vote["text"] == value and cad_ocr.accepted(vote) else ("single_rejected",)


def exact(ref, rows, old):
    """Use geometric assignment once across the complete reference before filtering."""
    identity = {id(row): j for j, row in enumerate(rows)}
    if len(identity) != len(rows):
        raise ValueError("duplicated row identity")
    return {
        i: identity[id(entry)]
        for i, entry in pair(ref, rows)
        if i not in old
        and entry is not None
        and ref["labels"][i]["value"] in (entry["binary"][0], entry["grayscale"][0])
    }


def verify_entries(rows, outcomes, evidence, base, cad):
    expected = [j for j, reason in enumerate(outcomes) if reason == "trial"]
    if len(rows) != len(outcomes) or [e["window"] for e in evidence] != expected:
        raise ValueError("window count or order changed")
    n = len(base["label_targets"])
    if (
        base["label_targets"] != cad["label_targets"][:n]
        or len(cad["label_targets"]) != n + len(evidence)
        or base["entities"][:n] != cad["entities"][:n]
    ):
        raise ValueError("existing label changed")
    indices = {}
    for index, e in enumerate(evidence, n):
        row = rows[e["window"]]
        actual = cad["entities"][index]
        if (
            index != e["index"]
            or e["box"] != row["box"]
            or e["box"] != cad["label_targets"][index]
            or actual["type"] not in ("TEXT", "MTEXT")
            or actual["value"] != row["binary"][0]
            or actual["value"] != row["grayscale"][0]
            or actual.get("rotation", 0) != row["rotation"]
        ):
            raise ValueError("misbound trial entity")
        indices[e["window"]] = index
    return indices


def artifacts(item, prior, old, trial):
    key = item["id"]

    def fetch(folder, suffix):
        return folder / (key + suffix)

    original = fetch(prior, ".cad.json")
    legacy = fetch(old / "rescan", ".json")
    expanded = fetch(old / "extended", ".json")
    a, b = read(legacy), read(expanded)
    before = read(original)
    receipt = read(fetch(trial, ".receipt.json"))
    past = old / "replay"
    hist = read(fetch(past, ".receipt.json"))
    if (
        any(packet["source"] != item for packet in (a, b, before, receipt, hist))
        or receipt["model"] != SINGLE
        or "allow" in receipt
        or a["model"] != PINNED
        or b["model"] != PINNED
        or a["limit"] != 960
        or b["limit"] != 1440
        or a["rows"] != b["rows"][: len(a["rows"])]
        or not digest(legacy) == b["previous"] == hist["predictions"]
        or digest(expanded) != receipt["observations"]
        or not digest(original) == receipt["prior"][".cad.json"] == hist["prior"]
    ):
        raise ValueError("unexpected replay inputs")
    previous = final = before
    if hist["screened"]:
        path = fetch(past, ".cad.json")
        if digest(path) != hist["files"][".cad.json"]:
            raise ValueError("changed P3.23 file")
        previous = read(path)
    evidence = []
    outcomes = receipt["outcomes"]
    if receipt["preflight"]:
        for suffix in (".cad.json", ".text.json"):
            if digest(fetch(trial, suffix)) != receipt["files"][suffix]:
                raise ValueError("changed P3.24 file")
        final = read(fetch(trial, ".cad.json"))
        trace = read(fetch(trial, ".text.json"))["recovery"]["coexist"]
        evidence = trace["accepted"]
        if trace["outcomes"] != outcomes or receipt["added"] != len(evidence):
            raise ValueError("inconsistent outcomes")
    elif receipt["files"] or fetch(trial, ".cad.json").exists():
        raise ValueError("unexpected trial output")
    indices = verify_entries(b["rows"], outcomes, evidence, before, final)
    return before, previous, final, a["rows"], b["rows"], outcomes, indices


def record(i, j, row, earlier, later, indices, outcomes):
    old = earlier.get(i, ("unpaired", None))[0]
    status, entity = later.get(i, ("unpaired", None))
    reason = outcomes[j]
    if reason == "uncertain":
        reason = uncertain(row)
    same = j in indices and indices[j] == entity
    return dict(window=j, reference=i, gate=reason, previous=old, final=status, matched_window=same)


def rotated_anchor(ref, i, entry, entity):
    """Diagnostic only. Compare the observed anchor and an unmodified left baseline."""
    angle = entry["rotation"]
    x, y, r, b = entry["box"]
    left = {90: (r - 1, b - 1), 270: (x, y)}[angle]
    observed = (entity["at"][0], -entity["at"][1])
    target = ref["labels"][i]
    truth = projected(target["anchor"], ref["transform"])
    return dict(
        angle=angle,
        reference_align=target["alignment"],
        observed_align=entity.get("align", "LEFT"),
        observed_distance=math.dist(truth, observed),
        left_distance=math.dist(truth, left),
    )


def count(groups, kind, entry):
    before = entry["previous"] == "strict"
    after = entry["final"] == "strict"
    counts = groups[kind]
    counts["count"] += 1
    counts["gate_" + entry["gate"]] += 1
    counts["final_" + entry["final"]] += 1
    if "anchor" in entry:
        comparison = entry["anchor"]
        counts["rotated_written"] += 1
        counts["left_within_radius"] += int(comparison["left_distance"] <= RADIUS)
    counts.update(
        previous_strict=int(before),
        gained=int(after and not before),
        lost=int(before and not after),
        strict_from_same_window=int(after and entry["matched_window"]),
    )


def assess(benchmark, prior, old, trial):
    verify(benchmark)
    if cad_ocr.current() is None:
        raise ValueError("missing pinned baseline model")
    cv2.setNumThreads(1)
    groups = defaultdict(Counter)
    overall = Counter()
    details = {}
    for item in map(json.loads, (benchmark / "inputs/manifest.jsonl").read_bytes().splitlines()):
        ink = load_sheet(benchmark / "inputs", item)
        before, previous, final, short, extended, outcomes, indices = artifacts(
            item, prior, old, trial
        )
        key = item["id"]
        ref = read(benchmark / "reference" / (key + ".json"))
        baseline, earlier, later = [_linked(cad, ref, item)[1] for cad in (before, previous, final)]
        original = exact(ref, short, baseline)
        expanded = exact(ref, extended, baseline)
        notes = []
        cleaned = None

        def clean(image=ink):
            nonlocal cleaned
            if cleaned is None:
                cleaned = without_rules(image)
            return cleaned

        for i, j in original.items():
            for kind in cohort(ink, clean, short[j]):
                entry = record(i, j, short[j], earlier, later, indices, outcomes)
                if j in indices and short[j]["rotation"]:
                    entry["anchor"] = rotated_anchor(
                        ref, i, short[j], final["entities"][indices[j]]
                    )
                count(groups, kind, entry)
                groups[kind]["same_extended_pair"] += int(expanded.get(i) == j)
                notes.append(dict(entry, group=kind))
        for i, j in expanded.items():
            entry = record(i, j, extended[j], earlier, later, indices, outcomes)
            if j in indices and extended[j]["rotation"]:
                entry["anchor"] = rotated_anchor(ref, i, extended[j], final["entities"][indices[j]])
            count(groups, "correct", entry)
            notes.append(dict(entry, group="correct"))
        details[key] = notes
        overall.update(
            pages=1, earlier_exact=len(original), expanded_exact=len(expanded), added=len(indices)
        )
        for i, _ in pair(ref, ()):
            old_strict = earlier.get(i, (None,))[0] == "strict"
            strict = later.get(i, (None,))[0] == "strict"
            overall.update(
                reference=1,
                earlier_strict=int(old_strict),
                strict=int(strict),
                gained=int(strict and not old_strict),
                lost=int(old_strict and not strict),
            )
        del ink, cleaned, clean
    return dict(overall=overall, groups=groups, details=details)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("benchmark", "prior", "old", "trial"):
        cli.add_argument(name, type=Path)
    print(json.dumps(assess(**vars(cli.parse_args())), indent=2))
