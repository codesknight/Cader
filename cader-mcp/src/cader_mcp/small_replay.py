"""Freeze a private, experimental redraw before scoring. No CAD launch or delivery."""

import argparse
import json
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2

from .corpus_audit import digest
from .sheet_benchmark import load_sheet
from .sheet_dxf import redraw
from .small_coexist import propose
from .small_review import PINNED
from .small_single import confirm, load_model

SINGLE = "2f1cc82e19c9d249ec9bd05c0e60ee13d5cae165735eadf986ace6f850c643cd"
FILES = (".dxf", ".cad.json", ".semantic.json", ".metrics.json", ".text.json", ".graph.json")


def read(path):
    return json.loads(path.read_bytes())


def fingerprints(folder, key):
    return {suffix: digest(folder / (key + suffix)) for suffix in FILES}


def replay(inputs, prior, predictions, ocr, model_path, output, item, *, allow=None):
    cv2.setNumThreads(1)
    ink = load_sheet(inputs, item)
    key = item["id"]
    raw = read(prior / (key + ".json"))
    old = read(prior / (key + ".cad.json"))
    text = read(prior / (key + ".text.json"))
    file = predictions / (key + ".json")
    packet = read(file)
    if not all(d["source"] == item for d in (raw, old, text, packet)) or packet["model"] != PINNED:
        raise ValueError("unbound predictions")
    model = load_model(model_path, SINGLE)
    if allow is not None:
        if not allow.issubset(range(len(packet["rows"]))):
            raise ValueError("unbound pilot window")
        # Leave every index stable. A print decision can only veto an observation.
        for i, row in enumerate(packet["rows"]):
            if i not in allow:
                row["ambiguity"] = True

    def verify(line, value):
        return confirm(line, value, model)

    guesses, outcomes = propose(ink, old, raw["records"], text["preflight"], packet["rows"], verify)
    receipt = dict(
        source=item,
        model=SINGLE,
        observations=digest(file),
        prior=fingerprints(prior, key),
        files={},
        preflight=len(guesses),
    )
    if allow is not None:
        receipt["allow"] = sorted(allow)
    del ink, raw, old, text
    if guesses:
        shutil.copyfile(prior / (key + ".json"), output / (key + ".json"))
        redraw((inputs, item, output, ocr, True), small=packet, coexist=verify)
        info = read(output / (key + ".text.json"))["recovery"]["coexist"]
        outcomes = info["outcomes"]
        receipt.update(files=fingerprints(output, key), added=len(info["accepted"]))
    receipt["outcomes"] = outcomes
    with (output / (key + ".receipt.json")).open("x") as stream:
        json.dump(receipt, stream)
    return len(guesses), receipt.get("added", 0)


def run(inputs, prior, predictions, ocr, model_path, output, workers=1, first=()):
    items = list(map(json.loads, (inputs / "manifest.jsonl").read_bytes().splitlines()))
    if len({p["id"] for p in items}) != len(items):
        raise ValueError("duplicate item")
    output.mkdir()
    indices = list(dict.fromkeys([*first, *range(len(items))]))
    if len(indices) != len(items):
        raise ValueError("bad ordering")
    with ProcessPoolExecutor(workers) as pool:
        jobs = [
            (i, pool.submit(replay, inputs, prior, predictions, ocr, model_path, output, items[i]))
            for i in indices
        ]
        for i, job in jobs:
            print(i, *job.result(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "prior", "predictions", "ocr", "model_path", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--workers", type=int, choices=[1, 2, 3], default=1)
    parser.add_argument("--first", type=int, nargs="*", default=[])
    run(**vars(parser.parse_args()))
