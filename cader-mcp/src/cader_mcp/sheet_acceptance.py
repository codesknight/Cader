"""Read-only, post-drawing comparison with independent projected labels and native evidence."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from .corpus_benchmark import verify
from .sheet_live import verify_entities
from .sheet_review import labels
from .sheet_series import manifest


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def check_native(folder, key, item, source, model):
    native = folder / "acceptance" / key / "native"
    report = read(native / "report.json")
    dispatch = read(native.parent / "dispatch.json")
    batch = folder / (key + ".cad.json")
    data = read(batch)
    if (
        not report["ok"]
        or not report["local_verified"]
        or dispatch != {"source": item["sha256"], "batch": digest(batch), "target": "native"}
        or report["batch_sha256"] != dispatch["batch"]
        or data["source"] != item
        or digest(native / "result.dwg") != report["dwg_sha256"]
        or digest(source) != item["sha256"]
    ):
        raise ValueError("unverified source or DWG")
    review = read(model / (key + ".json"))
    receipt = review["receipt"]
    if (
        review["mode"] != "agent-review"
        or review.get("review_window") is not None
        or review["source"] != item["sha256"]
        or not review["ok"]
        or not review.get("review")
        or receipt["proof_sha256"] != digest(native / "proof.png")
        or any(
            report[k] != receipt[k]
            for k in (
                "dwg_sha256",
                "batch_sha256",
                "counts",
                "verified_entities",
                "verified_blocks",
                "after",
                "retained",
            )
        )
    ):
        raise ValueError("unbound agent assessment")
    rows = data["entities"]
    changes = read(native / "changes.json")
    if (
        len(rows) != report["verified_entities"]
        or len(data["blocks"]) != report["verified_blocks"]
        or len(changes["accepted"]) != report["retained"]
    ):
        raise ValueError("receipt mismatch")
    for change in changes["accepted"]:
        row = rows[change["index"]]
        if row["type"] not in ("MTEXT", "TEXT") or change["after"] < change["before"] + 0.02:
            raise ValueError("unexpected correction")
        row.update(at=change["at"], height=change["height"])
        if row["type"] == "TEXT":
            row["factor"] = change["factor"]
            if "style" in change:
                if data.get("text_trials") != 1 or change["style"] not in ("CADER", "CADER_SONG"):
                    raise ValueError("unexpected font change")
                row["style"] = change["style"]
    if "typeset" in report:
        from .sheet_layout_audit import apply_layout

        apply_layout(native, data, report)
    if Counter(e["type"] for e in rows) != report["counts"]:
        raise ValueError("receipt mismatch")
    verify_entities(
        native, rows + [r for paths in data["blocks"].values() for r in paths], layout=True
    )
    return report, review, [e for e in rows if e["type"] in ("TEXT", "MTEXT")]


def evaluate(base, replay, model, retest=None):
    verify(base)
    cases = {
        v["id"]: v["category"]
        for v in map(json.loads, (base / "cases.jsonl").read_bytes().splitlines())
    }
    details = {}
    totals = Counter()
    for item in manifest((base / "inputs").resolve()):
        key = item["id"]
        rerun = bool(retest and (retest / "acceptance" / key).is_dir())
        folder = retest if rerun else replay
        report, review, rows = check_native(
            folder, key, item, base / "inputs" / (key + ".png"), model
        )
        if digest(replay / (key + ".cad.json")) != report["batch_sha256"]:
            raise ValueError("changed drawing plan")
        graph = read(replay / (key + ".semantic.json"))
        if graph["source"] != item:
            raise ValueError("wrong graph source")
        counts = labels(
            read(base / "reference" / (key + ".json")),
            rows,
            read(replay / (key + ".json")).get("frames", []),
        )
        counts.update(report["counts"])
        counts.update(
            entities=report["verified_entities"],
            blocks=report["verified_blocks"],
            tokens=review["reported_tokens"],
            accepted=int(review["quality_accepted"]),
            proposed=report["proposed"],
            retained=report["retained"],
            missing=len(graph["after"]["missing"]),
            unexpected=len(graph["after"]["unexpected"]),
        )
        totals.update(counts)
        details[key] = dict(
            category=cases[key],
            retested=rerun,
            counts=counts,
            before=report["before"]["f1"],
            after=report["after"]["f1"],
            vision={k: review["review"][k] for k in ("layout", "symbols", "labels", "connections")},
        )
    return dict(totals=totals, details=details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("replay", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("--retest", type=Path)
    args = parser.parse_args()
    result = evaluate(args.base, args.replay, args.model, args.retest)
    print(json.dumps(result, indent=2))
