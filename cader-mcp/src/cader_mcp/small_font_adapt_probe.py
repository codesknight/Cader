"""Freeze same-sheet OCR predictions from pixels, then score in a separate command."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _manifest(inputs):
    return list(map(json.loads, (inputs / "manifest.jsonl").read_bytes().splitlines()))


def predict(inputs, ocr, dest):
    import cv2

    from .sheet_benchmark import load_gray
    from .small_font_adapt import adapt

    cv2.setNumThreads(1)
    dest.mkdir()
    pages = []
    for item in _manifest(inputs):
        gray = load_gray(inputs, item)
        key = item["id"]
        raw = (ocr / f"{key}.json").read_bytes()
        evidence = json.loads(raw)
        if evidence["source"] != item:
            raise ValueError("OCR source mismatch")
        data = adapt(gray, evidence["rows"])
        # Auxiliary test only. Remove BOTH readings of every third high
        # agreement window. Donors are rebuilt from the remaining image rows.
        masked = []
        hidden = []
        for i, row in enumerate(evidence["rows"]):
            t, c = row["binary"]
            u, d = row["grayscale"]
            if i % 3 == 0 and t and t == u and min(c, d) >= 0.94:
                masked.append(i)
                row = dict(row, binary=["", 0.0], grayscale=["", 0.0])
            hidden.append(row)
        test = adapt(gray, hidden)["readings"] if masked else []
        data["masked"] = {str(i): test[i] for i in masked}
        page = json.dumps(data, allow_nan=False).encode()
        (dest / f"{key}.json").write_bytes(page)
        pages.append(dict(source=item, rows=_digest(raw), result=_digest(page)))
        del gray
    (dest / "frozen.json").write_text(json.dumps(pages))
    return dict(pages=len(pages), frozen=True)


def measure(reference, rows, data):
    from .corpus_benchmark import projected

    results = data["readings"]
    masked = data.get("masked", {})
    if len(results) != len(rows):
        raise ValueError("incomplete predictions")
    totals = Counter(
        pages=1,
        windows=len(rows),
        seeds=data["seed_words"],
        glyphs=data["seed_glyphs"],
        profiles=len(data["profiles"]),
        masked=len(masked),
        filled=sum(bool(m["text"]) for m in masked.values()),
        profiled_sheets=int(bool(data["profiles"])),
    )
    for p in data["profiles"]:
        totals["profiles_" + p["style"]] += 1
    for row, q in zip(rows, results, strict=True):
        if q["text"] != row["binary"][0]:
            totals["changes"] += 1
            totals[q["route"] + "_changes"] += 1
        totals["conflicts"] += int(q.get("conflict", False))

    taken = set()
    for label in reference["labels"]:
        if not 10 <= abs(label["height"] * reference["transform"][0]) < 15:
            continue
        totals["reference"] += 1
        # Same one-to-one, text-blind geometry rule as P3.22 small_text_probe.
        x, y = projected(label["anchor"], reference["transform"])
        choices = []
        for j, r in enumerate(rows):
            if j in taken or r["rotation"] != round(label["rotation"]) % 360:
                continue
            a, b, c, d = r["box"]
            if a - 5 <= x <= c + 5 and b - 5 <= y <= d + 5:
                choices.append(((x - (a + c) / 2) ** 2 + (y - (b + d) / 2) ** 2, j))
        if not choices:
            continue
        _, i = min(choices)
        taken.add(i)
        row, decision = rows[i], results[i]
        prior = row["binary"][0]
        candidate = decision["text"]
        expected = label["value"]
        a = prior == expected
        b = candidate == expected
        totals["paired"] += 1
        totals["binary_exact"] += int(a)
        totals["gray_exact"] += int(row["grayscale"][0] == expected)
        totals["adapted_exact"] += int(b)
        if str(i) in masked:
            q = masked[str(i)]
            totals["masked_paired"] += 1
            totals["masked_prior_exact"] += int(a)
            if q["text"]:
                totals["masked_filled"] += 1
                totals["masked_" + q["route"]] += 1
                totals["masked_correct"] += int(q["text"] == expected)
        if prior != candidate:
            result = "gain" if b else "loss" if a else "wrong_to_wrong"
            totals["paired_changes"] += 1
            totals[result] += 1
            totals[decision["route"] + "_" + result] += 1
    return totals


def score(base, ocr, dest):
    from .corpus_benchmark import verify

    pages = json.loads((dest / "frozen.json").read_bytes())
    files = []
    for item, page in zip(_manifest(base / "inputs"), pages, strict=True):
        if page["source"] != item:
            raise ValueError("changed input")
        name = item["id"] + ".json"
        if Path(name).name != name:
            raise ValueError("invalid id")
        evidence = (ocr / name).read_bytes()
        output = (dest / name).read_bytes()
        if page["rows"] != _digest(evidence) or page["result"] != _digest(output):
            raise ValueError("changed OCR or predictions")
        files.append((name, json.loads(evidence)["rows"], json.loads(output)))
    verify(base)
    total = Counter()
    for name, rows, data in files:
        ref = json.loads((base / "reference" / name).read_bytes())
        total.update(measure(ref, rows, data))
    with (dest / "summary.json").open("x") as file:
        json.dump(total, file, indent=2)
    return total


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("predict", "score"))
    for name in ("source", "ocr", "dest"):
        cli.add_argument(name, type=Path)
    options = cli.parse_args()
    run = predict if options.action == "predict" else score
    print(json.dumps(run(options.source, options.ocr, options.dest)))
