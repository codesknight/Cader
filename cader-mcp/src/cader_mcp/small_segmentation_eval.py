"""Character-level box recall on the independent P3.15 synthetic test split."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np

from .cad_ocr_annotations import load_image, rotate_box
from .cad_ocr_dataset import file_digest
from .small_regions import character_boxes


def iou(a, b):
    x, y, r, d = a
    s, t, u, v = b
    area = max(0, min(r, u) - max(x, s)) * max(0, min(d, v) - max(y, t))
    return area / ((r - x) * (d - y) + (u - s) * (v - t) - area)


def hits(expected, predicted):
    # Ordered comparison along the reading direction. Each prediction is consumed once.
    n = len(expected)
    m = len(predicted)
    score = [[0] * (m + 1) for _ in range(n + 1)]
    for i, a in enumerate(expected, 1):
        for j, b in enumerate(predicted, 1):
            score[i][j] = max(
                score[i - 1][j], score[i][j - 1], score[i - 1][j - 1] + (iou(a, b) >= 0.5)
            )
    return int(score[-1][-1])


def _blank(page, angle):
    line = np.rot90(page, -angle // 90)
    spans = np.flatnonzero(np.diff(np.r_[0, line.any(0), 0])).reshape(-1, 2)
    result = []
    for left, right in spans:
        x, y, w, h = cv2.boundingRect(line[:, left:right])
        result.append(rotate_box([left + x, y, left + x + w, y + h], line.shape, angle // 90))
    return result


def run(annotations):
    test = annotations / "test"
    manifest = json.loads((annotations / "manifest.json").read_bytes())["parts"]["test"]
    for file, key in [("images.zip", "images_sha256"), ("labels.jsonl", "labels_sha256")]:
        if file_digest(test / file) != manifest[key]:
            raise ValueError("changed test images or labels")
    results = defaultdict(Counter)
    with ZipFile(test / "images.zip") as archive, (test / "labels.jsonl").open("rb") as records:
        for item in map(json.loads, records):
            if item["kind"] != "line":
                continue
            angle = item["angle_deg"]
            raw = load_image(archive, item).astype(np.uint8)
            x, y, r, b = item["box"]
            scale = min(1.0, 12 / ((r - x) if angle % 180 else (b - y)))
            patch = raw[y:b, x:r]
            h, w = patch.shape
            page = cv2.resize(
                patch * 255,
                (max(1, round(w * scale)), max(1, round(h * scale))),
                interpolation=cv2.INTER_AREA,
            )
            page = (page >= 90).astype(np.uint8)
            expected = []
            for char in item["chars"]:
                a, c, u, d = char["box"]
                expected.append(
                    [
                        (a - x) * page.shape[1] / w,
                        (c - y) * page.shape[0] / h,
                        (u - x) * page.shape[1] / w,
                        (d - y) * page.shape[0] / h,
                    ]
                )
            boxes, weak = character_boxes(page, [0, 0, page.shape[1], page.shape[0]], angle)
            baseline = _blank(page, angle)
            score = hits(expected, boxes)
            data = dict(
                lines=1,
                reference=len(expected),
                found=len(boxes),
                hits=score,
                complete=int(len(expected) == score == len(boxes)),
                weak_cuts=len(weak),
                blank_found=len(baseline),
                blank_hits=hits(expected, baseline),
            )
            text = item["text"]
            category = (
                "han"
                if any("\u4e00" <= c <= "\u9fff" for c in text)
                else ("number" if text.isdigit() else "other")
            )
            for key in ("all", str(angle), category):
                results[key].update(data)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annotations", type=Path)
    print(json.dumps(run(**vars(parser.parse_args())), indent=2))
