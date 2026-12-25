"""Fit independently rendered small glyphs from a quarantined native character inventory."""

import argparse
import json
import re
import string
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

from . import cad_ocr
from .cad_ocr_dataset import FONTS, SPLITS, digest, file_digest, signature
from .cad_ocr_train import prototypes
from .font_pack import current
from .native_text_catalog import records
from .small_single import eligible


def alphabet(folder):
    letters = set(string.ascii_letters + string.digits)
    planned = list(map(json.loads, (folder / "plan.jsonl").read_bytes().splitlines()))
    plan = {p["id"]: p for p in planned}
    entries = list(map(json.loads, (folder / "index.jsonl").read_bytes().splitlines()))
    if (
        not plan
        or len(planned) != len(plan)
        or len(plan) != len(entries)
        or {e["id"] for e in entries} != set(plan)
    ):
        raise ValueError("incomplete native index")
    seen = defaultdict(set)
    blocked = defaultdict(set)
    counts = Counter()
    for item in entries:
        key = item["id"]
        if not re.fullmatch("[0-9a-f]{64}", key) or any(
            plan[key][field] != item[field]
            for field in ("split", "family", "projects", "png_sha256")
        ):
            raise ValueError("unbound split")
        training = item["split"] == "train"
        group = seen if training else blocked
        for field in ("family", "png_sha256"):
            group[field].add(item[field])
        group["projects"].update(item["projects"])
        if not training:
            continue
        if not item["projects"]:
            raise ValueError("unassigned training project")
        if not item["ok"] or file_digest(folder / "sheets" / (key + ".jsonl.gz")) != item["sha256"]:
            raise ValueError("invalid native shard")
        counts["sources"] += 1
        for row in records(folder, key):
            if row["split"] != "train":
                raise ValueError("invalid training sample")
            if row["eligible"]:
                letters.update(c for c in row["plain"] if cad_ocr.valid_symbol(c))
                counts["eligible"] += 1
    if not counts["eligible"] or any(values & blocked[field] for field, values in seen.items()):
        raise ValueError("shared evaluation source")
    return sorted(letters), counts


def variants(image):
    """Subpixel density and horizontal compression vary as a page is downsampled."""
    x, y, w, h = cv2.boundingRect(image)
    if not min(w, h):
        return
    for height, compression, level in (
        (8, 0.78, 0.33),
        (10, 1.0, 0.42),
        (11, 0.82, 0.22),
        (12, 0.7, 0.35),
        (13, 1.0, 0.24),
        (15, 0.9, 0.50),
        (18, 1.03, 0.38),
    ):
        width = max(2, round(height * compression * w / h))
        if width > 2 * height:
            continue
        v = cv2.resize(image[y : y + h, x : x + w], (width, height), interpolation=cv2.INTER_AREA)
        glyph = cad_ocr.tight(v >= max(1, round(level * float(v.max()))))
        if eligible(glyph):
            yield glyph


def render(letters):
    pack = current()
    if not pack:
        raise ValueError("missing local fonts")
    used = set()
    visited = set()
    for split in SPLITS:
        samples = []
        for name in FONTS[split]:
            sources = [pack.fallback] if name == "fallback" else pack.matches(name)
            if len(sources) != 1 or sources[0] in visited:
                raise ValueError("invalid font split")
            source = sources[0]
            visited.add(source)
            kind = pack.objects[source]["kind"]
            for letter in letters:
                if (kind == "bigfont" and letter.isascii()) or (
                    kind in ("unifont", "shapes") and not letter.isascii()
                ):
                    continue
                image = pack.mask(source, letter)
                if image is None:
                    continue
                for glyph in variants(image):
                    sig = signature(glyph)
                    if sig not in used:
                        samples.append((letter, glyph))
                        used.add(sig)
        yield split, samples


def fit(samples):
    groups = defaultdict(list)
    for char, glyph in samples:
        vector = cad_ocr.feature(glyph)
        if vector is not None:
            groups[char].append(vector)
    labels = []
    centers = []
    for char, values in sorted(groups.items()):
        group = prototypes(values, 24 if char.isascii() else 9)
        labels.extend([char] * len(group))
        centers.extend(group)
    return cad_ocr.Classifier(labels, np.stack(centers), 0.9, 0.06)


def classify(model, samples):
    return np.array(
        [
            (r["score"], r["margin"], r["text"] == c, c.isascii())
            for (c, _), r in zip(samples, model.classify([s[1] for s in samples]), strict=True)
            if r is not None
        ]
    ).reshape(-1, 4)


def score(data, threshold, margin):
    passed = (data[:, 0] >= threshold) & (data[:, 1] >= margin)
    return {
        tag: dict(
            total=int(mask.sum()),
            kept=int((mask & passed).sum()),
            correct=int(data[mask & passed, 2].sum()),
        )
        for tag, mask in (("han", data[:, 3] == 0), ("ascii", data[:, 3] == 1))
    }


def calibrate(data):
    # Select on disjoint development fonts only. Insufficient support is a failed run.
    choices = []
    for threshold in (0.73, 0.76, 0.79, 0.82, 0.85, 0.88, 0.91, 0.94, 0.97):
        for margin in (0.01, 0.015, 0.02, 0.03, 0.04, 0.05, 0.06, 0.08, 0.10, 0.12):
            metrics = score(data, threshold, margin)
            if all(v["kept"] >= 50 and v["correct"] >= 0.98 * v["kept"] for v in metrics.values()):
                choices.append((sum(v["kept"] for v in metrics.values()), threshold, margin))
    if not choices:
        raise ValueError("insufficient development precision")
    return max(choices)[1:]


def train(catalog, out):
    cv2.setNumThreads(1)
    alphabetic, counts = alphabet(catalog)
    info = dict(native=counts, alphabet=len(alphabetic), plan=file_digest(catalog / "plan.jsonl"))
    print(info, flush=True)
    out.mkdir(exist_ok=False)
    for split, samples in render(alphabetic):
        print(split, len(samples), flush=True)
        if split == "train":
            model = fit(samples)
            info["train"] = dict(
                samples=len(samples), classes=len(set(model.codes)), prototypes=len(model.codes)
            )
            continue
        data = classify(model, samples)
        if split == "development":
            model.score, model.margin = calibrate(data)
            raw = cad_ocr.encode(model, info)
            info.update(sha256=digest(raw), score=model.score, margin=model.margin)
            with (out / "single.bin").open("xb") as stream:
                stream.write(raw)
        info[split] = score(data, model.score, model.margin)
        print(info, flush=True)
    with (out / "training.json").open("x") as stream:
        json.dump(info, stream, indent=2)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("catalog", type=Path)
    cli.add_argument("out", type=Path)
    train(**vars(cli.parse_args()))
