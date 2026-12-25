"""Local P1 small-text study. Predict from pixels, then score frozen outputs separately."""

import argparse
import json
from collections import Counter
from pathlib import Path


def predict(inputs, item, limit):
    import cv2
    import numpy as np
    from rapidocr.ch_ppocr_rec.typings import TextRecInput

    from .sheet_benchmark import load_gray
    from .sheet_calibration import separate
    from .sheet_ocr import engine
    from .sheet_regions import RULE_LENGTH, words

    gray = load_gray(inputs, item)
    clean = separate((gray < 224).astype("uint8"), RULE_LENGTH)
    rows = []
    images = []
    for vertical in [False, True]:
        count = 0
        for box in words(clean, vertical, 2400):
            x, y, r, b = box
            height = r - x if vertical else b - y
            if not 9 <= height < 15:
                continue
            rows.append(dict(box=box, rotation=90 if vertical else 0))
            mask = 255 - clean[y:b, x:r] * 255
            patch = gray[y:b, x:r]
            for is_gray, view in enumerate((mask, patch)):
                if vertical:
                    view = np.rot90(view, -1)
                view = cv2.copyMakeBorder(view, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=255)
                if is_gray:
                    view = cv2.resize(view, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
                images.append(cv2.cvtColor(view, cv2.COLOR_GRAY2BGR))
            count += 1
            if count >= limit:
                break
    for i in range(0, len(images), 32):
        group = images[i : i + 32]
        output = engine()._load_rec_model()(TextRecInput(img=group))
        for j, txt, score in zip(range(i, i + len(group)), output.txts, output.scores, strict=True):
            rows[j // 2][("binary", "grayscale")[j % 2]] = [txt.strip(), float(score)]
    return dict(source=item, rows=rows)


def measure(ref, candidates, assignments):
    from .corpus_benchmark import projected

    totals = Counter(pages=1, windows=len(candidates))
    taken = set()
    for i, t in enumerate(ref["labels"]):
        if not 10 <= abs(t["height"] * ref["transform"][0]) < 15:
            continue
        totals["reference"] += 1
        status = assignments.get(i, ("unpaired", None))[0]
        totals[status] += 1
        x, y = projected(t["anchor"], ref["transform"])
        # Assign geometrically before seeing either reading. No candidate can count twice.
        choices = []
        for j, reading in enumerate(candidates):
            if j in taken or reading["rotation"] != round(t["rotation"]) % 360:
                continue
            a, b, c, d = reading["box"]
            if a - 5 <= x <= c + 5 and b - 5 <= y <= d + 5:
                choices.append(((x - (a + c) / 2) ** 2 + (y - (b + d) / 2) ** 2, j))
        if not choices:
            continue
        _, idx = min(choices)
        taken.add(idx)
        totals["paired_window"] += 1
        row = candidates[idx]
        first, second = (row[k][0] == t["value"] for k in ("binary", "grayscale"))
        totals["binary_exact"] += int(first)
        totals["gray_exact"] += int(second)
        totals["gray_only"] += int(second and not first)
        totals["binary_only"] += int(first and not second)
        if (
            row["binary"][0] == row["grayscale"][0]
            and min(row[k][1] for k in ("binary", "grayscale")) >= 0.94
        ):
            totals["agreement"] += 1
            totals["agreement_exact"] += int(first)
            totals["agreement_exact_unpaired"] += int(first and status == "unpaired")
    return totals


def study(base, previous, dest, limit=24):
    import cv2

    from .corpus_benchmark import verify
    from .sheet_diagnostics import diagnose

    cv2.setNumThreads(1)
    dest.mkdir()
    inputs = base / "inputs"
    manifest = list(map(json.loads, (inputs / "manifest.jsonl").read_bytes().splitlines()))
    for item in manifest:
        data = predict(inputs, item, limit)
        (dest / (item["id"] + ".json")).write_text(json.dumps(data))
    verify(base)
    totals = Counter()
    checks = json.loads((previous / "review.json").read_bytes())["details"]
    for item in manifest:
        key = item["id"]
        data = json.loads((dest / (key + ".json")).read_bytes())
        old = json.loads((previous / (key + ".cad.json")).read_bytes())
        if data["source"] != item or old["source"] != item:
            raise ValueError("changed prediction or source")
        reference = json.loads((base / "reference" / (key + ".json")).read_bytes())
        rows = [e for e in old["entities"] if e["type"] in ("TEXT", "MTEXT")]
        assignments = {}
        report = diagnose(reference, rows, old["label_targets"], assignments=assignments)
        if report["strict"] != checks[key]["oriented_matched"]:
            raise ValueError("different strict baseline")
        totals.update(measure(reference, data["rows"], assignments))
    (dest / "summary.json").write_text(json.dumps(totals, indent=2))
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "previous", "dest"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--limit", type=int, default=24, choices=range(1, 241), metavar="1..240")
    print(json.dumps(study(**vars(parser.parse_args()))))
