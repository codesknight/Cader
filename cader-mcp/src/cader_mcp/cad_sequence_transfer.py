"""Score frozen readers on known multi-character windows of local CAD print receipts."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

from . import cad_ocr, cad_sequence
from .cad_sequence_data import sha, signed
from .cad_sequence_eval import distance, groups


def cases(folder):
    receipt = json.loads((folder / "receipts.json").read_bytes())
    native = folder / "native"
    report = json.loads(signed(native / "report.json", receipt["report.json"]))
    if not report["ok"] or report["dwg_sha256"] != receipt["result.dwg"]:
        raise ValueError("unverified plot")
    signed(native / "result.dwg", receipt["result.dwg"])
    batch = json.loads(signed(folder / "synthetic.cad.json", report["batch_sha256"]))
    raw = signed(native / "proof.png", receipt["proof.png"])
    page = cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
    if list(page.shape[::-1]) != batch["page"]:
        raise ValueError("unbound plot dimensions")
    for target in batch["labels"]:
        row = batch["entities"][target["index"]]
        if row["type"] != "TEXT" or len(row["value"]) < 2:
            continue
        x, y, w, h = target["window"]
        ink = (page[y : y + h, x : x + w] < 224).astype(np.uint8)
        if ink.shape != (h, w):
            raise ValueError("invalid print window")
        x, y, w, h = cv2.boundingRect(ink)
        yield np.ascontiguousarray(ink[y : y + h, x : x + w]), row


def turns(ink):
    h, w = ink.shape
    if min(h, w) < 2:
        return ()
    return (0, 2) if w > h * 1.25 else (1, 3) if h > w * 1.25 else (0, 1, 2, 3)


def rapid(items):
    from rapidocr.ch_ppocr_rec.typings import TextRecInput

    from .sheet_ocr import engine

    rec = engine()._load_rec_model()
    for start in range(0, len(items), 32):
        inputs = []
        for ink in items[start : start + 32]:
            pad = max(2, round(ink.shape[0] * 0.16))
            framed = np.pad(ink, ((pad, pad), (2 * pad, 2 * pad)))
            inputs.append(cv2.cvtColor(255 - 255 * framed, cv2.COLOR_GRAY2BGR))
        result = rec(TextRecInput(img=inputs))
        for value, score in zip(result.txts, result.scores, strict=True):
            yield dict(text=value.strip(), score=float(score))


def oriented(ink, model):
    item = cad_sequence.prepare(ink)
    if item is None:
        return None
    x, n, _, _ = item
    logits = cad_sequence.forward(x[None, :, : 2 * (n + 9)].astype(np.float32) / 255, model[0])
    return cad_sequence.collapse(logits[:n], model[1]["alphabet"])


def measure(inputs, model):
    # Select candidate orientations without the answer, even when evaluating
    # the known-angle control on an additional orientation.
    choices = [turns(ink) for ink, _ in inputs]
    keys = [(i, t) for i, ts in enumerate(choices) for t in ts]
    images = [np.ascontiguousarray(np.rot90(inputs[i][0], -t)) for i, t in keys]
    preds = dict(zip(keys, rapid(images), strict=True))
    old = dict(zip(keys, map(cad_ocr.read_line, images), strict=True))
    known = [round(row["rotation"] / 90) % 4 for _, row in inputs]
    for i, (ink, _) in enumerate(inputs):
        turn = known[i]
        upright = np.ascontiguousarray(np.rot90(ink, -turn))
        current = cad_sequence.infer(ink, model)
        yield i, "independent", "p316", current
        yield i, "known", "p316", oriented(upright, model) if ink.size else None
        for name, reader, results in (
            ("rapid", lambda x: next(rapid([x])), preds),
            ("p315", cad_ocr.read_line, old),
        ):
            options = [dict(results[i, t], angle=90 * t) for t in choices[i] if results[i, t]]
            best = max(options, key=lambda r: r["score"], default=None)
            yield i, "independent", name, best
            control = results.get((i, turn))
            if turn not in choices[i] and ink.size:
                control = reader(upright)
            yield i, "known", name, control


def conflicts(rapid_text, guess, correct, accepted):
    """Measure what a disagreement veto would discard, without applying one."""
    return Counter(
        seen=1,
        reader_correct=int(guess == correct),
        agreed=int(bool(guess) and rapid_text == guess),
        agreed_correct=int(bool(guess) and rapid_text == guess == correct),
        rapid_missed=int(rapid_text != correct),
        rescued=int(rapid_text != correct and guess == correct),
        accepted_rescue=int(rapid_text != correct and guess == correct and accepted),
        accepted_disagreement=int(accepted and rapid_text != guess),
        incorrect_veto=int(accepted and rapid_text == correct and rapid_text != guess),
    )


def evaluate(root, out):
    cv2.setNumThreads(1)
    model = cad_sequence.current()
    if not model or not cad_ocr.current():
        raise ValueError("both frozen CAD readers required")
    stats = defaultdict(Counter)
    paired = defaultdict(Counter)
    batches = {}
    truths = set()
    for folder in ("pilot", "a", "b", "c"):
        path = root / folder
        items = list(cases(path))
        batches[folder] = dict(n=len(items), receipt=sha((path / "receipts.json").read_bytes()))
        readings = defaultdict(dict)
        for i, mode, reader, result in measure(items, model):
            ink, row = items[i]
            text = row["value"]
            truths.add(text)
            guess = result["text"] if result else ""
            angle = int(row["rotation"]) % 360
            metrics = dict(
                n=1,
                characters=len(text),
                edits=distance(guess, text),
                exact=int(guess == text),
                emitted=int(bool(guess)),
            )
            if mode == "independent":
                metrics["correct_direction"] = int(bool(result and result["angle"] == angle))
                readings[i][reader] = (guess, False)
                if reader != "rapid":
                    accepted = (
                        cad_sequence.passes(result, model[1])
                        if reader == "p316"
                        else cad_ocr.accepted(result)
                    )
                    metrics.update(
                        accepted=int(accepted), accepted_correct=int(accepted and guess == text)
                    )
                    readings[i][reader] = (guess, accepted)
            tags = ["all", folder, row["style"], f"angle_{angle}", *groups(text)]
            if all(c in model[1]["alphabet"] for c in text):
                tags.append("p316_alphabet")
            for tag in tags:
                stats[f"{mode}/{reader}/{tag}"].update(metrics)
        for i, (_, row) in enumerate(items):
            for name in ("p315", "p316"):
                guess, accepted = readings[i][name]
                paired[name].update(
                    conflicts(readings[i]["rapid"][0], guess, row["value"], accepted)
                )
        print(folder, len(items), flush=True)
    result = dict(
        p315=cad_ocr.PINNED_SHA256,
        p316=cad_sequence.PINNED_SHA256,
        distinct_strings=len(truths),
        batches=batches,
        stats=stats,
        paired=paired,
    )
    out.write_text(json.dumps(result, sort_keys=True, indent=2), encoding="utf8")
    print({k: dict(v) for k, v in stats.items() if k.endswith("/all")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    evaluate(args.root, args.out)
