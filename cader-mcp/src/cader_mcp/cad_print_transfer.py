"""Post-freeze disagreement audit. The demonstration never enters the held-out score."""

import argparse
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from . import cad_print, cad_sequence
from .cad_print_data import crop, inventory, normalize
from .cad_sequence_transfer import cases, conflicts, rapid, turns


def paired(items):
    keys = [(i, t) for i, (img, _) in enumerate(items) for t in turns(img)]
    batch = [np.ascontiguousarray(np.rot90(items[i][0], -t)) for i, t in keys]
    hits = dict(zip(keys, rapid(batch), strict=True))
    scores = Counter()
    strings = set()
    for i, (img, text) in enumerate(items):
        strings.add(text)
        shortlist = [hits[i, t] for t in turns(img)]
        popular = max(shortlist, key=lambda r: r["score"], default={}).get("text", "")
        baseline = cad_sequence.read_line(img)
        trial = cad_print.read_line(img)
        old = bool(baseline and baseline["text"] == text)
        guess = trial["text"] if trial else ""
        keep = cad_print.accepted(trial)
        scores.update(conflicts(popular, guess, text, keep))
        scores.update(
            rapid=int(popular == text),
            baseline=int(old),
            better=int(not old and guess == text),
            worse=int(old and guess != text),
            accepted=int(keep),
            accepted_correct=int(keep and guess == text),
        )
    return dict(scores, distinct=len(strings))


def compare(root, out):
    previous = json.loads((out / "validation.json").read_bytes())
    rows, signature = inventory(root)
    model = cad_print.current()
    if (
        not model
        or not cad_sequence.current()
        or model[1]["prints"] != signature
        or previous["model"] != cad_print.PINNED_SHA256
    ):
        raise ValueError("requires the frozen validation model")
    inputs = [
        (np.rot90(crop(root, row), int(row["rotation"]) // 90), row["text"])
        for part, row in rows
        if part == "validation"
    ]
    held = paired(inputs)
    if held["reader_correct"] != previous["new"]["print/all"]["exact"]:
        raise ValueError("validation mismatch")
    demo = [(ink, row["value"]) for ink, row in cases(root / "pilot")]
    trained = {normalize(row["text"]) for part, row in rows if part == "fit"}
    summary = dict(
        validation=held,
        public_demo=paired(demo),
        demo_seen_in_fit=sum(normalize(text) in trained for _, text in demo),
        model=cad_print.PINNED_SHA256,
    )
    (out / "transfer.json").write_text(json.dumps(summary, sort_keys=True, indent=2))
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cad", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    compare(args.cad, args.out)
