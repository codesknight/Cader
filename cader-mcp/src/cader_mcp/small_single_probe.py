"""Freeze local character votes before reading independent P1 CAD reference labels."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import cv2

from . import cad_ocr
from .corpus_audit import digest
from .sheet_benchmark import load_sheet
from .small_regions import upright
from .small_review import PINNED
from .small_single import confirm, isolated, load_model


def read(path):
    return json.loads(path.read_bytes())


def _proposal(row, ink):
    value, p = row["binary"]
    alt, q = row["grayscale"]
    x, y, r, b = row["box"]
    if not (
        value == alt
        and len(value) == 1
        and value.isalnum()
        and min(p, q) >= 0.982
        and max(p, q) <= 1
        and 0.42 <= row["detector"] <= 1
        and not row["ambiguity"]
        and row["rotation"] in (0, 90, 270)
        and 3 <= x < r <= ink.shape[1] - 3
        and 3 <= y < b <= ink.shape[0] - 3
    ):
        return
    patch = upright(ink, row["box"], row["rotation"])
    h, w = patch.shape
    if ink[y - 2 : b + 2, x - 2 : r + 2].sum() != patch.sum() or not (
        7 <= h <= 19 and 0.24 * h <= w <= 1.7 * h and 0.07 <= patch.mean() <= 0.72
    ):
        return
    return patch


def inspect(row, ink, model):
    from .sheet_fonts import fit

    patch = _proposal(row, ink)
    if patch is None:
        return None
    expected = row["binary"][0]
    first = cad_ocr.read_line(patch)
    baseline = bool(first and cad_ocr.accepted(first))
    prior = bool(baseline and first["text"] == expected)
    conflict = baseline and not prior
    second = confirm(patch, expected, model)
    new = second and not baseline
    fits = fit(patch, expected) if prior or new else []
    acceptable = bool(
        fits
        and fits[0]["score"] >= 0.79
        and 0.6 <= fits[0]["ink_ratio"] <= 1.6
        and 0.36 <= fits[0]["factor"] <= 1.52
    )
    guarded = new and acceptable and isolated(ink, row["box"], row["rotation"])
    return dict(
        prior=prior,
        conflict=conflict,
        second=second,
        added=new,
        added_fit=new and acceptable,
        guarded=guarded,
    )


def predict(inputs, earlier, extended, model_path, sha256, out):
    if cad_ocr.current() is None:
        raise ValueError("pinned baseline character model required")
    cv2.setNumThreads(1)
    model = load_model(model_path, sha256)
    out.mkdir()
    pages = []
    for item in map(json.loads, (inputs / "manifest.jsonl").read_bytes().splitlines()):
        ink = load_sheet(inputs, item)
        key = item["id"] + ".json"
        old = read(earlier / key)
        extra = read(extended / key)
        n = len(old["rows"])
        if (
            any(p["source"] != item or p["model"] != PINNED for p in (old, extra))
            or extra["rows"][:n] != old["rows"]
            or extra["previous"] != digest(earlier / key)
            or old["limit"] != 960
            or extra["limit"] != 1440
        ):
            raise ValueError("OCR input mismatch")
        votes = [inspect(row, ink, model) for row in extra["rows"]]
        path = out / key
        with path.open("x") as stream:
            json.dump(votes, stream)
        pages.append(
            dict(
                source=item,
                original=digest(earlier / key),
                extended=digest(extended / key),
                result=digest(path),
            )
        )
    with (out / "frozen.json").open("x") as stream:
        json.dump(dict(model=sha256, baseline=cad_ocr.PINNED_SHA256, pages=pages), stream)
    return dict(pages=len(pages), sha256=digest(out / "frozen.json"))


def groups(ref, linked, rows, votes):
    from .small_assess import pair

    if len(rows) != len(votes):
        raise ValueError("missing vote")
    by_row = {id(row): i for i, row in enumerate(rows)}
    counts = defaultdict(Counter)
    all_rows = counts["all"]
    all_rows.update(windows=len(rows))
    for v in votes:
        if v:
            all_rows.update(
                eligible=1,
                prior=int(v["prior"]),
                conflict=int(v["conflict"]),
                added=int(v["added"]),
                added_fit=int(v["added_fit"]),
                guarded=int(v["guarded"]),
            )
    for i, row in pair(ref, rows):
        if row is None:
            continue
        v = votes[by_row[id(row)]]
        if not v:
            continue
        val = ref["labels"][i]["value"]
        single = len(val) == 1
        is_ok = val == row["binary"][0]
        names = ["paired"]
        if single:
            names.append("single")
        if i not in linked:
            names.append("unpaired")
            if is_ok and not v["prior"]:
                names.extend(
                    ["previously_rejected", "rejected_ascii" if val.isascii() else "rejected_other"]
                )
        for name in names:
            entry = counts[name]
            entry.update(eligible=1, exact=int(is_ok), conflict=int(v["conflict"]))
            for key in ("prior", "second", "added", "added_fit", "guarded"):
                if v[key]:
                    entry[key] += 1
                    entry[key + ("_correct" if is_ok else "_wrong")] += 1
    return counts


def score(base, prior, earlier, extended, out):
    from .corpus_benchmark import verify
    from .small_assess import _linked

    verify(base)
    summary = {"960": defaultdict(Counter), "1440": defaultdict(Counter)}
    file = read(out / "frozen.json")
    items = list(map(json.loads, (base / "inputs/manifest.jsonl").read_bytes().splitlines()))
    for item, page in zip(items, file["pages"], strict=True):
        key = item["id"] + ".json"
        if page["source"] != item or any(
            digest(folder / key) != page[name]
            for name, folder in (("original", earlier), ("extended", extended), ("result", out))
        ):
            raise ValueError("changed predictions")
        ref = read(base / "reference" / key)
        _, linked, _ = _linked(read(prior / (item["id"] + ".cad.json")), ref, item)
        votes = read(out / key)
        for budget, folder in (("960", earlier), ("1440", extended)):
            rows = read(folder / key)["rows"]
            for cohort, data in groups(ref, linked, rows, votes[: len(rows)]).items():
                summary[budget][cohort].update(data)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    for fn, names in (
        (predict, ("inputs", "earlier", "extended", "model_path", "sha256", "out")),
        (score, ("base", "prior", "earlier", "extended", "out")),
    ):
        child = subs.add_parser(fn.__name__)
        for name in names:
            child.add_argument(name, type=str if name == "sha256" else Path)
    values = vars(parser.parse_args())
    action = values.pop("action")
    print(json.dumps((predict if action == "predict" else score)(**values), indent=2))
