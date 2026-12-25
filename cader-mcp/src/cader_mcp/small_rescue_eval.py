"""Score frozen proposals against the native database. No prediction or write path."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from .corpus_benchmark import digest, projected, verify
from .corpus_score import RADIUS
from .small_assess import _linked, pair
from .small_attribution import exact, uncertain
from .small_replay import read
from .small_rescue import verified


def _compare(entry, target, transform):
    label = entry["label"]
    point = label["at"][0], -label["at"][1]
    distance = math.dist(point, projected(target["anchor"], transform))
    if label["value"] != target["value"]:
        return "different"
    return "strict" if distance <= RADIUS else "shifted"


def measure(ref, rows, links, history, packet):
    by_id = {id(row): j for j, row in enumerate(rows)}
    assigned = {by_id[id(row)]: i for i, row in pair(ref, rows) if row is not None}
    withheld = {j for j in exact(ref, rows, links).values() if history[j] != "trial"}
    decisions = packet["outcomes"]
    gates = Counter()
    remaining = Counter()
    for j in withheld:
        key = uncertain(rows[j]) if history[j] == "uncertain" else history[j]
        gates[key] += 1
        remaining[decisions[j]] += 1
    summary = Counter()
    events = []
    for entry in packet["accepted"]:
        j = entry["window"]
        reason = uncertain(rows[j]) if history[j] == "uncertain" else history[j]
        target = j in withheld
        i = assigned.get(j)
        status = "unconfirmed" if i is None else _compare(entry, ref["labels"][i], ref["transform"])
        summary["proposed"] += 1
        summary["small_" + status] += 1
        summary["target"] += int(target)
        if target:
            summary["target_" + status] += 1
            summary["target_from_" + reason] += 1
        events.append(
            dict(
                window=j,
                reference=i,
                target=target,
                gate=reason,
                witness=entry["witness"],
                status=status,
            )
        )
    return summary, gates, remaining, events


def evaluate(benchmark, prior, predictions, previous, frozen):
    verify(benchmark)
    inputs = benchmark / "inputs"
    manifest = read(frozen / "manifest.json")
    items = list(map(json.loads, (inputs / "manifest.jsonl").read_bytes().splitlines()))
    if set(manifest["files"]) != {item["id"] for item in items}:
        raise ValueError("different benchmark membership")
    summary, gates, remaining, full = Counter(), Counter(), Counter(), Counter()
    details = {}
    witnesses = defaultdict(Counter)
    for item in items:
        key = item["id"]
        additions = verified(inputs, prior, predictions, previous, frozen, item)
        packet = read(frozen / (key + ".json"))
        rows = read(predictions / (key + ".json"))["rows"]
        history = read(previous / (key + ".receipt.json"))["outcomes"]
        cad = read(prior / (key + ".cad.json"))
        ref = read(benchmark / "reference" / (key + ".json"))
        base, links, before = _linked(cad, ref, item)
        count, old, new, events = measure(ref, rows, links, history, packet)
        summary.update(count)
        summary.update(
            sheets=1, with_proposals=int(bool(additions)), with_target=int(bool(count["target"]))
        )
        gates.update(old)
        remaining.update(new)
        if additions:
            preview = dict(
                cad,
                entities=base + [e["label"] for e in additions],
                label_targets=cad["label_targets"] + [e["box"] for e in additions],
            )
            _, after, result = _linked(preview, ref, item)
            full["strict_change"] += result["strict"] - before["strict"]
            by_prediction = {j: (s, i) for i, (s, j) in after.items()}
            for j, event in enumerate(events, len(base)):
                status, index = by_prediction.get(j, ("unconfirmed", None))
                full[status] += 1
                witnesses[event["witness"]][status] += 1
                event.update(full_status=status, full_index=index)
                if event["target"] and event["reference"] == index and status == "strict":
                    full["target_same_entity_strict"] += 1
                if status == "unconfirmed":
                    label = preview["entities"][j]
                    anchor = (label["at"][0], -label["at"][1])
                    if any(
                        math.dist(anchor, projected(t["anchor"], ref["transform"])) <= 20
                        for t in ref["labels"]
                    ):
                        full["unconfirmed_near_native_anchor"] += 1
                    else:
                        full["unconfirmed_no_nearby_anchor"] += 1
        details[key] = events
    if summary["proposed"] != manifest["accepted"] or remaining["trial"] != summary["target"]:
        raise ValueError("inconsistent count")
    return dict(
        manifest=digest(frozen / "manifest.json"),
        summary=summary,
        prior_gates=gates,
        decisions=remaining,
        all_heights=full,
        witnesses=witnesses,
        details=details,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("benchmark", "prior", "predictions", "previous", "frozen"):
        parser.add_argument(key, type=Path)
    print(json.dumps(evaluate(**vars(parser.parse_args())), indent=2))
