"""Freeze on development data before scoring the 94 native validation rows."""

import argparse
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from . import cad_print
from . import cad_sequence as seq
from .cad_print_data import crop, inventory
from .cad_sequence_data import sha
from .cad_sequence_eval import distance, predict, report
from .cad_sequence_transfer import oriented


def printed(cad, part, model):
    items, signature = inventory(cad)
    if signature != model[1].get("prints", signature):
        raise ValueError("wrong print dataset")
    for split, row in items:
        if split != part:
            continue
        upright = crop(cad, row)
        image = np.rot90(upright, int(row["rotation"]) // 90)
        for mode in ("print", "known"):
            if mode == "known" and part == "development":
                continue
            result = seq.infer(image, model) if mode == "print" else oriented(upright, model)
            text = row["text"]
            guessed = result["text"] if result else ""
            tags = ["all", row["category"], row["style"], "angle_" + str(row["rotation"])]
            if row["height"] < 20:
                tags.append("small")
            if all(c in model[1]["alphabet"] for c in text):
                tags.append("in_alphabet")
            yield dict(
                kind=mode,
                result=result,
                exact=guessed == text,
                edits=distance(guessed, text),
                tags=tags,
                length=len(text),
                angle=bool(result and result.get("angle") == row["rotation"]),
            )


def choose(rows, meta):
    choices = []
    for score in (
        0.90,
        0.95,
        0.97,
        0.98,
        0.99,
        0.995,
        0.998,
        0.999,
        0.9995,
        0.9998,
        0.9999,
        0.99999,
    ):
        for margin in (0.01, 0.03, 0.05, 0.08, 0.12, 0.16, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5):
            gate = dict(meta, score=score, margin=margin)
            take = Counter()
            wrong = Counter()
            for row in rows:
                if seq.passes(row["result"], gate):
                    take[row["kind"]] += 1
                    wrong[row["kind"]] += int(not row["exact"])
            if (
                take["line"] >= 30
                and take["clean"] >= 10
                and take["print"] >= 10
                and all(wrong[k] <= n * 0.02 for k, n in take.items())
            ):
                choices.append((take["print"], sum(take.values()), score, margin))
    if not choices:
        raise ValueError("insufficient development support")
    return max(choices)[2:]


def parity(out, weights):
    with np.load(out / "model/parity.npz", allow_pickle=False) as check:
        pred = np.stack([seq.forward(x, weights) for x in check["sample"]])
        expected = check["expected"]
        err = float(np.max(np.abs(pred - expected)))
        if err > 0.25 or not np.array_equal(pred.argmax(-1), expected.argmax(-1)):
            raise ValueError("CPU export changed predictions")
        return err


def freeze(out, model, rows):
    arrays, meta = model
    err = parity(out, arrays)
    score, margin = choose(rows, meta)
    meta = dict(meta, score=score, margin=margin)
    raw = seq.encode(arrays, meta)
    with (out / "sequence.bin").open("xb") as stream:
        stream.write(raw)
    stats = dict(
        model=sha(raw),
        epoch=meta["epoch"],
        score=score,
        margin=margin,
        parity=err,
        development=report(rows, meta),
    )
    (out / "development.json").write_text(json.dumps(stats, sort_keys=True, indent=2))
    print(stats["model"], score, margin, flush=True)
    print({k: v for k, v in stats["development"].items() if k.endswith("/all")})


def run(cad, old, out, test):
    if not test:
        raw = (out / "model/best.bin").read_bytes()
        model = seq.decode(raw, sha(raw))
        dev = list(printed(cad, "development", model)) + list(predict(old, "development", model))
        freeze(out, model, dev)
        return
    base, model = seq.current(), cad_print.current()
    frozen = json.loads((out / "development.json").read_bytes())
    if not model or not base or frozen["model"] != cad_print.PINNED_SHA256:
        raise ValueError("model not frozen")
    scores = dict(base=seq.PINNED_SHA256, model=cad_print.PINNED_SHA256)
    for name, reader in (("old", base), ("new", model)):
        scores[name] = report(printed(cad, "validation", reader), reader[1])
        print(name, scores[name]["print/all"], scores[name]["known/all"], flush=True)
    (out / "validation.json").write_text(json.dumps(scores, sort_keys=True, indent=2))
    previous = json.loads((cad.parent / "sequence/test.json").read_bytes())
    if previous["model_sha256"] != seq.PINNED_SHA256:
        raise ValueError("unverified previous baseline")
    scores["old_p2"] = previous["test"]
    scores["new_p2"] = report(predict(old, "test", model), model[1])
    (out / "comparison.json").write_text(json.dumps(scores, sort_keys=True, indent=2))
    print({k: v for k, v in scores["new_p2"].items() if k.endswith("/all")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("cad", "old", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    run(args.cad, args.old, args.out, args.test)
