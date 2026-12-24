"""Select on development only and audit the pinned recognizer on an untouched split."""

import argparse
import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

from . import cad_sequence as seq
from .cad_sequence_data import sha, source


def distance(prediction, truth):
    last = list(range(len(truth) + 1))
    for i, token in enumerate(prediction, 1):
        row = [i]
        for j, c in enumerate(truth, 1):
            row.append(min(row[-1] + 1, last[j] + 1, last[j - 1] + (token != c)))
        last = row
    return last[-1]


def groups(text):
    if re.search("[\u3400-\u9fff]", text):
        yield "contains_chinese"
    if re.fullmatch("[0-9]+", text):
        yield "digits"
    if re.fullmatch("[A-Za-z0-9./+-]+", text) and re.search("[0-9]", text):
        yield "identifier_like"
    if re.fullmatch("[\u3400-\u9fff]+", text):
        yield "chinese"


def predict(folder, part, model):
    if model[1]["annotations"] != sha((folder / "annotations/manifest.json").read_bytes()):
        raise ValueError("changed OCR annotations")
    start = time.monotonic()
    for i, (kind, record, image) in enumerate(source(folder, part), 1):
        result = seq.infer(image, model)
        if kind == "line":
            target = record["text"]
            angle = record["angle_deg"]
            height = record["chars"][0]["render_height_px"]
        else:
            target = record["value"]
            angle = 90 * record["turn"]
            height = image.shape[1 if angle in (90, 270) else 0]
        tags = ["all", f"angle_{angle}", *groups(target)]
        if kind == "line" and height <= 15:
            tags.append("small")
        if all(c in model[1]["alphabet"] for c in target):
            tags.append("in_alphabet")
        guess = result["text"] if result else ""
        yield dict(
            kind=kind,
            tags=tags,
            exact=target == guess,
            edits=distance(guess, target),
            angle=bool(result and result["angle"] == angle),
            length=len(target),
            result=result,
        )
        if i % 500 == 0:
            print(part, i, round(time.monotonic() - start, 1), flush=True)


def choose(rows, meta):
    choices = []
    for score in (0.70, 0.8, 0.85, 0.90, 0.93, 0.95, 0.97, 0.98, 0.99, 0.995, 0.999, 0.9999):
        for margin in (0.01, 0.03, 0.05, 0.08, 0.12, 0.16, 0.2, 0.3, 0.4):
            gate = dict(meta, score=score, margin=margin)
            take = Counter()
            errors = Counter()
            for row in rows:
                if seq.passes(row["result"], gate):
                    key = row["kind"]
                    take[key] += 1
                    errors[key] += int(not row["exact"])
            if (
                take["line"] >= 30
                and take["clean"] >= 10
                and all(errors[k] <= n * 0.02 for k, n in take.items())
            ):
                choices.append((sum(take.values()), score, margin))
    if not choices:
        raise ValueError("insufficient sequence development precision")
    return max(choices)


def report(rows, meta):
    stats = defaultdict(Counter)
    for row in rows:
        keep = seq.passes(row["result"], meta)
        for tag in row["tags"]:
            stats[row["kind"] + "/" + tag].update(
                n=1,
                exact=int(row["exact"]),
                edits=row["edits"],
                characters=row["length"],
                angle=int(row["angle"]),
                accepted=int(keep),
                accepted_correct=int(keep and row["exact"]),
                emitted=int(bool(row["result"])),
            )
    return stats


def validate(folder, out):
    raw = (out / "model/best.bin").read_bytes()
    model = seq.decode(raw, sha(raw))
    arrays, meta = model
    with np.load(out / "model/parity.npz", allow_pickle=False) as check:
        computed = np.stack([seq.forward(item, arrays) for item in check["sample"]])
        expected = check["expected"]
        diff = float(np.max(np.abs(computed - expected)))
        if diff > 0.25 or not np.array_equal(computed.argmax(-1), expected.argmax(-1)):
            raise ValueError("inconsistent training and inference logits", diff)
    print("development", meta["epoch"], diff, flush=True)
    rows = list(predict(folder, "development", model))
    (out / "development_predictions.json").write_text(json.dumps(rows), encoding="utf8")
    _, meta["score"], meta["margin"] = choose(rows, meta)
    frozen = seq.encode(arrays, meta)
    deployed = out / "sequence.bin"
    with deployed.open("xb") as stream:
        stream.write(frozen)
    return dict(
        model_sha256=sha(frozen),
        epoch=meta["epoch"],
        parity=diff,
        score=meta["score"],
        margin=meta["margin"],
        development=report(rows, meta),
    )


def compare_instances(samples, model):
    """Fixed pairs, original orientation. Count every extraction failure as a miss."""
    from .sheet_instances import extract

    counts = defaultdict(Counter)
    for kind, record, image in samples:
        if kind != "mixed":
            continue
        raw = seq.infer(image, model)
        part = extract(image)
        isolated = seq.infer(part.glyph, model) if part is not None else None
        target = record["value"]
        before = bool(raw and raw["text"] == target)
        after = bool(isolated and isolated["text"] == target)
        accepted = seq.passes(isolated, model[1])
        for tag in ("all", *groups(target)):
            counts[tag].update(
                n=1,
                extracted=int(part is not None),
                raw=int(before),
                separated=int(after),
                gained=int(after and not before),
                lost=int(before and not after),
                accepted=int(accepted),
                accepted_correct=int(after and accepted),
            )
    return counts


def test_pinned(folder, out):
    model = seq.current()
    development = json.loads((out / "development.json").read_bytes())
    if model is None or development["model_sha256"] != seq.PINNED_SHA256:
        raise ValueError("development selection is not pinned")
    return dict(
        model_sha256=seq.PINNED_SHA256,
        test=report(predict(folder, "test", model), model[1]),
        mixed_pairs=compare_instances(source(folder, "test"), model),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    part = "test" if args.test else "development"
    result = (test_pinned if args.test else validate)(args.folder, args.out)
    (args.out / (part + ".json")).write_text(json.dumps(result, sort_keys=True, indent=2))
    print(result["model_sha256"], {k: v for k, v in result[part].items() if k.endswith("/all")})
