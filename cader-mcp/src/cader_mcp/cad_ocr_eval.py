"""Verify archived P2 label evidence and evaluate only after model selection is frozen."""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import cv2

from .cad_ocr import PINNED_SHA256, decode, encode, tight
from .cad_ocr_dataset import SPLITS, file_digest, signature, write
from .cad_ocr_train import predictions, rows


def verify_labels(p2, pairs):
    for src, labels in pairs.items():
        path = p2 / "vectors" / (src + ".json.gz")
        if not path.resolve(strict=True).is_relative_to((p2 / "vectors").resolve()):
            raise ValueError("missing local P2 source")
        with gzip.open(path, "rt", encoding="utf8") as stream:
            entries = json.load(stream)["labels"]
        keys = {(t["handle"], t["raw"], t["value"].strip()) for t in entries}
        if not labels <= keys:
            raise ValueError("unbound CAD label")


def add(counter, **values):
    for k, v in values.items():
        counter[k] += int(v)


def input_stats(p2, folder, model):
    plan = json.loads((folder / "split.json").read_bytes())
    groups = {}
    samples = defaultdict(set)
    by_input = defaultdict(Counter)
    fonts = defaultdict(set)
    profiles = defaultdict(Counter)
    source_partition = {}
    all_classes = set(map(chr, model.codes))
    seen = set()
    exact_unseen = set()
    for part in SPLITS:
        families = set()
        sources = set()
        hashes = set()
        totals = Counter()
        p2_words = []
        for row, images in rows(folder, part):
            source = row["source"]
            if source_partition.setdefault(source, part) != part:
                raise ValueError("reused source across splits")
            text = row["value"]
            if row["tag"] == "font":
                info = plan["fonts"][source]
                if info["split"] != part:
                    raise ValueError("changed font split")
                hashes.add(source)
                add(totals, glyphs=1, distinct_glyphs=row["unique"])
                if part == "train":
                    fonts[info["kind"]].add(text)
                if part != "train":
                    continue
                img = images[0]
                if (glyph := tight(img)) is not None:
                    seen.add(signature(glyph))
            else:
                if plan["family"][str(row["family"])] != part:
                    raise ValueError("changed P2 split")
                families.add(row["family"])
                sources.add(source)
                samples[source].add((row["handle"], row["raw_dxf"], text))
                p2_words.append(row)
                add(
                    totals,
                    p2=1,
                    distinct_clean=row["unique"]["clean"],
                    distinct_source=row["unique"]["source"],
                    distinct_mixed=row["unique"]["mixed"],
                )
                if part == "train":
                    from .cad_ocr import segments

                    for piece in segments(images[1]):
                        if (glyph := tight(piece)) is not None:
                            seen.add(signature(glyph))
        shx = fonts["bigfont"] | fonts["shapes"] | fonts["unifont"]
        outline = fonts["ttf"] | fonts["ttc"] | fonts["otf"]
        for row in p2_words:
            value = row["value"]
            chars = list(value)
            report = dict(
                rows=1,
                characters=len(chars),
                model=sum(c in all_classes for c in chars),
                shx=sum(c in shx for c in chars),
                outline=sum(c in outline for c in chars),
                either=sum(c in shx | outline for c in chars),
                all_classes=all(c in all_classes for c in chars),
            )
            for key in ("all", row["category"]):
                add(by_input[part + "/" + key], **report)
                add(profiles[row["source"] + "/" + key], **report)
        groups[part] = dict(
            totals, source_count=len(sources), families=len(families), fonts=len(hashes)
        )
    verify_labels(p2, samples)
    for row, images in rows(folder, "test"):
        if row["tag"] == "font" and row["unique"]:
            glyph = tight(images[0])
            if glyph is not None and signature(glyph) not in seen:
                exact_unseen.add((row["source"], row["offset"]))
    return dict(groups=groups, coverage=by_input, by_source=profiles), exact_unseen


def evaluate(model, folder, part, unseen):
    metrics = defaultdict(Counter)
    by_source = defaultdict(Counter)
    for mode, row, result in predictions(model, folder, part):
        correct = bool(result and result["text"] == row["value"])
        accepted = model.accepts(result)
        quality = dict(
            n=1,
            emitted=bool(result),
            correct=correct,
            accepted=accepted,
            accepted_correct=correct and accepted,
        )
        labels = ["all", row["category"]]
        if mode == "font":
            labels.append("small" if row["shape"][0] <= 15 else "large")
            if (row["source"], row["offset"]) in unseen:
                labels.append("no_exact_training_match")
        else:
            labels.append(row["relation"])
            if row["turn"]:
                labels.append("rotated")
            if all(ord(c) in model.codes for c in row["value"]):
                labels.append("known_alphabet")
        for label in labels:
            add(metrics[mode + "/" + label], **quality)
        add(by_source[row["source"] + "/" + mode], **quality)
    return dict(metrics=metrics, sources=by_source)


def audit(p2, folder, fitted, output):
    raw = fitted.read_bytes()
    model = decode(raw, PINNED_SHA256)
    if raw != encode(model, file_digest(folder / "frozen.json")):
        raise ValueError("wrong frozen split")
    corpus, unseen = input_stats(p2, folder, model)
    result = dict(model=PINNED_SHA256, inputs=corpus)
    for part in ("development", "test"):
        result[part] = evaluate(model, folder, part, unseen)
        print(part, {k: dict(v) for k, v in result[part]["metrics"].items() if k.endswith("/all")})
    write(output, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("p2", "folder", "fitted", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    audit(args.p2, args.folder, args.fitted, args.output)
