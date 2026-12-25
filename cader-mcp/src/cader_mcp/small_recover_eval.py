"""Freeze image-only additions, then attribute the original withheld cohort separately."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import cv2

from .corpus_benchmark import digest, projected, verify
from .local_vectors import select
from .sheet_benchmark import load_sheet
from .sheet_series import manifest
from .small_assess import _linked
from .small_attribution import exact, uncertain
from .small_recover import propose
from .small_replay import read
from .small_rescue import verified


def _packet(inputs, prior, predictions, original, rescue, item):
    k = item["id"]
    raw, cad, text = (read(prior / (k + s)) for s in (".json", ".cad.json", ".text.json"))
    observations = read(predictions / (k + ".json"))
    history = read(original / (k + ".receipt.json"))
    if any(o["source"] != item for o in (cad, raw, text, observations, history)):
        raise ValueError("different sheet")
    guesses = []
    if history["files"]:
        plan = original / (k + ".text.json")
        if digest(plan) != history["files"][".text.json"]:
            raise ValueError("changed original proposals")
        guesses = read(plan)["recovery"]["coexist"]["accepted"]
    guesses.extend(verified(inputs, prior, predictions, original, rescue, item))
    return (
        load_sheet(inputs, item),
        cad,
        raw["records"],
        text["preflight"],
        observations["rows"],
        history["outcomes"],
        guesses,
    )


def freeze(inputs, prior, predictions, original, rescue, frozen):
    cv2.setNumThreads(1)
    frozen.mkdir()
    files = {}
    for item in manifest(inputs.resolve()):
        args = _packet(inputs, prior, predictions, original, rescue, item)
        additions = propose(*args)
        key = item["id"]
        path = frozen / (key + ".json")
        with path.open("x") as f:
            json.dump(dict(source=item, accepted=additions), f, allow_nan=False)
        files[key] = digest(path)
    with (frozen / "manifest.json").open("x") as f:
        json.dump(dict(files=files), f)


def withheld(ref, rows, pairs, first, second):
    """Lock the previous two stages. Do not re-add former trials lost to geometry."""
    if len(first) != len(rows) or len(second) != len(rows):
        raise ValueError("different window count")
    return {
        i: key
        for key, i in exact(ref, rows, pairs).items()
        if first[i] != "trial" and second[i] != "trial"
    }


def evaluate(benchmark, prior, predictions, original, previous, frozen):
    """Preview geometry against the actual previous DXF plan. This is not CAD acceptance."""
    verify(benchmark)
    inputs = benchmark / "inputs"
    totals = Counter()
    by_route = defaultdict(Counter)
    items = manifest(inputs.resolve())
    files = read(frozen / "manifest.json")["files"]
    if set(files) != {q["id"] for q in items}:
        raise ValueError("changed cohort")
    for item in items:
        key = item["id"]
        packet = frozen / (key + ".json")
        history = read(original / (key + ".receipt.json"))
        previous_trial = read(previous / (key + ".receipt.json"))
        observation = predictions / (key + ".json")
        before = prior / (key + ".cad.json")
        if (
            files[key] != digest(packet)
            or any(o["source"] != item for o in (history, previous_trial, read(packet)))
            or not digest(observation) == previous_trial["observations"] == history["observations"]
            or not digest(before)
            == previous_trial["prior"][".cad.json"]
            == history["prior"][".cad.json"]
        ):
            raise ValueError("unbound evaluation")
        if previous_trial.get("engine") != "local-v1" or "allow" in history:
            raise ValueError("expected full previous trials")
        cad = read(before)
        rows = read(observation)["rows"]
        ref = read(benchmark / "reference" / (key + ".json"))
        _, pairs, _ = _linked(cad, ref, item)
        one, two = history["outcomes"], previous_trial["outcomes"]
        targets = withheld(ref, rows, pairs, one, two)
        additions = read(packet)["accepted"]
        totals.update(
            sheets=1, withheld=len(targets), proposed=len(additions), active=int(bool(additions))
        )
        if not additions:
            continue
        if previous_trial["files"]:
            path = previous / (key + ".cad.json")
            if digest(path) != previous_trial["files"][".cad.json"]:
                raise ValueError("changed prior trial")
            cad = read(path)
        styles = {"CADER"} | {
            e.get("style", "CADER") for e in cad["entities"][: len(cad["label_targets"])]
        }
        eligible = []
        seen = set()
        for g in additions:
            i = g["window"]
            if type(i) is not int or not 0 <= i < len(rows):
                raise ValueError("invalid addition index")
            row = rows[i]
            if (
                i in seen
                or "trial" in (one[i], two[i])
                or g["recover"] != one[i]
                or row["box"] != g["box"]
                or not row["binary"][0] == row["grayscale"][0] == g["label"]["value"]
                or row["rotation"] != g["label"].get("rotation", 0)
            ):
                raise ValueError("unbound addition")
            seen.add(i)
            if g["label"].get("style", "CADER") in styles:
                eligible.append(g)
        records = read(prior / (key + ".json"))["records"]
        risk = read(prior / (key + ".text.json"))["preflight"]
        plan, accepted, _, states = select(
            load_sheet(inputs, item), cad, records, risk, eligible, ["style"] * len(rows)
        )
        _, after, _ = _linked(plan, ref, item)
        mapping = {j: (s, k) for k, (s, j) in after.items()}
        index = {g["window"]: g["index"] for g in accepted}
        totals.update(geometry=len(index), target_proposals=len(set(targets) & seen))
        points = [projected(t["anchor"], ref["transform"]) for t in ref["labels"]]
        for g in additions:
            i = g["window"]
            status, linked = mapping.get(
                index.get(i), ("no_reference" if i in index else states[i], None)
            )
            totals[status] += 1
            by_route[g["witness"]][status] += 1
            if status == "no_reference":
                x, y = g["label"]["at"]
                if any(math.dist((x, -y), p) <= 20 for p in points):
                    totals["unpaired_near_anchor"] += 1
                else:
                    totals["unpaired_without_anchor"] += 1
            if i in targets and i not in index:
                totals["target_blocked_" + status] += 1
            if i in targets and status == "strict" and linked == targets[i]:
                totals["target_strict"] += 1
                reason = uncertain(rows[i]) if one[i] == "uncertain" else one[i]
                totals["target_from_" + reason] += 1
    return dict(totals=totals, by_route=by_route, manifest=digest(frozen / "manifest.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, first, other in (
        ("freeze", "inputs", "rescue"),
        ("evaluate", "benchmark", "previous"),
    ):
        cli = commands.add_parser(name)
        for key in (first, "prior", "predictions", "original", other, "frozen"):
            cli.add_argument(key, type=Path)
    args = vars(parser.parse_args())
    if args.pop("command") == "freeze":
        freeze(**args)
    else:
        print(json.dumps(evaluate(**args), indent=2))
